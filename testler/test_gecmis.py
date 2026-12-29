from datetime import date, timedelta

import pytest

import gecmis
import toplayici
from test_kurallar import (ACIK_DENIZ, CONSTANTA_DEMIR, CONSTANTA_RIHTIM, NOVO_DEMIR, T0,
                           gozlem)

SAAT = timedelta(hours=1)
LU = {"urun": "Misir", "tonaj": 25000, "liman": "Kostence", "varis": "Samsun",
      "islem": "Yukleme", "kaynak": "acenta", "tarih": date(2027, 1, 4)}


def yurut(*gozlemler, onceki_veri=("Constanta",)):
    """Her gozlemi ayri calisma gibi isler; (gemi durumu, tablo) dondurur."""
    hepsi, tablo = {}, {}
    for g in gozlemler:
        hepsi, _, _, seferler = toplayici.isle(hepsi, [g], {}, g["zaman"], onceki_veri)
        for s in seferler:
            tablo[s["mmsi"], s["liman"], s["yaklasma"]] = s
    return hepsi[1], list(tablo.values())


def test_tam_sefer():
    """Yaklasma, demir, rihtim, ayrilis ve sonraki liman tek satirda toplanir."""
    _, (s, n) = yurut(
        gozlem(0, hiz=6, nav=0, draft=5.0),
        gozlem(4), gozlem(8), gozlem(28),
        gozlem(32, CONSTANTA_RIHTIM, 0, 5), gozlem(56, CONSTANTA_RIHTIM, 0, 5, draft=9.1),
        gozlem(60, ACIK_DENIZ, 11, 0, varis="TR SSX"),
        gozlem(90, NOVO_DEMIR))
    assert (s["liman"], s["yaklasma"], s["gelis_belirsiz"]) == ("Constanta", T0, False)
    assert (s["demir_baslangic"], s["demir_saat"]) == (T0 + 4 * SAAT, 24)
    assert (s["rihtim_baslangic"], s["rihtim_saat"]) == (T0 + 32 * SAAT, 24)
    assert (s["ayrilis"], s["varis_gidis"]) == (T0 + 60 * SAAT, "TR SSX")
    assert (s["draft_gelis"], s["draft_gidis"]) == (5.0, 9.1)
    assert gecmis.draft_yorumu(s) == "yuklemis olabilir"
    assert (s["sonraki_liman"], s["sonraki_zaman"]) == ("Novorossiysk", T0 + 90 * SAAT)
    assert (n["liman"], n["nereden"], n["ayrilis"]) == ("Novorossiysk", "Constanta", None)
    assert s["turkiyeye"] and n["turkiyeye"]     # hala TR SSX bildiriyor
    assert n["gelis_belirsiz"]      # onceki calismada Novorossiysk'ten veri yoktu


def test_durmadan_gecen_gemi_kaydedilmez():
    durum, tablo = yurut(gozlem(0, hiz=10, nav=0), gozlem(4, ACIK_DENIZ, 10, 0))
    assert tablo == [] and not gecmis.acik_mi(durum["sefer"])


def test_iki_ayri_ugrayis_iki_satirdir():
    _, tablo = yurut(gozlem(0), gozlem(4, ACIK_DENIZ, 10, 0), gozlem(200))
    assert [s["yaklasma"] for s in tablo] == [T0, T0 + 200 * SAAT]
    assert tablo[0]["sonraki_liman"] == "Constanta"


def test_uzun_aradan_sonra_sonraki_liman_yazilmaz():
    _, (s, n) = yurut(gozlem(0), gozlem(4, ACIK_DENIZ, 10, 0), gozlem(24 * 40, NOVO_DEMIR))
    assert s["sonraki_liman"] is None and n["nereden"] is None


def test_sinyal_kesikken_gidip_gelen_gemi():
    _, (s, n) = yurut(gozlem(0), gozlem(4), gozlem(104, CONSTANTA_RIHTIM, 0, 5))
    assert (s["ayrilis"], s["ayrilis_nedeni"]) == (T0 + 4 * SAAT, "sinyal kesikken ayrilmis")
    assert n["yaklasma"] == T0 + 104 * SAAT


@pytest.mark.parametrize("gun,veri,kapanir", [(6, {"Constanta": 3}, False), (8, {}, False),
                                              (8, {"Constanta": 3}, True)])
def test_sessiz_gemi(gun, veri, kapanir):
    hepsi, _, _, _ = toplayici.isle({}, [gozlem(0, CONSTANTA_RIHTIM, 0, 5)], {}, T0)
    hepsi, _, _, seferler = toplayici.isle(hepsi, [], veri, T0 + timedelta(days=gun))
    assert gecmis.acik_mi(hepsi[1]["sefer"]) != kapanir and len(seferler) == kapanir
    if kapanir:
        assert seferler[0]["ayrilis"] == T0 and "bilinmiyor" in seferler[0]["ayrilis_nedeni"]


def test_eski_zamanli_ve_konumsuz_gozlem_seferi_bozmaz():
    once, _ = yurut(gozlem(0), gozlem(8))
    sonra, _ = yurut(gozlem(0), gozlem(8), gozlem(4, ACIK_DENIZ, 10, 0),
                     {"mmsi": 1, "zaman": T0 + 9 * SAAT, "ad": "TEST"})
    assert sonra["sefer"] == once["sefer"]


@pytest.mark.parametrize("ek,eklenir", [
    ({}, True), ({"liman": "Novorossiysk", "varis": "Mersin"}, False),
    ({"liman": "Odessa", "varis": "Constanta"}, True), ({"liman": "", "varis": ""}, False),
    ({"tarih": date(2026, 12, 1)}, False), ({"urun": "bilinmiyor"}, False)])
def test_yuk_yalnizca_ilgili_limana_yazilir(ek, eklenir):
    durum, _ = yurut(gozlem(0))
    s = gecmis.yuk_ekle(durum["sefer"], {**LU, **ek})
    assert (s["urun"] == "Misir") == eklenir
    if not ek:
        assert (s["tonaj"], s["yuk_bilgi"]) == (
            "25000", "Kostence > Samsun, Yukleme, acenta, 04.01.2027")


def test_yuk_sonraki_calismada_ve_ayrilinca_korunur():
    durum, _ = yurut(gozlem(0))
    hepsi = {1: {**durum, "sefer": gecmis.yuk_ekle(durum["sefer"], LU)}}
    for g in (gozlem(4), gozlem(8, ACIK_DENIZ, 10, 0)):
        hepsi, _, _, (s,) = toplayici.isle(hepsi, [g], {}, g["zaman"])
        assert s["urun"] == "Misir"


def test_demir_kenarinda_salinan_gemi_ayrilmis_sayilmaz():
    from limanlar import LIMANLAR
    l = next(l for l in LIMANLAR if l.ad == "Constanta")
    enlem, boylam, yaricap = max(l.demir, key=lambda d: d[1])
    kenar = (enlem, boylam + (yaricap + 1) / 80)
    _, tablo = yurut(gozlem(0, (enlem, boylam)), gozlem(4, kenar), gozlem(8, CONSTANTA_DEMIR))
    assert len(tablo) == 1 and tablo[0]["ayrilis"] is None
