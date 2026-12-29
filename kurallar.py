"""Olay kurallari. Ag veya veritabani kullanmaz; ayni girdiye hep ayni sonucu verir.

Gemi durumu bir sozluktur (alanlar: ALANLAR). Olay turleri:
  BEKLEME_BASLADI, AYRILMA, SINYAL_KAYBI, DRAFT_ARTISI, TURKIYE_VARISI
"""
import re
from datetime import timedelta

from limanlar import CIKIS_PAYI_KM, bul, mesafe_km

DURAN_HIZ = 1.0            # knot; bu hizda veya altinda duran sayilir
AYRILMA_HIZI = 3.0         # knot; demirde salinan gemi ayrildi sayilmasin diye yuksek
SINYAL_KAYBI = timedelta(hours=12)
KAYIT_KAPATMA = timedelta(days=7)
KOPUKLUK = timedelta(hours=72)
AYNI_YER_KM = 2.0
DRAFT_ESIGI = 0.5          # metre

ALANLAR = ("mmsi", "imo", "ad", "tip", "draft", "draft_referans", "varis", "eta",
           "lat", "lon", "hiz", "nav_durum", "son_sinyal", "liman", "bolge",
           "bekleme_liman", "bekleme_baslangic", "sinyal_kaybi", "sefer")
STATIK = ("imo", "ad", "tip", "draft", "varis", "eta")

# UN/LOCODE listesinde deniz limani islevi olan Turkiye kodlari (harfli olanlar).
TR_KODLARI = frozenset("""
ADA ADY AKB AKC AKD AKY ALA ALI AMA AMR ANA AUT AYA AYD AYT AYV BBI BBP BDM BEY
BHN BOG BOL BOT BTS BUY BXN BZB BZC BZI CAM CES CID CKZ CUB DAR DAT DIK DIL DRC
DYL EDI EDO ENE ERE ERK EYP FAS FET FIN FOC FRZ GCA GCK GEB GEL GEM GIR GKV GOR
GTA GUL GZE HAR HAS HAY HER HIS HOP IDM IDS IGN INE ISK IST IZM IZT KAR KAS KBS
KBY KFK KFZ KKY KMR KMX KOC KPE KRB KRS KRT KSP KUS LMA MAD MAL MER MFZ MIM MPT
MRA MRM MUD MVG NEM ODU ORD PEN PLP PZR RIZ RZY SER SIC SIL SLE SRL SRS SSX SUR
SUT TAS TEK TGT TIR TUR TUT TUZ TZX UNY URL USK VAK YAL YAR YIK YPO ZEY ZON
""".split())
TR_ADLARI = ("SAMSUN", "MERSIN", "ISKENDERUN", "TEKIRDAG", "BANDIRMA", "DERINCE",
             "IZMIR", "ALIAGA", "GEMLIK", "MUDANYA", "KARASU", "TRABZON", "GIRESUN",
             "ORDU", "UNYE", "FATSA", "RIZE", "HOPA", "ZONGULDAK", "EREGLI", "BARTIN",
             "INEBOLU", "SINOP", "ANTALYA", "CEYHAN", "TASUCU", "TUZLA", "GEBZE",
             "DILISKELESI", "IZMIT", "KOCAELI", "ISTANBUL", "AMBARLI", "HAYDARPASA",
             "CANAKKALE", "TURKEY", "TURKIYE")
BOGAZ = re.compile(r"BOSPHORUS|BOSPORUS|BOGAZ|DARDANELLES|STRAIT|TRANSIT")


def turkiye_varisi(varis):
    """AIS varis metni Turkiye'yi gosteriyorsa varis kismini, yoksa None verir.

    Metni gemi personeli elle yazar. Bogaz gecisi yazanlar sayilmaz.
    """
    if not varis:
        return None
    hedef = re.split(r">+", varis.upper())[-1].strip()
    if not hedef or BOGAZ.search(hedef):
        return None
    kod = re.fullmatch(r"TR[\s\-/.]*([A-Z]{3})", hedef)
    if kod and kod.group(1) in TR_KODLARI:
        return hedef
    kelimeler = re.findall(r"[A-Z]+", hedef)
    return hedef if any(ad in kelimeler for ad in TR_ADLARI) else None


def yer_bul(lat, lon, simdiki):
    """bul() gibi; ama simdiki limaninin kenarinda salinan gemi disarida sayilmaz."""
    liman, tur = bul(lat, lon)
    if liman is None and simdiki:
        payli, payli_tur = bul(lat, lon, CIKIS_PAYI_KM)
        if payli and payli.ad == simdiki:
            return payli, payli_tur
    return liman, tur


def bekliyor_mu(liman, tur, hiz, nav):
    """nav: AIS seyir durumu (1 demirli, 5 bagli). hiz None ise bilinmiyor."""
    if liman is None or tur != "demir" or nav == 5:
        return False
    if liman.nehir and nav != 1:
        return False
    return nav == 1 if hiz is None else hiz <= DURAN_HIZ


def _olay(durum, tur, zaman, liman, **detay):
    return {"mmsi": durum["mmsi"], "tur": tur, "zaman": zaman,
            "liman": liman, "ad": durum["ad"], "detay": detay}


def _saat(sure):
    return round(sure.total_seconds() / 3600, 1)


def _beklemeyi_bitir(durum, zaman, son_gorulme, **detay):
    olay = _olay(durum, "AYRILMA", zaman, durum["bekleme_liman"],
                 bekleme_saat=_saat(son_gorulme - durum["bekleme_baslangic"]), **detay)
    durum.update(bekleme_liman=None, bekleme_baslangic=None, sinyal_kaybi=False)
    return olay


def guncelle(onceki, gozlem):
    """Bir gemi icin yeni gozlemi isler; (yeni durum, olaylar) dondurur.

    gozlem: mmsi, zaman ve bilinen alanlar. Konum gelmediyse lat/lon yoktur.
    """
    durum = {a: None for a in ALANLAR}
    durum["sinyal_kaybi"] = False
    if onceki:
        durum.update({a: onceki.get(a) for a in ALANLAR})
        if gozlem["zaman"] < onceki["son_sinyal"]:
            return durum, []
    durum["mmsi"] = gozlem["mmsi"]
    zaman, onceki_sinyal = gozlem["zaman"], durum["son_sinyal"]
    eski_varis = turkiye_varisi(durum["varis"])
    for alan in STATIK:
        if gozlem.get(alan) is not None:
            durum[alan] = gozlem[alan]
    durum["son_sinyal"] = zaman
    durum["sinyal_kaybi"] = False
    olaylar = []

    if gozlem.get("lat") is not None:
        olaylar += _konumu_isle(durum, gozlem, onceki_sinyal)

    # Draft: kucuk artislar da birikince yakalansin diye referansa gore olculur.
    draft, referans = durum["draft"], durum["draft_referans"]
    if draft:
        if referans is None or draft < referans:
            durum["draft_referans"] = draft
        elif round(draft - referans, 2) >= DRAFT_ESIGI:
            olaylar.append(_olay(durum, "DRAFT_ARTISI", zaman, durum["liman"],
                                 eski=referans, yeni=draft))
            durum["draft_referans"] = draft

    yeni_varis = turkiye_varisi(durum["varis"])
    if yeni_varis and yeni_varis != eski_varis and durum["bolge"] != "Turkiye":
        olaylar.append(_olay(durum, "TURKIYE_VARISI", zaman, durum["liman"],
                             varis=durum["varis"], eta=durum["eta"]))
    return durum, olaylar


def _konumu_isle(durum, gozlem, onceki_sinyal):
    zaman, lat, lon = gozlem["zaman"], gozlem["lat"], gozlem["lon"]
    hiz, nav = gozlem.get("hiz"), gozlem.get("nav_durum")
    eski_lat, eski_lon = durum["lat"], durum["lon"]
    liman, tur = bul(lat, lon)
    durum.update(lat=lat, lon=lon, hiz=hiz, nav_durum=nav,
                 liman=liman.ad if liman else None,
                 bolge=liman.bolge if liman else None)
    bekliyor = bekliyor_mu(liman, tur, hiz, nav)
    olaylar = []

    if durum["bekleme_baslangic"]:
        payli, payli_tur = (liman, tur) if liman else bul(lat, lon, CIKIS_PAYI_KM)
        yerinde = (payli is not None and payli.ad == durum["bekleme_liman"]
                   and payli_tur == "demir" and nav != 5
                   and (hiz is None or hiz < AYRILMA_HIZI))
        # Uzun sessizlikten sonra baska noktada gorulduyse arada gidip gelmis olabilir.
        kopuk = (zaman - onceki_sinyal > KOPUKLUK and eski_lat is not None
                 and mesafe_km(lat, lon, eski_lat, eski_lon) > AYNI_YER_KM)
        if (bekliyor and liman.ad != durum["bekleme_liman"]) or kopuk or not (yerinde or bekliyor):
            if kopuk:
                neden = "sinyal kesikken yer degistirmis"
            elif tur == "rihtim" and liman.ad == durum["bekleme_liman"]:
                neden = "limana girdi"
            else:
                neden = "sahadan ayrildi"
            olaylar.append(_beklemeyi_bitir(durum, zaman, onceki_sinyal, neden=neden))

    if bekliyor and not durum["bekleme_baslangic"]:
        durum.update(bekleme_liman=liman.ad, bekleme_baslangic=zaman)
        olaylar.append(_olay(durum, "BEKLEME_BASLADI", zaman, liman.ad))
    return olaylar


def sinyal_kontrol(durum, veri_olan_limanlar, simdi):
    """Bu calismada gorulmeyen bekleyen gemi icin; (yeni durum, olaylar) dondurur.

    Limandan hic veri gelmiyorsa sorun alicidadir, gemi hakkinda sonuc cikarilmaz.
    """
    if not durum["bekleme_baslangic"] or durum["bekleme_liman"] not in veri_olan_limanlar:
        return durum, []
    durum = dict(durum)
    sessiz = simdi - durum["son_sinyal"]
    if sessiz > KAYIT_KAPATMA:
        return durum, [_beklemeyi_bitir(durum, simdi, durum["son_sinyal"],
                                        neden="7 gundur sinyal yok, kayit kapatildi")]
    if sessiz > SINYAL_KAYBI and not durum["sinyal_kaybi"]:
        durum["sinyal_kaybi"] = True
        return durum, [_olay(durum, "SINYAL_KAYBI", simdi, durum["bekleme_liman"],
                             sessiz_saat=_saat(sessiz))]
    return durum, []
