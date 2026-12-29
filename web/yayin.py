"""Claude icinde acilan sayfayi web/index.html'den uretir.

  python web/yayin.py PROJE_KODU "BAGLANTI ADI" cikti.html

Bu surum giris istemez; veriyi sayfa sahibinin Supabase baglantisiyla okur.
"""
import json
import re
import sys
from pathlib import Path


def uret(proje, sunucu):
    h = (Path(__file__).parent / "index.html").read_text("utf-8")

    def degistir(desen, yeni, bayrak=0):
        nonlocal h
        h, n = re.subn(desen, lambda m: yeni, h, flags=bayrak)
        assert n == 1, desen

    degistir(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n', "")
    degistir(r"<!-- Bu dosyada.*?-->\n", "", re.S)
    degistir(r"const BAGLANTI = null;", "const BAGLANTI = " + json.dumps({"proje": proje, "sunucu": sunucu}) + ";")
    degistir(r'<button id="cikis">', '<button id="cikis" hidden>')
    # Giris formlari bu surumde yoktur; hata iletisi icin yalnizca bos kaplari kalir.
    degistir(r'<form id="ayar-formu" hidden>.*?</form>', '<form id="ayar-formu" hidden><p class="mesaj" role="alert"></p></form>', re.S)
    degistir(r'<form id="giris-formu" hidden>.*?</form>', '<div id="giris-formu" hidden><p class="mesaj" role="alert"></p>'
             '<button type="button" id="ayar-degistir" class="ana">Yeniden dene</button></div>', re.S)
    degistir(r"</title>", '</title>\n<meta name="claude:search" content="Live Black Sea and Turkish port vessel dashboard: ships waiting, ships inbound and port call history, read from the owner Supabase project. Turkish interface.">')
    return h


if __name__ == "__main__":
    Path(sys.argv[3]).write_text(uret(sys.argv[1], sys.argv[2]), "utf-8")
