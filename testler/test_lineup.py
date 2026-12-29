from datetime import date, timedelta

import pytest
from openpyxl import Workbook

import lineup

BUGUN = date(2027, 1, 5)


def gemi(mmsi, ad, imo=None):
    return {"mmsi": mmsi, "ad": ad, "imo": imo}


def satir(ad="OCEAN STAR", imo=None, gun=BUGUN, urun="Misir", ton=25000.0):
    return {"rapor_tarihi": gun, "liman": "Odesa", "gemi": ad, "imo": imo, "urun": urun,
            "tonaj": ton, "islem": "", "eta": "", "varis": "", "kaynak": "A", "yer": "x"}


@pytest.mark.parametrize("ham,beklenen", [
    (25000, 25000), ("25.000", 25000), ("25,000 MT", 25000), ("25.000,50", 25000.5),
    ("1.250.000", 1250000), ("6500", 6500), ("6500,5", 6500.5), ("", None), (None, None),
    ("yaklasik 20", None), (0, None)])
def test_tonaj(ham, beklenen):
    assert lineup.tonaj(ham) == beklenen


def test_gemi_adi_sadelesir():
    adlar = {"M/V Ocean  Star", "MV OCEAN STAR", "m.v. ocean-star", "OCEAN STAR"}
    assert {lineup.gemi_adi(a) for a in adlar} == {"OCEANSTAR"}
    assert lineup.gemi_adi("MVP STAR") == "MVPSTAR"
    assert lineup.gemi_adi("\u0130NC\u0130 \u015eAH\u0131N") == "INCISAHIN"


def test_once_imo_ile_eslesir():
    b, k = lineup.eslestir([gemi(1, "ESKI AD", 9074729), gemi(2, "OCEAN STAR")],
                           [satir(imo=9074729)], BUGUN)
    assert list(b) == [1] and k == []


def test_imo_yoksa_ad_ile_eslesir():
    assert list(lineup.eslestir([gemi(2, "OCEAN STAR", 9074729)], [satir()], BUGUN)[0]) == [2]


@pytest.mark.parametrize("gemiler,s", [
    ([gemi(1, "OCEAN STAR"), gemi(2, "OCEAN STAR")], satir()),          # iki adas
    ([gemi(1, "OCEAN STAR", 9074729)], satir(imo=9319466)),             # IMO farkli
    ([gemi(1, "OCEAN STAR 2")], satir()),                               # benzer ad yetmez
    ([gemi(1, "OCEAN STAR")], satir(gun=BUGUN - timedelta(days=46))),   # eski rapor
    ([gemi(1, "OCEAN STAR")], satir(gun=BUGUN + timedelta(days=5))),    # gelecekteki rapor
    ([gemi(1, None)], satir()),
])
def test_belirsizse_eslestirilmez(gemiler, s):
    b, k = lineup.eslestir(gemiler, [s], BUGUN)
    assert b == {} and len(k) == 1


def test_en_yeni_rapor_ve_birden_cok_parti():
    b, _ = lineup.eslestir([gemi(1, "OCEAN STAR")], [
        satir(gun=BUGUN - timedelta(days=9), urun="Soya"),
        satir(urun="Misir", ton=20000.0), satir(urun="Arpa", ton=5000.0)], BUGUN)
    o = lineup.ozet(b[1])
    assert o["urun"] == "Misir + Arpa" and o["tonaj"] == "20000 + 5000"


def test_eslesmeyen_bilinmiyor():
    assert lineup.ozet(None)["urun"] == lineup.ozet(None)["tonaj"] == "bilinmiyor"


def test_dosya_okuma(tmp_path):
    k = Workbook()
    k.active.append(["Haftalik liste"])
    k.active.append(["Date", "Port", "Vessel", "IMO", "Cargo", "Quantity"])
    k.active.append([BUGUN, "Odesa", "MV Ocean Star", 9074729, "Corn", 25000])
    k.active.append([BUGUN, "Odesa", "Hatali", 9074728, "Corn", "cok"])
    k.active.append([None, "Odesa", "Tarihsiz", None, "Corn", 1])
    k.save(tmp_path / "a.xlsx")
    (tmp_path / "b.csv").write_bytes(
        "Rapor tarihi;Liman;Gemi;IMO;\u00dcr\u00fcn;Tonaj\n05.01.2027;Reni;TUNA;;Ay\u00e7i\u00e7e\u011fi;3.000\n"
        .encode("cp1254"))
    (tmp_path / "c.pdf").write_bytes(b"x")
    (tmp_path / "bozuk.xlsx").write_bytes(b"x")
    (tmp_path / "SABLON_x.csv").write_text("a")
    satirlar, uyarilar = lineup.oku(tmp_path)
    assert [(s["gemi"], s["imo"], s["tonaj"]) for s in satirlar] == [
        ("MV Ocean Star", 9074729, 25000), ("Hatali", None, None), ("TUNA", None, 3000)]
    assert satirlar[2]["urun"] == "Ay\u00e7i\u00e7e\u011fi"
    assert len(uyarilar) == 5


def test_sablon_kendi_okuyucusuyla_okunur(tmp_path):
    lineup.sablon_yaz(tmp_path)
    for uzanti in ("xlsx", "csv"):
        (tmp_path / f"SABLON_lineup.{uzanti}").rename(tmp_path / f"dolu.{uzanti}")
    satirlar, uyarilar = lineup.oku(tmp_path)
    assert uyarilar == [] and len(satirlar) == 4
    assert satirlar[0]["imo"] == 9074729 and satirlar[0]["islem"] == "Yukleme"


def test_klasor_yoksa_bos(tmp_path):
    assert lineup.oku(tmp_path / "yok") == ([], [])
