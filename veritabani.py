"""Supabase REST (PostgREST) erisimi."""
import json
from datetime import datetime

import requests

from kurallar import ALANLAR

SAYFA = 1000
ZAMANLAR = ("son_sinyal", "bekleme_baslangic")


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

    def gemileri_oku(self):
        gemiler, bas = {}, 0
        while True:
            satirlar = self._istek("GET", "gt_gemiler", params={
                "select": ",".join(ALANLAR), "order": "mmsi",
                "limit": SAYFA, "offset": bas}).json()
            for s in satirlar:
                for a in ZAMANLAR:
                    s[a] = datetime.fromisoformat(s[a]) if s[a] else None
                gemiler[s["mmsi"]] = s
            if not satirlar:
                return gemiler
            bas += len(satirlar)

    def _yaz(self, tablo, satirlar, cakisma, cozum):
        for i in range(0, len(satirlar), 500):
            self._istek("POST", tablo, params={"on_conflict": cakisma},
                        headers={"Prefer": f"resolution={cozum},return=minimal",
                                 "Content-Type": "application/json"},
                        data=json.dumps(satirlar[i:i + 500], default=lambda z: z.isoformat()))

    def kaydet(self, gemiler, olaylar, calisma, panel):
        # Once olaylar: yarida kalirsa sonraki calisma ayni olaylari yeniden uretir.
        self._yaz("gt_olaylar", olaylar, "mmsi,tur,zaman", "ignore-duplicates")
        self._yaz("gt_gemiler", gemiler, "mmsi", "merge-duplicates")
        self._yaz("gt_calismalar", [calisma], "zaman", "merge-duplicates")
        self._yaz("gt_panel", [panel], "id", "merge-duplicates")
