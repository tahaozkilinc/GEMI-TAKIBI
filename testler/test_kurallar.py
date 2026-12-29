from datetime import datetime, timedelta, timezone

import pytest

from kurallar import guncelle, sinyal_kontrol, turkiye_varisi

T0 = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)
CONSTANTA_DEMIR = (44.1417, 28.779)
CONSTANTA_RIHTIM = (44.130, 28.650)
ACIK_DENIZ = (43.5, 31.0)
NOVO_DEMIR = (44.640, 37.590)
IZMAIL = (45.325, 28.840)


def gozlem(saat=0, yer=CONSTANTA_DEMIR, hiz=0.1, nav=1, **ek):
    return {"mmsi": 1, "zaman": T0 + timedelta(hours=saat), "lat": yer[0], "lon": yer[1],
            "hiz": hiz, "nav_durum": nav, "tip": 70, "ad": "TEST", **ek}


def yurut(*gozlemler):
    durum, hepsi = None, []
    for g in gozlemler:
        durum, olaylar = guncelle(durum, g)
        hepsi += olaylar
    return durum, hepsi


def turler(olaylar):
    return [o["tur"] for o in olaylar]


# --- bekleme ---

def test_demirde_duran_gemi_beklemeye_baslar():
    d, o = yurut(gozlem())
    assert turler(o) == ["BEKLEME_BASLADI"]
    assert (d["bekleme_liman"], d["bolge"], d["bekleme_baslangic"]) == ("Constanta", "Romanya", T0)


def test_bekleme_surerken_baslangic_degismez_ve_olay_tekrarlanmaz():
    d, o = yurut(gozlem(0), gozlem(4), gozlem(8))
    assert turler(o) == ["BEKLEME_BASLADI"]
    assert d["bekleme_baslangic"] == T0


@pytest.mark.parametrize("ek", [
    {"yer": CONSTANTA_RIHTIM}, {"yer": ACIK_DENIZ}, {"hiz": 8.0}, {"nav": 5},
    {"hiz": None, "nav": 0}, {"hiz": None, "nav": None},
])
def test_bekleme_sayilmayan_durumlar(ek):
    d, o = yurut(gozlem(**ek))
    assert o == [] and d["bekleme_baslangic"] is None


def test_hiz_bilinmiyorsa_demirli_durumu_yeterli():
    assert turler(yurut(gozlem(hiz=None, nav=1))[1]) == ["BEKLEME_BASLADI"]


def test_nehir_limaninda_yalnizca_demirli_durumu_sayilir():
    assert yurut(gozlem(yer=IZMAIL, nav=0))[1] == []
    assert turler(yurut(gozlem(yer=IZMAIL, nav=1))[1]) == ["BEKLEME_BASLADI"]


# --- ayrilma ---

def test_ayrilma_suresi_son_bekleme_sinyaline_kadardir():
    d, o = yurut(gozlem(0), gozlem(20), gozlem(24, yer=ACIK_DENIZ, hiz=11, nav=0))
    assert turler(o) == ["BEKLEME_BASLADI", "AYRILMA"]
    assert o[1]["liman"] == "Constanta"
    assert o[1]["detay"] == {"bekleme_saat": 20.0, "neden": "sahadan ayrildi"}
    assert d["bekleme_baslangic"] is None


def test_limana_giren_gemi_ayirt_edilir():
    o = yurut(gozlem(0), gozlem(4, yer=CONSTANTA_RIHTIM, nav=5))[1]
    assert o[1]["detay"]["neden"] == "limana girdi"


def test_demirde_salinim_ayrilma_sayilmaz():
    d, o = yurut(gozlem(0), gozlem(4, hiz=2.0), gozlem(8))
    assert turler(o) == ["BEKLEME_BASLADI"] and d["bekleme_baslangic"] == T0


def test_daire_kenarindan_hafif_tasma_ayrilma_sayilmaz():
    kenar = (44.1417, 28.779 + 7.0 / 79.8)      # merkezden 7 km; yaricap 6 km
    assert turler(yurut(gozlem(0), gozlem(4, yer=kenar))[1]) == ["BEKLEME_BASLADI"]


def test_baska_limanda_beklemeye_gecis():
    d, o = yurut(gozlem(0), gozlem(48, yer=NOVO_DEMIR))
    assert turler(o) == ["BEKLEME_BASLADI", "AYRILMA", "BEKLEME_BASLADI"]
    assert d["bekleme_liman"] == "Novorossiysk"
    assert d["bekleme_baslangic"] == T0 + timedelta(hours=48)


def test_uzun_kesintiden_sonra_ayni_yerdeyse_bekleme_surer():
    d, o = yurut(gozlem(0), gozlem(100))
    assert turler(o) == ["BEKLEME_BASLADI"] and d["bekleme_baslangic"] == T0


def test_uzun_kesintiden_sonra_yer_degistiyse_yeni_bekleme():
    baska = (44.110, 28.760)
    d, o = yurut(gozlem(0), gozlem(100, yer=baska))
    assert turler(o) == ["BEKLEME_BASLADI", "AYRILMA", "BEKLEME_BASLADI"]
    assert d["bekleme_baslangic"] == T0 + timedelta(hours=100)


def test_eski_tarihli_gozlem_yok_sayilir():
    d, _ = yurut(gozlem(4))
    d2, o = guncelle(d, gozlem(0, yer=ACIK_DENIZ, hiz=12))
    assert d2 == d and o == []


# --- sinyal kaybi ---

def test_sinyal_kaybi_bir_kez_bildirilir():
    d, _ = yurut(gozlem())
    assert sinyal_kontrol(d, {"Constanta"}, T0 + timedelta(hours=12))[1] == []
    d, o = sinyal_kontrol(d, {"Constanta"}, T0 + timedelta(hours=13))
    assert turler(o) == ["SINYAL_KAYBI"] and d["sinyal_kaybi"]
    assert sinyal_kontrol(d, {"Constanta"}, T0 + timedelta(hours=17))[1] == []


def test_limandan_veri_yoksa_gemi_hakkinda_sonuc_cikarilmaz():
    d, _ = yurut(gozlem())
    d2, o = sinyal_kontrol(d, {"Varna"}, T0 + timedelta(days=30))
    assert d2 == d and o == []


def test_sinyal_geri_gelince_isaret_kalkar():
    d, _ = yurut(gozlem())
    d, _ = sinyal_kontrol(d, {"Constanta"}, T0 + timedelta(hours=20))
    d, o = guncelle(d, gozlem(24))
    assert not d["sinyal_kaybi"] and o == [] and d["bekleme_baslangic"] == T0


def test_yedi_gun_sessiz_gemi_listeden_duser():
    d, _ = yurut(gozlem())
    d, o = sinyal_kontrol(d, {"Constanta"}, T0 + timedelta(days=8))
    assert turler(o) == ["AYRILMA"] and d["bekleme_baslangic"] is None


# --- draft ---

def test_draft_artisi():
    d, o = yurut(gozlem(0, draft=6.0), gozlem(4, draft=9.5))
    assert o[-1]["tur"] == "DRAFT_ARTISI"
    assert o[-1]["detay"] == {"eski": 6.0, "yeni": 9.5}
    assert d["draft_referans"] == 9.5


def test_kucuk_draft_artislari_birikir():
    assert "DRAFT_ARTISI" not in turler(yurut(gozlem(0, draft=6.0), gozlem(4, draft=6.3))[1])
    o = yurut(gozlem(0, draft=6.0), gozlem(4, draft=6.3), gozlem(8, draft=6.5))[1]
    assert turler(o).count("DRAFT_ARTISI") == 1


def test_draft_dususu_olay_degildir_ama_referansi_indirir():
    d, o = yurut(gozlem(0, draft=9.0), gozlem(4, draft=5.0), gozlem(8, draft=5.6))
    assert turler(o) == ["BEKLEME_BASLADI", "DRAFT_ARTISI"]
    assert o[-1]["detay"]["eski"] == 5.0


def test_bilinmeyen_alan_eski_bilgiyi_silmez():
    d, _ = yurut(gozlem(0, draft=6.0, imo=9074729, varis="CONSTANTA"), gozlem(4, draft=None))
    assert (d["draft"], d["imo"], d["varis"]) == (6.0, 9074729, "CONSTANTA")


# --- Turkiye varisi ---

@pytest.mark.parametrize("metin", [
    "TR SSX", "TRMER", "TR-ISK", "MERSIN", "SAMSUN TURKEY", "RUNVS>TRSSX", "ru nvs > tr tek",
    "ISKENDERUN/TR"])
def test_turkiye_varisi_taninir(metin):
    assert turkiye_varisi(metin)


@pytest.mark.parametrize("metin", [
    None, "", "TRIESTE", "TRURO", "EGALY", "TRSSX>EGALY", "ISTANBUL STRAIT", "BOSPHORUS",
    "TR IST TRANSIT", "FOR ORDERS", "BORDUNA"])
def test_turkiye_olmayan_varis(metin):
    assert turkiye_varisi(metin) is None


def test_turkiye_varisi_bir_kez_bildirilir():
    o = yurut(gozlem(0, varis="CONSTANTA"), gozlem(4, varis="TR SSX"), gozlem(8, varis="TR SSX"))[1]
    assert turler(o) == ["BEKLEME_BASLADI", "TURKIYE_VARISI"]


def test_turkiye_limanindaki_gemi_icin_varis_olayi_yok():
    assert turler(yurut(gozlem(yer=(36.72, 34.68), varis="MERSIN"))[1]) == ["BEKLEME_BASLADI"]


def test_konumsuz_mesaj_bekleme_durumunu_bozmaz():
    d, _ = yurut(gozlem())
    d, o = guncelle(d, {"mmsi": 1, "zaman": T0 + timedelta(hours=4), "varis": "TR MER"})
    assert turler(o) == ["TURKIYE_VARISI"] and d["bekleme_baslangic"] == T0
