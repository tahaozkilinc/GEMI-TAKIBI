"""Liman ugrayislari (sefer) gecmisi. Ag veya veritabani kullanmaz.

Sefer: bir geminin bir limandaki tek ugrayisi. Acik veya son kapanan sefer gemi
durumunda ("sefer") durur; gt_seferler tablosuna satir olarak yazilir. Zamanlar
sinyal zamanidir: program 4 saatte bir baktigi icin gercek an daha erken olabilir.
"""
from datetime import timedelta

from kurallar import (AYNI_YER_KM, DURAN_HIZ, KAYIT_KAPATMA, KOPUKLUK,
                      bekliyor_mu, turkiye_varisi, yer_bul)
from lineup import BILINMIYOR, _sade
from limanlar import LIMANLAR, mesafe_km

ALANLAR = ("mmsi", "liman", "bolge", "ad", "imo", "tip", "yaklasma", "gelis_belirsiz",
           "nereden", "demir_baslangic", "demir_saat", "rihtim_baslangic", "rihtim_saat",
           "son_gorulme", "ayrilis", "ayrilis_nedeni", "draft_gelis", "draft_gidis",
           "varis_gidis", "sonraki_liman", "sonraki_zaman", "urun", "tonaj", "yuk_bilgi", "turkiyeye")
ZAMANLAR = ("yaklasma", "demir_baslangic", "rihtim_baslangic", "son_gorulme", "ayrilis",
            "sonraki_zaman")
SEFER_ARASI = timedelta(days=30)      # daha uzun arada baska limana gitmis olabilir
YUK_GECERLILIK = timedelta(days=20)   # line-up, gemi gelmeden en cok bu kadar once cikmis olmali
BOLGE = {l.ad: l.bolge for l in LIMANLAR}
LIMAN_ADLARI = {"Constanta": ("CONSTANTA", "CONSTANZA", "KOSTENCE"),
                "Odesa": ("ODESA", "ODESSA"),
                "Chornomorsk": ("CHORNOMORSK", "CHERNOMORSK", "ILYICHEVSK"),
                "Pivdennyi": ("PIVDENNYI", "PIVDENNY", "YUZHNY", "YUZHNYY"),
                "Novorossiysk": ("NOVOROSSIYSK", "NOVOROSSISK"),
                "Rostov-Azov": ("ROSTOV", "AZOV"), "Sulina (Tuna girisi)": ("SULINA",),
                "Izmail": ("IZMAIL", "ISMAIL"), "Burgas": ("BURGAS", "BOURGAS")}


def durdu_mu(sefer):
    """Yalnizca gecip giden gemi sefer sayilmaz ve kaydedilmez."""
    return bool(sefer and (sefer["demir_baslangic"] or sefer["rihtim_baslangic"]))


def acik_mi(sefer):
    return bool(sefer and not sefer["ayrilis"])


def satir(sefer):
    """Tablo satiri. turkiyeye: baska ulkeden cikip Turkiye'ye giden (goruldu veya bildirdi)."""
    turkiyeye = sefer["bolge"] != "Turkiye" and (
        BOLGE.get(sefer["sonraki_liman"]) == "Turkiye" or turkiye_varisi(sefer["varis_gidis"]) is not None)
    return {**{a: sefer[a] for a in ALANLAR}, "turkiyeye": turkiyeye}


def _hal(liman, tur, hiz, nav):
    """"demir", "rihtim" veya hareket halindeyse None."""
    if bekliyor_mu(liman, tur, hiz, nav):
        return "demir"
    if nav == 5 or (tur == "rihtim" and nav != 1 and hiz is not None and hiz <= DURAN_HIZ):
        return "rihtim"
    return None


def _kapat(sefer, zaman, neden):
    return {**sefer, "ayrilis": zaman, "ayrilis_nedeni": neden, "hal": None}


def guncelle(sefer, onceki, durum, gozlem, onceki_veri):
    """Yeni gozlemi sefere isler; (durumda tutulacak sefer, yazilacak satirlar) dondurur.

    onceki/durum: geminin gozlemden onceki ve sonraki durumu.
    onceki_veri: bir onceki calismada sinyal alinan limanlar.
    """
    if gozlem.get("lat") is None or (onceki and gozlem["zaman"] < onceki["son_sinyal"]):
        return sefer, []
    zaman, lat, lon = gozlem["zaman"], gozlem["lat"], gozlem["lon"]
    hiz, nav = gozlem.get("hiz"), gozlem.get("nav_durum")
    liman, tur = yer_bul(lat, lon, sefer["liman"] if acik_mi(sefer) else None)
    yazilacak = []

    if acik_mi(sefer):
        kopuk = (zaman - sefer["son_gorulme"] > KOPUKLUK
                 and mesafe_km(lat, lon, sefer["lat"], sefer["lon"]) > AYNI_YER_KM)
        if kopuk or liman is None or liman.ad != sefer["liman"]:
            if kopuk and liman and liman.ad == sefer["liman"]:
                # Arada gidip gelmis; ne zaman ayrildigi bilinmiyor.
                sefer = _kapat(sefer, sefer["son_gorulme"], "sinyal kesikken ayrilmis")
            else:
                sefer = _kapat(sefer, zaman, "baska yerde goruldu")
                sefer["draft_gidis"] = durum["draft"] or sefer["draft_gidis"]
                sefer["varis_gidis"] = durum["varis"]
            yazilacak.append(sefer)

    if liman is None:
        return sefer, [satir(s) for s in yazilacak if durdu_mu(s)]

    if not acik_mi(sefer):
        nereden = None
        if durdu_mu(sefer) and zaman - sefer["ayrilis"] <= SEFER_ARASI:
            nereden = sefer["liman"]
            yazilacak = [{**sefer, "sonraki_liman": liman.ad, "sonraki_zaman": zaman}]
        sefer = {**dict.fromkeys(ALANLAR), "mmsi": gozlem["mmsi"], "liman": liman.ad,
                 "bolge": liman.bolge, "yaklasma": zaman, "nereden": nereden,
                 "gelis_belirsiz": liman.ad not in onceki_veri,
                 "demir_saat": 0, "rihtim_saat": 0, "hal": None, "son_gorulme": zaman}
    else:
        sefer = dict(sefer)

    hal = _hal(liman, tur, hiz, nav)
    if hal:
        if hal == sefer["hal"]:
            sefer[f"{hal}_saat"] = round(
                sefer[f"{hal}_saat"] + (zaman - sefer["son_gorulme"]).total_seconds() / 3600, 3)
        sefer[f"{hal}_baslangic"] = sefer[f"{hal}_baslangic"] or zaman
    sefer.update(hal=hal, son_gorulme=zaman, lat=lat, lon=lon, ad=durum["ad"],
                 imo=durum["imo"], tip=durum["tip"], varis_gidis=durum["varis"],
                 draft_gelis=sefer["draft_gelis"] or durum["draft"],
                 draft_gidis=durum["draft"])
    yazilacak.append(sefer)
    return sefer, [satir(s) for s in yazilacak if durdu_mu(s)]


def sessizlik(sefer, veri_olan, simdi):
    """7 gundur duyulmayan geminin seferini son gorulme aninda kapatir."""
    if (acik_mi(sefer) and sefer["liman"] in veri_olan
            and simdi - sefer["son_gorulme"] > KAYIT_KAPATMA):
        sefer = _kapat(sefer, sefer["son_gorulme"], "sinyal kesildi, ayrilis ani bilinmiyor")
        return sefer, [satir(sefer)] if durdu_mu(sefer) else []
    return sefer, []


def _liman_adi_mi(metin, liman):
    adlar = LIMAN_ADLARI.get(liman) or (_sade(liman),)
    return any(ad in _sade(metin) for ad in adlar)


def yuk_ekle(sefer, lu):
    """Line-up ozetini sefere yazar; yalnizca yukleme veya varis limani bu limansa."""
    if (not acik_mi(sefer) or lu["urun"] == BILINMIYOR
            or lu["tarih"] < (sefer["yaklasma"] - YUK_GECERLILIK).date()
            or not (_liman_adi_mi(lu["liman"], sefer["liman"])
                    or _liman_adi_mi(lu["varis"], sefer["liman"]))):
        return sefer
    yol = " > ".join(filter(None, (lu["liman"], lu["varis"])))
    bilgi = ", ".join(filter(None, (yol, lu["islem"], lu["kaynak"], f"{lu['tarih']:%d.%m.%Y}")))
    return {**sefer, "urun": lu["urun"], "tonaj": str(lu["tonaj"]), "yuk_bilgi": bilgi}


def draft_yorumu(s):
    """Draft farkindan ne anlasildigi. Kesin bilgi degildir."""
    if not s["draft_gelis"] or not s["draft_gidis"]:
        return ""
    fark = round(s["draft_gidis"] - s["draft_gelis"], 1)
    return "yuklemis olabilir" if fark >= 0.5 else "bosaltmis olabilir" if fark <= -0.5 else ""
