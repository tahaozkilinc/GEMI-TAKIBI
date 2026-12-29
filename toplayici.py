"""Ana program.

  python toplayici.py          dinle, veritabanina yaz, Excel raporu uret
  python toplayici.py --test   yalnizca dinle ve liman basina gemi sayisini yaz

Ortam degiskenleri: AIS_ANAHTARI, AIS_ADRESI; normal modda ayrica
SUPABASE_URL ve SUPABASE_ANAHTARI. AIS_ADRESI https:// ile basliyorsa
MyShipTracking, wss:// ile basliyorsa AISStream bicimli kaynak kullanilir.
"""
import argparse
import asyncio
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import ais
import gecmis
import gelenler
import lineup
import mst
import rapor
from kurallar import DURAN_HIZ, bekliyor_mu, guncelle, sinyal_kontrol
from limanlar import BOLGELER, LIMANLAR, bul, yakin_limanlar
from veritabani import Veritabani

log = logging.getLogger("gemi")
KOK = Path(__file__).parent
GECMIS_SURESI = timedelta(days=90)   # Excel sayfasi icin; veritabaninda hepsi durur


def sinyal_say(gozlemler):
    """Her liman cevresinde bu calismada duyulan gemi sayisi (her tur gemi)."""
    say = Counter()
    for g in gozlemler:
        if g.get("lat") is not None:
            say.update(yakin_limanlar(g["lat"], g["lon"]))
    return say


def isle(eski, gozlemler, sinyaller, simdi, onceki_veri=()):
    """Kurallari uygular; (tum gemiler, degisen gemiler, olaylar, seferler) dondurur.

    onceki_veri: bir onceki calismada sinyal alinan limanlar (gelis ani icin).
    """
    hepsi, degisen, olaylar, seferler = dict(eski), {}, [], []
    for g in gozlemler:
        onceki = eski.get(g["mmsi"])
        tip = g.get("tip") or (onceki or {}).get("tip")
        if tip is not None and not ais.yuk_gemisi_mi(tip):
            # Tipi sonradan ogrenilen romorkor vb. bekleyen listesinde kalmasin.
            if onceki and onceki["bekleme_baslangic"]:
                hepsi[g["mmsi"]] = degisen[g["mmsi"]] = {
                    **onceki, "tip": tip, "bekleme_baslangic": None,
                    "bekleme_liman": None, "sinyal_kaybi": False, "sefer": None}
            continue
        if onceki is None and (g.get("lat") is None or bul(g["lat"], g["lon"])[0] is None):
            continue
        durum, yeni = guncelle(onceki, g)
        durum["sefer"], satirlar = gecmis.guncelle(
            (onceki or {}).get("sefer"), onceki, durum, g, onceki_veri)
        seferler += satirlar
        hepsi[g["mmsi"]] = degisen[g["mmsi"]] = durum
        olaylar += yeni
    gorulen = {g["mmsi"] for g in gozlemler}
    veri_olan = {ad for ad, n in sinyaller.items() if n}
    for mmsi, durum in eski.items():
        if mmsi not in gorulen:
            yeni_durum, yeni = sinyal_kontrol(durum, veri_olan, simdi)
            sefer, satirlar = gecmis.sessizlik(durum.get("sefer"), veri_olan, simdi)
            if yeni or sefer is not durum.get("sefer"):
                hepsi[mmsi] = degisen[mmsi] = {**yeni_durum, "sefer": sefer}
                olaylar += yeni
                seferler += satirlar
    return hepsi, degisen, olaylar, seferler


def yukleri_isle(hepsi, degisen, seferler, eslesen):
    """Eslesen line-up bilgisini acik seferlere ekler (hepsi, degisen, seferler guncellenir)."""
    for mmsi, liste in eslesen.items():
        sefer = hepsi[mmsi].get("sefer")
        yeni = gecmis.yuk_ekle(sefer, lineup.ozet(liste))
        if yeni is not sefer and yeni != sefer:
            hepsi[mmsi] = degisen[mmsi] = {**hepsi[mmsi], "sefer": yeni}
            if gecmis.durdu_mu(yeni):
                seferler.append(gecmis.satir(yeni))


def test_ozeti(gozlemler):
    """Baglanti testi ciktisi (satir listesi)."""
    sinyaller = sinyal_say(gozlemler)
    yuk, bekleyen, disarida = Counter(), Counter(), Counter()
    for g in gozlemler:
        if g.get("lat") is None or (g.get("tip") and not ais.yuk_gemisi_mi(g["tip"])):
            continue
        if g.get("tip"):
            yuk.update(yakin_limanlar(g["lat"], g["lon"]))
        liman, tur = bul(g["lat"], g["lon"])
        if bekliyor_mu(liman, tur, g.get("hiz"), g.get("nav_durum")):
            bekleyen[liman.ad] += 1
        elif liman is None and g.get("nav_durum") == 1 and (g.get("hiz") or 0) <= DURAN_HIZ:
            disarida[(round(g["lat"], 1), round(g["lon"], 1))] += 1
    satirlar = [f"{'Bolge':<13}{'Liman':<23}{'Gemi':>9}{'Yuk/tanker':>12}{'Bekleyen':>10}"]
    for bolge in BOLGELER:
        for l in (l for l in LIMANLAR if l.bolge == bolge):
            if sinyaller[l.ad]:
                satirlar.append(f"{bolge:<13}{l.ad:<23}{sinyaller[l.ad]:>9}"
                                f"{yuk[l.ad]:>12}{bekleyen[l.ad]:>10}")
            else:
                satirlar.append(f"{bolge:<13}{l.ad:<23}{rapor.VERI_YOK:>9}")
    if disarida:
        satirlar.append("Liman daireleri disinda demirli gemi kumeleri (enlem, boylam: adet):")
        satirlar += [f"  {a:.1f}, {b:.1f}: {n}" for (a, b), n in disarida.most_common(15)]
    return satirlar


def _ortam(*adlar):
    degerler = [os.environ.get(a, "").strip() for a in adlar]
    eksik = [a for a, d in zip(adlar, degerler) if not d]
    if eksik:
        sys.exit("Eksik ayar: " + ", ".join(eksik) + " (KURULUM.txt, GitHub Secrets bolumu)")
    return degerler


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("websockets").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(description="Karadeniz bekleyen gemi izleme")
    p.add_argument("--test", action="store_true", help="veritabanina yazmadan baglanti testi")
    p.add_argument("--sure", type=int, default=360, help="websocket kaynaginda dinleme suresi (saniye)")
    a = p.parse_args(argv)

    adres, anahtar = _ortam("AIS_ADRESI", "AIS_ANAHTARI")
    vt = eski = None
    if not a.test:
        # Once veritabani: ayar hatasi 6 dakika dinledikten sonra ortaya cikmasin.
        vt = Veritabani(*_ortam("SUPABASE_URL", "SUPABASE_ANAHTARI"))
        eski, onceki_veri = vt.gemileri_oku(), vt.onceki_sinyaller(datetime.now(timezone.utc))
        log.info("Veritabaninda kayitli gemi: %d", len(eski))

    if adres.startswith("http"):
        log.info("MyShipTracking sorgulaniyor")
        bekleyenler = {m: g["son_sinyal"] for m, g in (eski or {}).items()
                       if g["bekleme_baslangic"] or
                       (gecmis.durdu_mu(g["sefer"]) and gecmis.acik_mi(g["sefer"]))}
        toplam, hata = mst.topla(adres, anahtar, a.test, bekleyenler)
        if a.test:
            # Tek liman yeter: anahtarin bu sorguya izni var mi, onu gosterir.
            mst.gelenleri_sor(adres, anahtar, ["Samsun"], datetime.now(timezone.utc))
    else:
        log.info("AIS dinleniyor: %d saniye", a.sure)
        toplam, hata = asyncio.run(ais.topla(adres, anahtar, a.sure))
    gozlemler, simdi = list(toplam.gemiler.values()), datetime.now(timezone.utc)
    log.info("Alinan mesaj: %d, farkli gemi: %d", toplam.mesaj, len(gozlemler))

    if a.test:
        print("\n".join(test_ozeti(gozlemler)))
    else:
        sinyaller = sinyal_say(gozlemler)
        hepsi, degisen, olaylar, seferler = isle(eski, gozlemler, sinyaller, simdi, onceki_veri)
        satirlar, uyarilar = lineup.oku(KOK / "lineup")
        for u in uyarilar:
            log.warning("Line-up uyarisi: %s", u)
        klasor = KOK / "rapor"
        klasor.mkdir(exist_ok=True)
        yol = klasor / f"gemi_raporu_{simdi.astimezone(rapor.TSI):%Y-%m-%d_%H%M}.xlsx"
        not_ = hata or ("AIS baglantisi sorunsuz tamamlandi" if toplam.mesaj
                        else "AIS kaynagindan hic mesaj gelmedi")
        gemiler, kaynak = list(hepsi.values()), urlsplit(adres).hostname
        eslesen, kalan = lineup.eslestir(gemiler, satirlar, simdi.astimezone(rapor.TSI).date())
        yukleri_isle(hepsi, degisen, seferler, eslesen)
        # Ayni sefer iki kez yazilacaksa sonuncusu gecerlidir.
        seferler = {(s["mmsi"], s["liman"], s["yaklasma"]): s for s in seferler}
        gecmis_satirlari = {**vt.seferleri_oku(simdi - GECMIS_SURESI), **seferler}
        tahminler = vt.panel_oku().get("tahminler") or {}
        if adres.startswith("http"):
            # Bu sorgu yardimci bilgidir; hatasi calismayi basarisiz saymaz, sayfada yazar.
            tahminler.update(mst.gelenleri_sor(
                adres, anahtar, gelenler.sorulacaklar(tahminler, simdi), simdi)[0])
        gelen_satirlari = gelenler.hazirla(gemiler, tahminler, eslesen, simdi)
        liman_satirlari, gemi_satirlari = rapor.hazirla(
            gemiler, sinyaller, set(toplam.gemiler), eslesen)
        rapor.yaz(yol, liman_satirlari, gemi_satirlari, olaylar, kalan, uyarilar, simdi,
                  not_, kaynak, gecmis_satirlari.values(), gelen_satirlari)
        log.info("Rapor: %s (line-up satiri: %d, eslesen: %d)", yol.name, len(satirlar),
                 len(satirlar) - len(kalan))
        vt.kaydet(list(degisen.values()), olaylar, list(seferler.values()), {
            "zaman": simdi, "mesaj_sayisi": toplam.mesaj,
            "liman_sinyalleri": {l.ad: sinyaller[l.ad] for l in LIMANLAR}},
            {"id": 1, "zaman": simdi, "icerik": {
                "not": not_, "kaynak": kaynak, "limanlar": liman_satirlari,
                "gemiler": gemi_satirlari, "gelenler": gelen_satirlari,
                "tahminler": tahminler}})
        log.info("Kaydedilen gemi: %d, olay: %d, sefer: %d", len(degisen), len(olaylar),
                 len(seferler))

    if hata or not toplam.mesaj:
        log.error("SONUC: AIS verisi eksik veya yok. %s", hata or "Hic mesaj gelmedi.")
        return 1   # GitHub calismayi kirmizi gosterir ve e-posta atar
    return 0


if __name__ == "__main__":
    sys.exit(main())
