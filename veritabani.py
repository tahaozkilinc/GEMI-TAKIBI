"""Supabase REST (PostgREST) erisimi."""
import json
from datetime import datetime, timedelta

import requests

import gecmis
from kurallar import ALANLAR

SAYFA = 1000
ZAMANLAR = ("son_sinyal", "bekleme_baslangic")
ONCEKI_CALISMA = timedelta(hours=9)   # daha eskiyse arada gelen gemi gorulmemis olabilir


def _zamanla(kayit, alanlar):
    for a in alanlar:
        kayit[a] = datetime.fromisoformat(kayit[a]) if kayit[a] else None


class Veritabani:
    def __init__(self, url, anahtar):
        self.taban = url.rstrip("/").removesuffix("/rest/v1") + "/rest/v1/"
        self.oturum = requests.Session()
        self.oturum.headers["apikey"] = anahtar
        if anahtar.startswith("eyJ"):   # eski tip service_role anahtari (JWT)
            self.oturum.headers["Authorization"] = f"Bearer {anahtar}"

    def _istek(self, yontem, tablo, **k):
        c = self.oturum.request(yontem, self.taban + tablo, timeout=30, **k)
        if not c.ok:
            raise RuntimeError(f"Supabase {tablo}: HTTP {c.status_code} {c.text[:300]}")
        return c

    def _oku(self, tablo, **parametreler):
        satirlar, bas = [], 0
        while True:
            sayfa = self._istek("GET", tablo, params={
                **parametreler, "limit": SAYFA, "offset": bas}).json()
            if not sayfa:
                return satirlar
            satirlar += sayfa
            bas += len(sayfa)

    def gemileri_oku(self):
        gemiler = {}
        for s in self._oku("gt_gemiler", select=",".join(ALANLAR), order="mmsi"):
            _zamanla(s, ZAMANLAR)
            if s["sefer"]:
                _zamanla(s["sefer"], gecmis.ZAMANLAR)
            gemiler[s["mmsi"]] = s
        return gemiler

    def onceki_sinyaller(self, simdi):
        """Kisa sure once yapilan son calismada veri gelen limanlar."""
        c = self._istek("GET", "gt_calismalar", params={
            "select": "zaman,liman_sinyalleri", "order": "zaman.desc", "limit": 1}).json()
        if not c or simdi - datetime.fromisoformat(c[0]["zaman"]) > ONCEKI_CALISMA:
            return set()
        return {ad for ad, n in c[0]["liman_sinyalleri"].items() if n}

    def panel_oku(self):
        """Web sayfasina yazilan son ozet; henuz yoksa bos."""
        c = self._istek("GET", "gt_panel", params={"select": "icerik"}).json()
        return c[0]["icerik"] if c else {}

    def seferleri_oku(self, baslangic):
        """O gunden beri limanda gorulen seferler: {(mmsi, liman, yaklasma): satir}."""
        sonuc = {}
        for s in self._oku("gt_seferler", select=",".join(gecmis.ALANLAR),
                           order="mmsi,liman,yaklasma",
                           son_gorulme=f"gte.{baslangic.isoformat()}"):
            _zamanla(s, gecmis.ZAMANLAR)
            sonuc[s["mmsi"], s["liman"], s["yaklasma"]] = s
        return sonuc

    def _yaz(self, tablo, satirlar, cakisma, cozum):
        for i in range(0, len(satirlar), 500):
            self._istek("POST", tablo, params={"on_conflict": cakisma},
                        headers={"Prefer": f"resolution={cozum},return=minimal",
                                 "Content-Type": "application/json"},
                        data=json.dumps(satirlar[i:i + 500], default=lambda z: z.isoformat()))

    def kaydet(self, gemiler, olaylar, seferler, calisma, panel):
        # Gemi durumu en son: yarida kalirsa sonraki calisma ayni satirlari yeniden uretir.
        self._yaz("gt_olaylar", olaylar, "mmsi,tur,zaman", "ignore-duplicates")
        self._yaz("gt_seferler", seferler, "mmsi,liman,yaklasma", "merge-duplicates")
        self._yaz("gt_gemiler", gemiler, "mmsi", "merge-duplicates")
        self._yaz("gt_calismalar", [calisma], "zaman", "merge-duplicates")
        self._yaz("gt_panel", [panel], "id", "merge-duplicates")
