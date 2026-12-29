from datetime import datetime, timedelta, timezone

import pytest

import gelenler
import toplayici
from limanlar import LIMANLAR, UNLOCODE

T0 = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)
NOVO = {"lat": 44.640, "lon": 37.590, "hiz": 0.1, "nav_durum": 1}
DENIZ = {"lat": 43.0, "lon": 36.0, "hiz": 11, "nav_durum": 0}
SAMSUN = {"lat": 41.287, "lon": 36.335, "hiz": 0, "nav_durum": 5}


def oynat(*adimlar, varis="TR SSX", **ek):
    """(saat, konum) adimlarini isler; gemi durumlarini dondurur."""
    hepsi = {}
    for saat, konum in adimlar:
        g = {"mmsi": 1, "zaman": T0 + timedelta(hours=saat), "ad": "OCEAN STAR", "tip": 70,
             "varis": varis, **konum, **ek}
        hepsi = toplayici.isle(hepsi, [g], {}, g["zaman"])[0]
    return list(hepsi.values())


def tahmin(liman="Samsun", mmsi=9, eta=30, **ek):
    return {liman: {"zaman": T0.isoformat(), "sonuc": "tamam", "gemiler": [
        {"mmsi": mmsi, "ad": "UZAK GEMI", "imo": None, "ais_tip": 70, "tip": "Bulk Carrier", "dwt": 30000,
         "eta": (T0 + timedelta(hours=eta)).isoformat(), **ek}]}}


def gelen(gemiler, tahminler=None, saat=0, eslesen=None):
    return gelenler.hazirla(gemiler, tahminler or {}, eslesen or {}, T0 + timedelta(hours=saat))


@pytest.mark.parametrize("metin, liman", [
    ("TR SSX", "Samsun"), ("TRSSX", "Samsun"), ("RU NVS>TR-MER", "Mersin"), ("SAMSUN/TURKEY", "Samsun"),
    ("RUKZP", "Kavkaz"), ("ODESSA", "Odesa"), ("ROCND", "Constanta"), ("CONSTANTA ROADS", "Constanta"),
    ("SAMSUN OR MERSIN", None), ("FOR ORDERS", None), ("ISTANBUL", None), ("BOSPHORUS TO VARNA", None),
    ("", None), (None, None), ("AZOVSTAL", None)])
def test_hedef_limani(metin, liman):
    assert gelenler.hedef_limani(metin) == liman


def test_her_limanin_kodu_var():
    assert set(UNLOCODE) == {l.ad for l in LIMANLAR}
    assert len(gelenler.KOD_LIMANI) == sum(map(len, UNLOCODE.values()))


def test_ais_eta_yili_en_yakin_olandir():
    aralik = datetime(2026, 12, 30, tzinfo=timezone.utc)
    assert gelenler.ais_eta("02.01 06:00 UTC", aralik) == datetime(2027, 1, 2, 6, tzinfo=timezone.utc)
    assert gelenler.ais_eta("20.12 06:00 UTC", aralik) is None      # gecmis
    assert gelenler.ais_eta("29.02 06:00 UTC", aralik) is None      # bu yillarda yok
    assert gelenler.ais_eta(None, aralik) is None


def test_yukleme_limanindaki_gemi_henuz_cikmamis_gorunur():
    s, = gelen(oynat((0, NOVO)))
    assert (s["liman"], s["nereden"], s["hal"], s["cikis"], s["kaynak"]) == \
        ("Samsun", "Novorossiysk", "limanda", None, "bildirim")


def test_yola_cikan_gemi():
    s, = gelen(oynat((0, NOVO), (4, DENIZ), eta="07.01 06:00 UTC"), saat=4)
    assert (s["nereden"], s["hal"], s["cikis"]) == ("Novorossiysk", "yolda", T0 + timedelta(hours=4))
    assert s["eta"] == datetime(2027, 1, 7, 6, tzinfo=timezone.utc)


def test_varan_ve_varisini_degistirmeden_ayrilan_gemi_gelen_sayilmaz():
    assert gelen(oynat((0, NOVO), (4, DENIZ), (30, SAMSUN)), saat=30) == []
    assert gelen(oynat((0, NOVO), (4, DENIZ), (30, SAMSUN), (60, DENIZ)), saat=60) == []


def test_eski_sinyal_listeye_girmez():
    assert gelen(oynat((0, NOVO), (4, DENIZ)), saat=4 + 9 * 24)
    assert not gelen(oynat((0, NOVO), (4, DENIZ)), saat=4 + 11 * 24)


def test_kaynagin_tahmini_dunyanin_her_yerinden_gelen_gemiyi_gosterir():
    s, = gelen([], tahmin())
    assert (s["gemi"], s["dwt"], s["nereden"], s["hal"], s["kaynak"], s["urun"]) == \
        ("UZAK GEMI", 30000, None, "", "tahmin", "bilinmiyor")


def test_iki_kaynak_tek_satirda_birlesir():
    lu = {1: [{"rapor_tarihi": T0.date(), "liman": "Novorossiysk", "urun": "Misir", "tonaj": 25000,
               "islem": "", "varis": "Samsun", "kaynak": "a"}]}
    s, = gelen(oynat((0, NOVO), (4, DENIZ)), tahmin(mmsi=1), saat=4, eslesen=lu)
    assert (s["kaynak"], s["nereden"], s["dwt"], s["urun"]) == ("tahmin", "Novorossiysk", 30000, "Misir")


def test_limana_varmis_veya_tahmini_gecmis_gemi_dusulur():
    assert gelen(oynat((0, SAMSUN)), tahmin(mmsi=1)) == []
    assert gelen([], tahmin(eta=-23)) and not gelen([], tahmin(eta=-25))


def test_etasi_yakin_olan_once_bilinmeyen_sonda():
    t = {**tahmin("Mersin", 2, 50), **tahmin("Samsun", 3, 10), **tahmin("Varna", 4)}
    t["Varna"]["gemiler"][0]["eta"] = None
    assert [s["mmsi"] for s in gelen([], t)] == [3, 2, 4]


def test_gunde_bir_kez_sorulur():
    t = tahmin()
    assert "Samsun" not in gelenler.sorulacaklar(t, T0 + timedelta(hours=16))
    assert len(gelenler.sorulacaklar(t, T0 + timedelta(hours=16))) == len(LIMANLAR) - 1
    assert "Samsun" in gelenler.sorulacaklar(t, T0 + timedelta(hours=24, minutes=-3))
