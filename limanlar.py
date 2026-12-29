"""Izlenen limanlar.

Her limanda iki tur daire vardir (enlem, boylam, yaricap km):
  rihtim : liman ici. Buradaki gemi "limanda" sayilir, bekleyen sayilmaz.
  demir  : aciktaki demir sahasi. Burada duran gemi "bekliyor" sayilir.

GUVEN alani, demir sahasinin dayandigi bilginin turudur:
  resmi     : liman idaresi / resmi yonetmelik metnindeki koordinatlar
  rehber    : liman rehberi veya acenta bilgisi
  yaklasik  : yayinlanmis saha koordinati bulunamadi, liman onundeki su alani
Daireler denizcilik amacli DEGILDIR. Baglanti testi, dairelerin disinda
demirli gorulen gemi kumelerini de listeler; daireler onunla duzeltilebilir.
"""
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

BOLGELER = ("Rusya", "Ukrayna", "Romanya", "Bulgaristan", "Turkiye")

# Bir limandan bu mesafede hic AIS mesaji yoksa o liman icin "veri yok" denir.
VERI_YARICAPI_KM = 30

# UN/LOCODE listesinden (unece.org) dogrulandi. Beklenen varis sorgusunda kullanilir.
UNLOCODE = {
    "Novorossiysk": ("RUNVS",), "Taman": ("RUTAM",), "Kavkaz": ("RUKZP",),
    "Rostov-Azov": ("RURND", "RUAZO"), "Odesa": ("UAODS",), "Chornomorsk": ("UAILK",),
    "Pivdennyi": ("UAYUZ",), "Izmail": ("UAIZM",), "Reni": ("UARNI",),
    "Constanta": ("ROCND",), "Sulina (Tuna girisi)": ("ROSUL",), "Varna": ("BGVAR",),
    "Burgas": ("BGBOJ",), "Samsun": ("TRSSX",), "Tekirdag": ("TRTEK",),
    "Bandirma": ("TRBDM",), "Mersin": ("TRMER",), "Iskenderun": ("TRISK",),
}

CIKIS_PAYI_KM = 2.0        # daire kenarindaki salinim icin pay


@dataclass(frozen=True)
class Liman:
    ad: str
    bolge: str
    rihtim: tuple
    demir: tuple
    guven: str
    kaynak: str
    # Nehir limaninda acik deniz demir sahasi yoktur; yalnizca AIS durumu
    # "demirli" olan gemi bekliyor sayilir.
    nehir: bool = False


LIMANLAR = (
    # --- Rusya ---
    Liman("Novorossiysk", "Rusya", ((44.720, 37.780, 5),),
          ((44.640, 37.590, 10),), "rehber",
          "eisa-moscow.ru liman rehberi: 44 40 34 N 37 34 00 E ve 44 36 42 N 37 34 00 E"),
    Liman("Taman", "Rusya", ((45.120, 36.680, 4),),
          ((45.030, 36.600, 7),), "yaklasik",
          "Taman liman kurallarinda gecen 45 01 N 36 36 E cevresi; saha sinirlari dogrulanmadi"),
    Liman("Kavkaz", "Rusya", ((45.3417, 36.6764, 2),),
          ((45.1633, 36.5550, 3), (45.3900, 36.6917, 2.5), (45.4768, 36.6268, 3)), "resmi",
          "Kavkaz liman kurallari (garant.ru, rosmorport.ru): saha 451, 455 ve 453"),
    Liman("Rostov-Azov", "Rusya", (),
          ((47.233, 39.717, 10), (47.110, 39.420, 10)), "yaklasik",
          "UN/LOCODE RURND; Azov sehir konumu. Taganrog korfezi bekleme yeri dahil degil",
          nehir=True),
    # --- Ukrayna ---
    Liman("Odesa", "Ukrayna", ((46.504, 30.744, 4),),
          ((46.460, 30.850, 6),), "yaklasik",
          "Liman noktasi dogrulandi; 354/355 sahalarinin koordinatlari bulunamadi"),
    Liman("Chornomorsk", "Ukrayna", ((46.317, 30.667, 4),),
          ((46.260, 30.780, 6),), "yaklasik",
          "UN/LOCODE UAILK; uspa.gov.ua liman su alani siniri 46 11 N 30 48 E cevresi"),
    Liman("Pivdennyi", "Ukrayna", ((46.610, 31.020, 5),),
          ((46.500, 31.030, 6),), "yaklasik",
          "UN/LOCODE UAYUZ; demir sahasi koordinati bulunamadi"),
    Liman("Izmail", "Ukrayna", (), ((45.325, 28.840, 8),), "yaklasik",
          "UN/LOCODE UAIZM (Tuna nehri)", nehir=True),
    Liman("Reni", "Ukrayna", (), ((45.430, 28.280, 8),), "yaklasik",
          "UN/LOCODE UARNI (Tuna nehri)", nehir=True),
    # --- Romanya ---
    Liman("Constanta", "Romanya", ((44.130, 28.650, 6),),
          ((44.1417, 28.7790, 6),), "rehber",
          "Comvex / acenta rehberleri: 44 06.5-44 10.5 N, 28 44.0-28 49.5 E"),
    Liman("Sulina (Tuna girisi)", "Romanya", ((45.155, 29.650, 4),),
          ((45.150, 29.820, 9),), "yaklasik",
          "Liman noktasi dogrulandi; Izmail ve Reni'ye gidenler de burada bekleyebilir"),
    # --- Bulgaristan ---
    Liman("Varna", "Bulgaristan", ((43.206, 27.921, 3),),
          ((43.200, 28.000, 4), (43.133, 27.950, 3), (43.075, 27.950, 3)), "resmi",
          "vtmis.bg (VTS Varna) saha 1, 2 ve 4"),
    Liman("Burgas", "Bulgaristan", ((42.475, 27.467, 3),),
          ((42.464, 27.500, 1.8), (42.480, 27.560, 5)), "rehber",
          "eisa-varna.com liman rehberi: Nos Poros'un 0.5-4.5 mil dogu-kuzeydogusu"),
    # --- Turkiye ---
    Liman("Samsun", "Turkiye", ((41.287, 36.335, 1.8),),
          ((41.310, 36.410, 6),), "resmi",
          "Samsunport rehberindeki yonetmelik metni, saha 2; saha 3 koordinati teyit edilmedi"),
    Liman("Tekirdag", "Turkiye", ((40.970, 27.510, 3),),
          ((40.950, 27.570, 5),), "resmi",
          "Tekirdag Liman Yonetmeligi: 40 58 15 K 27 34 15 D kosesi"),
    Liman("Bandirma", "Turkiye", ((40.353, 27.965, 1.2),),
          ((40.376, 27.980, 3), (40.375, 28.040, 3)), "resmi",
          "bandirmaliman.uab.gov.tr demir mevkileri 1 ve 2"),
    Liman("Mersin", "Turkiye", ((36.800, 34.640, 3),),
          ((36.720, 34.680, 10),), "resmi",
          "Mersin Liman Baskanligi eki: 36 40-36 46 K, 34 35-34 47 D"),
    Liman("Iskenderun", "Turkiye", ((36.595, 36.180, 3),),
          ((36.650, 36.140, 5), (36.845, 36.100, 7)), "yaklasik",
          "2011 yonetmeligi Delicay noktasi 36 49 48 K 36 10 00 D; sehir onu yaklasik"),
)

# AIS aboneligi icin kutular: ((guney, bati), (kuzey, dogu)).
# Kutular limanlardan genistir ki limandan ayrilan gemi de gorulebilsin.
KUTULAR = (
    ((40.9, 27.4), (47.4, 41.9)),   # Karadeniz, Azak, asagi Tuna
    ((40.2, 26.5), (40.9, 30.0)),   # Marmara
    ((35.8, 33.5), (37.1, 36.4)),   # Mersin ve Iskenderun
)


def mesafe_km(lat1, lon1, lat2, lon2):
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(h))


def bul(lat, lon, pay_km=0.0):
    """Konumun dustugu (liman, "demir" | "rihtim") ciftini, yoksa (None, None) verir.

    Cakisan dairelerde merkezine goreli olarak en yakin olunan daire kazanir.
    """
    en_iyi, sonuc = 1.0, (None, None)
    for liman in LIMANLAR:
        for tur in ("rihtim", "demir"):
            for enlem, boylam, yaricap in getattr(liman, tur):
                oran = mesafe_km(lat, lon, enlem, boylam) / (yaricap + pay_km)
                if oran <= en_iyi:
                    en_iyi, sonuc = oran, (liman, tur)
    return sonuc


def yakin_limanlar(lat, lon):
    """Bu konumdan gelen bir mesajin "veri var" dedirttigi limanlarin adlari."""
    return [l.ad for l in LIMANLAR
            if any(mesafe_km(lat, lon, e, b) <= VERI_YARICAPI_KM
                   for e, b, _ in l.rihtim + l.demir)]


def kutu(liman, pay_km):
    """Limanin tum dairelerini kapsayan (guney, bati, kuzey, dogu) kutusu."""
    kenarlar = []
    for enlem, boylam, yaricap in liman.rihtim + liman.demir:
        dy = (yaricap + pay_km) / 111.2
        dx = dy / cos(radians(enlem))
        kenarlar.append((enlem - dy, boylam - dx, enlem + dy, boylam + dx))
    guney, bati, kuzey, dogu = zip(*kenarlar)
    return min(guney), min(bati), max(kuzey), max(dogu)
