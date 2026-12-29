"""AIS websocket istemcisi (AISStream mesaj bicimi)."""
import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone

import websockets

from limanlar import KUTULAR

log = logging.getLogger("gemi")
MESAJ_TURLERI = ["PositionReport", "ShipStaticData"]


class AnahtarHatasi(Exception):
    """Saglayici aboneligi reddetti; yeniden denemek ise yaramaz."""


def abonelik(anahtar):
    return {"APIKey": anahtar,
            "BoundingBoxes": [[list(a), list(b)] for a, b in KUTULAR],
            "FilterMessageTypes": MESAJ_TURLERI}


def imo_gecerli(imo):
    """IMO numarasinin son hanesi, ilk alti hanenin kontrol hanesidir."""
    s = str(imo or "")
    return (len(s) == 7 and s.isdigit()
            and sum(int(c) * k for c, k in zip(s, range(7, 1, -1))) % 10 == int(s[6]))


def _metin(deger):
    s = re.sub(r"[^\x20-\x7e]", "", str(deger or "")).split("@")[0].strip()
    return s or None


def _zaman(meta, simdi):
    # Ornek: "2026-12-29 18:22:32.318353373 +0000 UTC"
    m = re.match(r"(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)", str(meta.get("time_utc") or ""))
    if not m:
        return simdi
    z = datetime.fromisoformat(f"{m[1]}T{m[2]}+00:00")
    return min(z, simdi)


def coz(mesaj, simdi):
    """Ham mesaji gozleme cevirir; kullanilamayan mesajda None verir."""
    tur = mesaj.get("MessageType")
    if tur not in MESAJ_TURLERI:
        return None
    ic = (mesaj.get("Message") or {}).get(tur) or {}
    meta = mesaj.get("MetaData") or mesaj.get("Metadata") or {}
    mmsi = ic.get("UserID") or meta.get("MMSI")
    if not mmsi or ic.get("Valid") is False:
        return None
    g = {"mmsi": int(mmsi), "zaman": _zaman(meta, simdi)}
    if tur == "PositionReport":
        lat, lon = ic.get("Latitude"), ic.get("Longitude")
        if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
            return None   # 91 / 181 AIS'te "konum yok" demektir
        hiz, nav = ic.get("Sog"), ic.get("NavigationalStatus")
        g.update(lat=lat, lon=lon,
                 hiz=hiz if hiz is not None and 0 <= hiz < 102.2 else None,
                 nav_durum=nav if nav != 15 else None,
                 ad=_metin(meta.get("ShipName")))
    else:
        imo, draft, eta = ic.get("ImoNumber"), ic.get("MaximumStaticDraught"), ic.get("Eta") or {}
        ay, gun = eta.get("Month") or 0, eta.get("Day") or 0
        saat, dakika = eta.get("Hour", 24), eta.get("Minute", 60)
        eta_metni = None
        if 1 <= ay <= 12 and 1 <= gun <= 31:
            eta_metni = f"{gun:02d}.{ay:02d}"
            if saat < 24 and dakika < 60:
                eta_metni += f" {saat:02d}:{dakika:02d} UTC"
        g.update(imo=int(imo) if imo_gecerli(imo) else None,
                 ad=_metin(ic.get("Name")) or _metin(meta.get("ShipName")),
                 tip=ic.get("Type") or None,
                 draft=round(draft, 1) if draft and draft > 0 else None,
                 varis=_metin(ic.get("Destination")), eta=eta_metni)
    return g


def yuk_gemisi_mi(tip):
    """70-79 kuru yuk, 80-89 tanker (bitkisel yag da tankerle tasinir)."""
    return tip is not None and 70 <= tip <= 89


class Toplam:
    """Dinleme boyunca gemi basina son bilgiyi biriktirir."""

    def __init__(self):
        self.gemiler, self.mesaj = {}, 0

    def ekle(self, g):
        self.mesaj += 1
        eski = self.gemiler.setdefault(g["mmsi"], {})
        yeni_mi = not eski or g["zaman"] >= eski["zaman"]
        for alan, deger in g.items():
            if yeni_mi and alan in ("hiz", "nav_durum"):
                eski[alan] = deger      # "bilinmiyor" eski degeri gecersiz kilar
            elif deger is not None and (yeni_mi or eski.get(alan) is None):
                eski[alan] = deger


async def _dinle(url, anahtar, bitis, toplam):
    async with websockets.connect(url, compression="deflate", open_timeout=20,
                                  close_timeout=2, max_queue=4096) as ws:
        await ws.send(json.dumps(abonelik(anahtar)))
        while (kalan := bitis - time.monotonic()) > 0:
            try:
                ham = await asyncio.wait_for(ws.recv(), kalan)
            except asyncio.TimeoutError:
                return
            try:
                mesaj = json.loads(ham)
            except ValueError:
                continue
            if not isinstance(mesaj, dict):
                continue
            hata = mesaj.get("error") or mesaj.get("Error")
            if hata:
                raise AnahtarHatasi(str(hata))
            g = coz(mesaj, datetime.now(timezone.utc))
            if g:
                toplam.ekle(g)


async def topla(url, anahtar, sure):
    """sure saniye dinler. Kopan baglantiyi yeniler. (Toplam, hata metni) verir."""
    toplam, bitis, bekle, hata = Toplam(), time.monotonic() + sure, 2, None
    while time.monotonic() < bitis:
        try:
            await _dinle(url, anahtar, bitis, toplam)
        except AnahtarHatasi as e:
            hata = f"Saglayici aboneligi reddetti: {e}"
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as e:
            hata = f"Baglanti hatasi: {type(e).__name__}: {e}"
        else:
            hata = None
            continue
        hata = hata.replace(anahtar, "***")
        log.warning(hata)
        if "reddetti" in hata:
            break
        await asyncio.sleep(max(0, min(bekle, bitis - time.monotonic())))
        bekle = min(bekle * 2, 30)
    return toplam, hata
