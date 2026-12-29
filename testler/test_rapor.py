from datetime import datetime, timedelta, timezone

from openpyxl import load_workbook

import lineup
import rapor
import toplayici
from kurallar import guncelle
from limanlar import LIMANLAR

T0 = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)


def g(mmsi=1, saat=0, lat=44.1417, lon=28.779, **ek):
    return {"mmsi": mmsi, "zaman": T0 + timedelta(hours=saat), "lat": lat, "lon": lon,
            "hiz": 0.0, "nav_durum": 1, "ad": "OCEAN STAR", "tip": 70, **ek}


def raporla(yol, hepsi, olaylar, sinyaller, gorulen, lu, uyarilar, simdi):
    gemiler = list(hepsi)
    eslesen, kalan = lineup.eslestir(gemiler, lu, simdi.date())
    veri = rapor.hazirla(gemiler, sinyaller, gorulen, eslesen)
    rapor.yaz(yol, *veri, olaylar, kalan, uyarilar, simdi, "not", "kaynak")
    return veri


def satirlar(sayfa):
    return [list(r) for r in sayfa.iter_rows(values_only=True)]


def test_rapor(tmp_path):
    hepsi, _, olaylar, _ = toplayici.isle({}, [g(varis="=1+1", imo=9074729)], {}, T0)
    hepsi, _, yeni, _ = toplayici.isle(hepsi, [g(saat=10)], {}, T0)
    lu = [{"rapor_tarihi": T0.date(), "liman": "Constanta", "gemi": "X", "imo": 9074729,
           "urun": "Misir", "tonaj": 25000.0, "islem": "Yukleme", "eta": "", "varis": "Samsun",
           "kaynak": "Acenta", "yer": "a"}]
    yol = tmp_path / "r.xlsx"
    limanlar, gemiler = raporla(yol, hepsi.values(), olaylar + yeni, {"Constanta": 3, "Varna": 2}, {1},
                                lu, ["bir uyari"], T0 + timedelta(hours=10))
    k = load_workbook(yol)
    assert len(limanlar) == len(LIMANLAR) and len(gemiler) == 1
    assert (gemiler[0]["turkiye"], gemiler[0]["lu_varis"]) == (False, "Samsun")
    assert k.sheetnames[:6] == ["Ozet", "Rusya", "Ukrayna", "Romanya", "Bulgaristan", "Turkiye"]
    r = satirlar(k["Romanya"])[1]
    assert r[:10] == ["Constanta", "OCEAN STAR", 9074729, 10.0, "bilinmiyor", "=1+1", "Misir",
                      25000, datetime(2027, 1, 5, 21), "bekliyor"]
    assert k["Romanya"]["F2"].data_type == "s"      # formul olarak calismaz
    durum = {s[1]: (s[2], s[4]) for s in satirlar(k["Ozet"])[4:]}
    assert len(durum) == len(LIMANLAR)
    assert durum["Constanta"] == ("bekleyen var", 1)
    assert durum["Varna"] == ("sinyal var, bekleyen gorulmedi", 0)
    assert durum["Odesa"] == ("veri yok", "veri yok")
    assert all(s[9] == "veri yok" for s in satirlar(k["Ukrayna"])[1:])


def test_veri_kesilince_gemi_silinmez(tmp_path):
    d, _ = guncelle(None, g())
    raporla(tmp_path / "r.xlsx", [d], [], {}, set(), [], [], T0 + timedelta(days=1))
    k = load_workbook(tmp_path / "r.xlsx")
    s = satirlar(k["Romanya"])
    assert s[1][9] == "veri yok" and s[2][9] == "son bilinen"


def test_isle_yuk_disi_ve_uzaktaki_gemileri_almaz():
    hepsi, _, _, _ = toplayici.isle({}, [g(1, tip=52), g(2, lat=43.5, lon=31.0), g(3, tip=None)], {}, T0)
    assert set(hepsi) == {3}
    # Tip sonradan romorkor cikarsa bekleyenlerden duser.
    hepsi, _, _, _ = toplayici.isle(hepsi, [g(3, saat=4, tip=52)], {}, T0)
    assert hepsi[3]["bekleme_baslangic"] is None


def test_baglanti_testi_ciktisi():
    cikti = "\n".join(toplayici.test_ozeti([g(1), g(2, tip=52), g(3, lat=43.5, lon=31.0)]))
    constanta = next(s for s in cikti.splitlines() if "Constanta" in s).split()
    assert constanta == ["Romanya", "Constanta", "2", "1", "1"]
    assert "veri yok" in next(s for s in cikti.splitlines() if "Odesa" in s)
    assert "43.5, 31.0: 1" in cikti
