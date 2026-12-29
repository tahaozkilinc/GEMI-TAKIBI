"""Python ve Supabase (TypeScript) surumlerine ayni yapay veriyi verip sonuclari karsilastirir.

  python supabase/testler/karsilastir.py [deno yolu]
"""
import json
import random
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

BURASI = Path(__file__).parent
sys.path.insert(0, str(BURASI.parents[1]))
import ais, gelenler, lineup, mst, rapor, toplayici  # noqa: E402
from limanlar import LIMANLAR  # noqa: E402

BAS = datetime(2026, 12, 20, 1, 7, 3, tzinfo=timezone.utc)
VARIS = ("TR SSX", "TRSSX", "MERSIN", "FOR ORDERS", "ROCND>TRSAM", "RUNVS>>TRSSX", "ISTANBUL BOGAZ", "BANDIRMA/TR",
         "CONSTANTA", "BG VAR", "ODESSA", "", "TR XXX", "KAVKAZ ANCH", "iskenderun", "TEKIRDAG @@", "ROSTOV AZOV")


def senaryo(tohum, adim=60):
    """Her adim: API kayitlari. Gemi limanlar arasinda gezer, bazen susar, bazen tasinir."""
    r, gemiler, adimlar = random.Random(tohum), [], []
    for i in range(70):
        gemiler.append({"mmsi": 271000000 + i, "ad": f"{r.choice(['M/V ', '', 'MV '])}GEMI {i:03d}", "imo": r.choice([9074729, 1234567, None, 0]),
                        "tip": r.choice([70, 74, 80, 89, 70, 52, None, 0]), "yer": None, "kalan": 0, "draft": 6.0, "varis": "FOR ORDERS"})
    t = BAS
    for a in range(adim):
        t += timedelta(hours=r.choice([4, 4, 4, 4, 11, 80 if r.random() < .15 else 4]), seconds=r.randint(0, 900))
        kapali = {l.ad for l in LIMANLAR if r.random() < .08}
        kayitlar = []
        for g in gemiler:
            if g["kalan"] <= 0:
                g["yer"], g["kalan"] = r.choice([None, *LIMANLAR, *LIMANLAR]), r.randint(1, 9)
                g["tur"], g["draft"], g["varis"] = r.choice(["rihtim", "demir", "demir"]), round(r.uniform(3, 12), 1), r.choice(VARIS)
            g["kalan"] -= 1
            if r.random() < .15 or (g["yer"] and g["yer"].ad in kapali) or g["mmsi"] % 23 == 5 and a > 20:
                continue
            if g["yer"]:
                la, lo, km = r.choice(getattr(g["yer"], g["tur"]) or g["yer"].demir)
                la, lo = la + r.uniform(-1, 1) * km / 105, lo + r.uniform(-1, 1) * km / 80
            else:
                la, lo = r.uniform(41, 46), r.uniform(28, 40)
            k = {"vessel_name": g["ad"], "mmsi": g["mmsi"], "imo": g["imo"], "vtype": r.choice([7, 8, 7, 3, None]) if not g["tip"] else 7,
                 "ais_type": g["tip"], "lat": la, "lng": lo, "speed": r.choice([0, 0.4, 1.0, 1.1, 2.9, 3.0, 9, None, 102.3]),
                 "nav_status": r.choice([0, 1, 1, 5, 15, None]), "draught": g["draft"], "destination": g["varis"],
                 "received": (t - timedelta(seconds=r.randint(-60, 7200))).isoformat().replace("+00:00", r.choice(["Z", " UTC", "+00:00"])),
                 "eta": r.choice([None, (t + timedelta(hours=r.randint(-200, 300))).strftime("%Y-%m-%dT%H:%M:%SZ")])}
            kayitlar.append(k)
        beklenen = {l.ad: [{"mmsi": 271000000 + r.randint(0, 90), "vtype": r.choice([7, 8, 9]), "vessel_name": "X", "imo": 9074729, "dwt": r.choice([None, 0, 8000]),
                            "vessel_type": "Bulk Carrier", "eta_utc": r.choice([None, (t + timedelta(hours=r.randint(-40, 200))).strftime("%Y-%m-%d %H:%M:%S")])}
                           for _ in range(r.randint(0, 5))] for l in LIMANLAR}
        lu = [{"rapor_tarihi": (t - timedelta(days=r.randint(-2, 50))).date().isoformat(), "liman": r.choice(["Novorossiysk", "Kostence", "Odessa", "Samsun", ""]),
               "gemi": f"GEMI {r.randint(0, 80):03d}", "imo": r.choice([None, None, 9074729, 9074730]), "urun": r.choice(["MISIR", "SOYA", "bilinmiyor"]),
               "tonaj": r.choice([None, 5000, 27500]), "islem": r.choice(["", "Yukleme"]), "eta": "", "varis": r.choice(["Samsun", "Mersin", ""]), "kaynak": "k.xlsx"} for _ in range(12)]
        adimlar.append({"simdi": t.isoformat(), "kayitlar": kayitlar, "beklenen": beklenen, "lineup": lu})
    return adimlar


def python_sonucu(adimlar):
    eski, onceki, sonuc = {}, set(), []
    for a in adimlar:
        t, top = datetime.fromisoformat(a["simdi"]), ais.Toplam()
        for g in filter(None, (mst.coz(k, t) for k in a["kayitlar"])):
            top.ekle(g)
        gozlem = list(top.gemiler.values())
        sinyal = {l.ad: toplayici.sinyal_say(gozlem)[l.ad] for l in LIMANLAR}
        hepsi, degisen, olaylar, seferler = toplayici.isle(eski, gozlem, sinyal, t, onceki)
        satirlar = [{**s, "rapor_tarihi": datetime.fromisoformat(s["rapor_tarihi"]).date()} for s in a["lineup"]]
        es, _ = lineup.eslestir(list(hepsi.values()), satirlar, t.astimezone(rapor.TSI).date())
        toplayici.yukleri_isle(hepsi, degisen, seferler, es)
        th = {l: {"zaman": t, "sonuc": "tamam", "gemiler": list({g["mmsi"]: g for g in filter(None, map(mst.varis_coz, k))}.values())}
              for l, k in a["beklenen"].items()}
        limanlar, gemiler = rapor.hazirla(list(hepsi.values()), sinyal, set(top.gemiler), es)
        sonuc.append({"degisen": sorted(degisen.values(), key=lambda g: g["mmsi"]), "olaylar": olaylar, "seferler": seferler,
                      "limanlar": limanlar, "gemiler": gemiler, "gelenler": gelenler.hazirla(list(hepsi.values()), th, es, t)})
        eski, onceki = hepsi, {k for k, n in sinyal.items() if n}
    return json.loads(json.dumps(sonuc, default=lambda z: z.isoformat()))


def farklar(a, b, yol=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a.keys() | b.keys():
            yield from farklar(a.get(k, "YOK"), b.get(k, "YOK"), f"{yol}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            yield f"{yol}: uzunluk {len(a)} / {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            yield from farklar(x, y, f"{yol}[{i}]")
    elif isinstance(a, str) and isinstance(b, str) and a != b and "T" in a:
        try:
            if abs(datetime.fromisoformat(a) - datetime.fromisoformat(b)) < timedelta(milliseconds=2):
                return
        except ValueError:
            pass
        yield f"{yol}: {a!r} / {b!r}"
    elif isinstance(a, float) and isinstance(b, float) and abs(a - b) < 0.0011:
        return   # tam yarim degerlerde yuvarlama yonu farkli
    elif a != b:
        yield f"{yol}: {a!r} / {b!r}"


def dene(tohum, deno):
    adimlar = senaryo(tohum)
    c = subprocess.run([deno, "run", "--quiet", str(BURASI / "kostur.ts")], input=json.dumps(adimlar), capture_output=True, text=True)
    if c.returncode:
        return tohum, {}, 0, 0, [c.stderr]
    p = python_sonucu(adimlar)
    say = {k: sum(len(x[k]) for x in p) for k in p[0]}
    turler = {o["tur"] for x in p for o in x["olaylar"]}
    nedenler = {o["detay"].get("neden") for x in p for o in x["olaylar"]} | {x["ayrilis_nedeni"] for y in p for x in y["seferler"]}
    return tohum, say, len(turler), len(nedenler), list(farklar(p, json.loads(c.stdout)))


def main():
    deno, hata = sys.argv[1] if len(sys.argv) > 1 else "deno", 0
    with ProcessPoolExecutor(4) as havuz:
        for tohum, say, tur, neden, f in havuz.map(dene, range(1, 9), [deno] * 8):
            print(f"senaryo {tohum}: {say}, olay turu {tur}, neden {neden}, FARK {len(f)}")
            for x in f[:8]:
                print("   ", x)
            hata += len(f)
    sys.exit(bool(hata))


if __name__ == "__main__":
    main()
