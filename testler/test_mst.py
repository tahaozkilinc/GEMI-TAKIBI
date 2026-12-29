import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

import mst
import toplayici
from limanlar import LIMANLAR

SIMDI = datetime.now(timezone.utc).replace(microsecond=0)


def kayit(mmsi=271000001, lat=44.1417, lng=28.779, dakika=5, **ek):
    return {"vessel_name": "OCEAN STAR", "mmsi": mmsi, "imo": 9074729, "vtype": 7, "lat": lat,
            "lng": lng, "course": 511, "speed": 0, "nav_status": 1,
            "received": (SIMDI - timedelta(minutes=dakika)).isoformat().replace("+00:00", "Z"),
            **ek}


AYRINTI = {"ais_type": 74, "draught": 7.4, "destination": "TR SSX", "eta": "2027-01-09T06:30:00Z"}


@pytest.fixture
def sunucu(monkeypatch):
    """Dokumandaki zarf ve baslik bicimini taklit eden yerel sunucu."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    durum = {"istekler": [], "alan": [], "toplu": [], "hata": None, "beklenen": {}}

    class Isleyici(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            durum["istekler"].append((u.path, q))
            kod, kredi = 200, 0
            if self.headers["Authorization"] != "Bearer GIZLI-ANAHTAR":
                kod, govde = 401, {"status": "error", "code": "ERR_INVALID_KEY"}
            elif durum["hata"] and "account" not in u.path:
                kod, govde = durum["hata"]
            else:
                if u.path.endswith("/account/info"):
                    veri = {"available_coins": 635, "expire_date": None, "is_trial": True}
                elif u.path.endswith("/port/estimate"):
                    veri = durum["beklenen"].get(q["unloco"])
                    kredi = len(veri or [])
                elif u.path.endswith("/vessel/bulk"):
                    veri = [k for k in durum["toplu"] if str(k["mmsi"]) in q["mmsi"].split(",")]
                else:
                    veri = [k for k in durum["alan"]
                            if float(q["minlat"]) <= k["lat"] <= float(q["maxlat"])
                            and float(q["minlon"]) <= k["lng"] <= float(q["maxlon"])]
                    kredi = len(veri) * (3 if q["response"] == "extended" else 1)
                govde = {"status": "success", "data": veri}
                if veri is None:
                    kod, govde = 404, {"status": "error", "code": "ERR_NOT_FOUND"}
            self.send_response(kod)
            self.send_header("X-Credit-Charged", str(kredi))
            self.end_headers()
            self.wfile.write(govde if isinstance(govde, bytes) else json.dumps(govde).encode())

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Isleyici)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    durum["adres"] = f"http://127.0.0.1:{s.server_port}"
    yield durum
    s.shutdown()
    s.server_close()


def test_kutular_tum_daireleri_kapsar_ve_kesismez():
    k = mst.kutular()
    for l in LIMANLAR:
        for enlem, boylam, _ in l.rihtim + l.demir:
            assert sum(a <= enlem <= c and b <= boylam <= d for a, b, c, d in k) == 1
    for i, a in enumerate(k):
        for b in k[i + 1:]:
            assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]


def test_ayrintili_kayit():
    g = mst.coz(kayit(**AYRINTI), SIMDI)
    assert (g["tip"], g["draft"], g["varis"], g["eta"], g["imo"]) == (
        74, 7.4, "TR SSX", "09.01 06:30 UTC", 9074729)
    assert g["zaman"] == SIMDI - timedelta(minutes=5)


@pytest.mark.parametrize("grup,tip", [(7, 70), (8, 80), (3, 99), (13, 99), (0, None), (None, None)])
def test_basit_kayitta_gemi_grubu(grup, tip):
    assert mst.coz(kayit(vtype=grup), SIMDI)["tip"] == tip


def test_eksik_alanlar():
    g = mst.coz(kayit(imo=None, nav_status=15, speed=None, vessel_name=None, draught=0,
                      destination="", eta=None), SIMDI)
    assert all(g[a] is None for a in ("imo", "nav_durum", "hiz", "ad", "draft", "varis", "eta"))
    assert mst.coz(kayit(received=None), SIMDI) is None
    assert mst.coz(kayit(lat=None), SIMDI) is None
    assert mst.coz(kayit(nav_status="At anchor"), SIMDI)["nav_durum"] is None


def test_test_modu_basit_sorgu_kullanir_ve_krediyi_yazar(sunucu, caplog):
    caplog.set_level("INFO")
    sunucu["alan"] = [kayit(1), kayit(2, lat=44.64, lng=37.59)]
    toplam, hata = mst.topla(sunucu["adres"], "GIZLI-ANAHTAR", True, {})
    assert hata is None and set(toplam.gemiler) == {1, 2}
    alanlar = [q for yol, q in sunucu["istekler"] if yol.endswith("/zone")]
    assert len(alanlar) == len(mst.kutular()) and {q["response"] for q in alanlar} == {"simple"}
    assert "Harcanan kredi: 2" in caplog.text and "Kalan kredi: 635" in caplog.text
    assert f"tahmini: {186 * 6}" in caplog.text and "GIZLI" not in caplog.text


def test_aylik_kredi_istek_basina_500_ile_sinirli():
    assert mst.aylik_kredi([10, 400], 1) == 530


@pytest.mark.parametrize("kod,ad,metin", [
    (401, "ERR_INVALID_KEY", "anahtar gecersiz"), (402, "ERR_NO_CREDITS", "kredi bitti"),
    (429, "ERR_RATE_LIMIT", "istek siniri")])
def test_durdurucu_hatada_tek_istek_yapilir(sunucu, kod, ad, metin):
    sunucu["hata"] = (kod, {"status": "error", "code": ad})
    toplam, hata = mst.topla(sunucu["adres"], "GIZLI-ANAHTAR", False, {})
    assert metin in hata and toplam.mesaj == 0
    assert len([y for y, _ in sunucu["istekler"] if "vessel" in y]) == 1


@pytest.mark.parametrize("yanit", [(500, {"status": "error", "code": "ERR_INTERNAL"}),
                                   (502, b"<html>")])
def test_gecici_hata_diger_limanlari_durdurmaz(sunucu, yanit):
    sunucu["hata"] = yanit
    _, hata = mst.topla(sunucu["adres"], "GIZLI-ANAHTAR", False, {})
    assert len([y for y, _ in sunucu["istekler"] if "zone" in y]) == len(mst.kutular())
    assert f"HTTP {yanit[0]}" in hata


def test_sunucuya_ulasilamazsa_hata_doner():
    toplam, hata = mst.topla("http://127.0.0.1:1", "GIZLI-ANAHTAR", False, {})
    assert toplam.mesaj == 0 and "ConnectionError" in hata


def test_500_kayit_siniri_bildirilir(sunucu):
    sunucu["alan"] = [kayit(i) for i in range(1, 501)]
    assert "liste eksik" in mst.topla(sunucu["adres"], "GIZLI-ANAHTAR", True, {})[1]


def test_ayrilan_gemi_toplu_sorguyla_yakalanir(sunucu):
    """1: acik denizde goruldu -> ayrilma. 2: yeni sinyali yok -> hala bekliyor."""
    eski, _, _, _ = toplayici.isle({}, [mst.coz(kayit(i, dakika=240), SIMDI) for i in (1, 2)], {}, SIMDI)
    sunucu["toplu"] = [kayit(1, lat=43.5, lng=31.0, speed=11, nav_status=0), kayit(2, dakika=240)]
    sunucu["alan"] = [kayit(3)]
    toplam, hata = mst.topla(sunucu["adres"], "GIZLI-ANAHTAR", False,
                             {m: g["son_sinyal"] for m, g in eski.items()})
    assert hata is None and set(toplam.gemiler) == {1, 3}
    gozlem = list(toplam.gemiler.values())
    hepsi, _, olaylar, _ = toplayici.isle(eski, gozlem, toplayici.sinyal_say(gozlem), SIMDI)
    assert [(o["mmsi"], o["tur"]) for o in olaylar if o["tur"] == "AYRILMA"] == [(1, "AYRILMA")]
    assert hepsi[2]["bekleme_baslangic"] and not hepsi[2]["sinyal_kaybi"]


def test_ana_program_https_adresinde_mst_kullanir(sunucu, monkeypatch, capsys):
    monkeypatch.setenv("AIS_ADRESI", sunucu["adres"])
    monkeypatch.setenv("AIS_ANAHTARI", "GIZLI-ANAHTAR")
    sunucu["alan"] = [kayit(1)]
    assert toplayici.main(["--test"]) == 0
    satir = next(s for s in capsys.readouterr().out.splitlines() if "Constanta" in s)
    assert satir.split() == ["Romanya", "Constanta", "1", "1", "1"]


BEKLENEN = {"mmsi": 677072000, "imo": 7414183, "vessel_name": "MODY M", "vtype": 7,
            "vessel_type": "Bulk Carrier", "dwt": 6085, "eta_utc": "2026-12-29T19:19:32Z",
            "eta_local": "2026-12-29T21:19:32"}


def sor(sunucu, *limanlar):
    return mst.gelenleri_sor(sunucu["adres"], "GIZLI-ANAHTAR", limanlar, SIMDI)


def test_beklenen_varis_dokumandaki_kayit(sunucu):
    sunucu["beklenen"] = {"TRSSX": [BEKLENEN, {**BEKLENEN, "mmsi": 2, "vtype": 6}]}
    sonuc, hata = sor(sunucu, "Samsun")
    assert hata is None and sonuc["Samsun"]["sonuc"] == "tamam"
    assert sonuc["Samsun"]["gemiler"] == [       # yolcu gemisi elenir
        {"mmsi": 677072000, "ad": "MODY M", "imo": 7414183, "ais_tip": 70, "tip": "Bulk Carrier",
         "dwt": 6085, "eta": "2026-12-29T19:19:32+00:00"}]


def test_kaynagin_tanimadigi_liman_bos_liman_sayilmaz(sunucu):
    sunucu["beklenen"] = {"TRSSX": [], "RUAZO": [BEKLENEN]}
    sonuc, hata = sor(sunucu, "Samsun", "Taman", "Rostov-Azov")
    assert hata is None
    assert {l: s["sonuc"] for l, s in sonuc.items()} == \
        {"Samsun": "tamam", "Taman": "bulunamadi", "Rostov-Azov": "tamam"}


@pytest.mark.parametrize("yanit, istek", [
    ((403, {"status": "error", "code": "ERR_NOACCESS"}), 1), ((500, b"<html>"), 2)])
def test_beklenen_varis_hatasinda_liman_sonuca_yazilmaz(sunucu, yanit, istek):
    sunucu["hata"] = yanit
    sonuc, hata = sor(sunucu, "Samsun", "Mersin")
    assert sonuc == {} and hata and "GIZLI" not in hata
    assert len(sunucu["istekler"]) == istek


def test_normal_calismada_beklenen_varis_hatasi_calismayi_durdurmaz(sunucu, monkeypatch, tmp_path):
    from openpyxl import load_workbook

    from test_toplayici import SahteVeritabani
    monkeypatch.setattr(toplayici, "KOK", tmp_path)
    monkeypatch.setattr(toplayici, "Veritabani", SahteVeritabani)
    for ad, deger in (("AIS_ADRESI", sunucu["adres"]), ("AIS_ANAHTARI", "GIZLI-ANAHTAR"),
                      ("SUPABASE_URL", "https://x"), ("SUPABASE_ANAHTARI", "GIZLI")):
        monkeypatch.setenv(ad, deger)
    sunucu["alan"] = [kayit(1, **AYRINTI)]
    eta = (SIMDI + timedelta(days=2)).isoformat()
    sunucu["beklenen"] = {"TRMER": [{**BEKLENEN, "eta_utc": eta}]}
    assert toplayici.main([]) == 0
    icerik = SahteVeritabani.kayit[4]["icerik"]
    assert {(g["gemi"], g["liman"], g["nereden"]) for g in icerik["gelenler"]} == \
        {("MODY M", "Mersin", None), ("OCEAN STAR", "Samsun", "Constanta")}
    assert icerik["tahminler"]["Mersin"]["sonuc"] == "tamam"
    sayfa = load_workbook(next((tmp_path / "rapor").iterdir()))["Gelmekte olan"]
    assert [r[0] for r in sayfa.iter_rows(min_row=2, values_only=True)] == ["Samsun", "Mersin"]
