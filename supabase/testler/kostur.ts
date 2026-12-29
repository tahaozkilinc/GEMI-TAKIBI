// karsilastir.py'nin verdigi adimlari Supabase surumuyle isler; sonucu JSON olarak yazar.
// deno-lint-ignore-file no-explicit-any
import * as g from "../functions/gemi-takibi/toplayici.ts";
const adimlar = JSON.parse(await new Response(Deno.stdin.readable).text()), sonuc: any[] = [];
let eski = new Map<number, any>(), onceki = new Set<string>();
for (const a of adimlar) {
  const simdi = Date.parse(a.simdi);
  // Gercek toplama yolu: butun kayitlar ilk alan sorgusunda donuyormus gibi.
  let ilk = true;
  const kaynak: any = { al: () => { const l = ilk ? a.kayitlar : []; ilk = false; return Promise.resolve(l); } };
  const { gozlemler } = await g.topla(kaynak, false, new Map(), simdi), sinyal = g.sinyalSay(gozlemler);
  // Veritabanina yazilip geri okunmus gibi.
  const r = g.isle(new Map(g.okuJson(g.yazJson([...eski]))), gozlemler, sinyal, simdi, onceki);
  const liste = () => [...r.hepsi.values()], es = g.eslestir(liste(), a.lineup, new Date(simdi + 3 * 3600e3).toISOString().slice(0, 10));
  g.yukleriIsle(r, es);
  const th: any = {};
  for (const [l, k] of Object.entries<any>(a.beklenen)) {
    th[l] = { zaman: simdi, gemiler: [...new Map(k.map(g.varisCoz).filter(Boolean).map((v: any) => [v.mmsi, v])).values()] };
  }
  sonuc.push({ degisen: [...r.degisen.values()].sort((x, y) => x.mmsi - y.mmsi), olaylar: r.olaylar, seferler: r.seferler,
    ...g.ozetle(liste(), sinyal, new Set(gozlemler.map((x: any) => x.mmsi)), es), gelenler: g.gelenler(liste(), th, es, simdi) });
  eski = r.hepsi; onceki = new Set(Object.keys(sinyal).filter((k) => sinyal[k]));
}
console.log(g.yazJson(sonuc));
