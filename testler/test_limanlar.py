import pytest

from limanlar import BOLGELER, KUTULAR, LIMANLAR, bul, mesafe_km

# Bagimsiz referanslar: UN/LOCODE listesi (derece dakika) veya liman/ansiklopedi noktasi.
REFERANS = {
    "Novorossiysk": (44.717, 37.767), "Taman": (45.217, 36.717), "Kavkaz": (45.417, 36.767),
    "Rostov-Azov": (47.233, 39.717), "Odesa": (46.500, 30.750), "Chornomorsk": (46.317, 30.667),
    "Pivdennyi": (46.600, 31.017), "Izmail": (45.317, 28.850), "Reni": (45.417, 28.283),
    "Constanta": (44.183, 28.650), "Sulina (Tuna girisi)": (45.150, 29.617),
    "Varna": (43.2064, 27.9214), "Burgas": (42.467, 27.467), "Samsun": (41.283, 36.333),
    "Tekirdag": (40.967, 27.517), "Bandirma": (40.350, 27.967), "Mersin": (36.800, 34.633),
    "Iskenderun": (36.583, 36.167)}


def test_her_limanin_referansi_var():
    assert {l.ad for l in LIMANLAR} == set(REFERANS)
    assert {l.bolge for l in LIMANLAR} == set(BOLGELER)


@pytest.mark.parametrize("liman", LIMANLAR, ids=lambda l: l.ad)
def test_liman_merkezi_referansa_yakin(liman):
    enlem, boylam, _ = (liman.rihtim or liman.demir)[0]
    assert mesafe_km(enlem, boylam, *REFERANS[liman.ad]) < 12


@pytest.mark.parametrize("liman", LIMANLAR, ids=lambda l: l.ad)
def test_daireler_abonelik_kutusunda_ve_kendi_limanina_dusuyor(liman):
    for tur in ("rihtim", "demir"):
        for enlem, boylam, _ in getattr(liman, tur):
            assert bul(enlem, boylam) == (liman, tur)
            assert any(g < enlem < k and b < boylam < d for (g, b), (k, d) in KUTULAR)


@pytest.mark.parametrize("enlem,boylam,ad", [
    (44.6761, 37.5667, "Novorossiysk"), (44.6117, 37.5667, "Novorossiysk"),
    (44.175, 28.75, "Constanta"), (44.108, 28.80, "Constanta"),
    (45.1633, 36.5550, "Kavkaz"), (41.3025, 36.3517, "Samsun"), (41.2833, 36.3833, "Samsun"),
    (40.9708, 27.5708, "Tekirdag"), (36.7333, 34.7111, "Mersin"), (43.133, 27.95, "Varna"),
    (42.464, 27.497, "Burgas"), (36.83, 36.1667, "Iskenderun")])
def test_yayinlanmis_demir_noktalari_sahada(enlem, boylam, ad):
    liman, tur = bul(enlem, boylam)
    assert (liman.ad, tur) == (ad, "demir")
