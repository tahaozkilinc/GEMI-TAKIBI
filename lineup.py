"""Line-up dosyalarini okur ve AIS gemileriyle eslestirir.

Eslesme kesin degilse tahmin edilmez; raporda "bilinmiyor" yazar.
Sablon uretmek icin: python lineup.py
"""
import csv
import io
import logging
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from ais import imo_gecerli

log = logging.getLogger("gemi")
BILINMIYOR = "bilinmiyor"
GECERLILIK = timedelta(days=45)   # daha eski line-up onceki sefere ait olabilir

BASLIKLAR = ("Rapor tarihi", "Liman", "Gemi", "IMO", "Urun", "Tonaj",
             "Yukleme/Tahliye", "ETA/ETB", "Varis", "Kaynak")
ES_ADLAR = {
    "rapor_tarihi": ("raportarihi", "tarih", "reportdate", "date"),
    "liman": ("liman", "port", "loadport"),
    "gemi": ("gemi", "gemiadi", "vessel", "vesselname", "ship", "mv"),
    "imo": ("imo", "imono", "imonumber"),
    "urun": ("urun", "yuk", "cargo", "commodity", "product"),
    "tonaj": ("tonaj", "miktar", "ton", "tonnage", "quantity", "qty", "mt"),
    "islem": ("yuklemetahliye", "islem", "operation", "loaddischarge"),
    "eta": ("etaetb", "eta", "etb"),
    "varis": ("varis", "destination", "disport", "dischargeport"),
    "kaynak": ("kaynak", "source"),
}


def _sade(metin):
    """Buyuk harf, aksansiz, yalnizca harf ve rakam."""
    s = str(metin or "").replace("\u0131", "i")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def gemi_adi(metin):
    """Eslestirme icin ad: 'M/V Ocean  Star' ve 'OCEAN STAR' ayni olur."""
    return _sade(re.sub(r"^\s*(M\s*[/.]?\s*[VT])[.\s]+", "", str(metin or ""), flags=re.I))


def tarih(deger):
    if isinstance(deger, datetime):
        return deger.date()
    if isinstance(deger, date):
        return deger
    s = str(deger or "").strip().split(" ")[0]
    for bicim in ("%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, bicim).date()
        except ValueError:
            pass
    return None


def tonaj(deger):
    """25000, '25.000', '25,000 mt', '25.000,50' okunur. Anlasilmayan: None."""
    if isinstance(deger, (int, float)) and not isinstance(deger, bool):
        return float(deger) if deger > 0 else None
    s = re.sub(r"\s|MTS?$|TONS?$|T$", "", str(deger or "").strip().upper())
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)
    elif m := re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+|\d+)[.,](\d{1,2})", s):
        s = re.sub(r"[.,]", "", m[1]) + "." + m[2]
    elif not s.isdigit():
        return None
    return float(s) or None


def _metin(deger):
    if isinstance(deger, datetime):
        return deger.strftime("%d.%m.%Y %H:%M" if deger.hour or deger.minute else "%d.%m.%Y")
    if isinstance(deger, date):
        return deger.strftime("%d.%m.%Y")
    return re.sub(r"\s+", " ", str(deger)).strip() if deger is not None else ""


def _tablolar(yol):
    """Dosyadaki tablolari (ad, satir listesi) olarak verir."""
    if yol.suffix.lower() == ".xlsx":
        kitap = load_workbook(yol, read_only=True, data_only=True)
        try:
            return [(f"{yol.name}/{s.title}", [list(r) for r in s.iter_rows(values_only=True)])
                    for s in kitap.worksheets]
        finally:
            kitap.close()
    ham = yol.read_bytes()
    try:
        metin = ham.decode("utf-8-sig")
    except UnicodeDecodeError:
        metin = ham.decode("cp1254", "replace")
    ilk = metin.split("\n", 1)[0]
    ayrac = max(";\t,", key=ilk.count)
    return [(yol.name, list(csv.reader(io.StringIO(metin), delimiter=ayrac)))]


def _sutunlar(satir):
    sonuc = {}
    for i, h in enumerate(satir):
        sade = _sade(h).lower()
        for alan, adlar in ES_ADLAR.items():
            if sade in adlar and alan not in sonuc:
                sonuc[alan] = i
    return sonuc


def oku(klasor):
    """Klasordeki dosyalari okur; (satirlar, uyarilar) dondurur.

    SABLON ile baslayan dosyalar atlanir. Bozuk satir sessizce yutulmaz.
    """
    satirlar, uyarilar = [], []
    klasor = Path(klasor)
    for yol in sorted(klasor.iterdir()) if klasor.is_dir() else []:
        if yol.name.startswith(("~$", ".")) or yol.name.upper().startswith("SABLON"):
            continue
        if yol.suffix.lower() not in (".xlsx", ".csv"):
            uyarilar.append(f"{yol.name}: desteklenmeyen dosya turu (.xlsx veya .csv olmali)")
            continue
        try:
            tablolar = _tablolar(yol)
        except Exception as e:   # bozuk bir dosya butun raporu durdurmasin
            uyarilar.append(f"{yol.name}: dosya acilamadi ({type(e).__name__})")
            continue
        for ad, tablo in tablolar:
            _tabloyu_isle(ad, tablo, satirlar, uyarilar)
    return satirlar, uyarilar


def _tabloyu_isle(ad, tablo, satirlar, uyarilar):
    # Baslik ilk 20 satirda aranir; ustunde rapor basligi olabilir.
    bas = next((i for i, r in enumerate(tablo[:20])
                if {"gemi", "urun"} <= _sutunlar(r).keys()), None)
    if bas is None:
        if any(any(h not in (None, "") for h in r) for r in tablo):
            uyarilar.append(f"{ad}: baslik satiri bulunamadi (en az Gemi ve Urun sutunu gerekli)")
        return
    sutun = _sutunlar(tablo[bas])
    for no, r in enumerate(tablo[bas + 1:], bas + 2):
        al = lambda alan: r[sutun[alan]] if alan in sutun and sutun[alan] < len(r) else None
        if not any(_metin(h) for h in r):
            continue
        gemi, urun, gun = _metin(al("gemi")), _metin(al("urun")), tarih(al("rapor_tarihi"))
        if not gemi or gun is None:
            uyarilar.append(f"{ad} satir {no}: gemi adi veya rapor tarihi eksik/okunamadi, atlandi")
            continue
        ham_imo = re.sub(r"\D", "", _metin(al("imo")).removesuffix(".0"))
        imo = int(ham_imo) if imo_gecerli(ham_imo) else None
        if ham_imo and imo is None:
            uyarilar.append(f"{ad} satir {no}: IMO gecersiz ({ham_imo}), gemi adiyla eslestirilecek")
        ton = tonaj(al("tonaj"))
        if _metin(al("tonaj")) and ton is None:
            uyarilar.append(f"{ad} satir {no}: tonaj okunamadi ({_metin(al('tonaj'))})")
        satirlar.append({
            "rapor_tarihi": gun, "liman": _metin(al("liman")), "gemi": gemi, "imo": imo,
            "urun": urun or BILINMIYOR, "tonaj": ton, "islem": _metin(al("islem")),
            "eta": _metin(al("eta")), "varis": _metin(al("varis")),
            "kaynak": _metin(al("kaynak")) or ad, "yer": f"{ad} satir {no}"})


def eslestir(gemiler, satirlar, bugun):
    """{mmsi: line-up satirlari} ve eslesmeyen [(satir, neden)] dondurur.

    Once IMO. IMO ile bulunamazsa ad; ancak iki tarafin IMO'su farkliysa veya
    ayni adda birden fazla gemi varsa eslestirilmez.
    """
    imodan, addan = {}, {}
    for g in gemiler:
        if g["imo"]:
            imodan.setdefault(g["imo"], []).append(g)
        if gemi_adi(g["ad"]):
            addan.setdefault(gemi_adi(g["ad"]), []).append(g)
    bulunan, kalan = {}, []
    for s in satirlar:
        if not timedelta(days=-1) <= bugun - s["rapor_tarihi"] <= GECERLILIK:
            kalan.append((s, "rapor tarihi gelecekte" if s["rapor_tarihi"] > bugun
                          else "rapor 45 gunden eski"))
            continue
        aday, neden = imodan.get(s["imo"], []) if s["imo"] else [], "AIS'te gorulmedi"
        if not aday:
            adas = addan.get(gemi_adi(s["gemi"]), [])
            aday = [g for g in adas if not (s["imo"] and g["imo"])]
            if adas and not aday:
                neden = "ayni adli geminin IMO'su farkli"
        if len(aday) == 1:
            bulunan.setdefault(aday[0]["mmsi"], []).append(s)
        else:
            kalan.append((s, "birden fazla gemi uyuyor" if aday else neden))
    # Her gemi icin yalnizca en yeni raporun satirlari (birden cok parti olabilir).
    for mmsi, liste in bulunan.items():
        son = max(s["rapor_tarihi"] for s in liste)
        bulunan[mmsi] = [s for s in liste if s["rapor_tarihi"] == son]
    return bulunan, kalan


def ozet(liste):
    """Bir geminin satirlarini rapor hucrelerine cevirir."""
    if not liste:
        return {"urun": BILINMIYOR, "tonaj": BILINMIYOR, "liman": "", "varis": "",
                "islem": "", "kaynak": "", "tarih": None}
    # Ayni parti iki kaynakta geciyorsa bir kez yazilir.
    partiler = list(dict.fromkeys((s["urun"], s["tonaj"]) for s in liste))
    birles = lambda alan: " / ".join(dict.fromkeys(s[alan] for s in liste if s[alan]))
    yaz = lambda t: BILINMIYOR if t is None else f"{t:.0f}"
    return {"urun": " + ".join(dict.fromkeys(u for u, _ in partiler)),
            "tonaj": (partiler[0][1] or BILINMIYOR) if len(partiler) == 1
            else " + ".join(yaz(t) for _, t in partiler),
            "liman": birles("liman"), "varis": birles("varis"), "islem": birles("islem"),
            "kaynak": birles("kaynak"), "tarih": liste[0]["rapor_tarihi"]}


ORNEKLER = (
    (date(2027, 1, 4), "Novorossiysk", "ORNEK GEMI BIR", 9074729, "Misir", 25000,
     "Yukleme", "06.01.2027", "Samsun", "Ornek acenta"),
    (date(2027, 1, 4), "Odesa", "ORNEK GEMI IKI", None, "Aycicegi kuspesi", 6500,
     "Yukleme", "08.01.2027", "Mersin", "Ornek acenta"),
)


def sablon_yaz(klasor):
    klasor = Path(klasor)
    klasor.mkdir(exist_ok=True)
    kitap = Workbook()
    sayfa = kitap.active
    sayfa.title = "Line-up"
    for r in (BASLIKLAR, *ORNEKLER):
        sayfa.append(r)
    for sutun in "ABCDEFGHIJ":
        sayfa.column_dimensions[sutun].width = 20
        sayfa[f"{sutun}1"].font = Font(bold=True)
    for hucre in sayfa["A"][1:]:
        hucre.number_format = "dd.mm.yyyy"
    sayfa.freeze_panes = "A2"
    kitap.save(klasor / "SABLON_lineup.xlsx")
    with open(klasor / "SABLON_lineup.csv", "w", newline="", encoding="ascii") as f:
        y = csv.writer(f, delimiter=";")
        y.writerows([BASLIKLAR] + [[_metin(h) for h in r] for r in ORNEKLER])


if __name__ == "__main__":
    sablon_yaz(Path(__file__).parent / "lineup")
