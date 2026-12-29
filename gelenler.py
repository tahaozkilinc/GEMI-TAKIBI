"""Izlenen limanlara gelmekte olan yuk gemileri. Ag veya veritabani kullanmaz.

Iki kaynak birlestirilir:
  tahmin   : MyShipTracking "Expected Arrivals". Cikis yeri fark etmez, ama yalnizca
             kaynagin karasal AIS ile gordugu gemiler; nereden geldigini vermez.
  bildirim : izlenen limanlarda gorulmus geminin AIS'e yazdigi varis.
"""
import re
from datetime import datetime, timedelta, timezone

import gecmis
import lineup
from kurallar import BOGAZ
from limanlar import LIMANLAR, UNLOCODE

BILDIRIM_OMRU = timedelta(days=10)   # daha eski sinyalin varisi artik gecerli sayilmaz
ETA_PAYI = timedelta(hours=24)       # tahmini varis bu kadar gectiyse gemi listeden cikar
SORGU_ARASI = timedelta(hours=20)    # 4 saatte bir calisan program gunde bir kez sorar
KOD_LIMANI = {kod: liman for liman, kodlar in UNLOCODE.items() for kod in kodlar}
AD_LIMANI = {ad: l.ad for l in LIMANLAR
             for ad in gecmis.LIMAN_ADLARI.get(l.ad) or (l.ad.upper(),)}


def hedef_limani(varis):
    """AIS varis metninin gosterdigi izlenen liman; anlasilmiyorsa None."""
    hedef = re.split(r">+", (varis or "").upper())[-1].strip()
    if not hedef or BOGAZ.search(hedef):
        return None
    kod = re.fullmatch(r"([A-Z]{2})[\s\-/.]*([A-Z]{3})", hedef)
    if kod and kod[1] + kod[2] in KOD_LIMANI:
        return KOD_LIMANI[kod[1] + kod[2]]
    bulunan = {AD_LIMANI[k] for k in re.findall(r"[A-Z]+", hedef) if k in AD_LIMANI}
    return bulunan.pop() if len(bulunan) == 1 else None


def ais_eta(metin, simdi):
    """AIS ETA'sinda yil yoktur: simdiye en yakin yil alinir. Gecmis ETA eskidir, None verir."""
    m = re.fullmatch(r"(\d\d)\.(\d\d) (\d\d):(\d\d) UTC", metin or "")
    if not m:
        return None
    gun, ay, saat, dakika = map(int, m.groups())
    adaylar = []
    for yil in (simdi.year - 1, simdi.year, simdi.year + 1):
        try:
            adaylar.append(datetime(yil, ay, gun, saat, dakika, tzinfo=timezone.utc))
        except ValueError:
            pass
    eta = min(adaylar, key=lambda z: abs(z - simdi), default=None)
    return eta if eta and eta >= simdi else None


def sorulacaklar(tahminler, simdi):
    """Bugun henuz sorulmamis limanlar."""
    return [l.ad for l in LIMANLAR if l.ad not in tahminler
            or simdi - datetime.fromisoformat(tahminler[l.ad]["zaman"]) > SORGU_ARASI]


def _cikis(g):
    """(nereden, cikis zamani, hal). hal: "limanda", "yolda" veya "" (bilinmiyor)."""
    sefer = g["sefer"] if g else None
    if not gecmis.durdu_mu(sefer):
        return None, None, "yolda" if g and g["liman"] is None else ""
    if gecmis.acik_mi(sefer):
        return sefer["liman"], None, "limanda"
    kesin = sefer["ayrilis_nedeni"] == "baska yerde goruldu"
    return sefer["liman"], sefer["ayrilis"] if kesin else None, "yolda" if kesin else ""


def hazirla(gemiler, tahminler, eslesen, simdi):
    """Rapor ve sayfa satirlari; ETA'si yakin olan once.

    tahminler: {liman: {"zaman", "gemiler": [mst.varis_coz sonucu]}}
    """
    kayitli = {g["mmsi"]: g for g in gemiler if simdi - g["son_sinyal"] <= BILDIRIM_OMRU}
    satirlar = {}

    def ekle(liman, mmsi, g, **ek):
        nereden, cikis, hal = _cikis(g)
        if nereden == liman:      # az once oradan ayrilmis; ne yaptigi bilinmiyor
            nereden, cikis = None, None
        lu = lineup.ozet(eslesen.get(mmsi))
        satirlar[liman, mmsi] = {
            "liman": liman, "bolge": gecmis.BOLGE[liman], "mmsi": mmsi, "nereden": nereden,
            "cikis": cikis, "hal": hal, "urun": lu["urun"], "tonaj": lu["tonaj"],
            "varis": g["varis"] if g else None, "draft": g["draft"] if g else None,
            "son_sinyal": g["son_sinyal"] if g else None, **ek}

    for mmsi, g in kayitli.items():
        liman, sefer = hedef_limani(g["varis"]), g["sefer"]
        # Limandan ayrilip varisini degistirmemis gemi oraya geliyor sayilmaz.
        if liman and g["liman"] != liman and not (sefer and sefer["liman"] == liman):
            ekle(liman, mmsi, g, gemi=g["ad"], imo=g["imo"], ais_tip=g["tip"], tip=None, dwt=None,
                 eta=ais_eta(g["eta"], simdi), kaynak="bildirim")
    for liman, t in tahminler.items():
        for v in t["gemiler"]:
            g, eta = kayitli.get(v["mmsi"]), v["eta"] and datetime.fromisoformat(v["eta"])
            if (g and g["liman"] == liman) or (eta and simdi - eta > ETA_PAYI):
                continue
            ekle(liman, v["mmsi"], g, gemi=v["ad"] or (g and g["ad"]),
                 imo=v["imo"] or (g and g["imo"]), ais_tip=v["ais_tip"], tip=v["tip"],
                 dwt=v["dwt"], eta=eta, kaynak="tahmin")
    uzak = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(satirlar.values(), key=lambda s: (s["eta"] or uzak, s["gemi"] or "", s["mmsi"]))
