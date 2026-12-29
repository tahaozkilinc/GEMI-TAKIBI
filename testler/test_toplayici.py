from datetime import datetime, timezone

import pytest
from openpyxl import load_workbook

import ais
import toplayici

GEMI = {"mmsi": 1, "zaman": datetime.now(timezone.utc), "lat": 44.1417, "lon": 28.779,
        "hiz": 0.0, "nav_durum": 1, "ad": "OCEAN STAR", "tip": 70}


class SahteVeritabani:
    kayit = None

    def __init__(self, url, anahtar):
        pass

    def gemileri_oku(self):
        return {}

    def onceki_sinyaller(self, simdi):
        return set()

    def seferleri_oku(self, baslangic):
        return {}

    def panel_oku(self):
        return {}

    def kaydet(self, *kayit):
        SahteVeritabani.kayit = kayit


@pytest.fixture
def ortam(monkeypatch, tmp_path):
    def kur(gozlemler, hata=None):
        async def topla(url, anahtar, sure):
            t = ais.Toplam()
            for g in gozlemler:
                t.ekle(g)
            return t, hata
        monkeypatch.setattr(ais, "topla", topla)
    SahteVeritabani.kayit = None
    monkeypatch.setattr(toplayici, "KOK", tmp_path)
    monkeypatch.setattr(toplayici, "Veritabani", SahteVeritabani)
    for ad, deger in (("AIS_ADRESI", "wss://ornek.test/v0?key=GIZLI"), ("AIS_ANAHTARI", "GIZLI"),
                      ("SUPABASE_URL", "https://x"), ("SUPABASE_ANAHTARI", "GIZLI")):
        monkeypatch.setenv(ad, deger)
    return kur


def test_normal_calisma(ortam, tmp_path):
    ortam([GEMI])
    assert toplayici.main([]) == 0
    gemiler, olaylar, seferler, calisma, panel = SahteVeritabani.kayit
    assert len(gemiler) == len(olaylar) == len(seferler) == 1
    assert calisma["liman_sinyalleri"]["Odesa"] == 0
    assert [g["gemi"] for g in panel["icerik"]["gemiler"]] == ["OCEAN STAR"]
    assert "GIZLI" not in str(panel)
    ozet = load_workbook(next((tmp_path / "rapor").iterdir()))["Ozet"]
    assert ozet["B3"].value == "ornek.test"     # adresteki anahtar rapora yazilmaz


def test_veri_gelmezse_rapor_uretilir_ama_calisma_basarisizdir(ortam, tmp_path):
    ortam([])
    assert toplayici.main([]) == 1
    assert len(list((tmp_path / "rapor").iterdir())) == 1


def test_baglanti_testi_veritabanina_dokunmaz(ortam, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_URL")
    ortam([GEMI])
    assert toplayici.main(["--test"]) == 0
    assert SahteVeritabani.kayit is None and not (tmp_path / "rapor").exists()
    assert "veri yok" in capsys.readouterr().out


def test_eksik_ayar_adiyla_bildirilir(ortam, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL")
    with pytest.raises(SystemExit, match="SUPABASE_URL"):
        toplayici.main([])
