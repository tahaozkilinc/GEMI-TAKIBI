"""Bolge bazli Excel raporu."""
from datetime import datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import lineup
from kurallar import turkiye_varisi
from limanlar import BOLGELER, LIMANLAR

TSI = timezone(timedelta(hours=3))
VERI_YOK = "veri yok"
BEKLEYEN_YOK = "sinyal var, bekleyen gorulmedi"
BASLIK = PatternFill("solid", fgColor="1F3864")
SARI = PatternFill("solid", fgColor="FFF2CC")
GRI = PatternFill("solid", fgColor="E7E6E6")

GEMI_BASLIK = ("Liman", "Gemi", "IMO", "Bekleme suresi (saat, en az)", "Draft (m)",
               "Varis (AIS)", "Urun", "Tonaj", "Son sinyal (TSI)", "Durum", "Tip",
               "ETA (AIS)", "Line-up limani", "Line-up varisi", "Line-up islemi",
               "Line-up tarihi", "Line-up kaynagi", "MMSI")
GEMI_ALANLARI = ("liman", "gemi", "imo", "bekleme_saat", "draft", "varis", "urun", "tonaj",
                 "son_sinyal", "durum", "tip", "eta", "lu_liman", "lu_varis", "lu_islem",
                 "lu_tarih", "lu_kaynak", "mmsi")

OLAY_ADI = {"BEKLEME_BASLADI": "Bekleme basladi", "AYRILMA": "Ayrilma",
            "SINYAL_KAYBI": "Sinyal kaybi", "DRAFT_ARTISI": "Draft artisi",
            "TURKIYE_VARISI": "Turkiye varisi bildirdi"}

ACIKLAMA = (
    "Bekleme suresi, geminin ilk goruldugu andan son sinyaline kadardir. Gercek sure daha uzun olabilir.",
    "Veri yok: o liman cevresinden hic AIS mesaji gelmedi. Limanda gemi olmadigi anlamina GELMEZ.",
    "Sinyal var, bekleyen gorulmedi: yayin geliyor ama demir sahasinda duran yuk gemisi gorulmedi.",
    "Son bilinen: gemi bu calismada duyulmadi; satir onceki calismalardan kalan bilgidir.",
    "Sinyal kaybi: limandan veri geldigi halde gemiden 12 saatten uzun suredir sinyal yok.",
    "Varis, ETA ve draft gemi personelince elle girilir; eski veya hatali olabilir.",
    "Urun ve tonaj yalnizca lineup klasorundeki dosyalardan gelir. Eslesmeyen gemide bilinmiyor yazar.",
    "Draft artisi geminin yuklendigine isaret edebilir; urunu gostermez.",
    "Rapor sirket ici kullanim icindir. MyShipTracking sartlari verinin disariya verilmesini yasaklar.",
    "Demir sahalari yaklasik dairelerdir; seyir amacli kullanilamaz.",
)


def _yaz(sayfa, satir):
    """AIS metni disaridan gelir; '=' ile baslasa bile formul sayilmamali."""
    sayfa.append([ILLEGAL_CHARACTERS_RE.sub("", h) if isinstance(h, str) else h for h in satir])
    for hucre in sayfa[sayfa.max_row]:
        if isinstance(hucre.value, str):
            hucre.data_type = "s"
        elif isinstance(hucre.value, datetime):
            hucre.number_format = "dd.mm.yyyy hh:mm"
        elif hasattr(hucre.value, "year"):
            hucre.number_format = "dd.mm.yyyy"


def _bicimle(sayfa, baslik_satiri=1):
    for hucre in sayfa[baslik_satiri]:
        hucre.font = Font(bold=True, color="FFFFFF")
        hucre.fill = BASLIK
        hucre.alignment = Alignment(wrap_text=True, vertical="center")
    for i, sutun in enumerate(sayfa.iter_cols(min_row=baslik_satiri), 1):
        en = max((16 if isinstance(h.value, datetime) else len(str(h.value))
                  for h in sutun[1:] if h.value is not None), default=0)
        sayfa.column_dimensions[get_column_letter(i)].width = min(max(en + 2, 13), 45)
    sayfa.freeze_panes = sayfa.cell(baslik_satiri + 1, 1)
    if sayfa.max_row > baslik_satiri:
        sayfa.auto_filter.ref = (f"A{baslik_satiri}:"
                                 f"{get_column_letter(sayfa.max_column)}{sayfa.max_row}")


def _tsi(zaman):
    return zaman.astimezone(TSI).replace(tzinfo=None) if zaman else None


def _tip(tip):
    if tip is None:
        return lineup.BILINMIYOR
    return "Kuru yuk" if tip < 80 else "Tanker"


def bekleme_saati(g):
    return round((g["son_sinyal"] - g["bekleme_baslangic"]).total_seconds() / 3600, 1)


def hazirla(gemiler, sinyaller, gorulen, eslesen):
    """Excel raporunun ve web sayfasinin ortak verisi: (liman satirlari, gemi satirlari).

    sinyaller: {liman: bu calismada duyulan gemi sayisi}; gorulen: duyulan mmsi kumesi.
    """
    bekleyen, b = {}, lineup.BILINMIYOR
    for g in gemiler:
        if g["bekleme_baslangic"]:
            bekleyen.setdefault(g["bekleme_liman"], []).append(g)
    limanlar, satirlar = [], []
    for l in LIMANLAR:
        liste = sorted(bekleyen.get(l.ad, []), key=lambda g: g["bekleme_baslangic"])
        sinyal = sinyaller.get(l.ad, 0)
        limanlar.append({
            "bolge": l.bolge, "liman": l.ad, "sinyal": sinyal, "bekleyen": len(liste),
            "durum": VERI_YOK if not sinyal else "bekleyen var" if liste else BEKLEYEN_YOK,
            "en_uzun": max(map(bekleme_saati, liste), default=None), "guven": l.guven,
            "lat": l.demir[0][0], "lon": l.demir[0][1]})
        for g in liste:
            lu = lineup.ozet(eslesen.get(g["mmsi"]))
            satirlar.append({
                "bolge": l.bolge, "liman": l.ad, "gemi": g["ad"] or b, "imo": g["imo"] or b,
                "bekleme_saat": bekleme_saati(g), "draft": g["draft"] or b,
                "varis": g["varis"] or b, "turkiye": turkiye_varisi(g["varis"]) is not None,
                "urun": lu["urun"], "tonaj": lu["tonaj"], "son_sinyal": g["son_sinyal"],
                "durum": ("sinyal kaybi" if g["sinyal_kaybi"] else
                          "bekliyor" if g["mmsi"] in gorulen else "son bilinen"),
                "tip": _tip(g["tip"]), "eta": g["eta"] or b, "lu_liman": lu["liman"],
                "lu_varis": lu["varis"], "lu_islem": lu["islem"], "lu_tarih": lu["tarih"],
                "lu_kaynak": lu["kaynak"], "mmsi": g["mmsi"]})
    return limanlar, satirlar


def yaz(yol, limanlar, gemi_satirlari, olaylar, kalan, uyarilar, simdi, not_, ais_kaynagi):
    """limanlar ve gemi_satirlari: hazirla() sonucu; kalan: eslesmeyen line-up satirlari."""
    kitap = Workbook()
    ozet = kitap.active
    ozet.title = "Ozet"
    _yaz(ozet, ["Rapor zamani (TSI)", _tsi(simdi)])
    _yaz(ozet, ["Not", not_])
    _yaz(ozet, ["AIS kaynagi", ais_kaynagi])
    _yaz(ozet, ["Bolge", "Liman", "Durum", "Sinyal alinan gemi", "Bekleyen gemi",
                "En uzun bekleme (saat)", "Demir sahasi bilgisi"])
    for l in limanlar:
        # Veri yokken 0 yazmak "gemi yok" diye okunur.
        sayi = l["bekleyen"] if l["sinyal"] else (
            f"{l['bekleyen']} (son bilinen)" if l["bekleyen"] else VERI_YOK)
        _yaz(ozet, [l["bolge"], l["liman"], l["durum"], l["sinyal"] or VERI_YOK, sayi,
                    l["en_uzun"], l["guven"]])
        if not l["sinyal"]:
            for hucre in ozet[ozet.max_row]:
                hucre.fill = GRI
    _bicimle(ozet, 4)

    for bolge in BOLGELER:
        sayfa = kitap.create_sheet(bolge)
        _yaz(sayfa, GEMI_BASLIK)
        for l in (l for l in limanlar if l["bolge"] == bolge):
            if not l["sinyal"] or not l["bekleyen"]:
                _yaz(sayfa, [l["liman"]] + [None] * 8 + [l["durum"]])
                for hucre in sayfa[sayfa.max_row]:
                    hucre.fill = GRI
            for g in (g for g in gemi_satirlari if g["liman"] == l["liman"]):
                _yaz(sayfa, [_tsi(g[a]) if a == "son_sinyal" else g[a] for a in GEMI_ALANLARI])
                if g["durum"] != "bekliyor":
                    sayfa.cell(sayfa.max_row, 10).fill = SARI
        for hucre in sayfa["H"][1:]:
            hucre.number_format = "#,##0"
        _bicimle(sayfa)

    sayfa = kitap.create_sheet("Olaylar")
    _yaz(sayfa, ("Zaman (TSI)", "Olay", "Liman", "Gemi", "MMSI", "Ayrinti"))
    for o in sorted(olaylar, key=lambda o: o["zaman"], reverse=True):
        _yaz(sayfa, [_tsi(o["zaman"]), OLAY_ADI[o["tur"]], o["liman"] or "liman disi",
                     o["ad"] or lineup.BILINMIYOR, o["mmsi"],
                     ", ".join(f"{k}: {v}" for k, v in o["detay"].items() if v is not None)])
    _bicimle(sayfa)

    sayfa = kitap.create_sheet("Line-up eslesmeyen")
    _yaz(sayfa, ("Rapor tarihi", "Liman", "Gemi", "IMO", "Urun", "Tonaj", "Neden", "Yer"))
    for s, neden in kalan:
        _yaz(sayfa, [s["rapor_tarihi"], s["liman"], s["gemi"], s["imo"], s["urun"],
                     s["tonaj"], neden, s["yer"]])
    for u in uyarilar:
        _yaz(sayfa, [None] * 6 + [u])
    _bicimle(sayfa)

    sayfa = kitap.create_sheet("Aciklama")
    for a in ACIKLAMA:
        _yaz(sayfa, [a])
    sayfa.column_dimensions["A"].width = 110
    kitap.save(yol)
