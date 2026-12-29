"""MyShipTracking REST istemcisi (API v2).

Alan sorgusu basit yanitta gemi basina 1, ayrintili yanitta 3 kredi harcar;
bir istek en fazla 500 kredi ve 500 gemidir. Bos sonuc ucretsizdir.
"""
import logging
from datetime import datetime, timezone

import requests

from ais import Toplam, _metin, imo_gecerli
from limanlar import CIKIS_PAYI_KM, LIMANLAR, UNLOCODE, kutu

log = logging.getLogger("gemi")
KAYIT_SINIRI = 500
TOPLU_SINIR = 100
HATALAR = {
    "ERR_NO_KEY": "anahtar gonderilmedi",
    "ERR_INVALID_KEY": "anahtar gecersiz",
    "ERR_NOACCESS": "anahtarin bu sorguya izni yok",
    "ERR_NO_CREDITS": "kredi bitti",
    "ERR_RATE_LIMIT": "istek siniri asildi",
}


class DurdurucuHata(Exception):
    """Sonraki istekler de basarisiz olacagi icin devam edilmez."""


def kutular():
    """Limanlari kapsayan (guney, bati, kuzey, dogu) kutulari.

    Kesisen kutular birlestirilir ki ayni gemi icin iki kez kredi harcanmasin.
    """
    sonuc = []
    for liman in LIMANLAR:
        yeni = kutu(liman, CIKIS_PAYI_KM)
        while kesisen := [k for k in sonuc if k[0] <= yeni[2] and yeni[0] <= k[2]
                          and k[1] <= yeni[3] and yeni[1] <= k[3]]:
            sonuc = [k for k in sonuc if k not in kesisen]
            hepsi = kesisen + [yeni]
            yeni = (min(k[0] for k in hepsi), min(k[1] for k in hepsi),
                    max(k[2] for k in hepsi), max(k[3] for k in hepsi))
        sonuc.append(yeni)
    return sonuc


def _sayi(deger, tur=float):
    try:
        return tur(deger)
    except (TypeError, ValueError):
        return None


def _tarih(deger):
    try:
        z = datetime.fromisoformat(str(deger).replace(" UTC", ""))
    except ValueError:
        return None
    return z if z.tzinfo else z.replace(tzinfo=timezone.utc)


def coz(k, simdi):
    """API kaydini gozleme cevirir; kullanilamayan kayitta None verir."""
    mmsi, zaman = _sayi(k.get("mmsi"), int), _tarih(k.get("received"))
    lat, lon = _sayi(k.get("lat")), _sayi(k.get("lng"))
    if not mmsi or zaman is None or lat is None or lon is None \
            or abs(lat) > 90 or abs(lon) > 180:
        return None
    # Ayrintili yanitta AIS tip kodu, basit yanitta yalnizca grup kodu vardir.
    tip, grup = _sayi(k.get("ais_type"), int), _sayi(k.get("vtype"), int)
    if not tip and grup:
        tip = {7: 70, 8: 80}.get(grup, 99)
    hiz, nav = _sayi(k.get("speed")), _sayi(k.get("nav_status"), int)
    draft, imo, eta = _sayi(k.get("draught")), _sayi(k.get("imo"), int), _tarih(k.get("eta"))
    return {"mmsi": mmsi, "zaman": min(zaman, simdi), "lat": lat, "lon": lon,
            "hiz": hiz if hiz is not None and 0 <= hiz < 102.2 else None,
            "nav_durum": nav if nav != 15 else None,
            "ad": _metin(k.get("vessel_name")), "imo": imo if imo_gecerli(imo) else None,
            "tip": tip or None, "draft": round(draft, 1) if draft and draft > 0 else None,
            "varis": _metin(k.get("destination")),
            "eta": f"{eta:%d.%m %H:%M} UTC" if eta else None}


def varis_coz(k):
    """Beklenen varis kaydi; yuk gemisi veya tanker degilse None verir."""
    mmsi, grup = _sayi(k.get("mmsi"), int), _sayi(k.get("vtype"), int)
    if not mmsi or grup not in (7, 8):
        return None
    imo, eta = _sayi(k.get("imo"), int), _tarih(k.get("eta_utc"))
    return {"mmsi": mmsi, "ad": _metin(k.get("vessel_name")),
            "imo": imo if imo_gecerli(imo) else None, "ais_tip": grup * 10,
            "tip": _metin(k.get("vessel_type")), "dwt": _sayi(k.get("dwt"), int) or None,
            "eta": eta.isoformat() if eta else None}


class LimanYok(RuntimeError):
    """Kaynak bu limani tanimiyor; "gelen gemi yok" ile karistirilmamali."""


class Istemci:
    def __init__(self, adres, anahtar):
        self.taban = adres.rstrip("/") + "/api/v2/"
        self.oturum = requests.Session()
        self.oturum.headers["Authorization"] = f"Bearer {anahtar}"
        self.harcanan = 0

    def _al(self, yol, **parametreler):
        try:
            c = self.oturum.get(self.taban + yol, params=parametreler, timeout=30)
            self.harcanan += _sayi(c.headers.get("X-Credit-Charged"), int) or 0
            govde = c.json()
        except requests.exceptions.JSONDecodeError:
            raise RuntimeError(f"HTTP {c.status_code}, yanit okunamadi") from None
        except requests.RequestException as e:
            raise RuntimeError(type(e).__name__) from None
        if c.ok and govde.get("status") == "success":
            return govde.get("data") or []
        kod = str(govde.get("code"))
        if "NOT_FOUND" in kod:
            if yol == "port/estimate":
                raise LimanYok("liman kaynakta bulunamadi")
            return []
        if c.status_code in (401, 402, 403, 429):
            raise DurdurucuHata(HATALAR.get(kod, f"HTTP {c.status_code} {kod}"))
        raise RuntimeError(f"HTTP {c.status_code} {kod}")

    def hesap(self):
        return self._al("account/info")

    def alan(self, k, ayrinti):
        return self._al("vessel/zone", minlat=round(k[0], 4), minlon=round(k[1], 4),
                        maxlat=round(k[2], 4), maxlon=round(k[3], 4), response=ayrinti)

    def beklenen(self, kod):
        return self._al("port/estimate", unloco=kod)

    def gemiler(self, mmsiler):
        return self._al("vessel/bulk", mmsi=",".join(map(str, mmsiler)), response="extended")


def aylik_kredi(kutu_sayilari, calisma=186):
    """Gorulen gemi sayisina gore normal modun aylik kredi tahmini."""
    return calisma * sum(min(3 * n, 500) for n in kutu_sayilari)


def topla(adres, anahtar, test, bekleyenler):
    """Tum limanlari bir kez sorgular; (Toplam, hata metni) verir.

    bekleyenler: {mmsi: son sinyal}. Bekleyip de kutularda gorulmeyen gemi ayrica
    sorulur; yoksa limandan ayrilan gemi "sinyal kaybi" gibi gorunurdu.
    """
    istemci, toplam, hatalar, sayilar = Istemci(adres, anahtar), Toplam(), [], []
    simdi = datetime.now(timezone.utc)
    try:
        for k in kutular():
            try:
                kayitlar = istemci.alan(k, "simple" if test else "extended")
            except RuntimeError as e:
                hatalar.append(f"alan sorgusu {k[0]:.1f},{k[1]:.1f}: {e}")
                continue
            sayilar.append(len(kayitlar))
            if len(kayitlar) >= KAYIT_SINIRI:
                hatalar.append(f"alan {k[0]:.1f},{k[1]:.1f}: 500 kayit siniri doldu, liste eksik")
            for g in filter(None, (coz(x, simdi) for x in kayitlar)):
                toplam.ekle(g)
        eksik = sorted(set(bekleyenler) - set(toplam.gemiler))
        for i in range(0, len(eksik), TOPLU_SINIR):
            try:
                kayitlar = istemci.gemiler(eksik[i:i + TOPLU_SINIR])
            except RuntimeError as e:
                hatalar.append(f"toplu gemi sorgusu: {e}")
                continue
            for g in filter(None, (coz(x, simdi) for x in kayitlar)):
                # Son bilinen konum eskiyse gemi bu calismada duyulmus sayilmaz.
                if g["mmsi"] in bekleyenler and g["zaman"] > bekleyenler[g["mmsi"]]:
                    toplam.ekle(g)
    except DurdurucuHata as e:
        hatalar.append(f"MyShipTracking istegi reddetti: {e}")
    log.info("Harcanan kredi: %d", istemci.harcanan)
    try:
        h = istemci.hesap()
        log.info("Kalan kredi: %s, gecerlilik: %s", h["available_coins"], h.get("expire_date"))
    except (DurdurucuHata, RuntimeError, KeyError, TypeError):
        log.info("Kalan kredi okunamadi")
    if test and sayilar:
        log.info("Normal modda 4 saatte bir calisma icin aylik kredi tahmini: %d",
                 aylik_kredi(sayilar))
    hata = "; ".join(hatalar).replace(anahtar, "***") or None
    if hata:
        log.warning(hata)
    return toplam, hata


def gelenleri_sor(adres, anahtar, limanlar, simdi):
    """Limanlara beklenen gemileri sorar (kayit basina 1 kredi).

    ({liman: {"zaman", "sonuc", "gemiler"}}, hata metni) verir. Hata alinan liman
    sonucta yoktur: eski bilgisi korunur ve sonraki calismada yeniden sorulur.
    """
    istemci, sonuc, hatalar = Istemci(adres, anahtar), {}, []
    for liman in limanlar:
        kayitlar, taninan, hata = [], False, None
        for kod in UNLOCODE[liman]:
            try:
                kayitlar += istemci.beklenen(kod)
                taninan = True
            except LimanYok:
                pass
            except DurdurucuHata as e:
                hatalar.append(f"beklenen varis sorgusu reddedildi: {e}")
                break
            except RuntimeError as e:
                hata = f"beklenen varis {liman}: {e}"
        if hatalar and hatalar[-1].startswith("beklenen varis sorgusu"):
            break
        if hata:
            hatalar.append(hata)
            continue
        gemiler = {g["mmsi"]: g for g in filter(None, map(varis_coz, kayitlar))}
        sonuc[liman] = {"zaman": simdi.isoformat(), "sonuc": "tamam" if taninan else "bulunamadi",
                        "gemiler": list(gemiler.values())}
    log.info("Beklenen varis: %d liman soruldu, %d gemi, %d kredi", len(sonuc),
             sum(len(s["gemiler"]) for s in sonuc.values()), istemci.harcanan)
    hata = "; ".join(hatalar).replace(anahtar, "***") or None
    if hata:
        log.warning(hata)
    return sonuc, hata
