// Gemi takibi: Supabase Edge Function. Python surumuyle (kok klasor) ayni kurallari uygular;
// supabase/testler/karsilastir.py ikisinin ayni sonucu verdigini denetler.
// Zamanlar program icinde milisaniye, veritabaninda ve sayfada ISO metnidir.
// deno-lint-ignore-file no-explicit-any
type N = any;
const SAAT = 3600e3, GUN = 24 * SAAT;
const VERI_YARICAPI_KM = 30, CIKIS_PAYI_KM = 2, DURAN_HIZ = 1, AYRILMA_HIZI = 3, AYNI_YER_KM = 2, DRAFT_ESIGI = 0.5;
const SINYAL_KAYBI = 12 * SAAT, KAYIT_KAPATMA = 7 * GUN, KOPUKLUK = 72 * SAAT;
const BILINMIYOR = "bilinmiyor", KAYIT_SINIRI = 500, TOPLU_SINIR = 100;
const EN_SIK = 4 * SAAT, EN_SEYREK = 24 * SAAT;

// ad, bolge, rihtim daireleri, demir daireleri, bilgi turu, nehir, UN/LOCODE. Kaynaklar: limanlar.py
const HAM: N[] = [
  ["Novorossiysk","Rusya",[[44.72,37.78,5]],[[44.64,37.59,10]],"rehber",0,["RUNVS"]],
  ["Taman","Rusya",[[45.12,36.68,4]],[[45.03,36.6,7]],"yaklasik",0,["RUTAM"]],
  ["Kavkaz","Rusya",[[45.3417,36.6764,2]],[[45.1633,36.555,3],[45.39,36.6917,2.5],[45.4768,36.6268,3]],"resmi",0,["RUKZP"]],
  ["Rostov-Azov","Rusya",[],[[47.233,39.717,10],[47.11,39.42,10]],"yaklasik",1,["RURND","RUAZO"]],
  ["Odesa","Ukrayna",[[46.504,30.744,4]],[[46.46,30.85,6]],"yaklasik",0,["UAODS"]],
  ["Chornomorsk","Ukrayna",[[46.317,30.667,4]],[[46.26,30.78,6]],"yaklasik",0,["UAILK"]],
  ["Pivdennyi","Ukrayna",[[46.61,31.02,5]],[[46.5,31.03,6]],"yaklasik",0,["UAYUZ"]],
  ["Izmail","Ukrayna",[],[[45.325,28.84,8]],"yaklasik",1,["UAIZM"]],
  ["Reni","Ukrayna",[],[[45.43,28.28,8]],"yaklasik",1,["UARNI"]],
  ["Constanta","Romanya",[[44.13,28.65,6]],[[44.1417,28.779,6]],"rehber",0,["ROCND"]],
  ["Sulina (Tuna girisi)","Romanya",[[45.155,29.65,4]],[[45.15,29.82,9]],"yaklasik",0,["ROSUL"]],
  ["Varna","Bulgaristan",[[43.206,27.921,3]],[[43.2,28.0,4],[43.133,27.95,3],[43.075,27.95,3]],"resmi",0,["BGVAR"]],
  ["Burgas","Bulgaristan",[[42.475,27.467,3]],[[42.464,27.5,1.8],[42.48,27.56,5]],"rehber",0,["BGBOJ"]],
  ["Samsun","Turkiye",[[41.287,36.335,1.8]],[[41.31,36.41,6]],"resmi",0,["TRSSX"]],
  ["Tekirdag","Turkiye",[[40.97,27.51,3]],[[40.95,27.57,5]],"resmi",0,["TRTEK"]],
  ["Bandirma","Turkiye",[[40.353,27.965,1.2]],[[40.376,27.98,3],[40.375,28.04,3]],"resmi",0,["TRBDM"]],
  ["Mersin","Turkiye",[[36.8,34.64,3]],[[36.72,34.68,10]],"resmi",0,["TRMER"]],
  ["Iskenderun","Turkiye",[[36.595,36.18,3]],[[36.65,36.14,5],[36.845,36.1,7]],"yaklasik",0,["TRISK"]],
];
export const LIMANLAR = HAM.map(([ad, bolge, rihtim, demir, guven, nehir, kodlar]) => ({ ad, bolge, rihtim, demir, guven, nehir: !!nehir, kodlar }));
const BOLGE = Object.fromEntries(LIMANLAR.map((l) => [l.ad, l.bolge]));

const ALANLAR = ["mmsi", "imo", "ad", "tip", "draft", "draft_referans", "varis", "eta", "lat", "lon", "hiz", "nav_durum",
  "son_sinyal", "liman", "bolge", "bekleme_liman", "bekleme_baslangic", "sinyal_kaybi", "sefer"];
const SEFER_ALANLARI = ["mmsi", "liman", "bolge", "ad", "imo", "tip", "yaklasma", "gelis_belirsiz", "nereden", "demir_baslangic",
  "demir_saat", "rihtim_baslangic", "rihtim_saat", "son_gorulme", "ayrilis", "ayrilis_nedeni", "draft_gelis", "draft_gidis",
  "varis_gidis", "sonraki_liman", "sonraki_zaman", "urun", "tonaj", "yuk_bilgi", "turkiyeye"];
const ZAMANLAR = new Set(["zaman", "son_sinyal", "bekleme_baslangic", "yaklasma", "demir_baslangic", "rihtim_baslangic",
  "son_gorulme", "ayrilis", "sonraki_zaman", "cikis", "eta"]);
export const yazJson = (x: N) => JSON.stringify(x, (k, v) => (typeof v === "number" && ZAMANLAR.has(k) ? new Date(v).toISOString() : v));
export const okuJson = (s: string) => JSON.parse(s, (k, v) => (k !== "eta" && ZAMANLAR.has(k) && typeof v === "string" ? Date.parse(v) : v));

const yuv = (x: number, n: number) => +x.toFixed(n);
const bos = (x: N) => x === null || x === undefined;
const gunu = (ms: number) => new Date(ms).toISOString().slice(0, 10);

// --- Konum ---
const RAD = Math.PI / 180;
function mesafe(a: number, b: number, c: number, d: number) {
  const h = Math.sin((c - a) * RAD / 2) ** 2 + Math.cos(a * RAD) * Math.cos(c * RAD) * Math.sin((d - b) * RAD / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
function bul(lat: number, lon: number, pay = 0): [N, string | null] {
  let enIyi = 1, sonuc: [N, string | null] = [null, null];
  for (const l of LIMANLAR) for (const tur of ["rihtim", "demir"]) for (const [e, b, r] of (l as N)[tur]) {
    const oran = mesafe(lat, lon, e, b) / (r + pay);
    if (oran <= enIyi) { enIyi = oran; sonuc = [l, tur]; }
  }
  return sonuc;
}
function yerBul(lat: number, lon: number, simdiki: N): [N, string | null] {
  const y = bul(lat, lon);
  if (!y[0] && simdiki) { const p = bul(lat, lon, CIKIS_PAYI_KM); if (p[0]?.ad === simdiki) return p; }
  return y;
}
export function sinyalSay(gozlemler: N[]) {
  const say: N = Object.fromEntries(LIMANLAR.map((l) => [l.ad, 0]));
  for (const g of gozlemler) for (const l of LIMANLAR) {
    if ([...l.rihtim, ...l.demir].some(([e, b]: N) => mesafe(g.lat, g.lon, e, b) <= VERI_YARICAPI_KM)) say[l.ad]++;
  }
  return say;
}
// Limanlari kapsayan [guney, bati, kuzey, dogu]; kesisenler birlesir ki ayni gemiye iki kez kredi harcanmasin.
export function kutular() {
  let sonuc: number[][] = [];
  for (const l of LIMANLAR) {
    let k = [Infinity, Infinity, -Infinity, -Infinity];
    const kat = (a: number[], b: number[]) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
    for (const [e, b, r] of [...l.rihtim, ...l.demir]) {
      const dy = (r + CIKIS_PAYI_KM) / 111.2, dx = dy / Math.cos(e * RAD);
      k = kat(k, [e - dy, b - dx, e + dy, b + dx]);
    }
    for (;;) {
      const kes = sonuc.filter((x) => x[0] <= k[2] && k[0] <= x[2] && x[1] <= k[3] && k[1] <= x[3]);
      if (!kes.length) break;
      sonuc = sonuc.filter((x) => !kes.includes(x)); k = kes.reduce(kat, k);
    }
    sonuc.push(k);
  }
  return sonuc;
}

// --- Kurallar (kurallar.py) ---
const TR_KODLARI = new Set(`ADA ADY AKB AKC AKD AKY ALA ALI AMA AMR ANA AUT AYA AYD AYT AYV BBI BBP BDM BEY BHN BOG BOL BOT BTS BUY BXN BZB BZC BZI CAM CES CID CKZ CUB DAR DAT DIK DIL DRC DYL EDI EDO ENE ERE ERK EYP FAS FET FIN FOC FRZ GCA GCK GEB GEL GEM GIR GKV GOR GTA GUL GZE HAR HAS HAY HER HIS HOP IDM IDS IGN INE ISK IST IZM IZT KAR KAS KBS KBY KFK KFZ KKY KMR KMX KOC KPE KRB KRS KRT KSP KUS LMA MAD MAL MER MFZ MIM MPT MRA MRM MUD MVG NEM ODU ORD PEN PLP PZR RIZ RZY SER SIC SIL SLE SRL SRS SSX SUR SUT TAS TEK TGT TIR TUR TUT TUZ TZX UNY URL USK VAK YAL YAR YIK YPO ZEY ZON`.split(" "));
const TR_ADLARI = `SAMSUN MERSIN ISKENDERUN TEKIRDAG BANDIRMA DERINCE IZMIR ALIAGA GEMLIK MUDANYA KARASU TRABZON GIRESUN ORDU UNYE FATSA RIZE HOPA ZONGULDAK EREGLI BARTIN INEBOLU SINOP ANTALYA CEYHAN TASUCU TUZLA GEBZE DILISKELESI IZMIT KOCAELI ISTANBUL AMBARLI HAYDARPASA CANAKKALE TURKEY TURKIYE`.split(" ");
const BOGAZ = /BOSPHORUS|BOSPORUS|BOGAZ|DARDANELLES|STRAIT|TRANSIT/;
const hedefi = (varis: N) => { const h = (varis || "").toUpperCase().split(/>+/).pop().trim(); return !h || BOGAZ.test(h) ? null : h; };
export function turkiyeVarisi(varis: N) {
  const h = hedefi(varis);
  if (!h) return null;
  const kod = h.match(/^TR[\s\-/.]*([A-Z]{3})$/);
  if (kod && TR_KODLARI.has(kod[1])) return h;
  const kelimeler = h.match(/[A-Z]+/g) || [];
  return TR_ADLARI.some((a) => kelimeler.includes(a)) ? h : null;
}
function bekliyorMu(liman: N, tur: N, hiz: N, nav: N) {
  if (!liman || tur !== "demir" || nav === 5 || (liman.nehir && nav !== 1)) return false;
  return bos(hiz) ? nav === 1 : hiz <= DURAN_HIZ;
}
const olay = (d: N, tur: string, zaman: number, liman: N, detay: N) => ({ mmsi: d.mmsi, tur, zaman, liman, ad: d.ad, detay });
function beklemeyiBitir(d: N, zaman: number, sonGorulme: number, detay: N) {
  const o = olay(d, "AYRILMA", zaman, d.bekleme_liman, { bekleme_saat: yuv((sonGorulme - d.bekleme_baslangic) / SAAT, 1), ...detay });
  Object.assign(d, { bekleme_liman: null, bekleme_baslangic: null, sinyal_kaybi: false });
  return o;
}
function guncelle(onceki: N, g: N): [N, N[]] {
  const d: N = {};
  for (const a of ALANLAR) d[a] = onceki?.[a] ?? null;
  d.sinyal_kaybi ??= false;
  if (onceki && g.zaman < onceki.son_sinyal) return [d, []];
  const zaman = g.zaman, oncekiSinyal = d.son_sinyal, eskiVaris = turkiyeVarisi(d.varis), olaylar: N[] = [];
  d.mmsi = g.mmsi;
  for (const a of ["imo", "ad", "tip", "draft", "varis", "eta"]) if (!bos(g[a])) d[a] = g[a];
  d.son_sinyal = zaman; d.sinyal_kaybi = false;

  const { lat, lon } = g, hiz = g.hiz ?? null, nav = g.nav_durum ?? null, eLat = d.lat, eLon = d.lon;
  const [liman, tur] = bul(lat, lon);
  Object.assign(d, { lat, lon, hiz, nav_durum: nav, liman: liman?.ad ?? null, bolge: liman?.bolge ?? null });
  const bekliyor = bekliyorMu(liman, tur, hiz, nav);
  if (d.bekleme_baslangic) {
    const [p, pt] = liman ? [liman, tur] : bul(lat, lon, CIKIS_PAYI_KM);
    const yerinde = p?.ad === d.bekleme_liman && pt === "demir" && nav !== 5 && (bos(hiz) || hiz < AYRILMA_HIZI);
    const kopuk = zaman - oncekiSinyal > KOPUKLUK && !bos(eLat) && mesafe(lat, lon, eLat, eLon) > AYNI_YER_KM;
    if ((bekliyor && liman.ad !== d.bekleme_liman) || kopuk || !(yerinde || bekliyor)) {
      const neden = kopuk ? "sinyal kesikken yer degistirmis"
        : tur === "rihtim" && liman.ad === d.bekleme_liman ? "limana girdi" : "sahadan ayrildi";
      olaylar.push(beklemeyiBitir(d, zaman, oncekiSinyal, { neden }));
    }
  }
  if (bekliyor && !d.bekleme_baslangic) {
    Object.assign(d, { bekleme_liman: liman.ad, bekleme_baslangic: zaman });
    olaylar.push(olay(d, "BEKLEME_BASLADI", zaman, liman.ad, {}));
  }
  if (d.draft) {
    if (bos(d.draft_referans) || d.draft < d.draft_referans) d.draft_referans = d.draft;
    else if (yuv(d.draft - d.draft_referans, 2) >= DRAFT_ESIGI) {
      olaylar.push(olay(d, "DRAFT_ARTISI", zaman, d.liman, { eski: d.draft_referans, yeni: d.draft }));
      d.draft_referans = d.draft;
    }
  }
  const yeniVaris = turkiyeVarisi(d.varis);
  if (yeniVaris && yeniVaris !== eskiVaris && d.bolge !== "Turkiye") {
    olaylar.push(olay(d, "TURKIYE_VARISI", zaman, d.liman, { varis: d.varis, eta: d.eta }));
  }
  return [d, olaylar];
}
// Limandan hic veri gelmiyorsa sorun alicidadir; gemi hakkinda sonuc cikarilmaz.
function sinyalKontrol(d: N, veriOlan: Set<string>, simdi: number): [N, N[]] {
  if (!d.bekleme_baslangic || !veriOlan.has(d.bekleme_liman)) return [d, []];
  const y = { ...d }, sessiz = simdi - d.son_sinyal;
  if (sessiz > KAYIT_KAPATMA) return [y, [beklemeyiBitir(y, simdi, y.son_sinyal, { neden: "7 gundur sinyal yok, kayit kapatildi" })]];
  if (sessiz > SINYAL_KAYBI && !y.sinyal_kaybi) {
    y.sinyal_kaybi = true;
    return [y, [olay(y, "SINYAL_KAYBI", simdi, y.bekleme_liman, { sessiz_saat: yuv(sessiz / SAAT, 1) })]];
  }
  return [d, []];
}

// --- Liman ugrayislari (gecmis.py) ---
const LIMAN_ADLARI: N = { Constanta: ["CONSTANTA", "CONSTANZA", "KOSTENCE"], Odesa: ["ODESA", "ODESSA"],
  Chornomorsk: ["CHORNOMORSK", "CHERNOMORSK", "ILYICHEVSK"], Pivdennyi: ["PIVDENNYI", "PIVDENNY", "YUZHNY", "YUZHNYY"],
  Novorossiysk: ["NOVOROSSIYSK", "NOVOROSSISK"], "Rostov-Azov": ["ROSTOV", "AZOV"], "Sulina (Tuna girisi)": ["SULINA"],
  Izmail: ["IZMAIL", "ISMAIL"], Burgas: ["BURGAS", "BOURGAS"] };
const durduMu = (s: N) => !!(s && (s.demir_baslangic || s.rihtim_baslangic));
const acikMi = (s: N) => !!(s && !s.ayrilis);
function seferSatiri(s: N) {
  const r: N = {};
  for (const a of SEFER_ALANLARI) r[a] = s[a] ?? null;
  r.turkiyeye = s.bolge !== "Turkiye" && (BOLGE[s.sonraki_liman] === "Turkiye" || turkiyeVarisi(s.varis_gidis) !== null);
  return r;
}
function seferGuncelle(sefer: N, onceki: N, d: N, g: N, oncekiVeri: Set<string>): [N, N[]] {
  if (onceki && g.zaman < onceki.son_sinyal) return [sefer, []];
  const { zaman, lat, lon } = g, hiz = g.hiz ?? null, nav = g.nav_durum ?? null;
  const [liman, tur] = yerBul(lat, lon, acikMi(sefer) ? sefer.liman : null);
  let yaz: N[] = [];
  if (acikMi(sefer)) {
    const kopuk = zaman - sefer.son_gorulme > KOPUKLUK && mesafe(lat, lon, sefer.lat, sefer.lon) > AYNI_YER_KM;
    if (kopuk || liman?.ad !== sefer.liman) {
      if (kopuk && liman?.ad === sefer.liman) {
        sefer = { ...sefer, ayrilis: sefer.son_gorulme, ayrilis_nedeni: "sinyal kesikken ayrilmis", hal: null };
      } else {
        sefer = { ...sefer, ayrilis: zaman, ayrilis_nedeni: "baska yerde goruldu", hal: null,
          draft_gidis: d.draft || sefer.draft_gidis, varis_gidis: d.varis };
      }
      yaz.push(sefer);
    }
  }
  if (!liman) return [sefer, yaz.filter(durduMu).map(seferSatiri)];
  if (!acikMi(sefer)) {
    let nereden = null;
    if (durduMu(sefer) && zaman - sefer.ayrilis <= 30 * GUN) {
      nereden = sefer.liman;
      yaz = [{ ...sefer, sonraki_liman: liman.ad, sonraki_zaman: zaman }];
    }
    sefer = { ...Object.fromEntries(SEFER_ALANLARI.map((a) => [a, null])), mmsi: g.mmsi, liman: liman.ad, bolge: liman.bolge,
      yaklasma: zaman, nereden, gelis_belirsiz: !oncekiVeri.has(liman.ad), demir_saat: 0, rihtim_saat: 0, hal: null, son_gorulme: zaman };
  } else sefer = { ...sefer };
  const hal = bekliyorMu(liman, tur, hiz, nav) ? "demir"
    : nav === 5 || (tur === "rihtim" && nav !== 1 && !bos(hiz) && hiz <= DURAN_HIZ) ? "rihtim" : null;
  if (hal) {
    if (hal === sefer.hal) sefer[hal + "_saat"] = yuv(sefer[hal + "_saat"] + (zaman - sefer.son_gorulme) / SAAT, 3);
    sefer[hal + "_baslangic"] ||= zaman;
  }
  Object.assign(sefer, { hal, son_gorulme: zaman, lat, lon, ad: d.ad, imo: d.imo, tip: d.tip, varis_gidis: d.varis,
    draft_gelis: sefer.draft_gelis || d.draft, draft_gidis: d.draft });
  yaz.push(sefer);
  return [sefer, yaz.filter(durduMu).map(seferSatiri)];
}
function seferSessizlik(s: N, veriOlan: Set<string>, simdi: number): [N, N[]] {
  if (!acikMi(s) || !veriOlan.has(s.liman) || simdi - s.son_gorulme <= KAYIT_KAPATMA) return [s, []];
  s = { ...s, ayrilis: s.son_gorulme, ayrilis_nedeni: "sinyal kesildi, ayrilis ani bilinmiyor", hal: null };
  return [s, durduMu(s) ? [seferSatiri(s)] : []];
}

const yukGemisiMi = (tip: N) => !bos(tip) && tip >= 70 && tip <= 89;
export function isle(eski: Map<number, N>, gozlemler: N[], sinyaller: N, simdi: number, oncekiVeri: Set<string>) {
  const hepsi = new Map(eski), degisen = new Map<number, N>(), olaylar: N[] = [], seferler: N[] = [];
  const koy = (m: number, d: N) => { hepsi.set(m, d); degisen.set(m, d); };
  for (const g of gozlemler) {
    const onceki = eski.get(g.mmsi), tip = g.tip || (onceki?.tip ?? null);
    if (tip !== null && !yukGemisiMi(tip)) {
      if (onceki?.bekleme_baslangic) koy(g.mmsi, { ...onceki, tip, bekleme_baslangic: null, bekleme_liman: null, sinyal_kaybi: false, sefer: null });
      continue;
    }
    if (!onceki && !bul(g.lat, g.lon)[0]) continue;
    const [d, yeni] = guncelle(onceki, g);
    const [sefer, satirlar] = seferGuncelle(onceki?.sefer ?? null, onceki, d, g, oncekiVeri);
    d.sefer = sefer; seferler.push(...satirlar); olaylar.push(...yeni); koy(g.mmsi, d);
  }
  const gorulen = new Set(gozlemler.map((g) => g.mmsi)), veriOlan = new Set(Object.keys(sinyaller).filter((k) => sinyaller[k]));
  for (const [m, d] of eski) if (!gorulen.has(m)) {
    const [y, yeni] = sinyalKontrol(d, veriOlan, simdi), [sefer, satirlar] = seferSessizlik(d.sefer, veriOlan, simdi);
    if (yeni.length || sefer !== d.sefer) { koy(m, { ...y, sefer }); olaylar.push(...yeni); seferler.push(...satirlar); }
  }
  return { hepsi, degisen, olaylar, seferler };
}

// --- Yuk listeleri (lineup.py). Satirlar gt_lineup tablosundan gelir. ---
const sade = (m: N) => String(m ?? "").replace(/\u0131/g, "i").normalize("NFKD").toUpperCase().replace(/[^A-Z0-9]/g, "");
const gemiAdi = (m: N) => sade(String(m ?? "").replace(/^\s*(M\s*[/.]?\s*[VT])[.\s]+/i, ""));
export function eslestir(gemiler: N[], satirlar: N[], bugun: string) {
  const imodan = new Map<N, N[]>(), addan = new Map<N, N[]>(), bulunan = new Map<number, N[]>();
  const ekle = (h: Map<N, N[]>, k: N, v: N) => h.set(k, [...(h.get(k) || []), v]);
  for (const g of gemiler) { if (g.imo) ekle(imodan, g.imo, g); if (gemiAdi(g.ad)) ekle(addan, gemiAdi(g.ad), g); }
  for (const s of satirlar) {
    const fark = (Date.parse(bugun) - Date.parse(s.rapor_tarihi)) / GUN;
    if (fark < -1 || fark > 45) continue;
    let aday = (s.imo && imodan.get(s.imo)) || [];
    if (!aday.length) aday = (addan.get(gemiAdi(s.gemi)) || []).filter((g) => !(s.imo && g.imo));
    if (aday.length === 1) ekle(bulunan, aday[0].mmsi, s);
  }
  for (const [m, l] of bulunan) {
    const son = l.map((s) => s.rapor_tarihi).sort().pop();
    bulunan.set(m, l.filter((s) => s.rapor_tarihi === son));
  }
  return bulunan;
}
function yukOzeti(liste?: N[]) {
  if (!liste?.length) return { urun: BILINMIYOR, tonaj: BILINMIYOR, liman: "", varis: "", islem: "", kaynak: "", tarih: null };
  const tek = (x: N[]) => [...new Set(x)], birles = (a: string) => tek(liste.map((s) => s[a]).filter(Boolean)).join(" / ");
  const partiler = [...new Map(liste.map((s) => [s.urun + "|" + s.tonaj, [s.urun, s.tonaj]])).values()];
  return { urun: tek(partiler.map((p) => p[0])).join(" + "),
    tonaj: partiler.length === 1 ? partiler[0][1] || BILINMIYOR : partiler.map((p) => (bos(p[1]) ? BILINMIYOR : p[1].toFixed(0))).join(" + "),
    liman: birles("liman"), varis: birles("varis"), islem: birles("islem"), kaynak: birles("kaynak"), tarih: liste[0].rapor_tarihi };
}
export function yukleriIsle(r: N, eslesen: Map<number, N[]>) {
  for (const [m, liste] of eslesen) {
    const d = r.hepsi.get(m), s = d.sefer, lu = yukOzeti(liste);
    if (!acikMi(s) || lu.urun === BILINMIYOR || lu.tarih < gunu(s.yaklasma - 20 * GUN)) continue;
    const uyar = (x: N) => (LIMAN_ADLARI[s.liman] || [sade(s.liman)]).some((a: string) => sade(x).includes(a));
    if (!uyar(lu.liman) && !uyar(lu.varis)) continue;
    const yol = [lu.liman, lu.varis].filter(Boolean).join(" > "), tarih = lu.tarih.split("-").reverse().join(".");
    const ek: N = { urun: lu.urun, tonaj: String(lu.tonaj), yuk_bilgi: [yol, lu.islem, lu.kaynak, tarih].filter(Boolean).join(", ") };
    if (Object.keys(ek).every((k) => s[k] === ek[k])) continue;
    const y = { ...d, sefer: { ...s, ...ek } };
    r.hepsi.set(m, y); r.degisen.set(m, y);
    if (durduMu(y.sefer)) r.seferler.push(seferSatiri(y.sefer));
  }
}

// --- Gelmekte olan gemiler (gelenler.py) ---
const KOD_LIMANI: N = Object.fromEntries(LIMANLAR.flatMap((l) => l.kodlar.map((k: string) => [k, l.ad])));
const AD_LIMANI: N = Object.fromEntries(LIMANLAR.flatMap((l) => (LIMAN_ADLARI[l.ad] || [l.ad.toUpperCase()]).map((a: string) => [a, l.ad])));
export function hedefLimani(varis: N) {
  const h = hedefi(varis), kod = h?.match(/^([A-Z]{2})[\s\-/.]*([A-Z]{3})$/);
  if (!h) return null;
  if (kod && KOD_LIMANI[kod[1] + kod[2]]) return KOD_LIMANI[kod[1] + kod[2]];
  const b = new Set((h.match(/[A-Z]+/g) || []).filter((k: string) => AD_LIMANI[k]).map((k: string) => AD_LIMANI[k]));
  return b.size === 1 ? [...b][0] : null;
}
// AIS ETA'sinda yil yoktur: simdiye en yakin yil alinir; gecmis ETA eskidir.
export function aisEta(metin: N, simdi: number) {
  const m = (metin || "").match(/^(\d\d)\.(\d\d) (\d\d):(\d\d) UTC$/);
  if (!m) return null;
  const [gun, ay, saat, dk] = m.slice(1).map(Number), yil = new Date(simdi).getUTCFullYear();
  const aday = [yil - 1, yil, yil + 1].map((y) => Date.UTC(y, ay - 1, gun, saat, dk)).filter((z) => new Date(z).getUTCDate() === gun)
    .sort((a, b) => Math.abs(a - simdi) - Math.abs(b - simdi))[0];
  return aday >= simdi ? aday : null;
}
export function gelenler(gemiler: N[], tahminler: N, eslesen: Map<number, N[]>, simdi: number) {
  const kayitli = new Map(gemiler.filter((g) => simdi - g.son_sinyal <= 10 * GUN).map((g) => [g.mmsi, g])), satirlar = new Map<string, N>();
  const ekle = (liman: string, mmsi: number, g: N, ek: N) => {
    const s = g?.sefer;
    let nereden = null, cikis = null, hal = g && g.liman === null ? "yolda" : "";
    if (durduMu(s)) {
      const kesin = s.ayrilis_nedeni === "baska yerde goruldu";
      nereden = s.liman; hal = acikMi(s) ? "limanda" : kesin ? "yolda" : ""; cikis = !acikMi(s) && kesin ? s.ayrilis : null;
    }
    if (nereden === liman) nereden = cikis = null;
    const lu = yukOzeti(eslesen.get(mmsi));
    satirlar.set(liman + "|" + mmsi, { liman, bolge: BOLGE[liman], mmsi, nereden, cikis, hal, urun: lu.urun, tonaj: lu.tonaj,
      varis: g?.varis ?? null, draft: g?.draft ?? null, son_sinyal: g?.son_sinyal ?? null, ...ek });
  };
  for (const [m, g] of kayitli) {
    const l = hedefLimani(g.varis);
    if (l && g.liman !== l && g.sefer?.liman !== l) {
      ekle(l, m, g, { gemi: g.ad, imo: g.imo, ais_tip: g.tip, tip: null, dwt: null, eta: aisEta(g.eta, simdi), kaynak: "bildirim" });
    }
  }
  for (const [l, t] of Object.entries<N>(tahminler)) for (const v of t.gemiler) {
    const g = kayitli.get(v.mmsi), eta = v.eta ? Date.parse(v.eta) : null;
    if (g?.liman === l || (eta && simdi - eta > GUN)) continue;
    ekle(l, v.mmsi, g, { gemi: v.ad || (g?.ad ?? null), imo: v.imo || (g?.imo ?? null), ais_tip: v.ais_tip, tip: v.tip, dwt: v.dwt, eta, kaynak: "tahmin" });
  }
  const kiyas = (a: N, b: N) => (a < b ? -1 : a > b ? 1 : 0);
  return [...satirlar.values()].sort((a, b) => kiyas(a.eta ?? Infinity, b.eta ?? Infinity) || kiyas(a.gemi || "", b.gemi || "") || a.mmsi - b.mmsi);
}

// --- Sayfa ozeti (rapor.py hazirla) ---
export function ozetle(gemiler: N[], sinyaller: N, gorulen: Set<number>, eslesen: Map<number, N[]>) {
  const b = BILINMIYOR, saat = (g: N) => yuv((g.son_sinyal - g.bekleme_baslangic) / SAAT, 1), limanlar: N[] = [], satirlar: N[] = [];
  for (const l of LIMANLAR) {
    const liste = gemiler.filter((g) => g.bekleme_baslangic && g.bekleme_liman === l.ad).sort((x, y) => x.bekleme_baslangic - y.bekleme_baslangic);
    const sinyal = sinyaller[l.ad] || 0;
    limanlar.push({ bolge: l.bolge, liman: l.ad, sinyal, bekleyen: liste.length,
      durum: !sinyal ? "veri yok" : liste.length ? "bekleyen var" : "sinyal var, bekleyen gorulmedi",
      en_uzun: liste.length ? Math.max(...liste.map(saat)) : null, guven: l.guven, lat: l.demir[0][0], lon: l.demir[0][1] });
    for (const g of liste) {
      const lu = yukOzeti(eslesen.get(g.mmsi));
      satirlar.push({ bolge: l.bolge, liman: l.ad, gemi: g.ad || b, imo: g.imo || b, bekleme_saat: saat(g), draft: g.draft || b,
        varis: g.varis || b, turkiye: turkiyeVarisi(g.varis) !== null, urun: lu.urun, tonaj: lu.tonaj, son_sinyal: g.son_sinyal,
        durum: g.sinyal_kaybi ? "sinyal kaybi" : gorulen.has(g.mmsi) ? "bekliyor" : "son bilinen",
        tip: bos(g.tip) ? b : g.tip < 80 ? "Kuru yuk" : "Tanker", eta: g.eta || b, lu_liman: lu.liman, lu_varis: lu.varis,
        lu_islem: lu.islem, lu_tarih: lu.tarih, lu_kaynak: lu.kaynak, mmsi: g.mmsi });
    }
  }
  return { limanlar, gemiler: satirlar };
}

// --- MyShipTracking (mst.py) ---
const sayi = (x: N, tam = false) => {
  if (bos(x) || x === "" || typeof x === "boolean") return null;
  const n = Number(x);
  return Number.isFinite(n) ? (tam ? Math.trunc(n) : n) : null;
};
const metin = (x: N) => String(x || "").replace(/[^\x20-\x7e]/g, "").split("@")[0].trim() || null;
function tarih(x: N) {
  let s = String(x ?? "").replace(" UTC", "").replace(" ", "T");
  if (!/^\d{4}-\d\d-\d\d/.test(s)) return null;
  if (s.includes("T") && !/(Z|[+-]\d\d:?\d\d)$/.test(s)) s += "Z";
  const z = Date.parse(s);
  return Number.isNaN(z) ? null : z;
}
function imoGecerli(x: N) {
  const s = String(x || "");
  return /^\d{7}$/.test(s) && [7, 6, 5, 4, 3, 2].reduce((t, k, i) => t + k * +s[i], 0) % 10 === +s[6];
}
export function coz(k: N, simdi: number) {
  const mmsi = sayi(k.mmsi, true), zaman = tarih(k.received), lat = sayi(k.lat), lon = sayi(k.lng);
  if (!mmsi || !zaman || lat === null || lon === null || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  const grup = sayi(k.vtype, true), tip = sayi(k.ais_type, true) || (grup ? ({ 7: 70, 8: 80 } as N)[grup] ?? 99 : null);
  const hiz = sayi(k.speed), nav = sayi(k.nav_status, true), draft = sayi(k.draught), imo = sayi(k.imo, true), eta = tarih(k.eta);
  const e = eta && new Date(eta).toISOString();
  return { mmsi, zaman: Math.min(zaman, simdi), lat, lon, hiz: hiz !== null && hiz >= 0 && hiz < 102.2 ? hiz : null,
    nav_durum: nav === 15 ? null : nav, ad: metin(k.vessel_name), imo: imoGecerli(imo) ? imo : null, tip,
    draft: draft && draft > 0 ? yuv(draft, 1) : null, varis: metin(k.destination),
    eta: e ? `${e.slice(8, 10)}.${e.slice(5, 7)} ${e.slice(11, 16)} UTC` : null };
}
export function varisCoz(k: N) {
  const mmsi = sayi(k.mmsi, true), grup = sayi(k.vtype, true), imo = sayi(k.imo, true), eta = tarih(k.eta_utc);
  if (!mmsi || (grup !== 7 && grup !== 8)) return null;
  return { mmsi, ad: metin(k.vessel_name), imo: imoGecerli(imo) ? imo : null, ais_tip: grup * 10, tip: metin(k.vessel_type),
    dwt: sayi(k.dwt, true) || null, eta: eta ? new Date(eta).toISOString() : null };
}
const HATALAR: N = { ERR_NO_KEY: "anahtar gonderilmedi", ERR_INVALID_KEY: "anahtar gecersiz", ERR_NOACCESS: "anahtarin bu sorguya izni yok",
  ERR_NO_CREDITS: "kredi bitti", ERR_RATE_LIMIT: "istek siniri asildi" };
class Durdurucu extends Error {}
class LimanYok extends Error {}
export class Mst {
  harcanan = 0;
  constructor(private taban: string, private anahtar: string) {}
  async al(yol: string, p: N = {}): Promise<N> {
    let c: Response, g: N;
    try {
      c = await fetch(`${this.taban}/api/v2/${yol}?${new URLSearchParams(p)}`,
        { headers: { Authorization: "Bearer " + this.anahtar }, signal: AbortSignal.timeout(25e3) });
      this.harcanan += sayi(c.headers.get("X-Credit-Charged"), true) || 0;
    } catch (e) { throw new Error((e as Error).name); }
    try { g = await c.json(); } catch { throw new Error(`HTTP ${c.status}, yanit okunamadi`); }
    if (c.ok && g.status === "success") return g.data || [];
    const kod = String(g.code).replaceAll(this.anahtar, "***");   // hata metni kayda gecer
    if (kod.includes("NOT_FOUND")) { if (yol === "port/estimate") throw new LimanYok(); return []; }
    if ([401, 402, 403, 429].includes(c.status)) throw new Durdurucu(HATALAR[kod] || `HTTP ${c.status} ${kod}`);
    throw new Error(`HTTP ${c.status} ${kod}`);
  }
}
// bekleyenler: Map(mmsi, son sinyal). Kutularda gorulmeyen bekleyen ayrica sorulur; yoksa ayrilan gemi "sinyal kaybi" gorunurdu.
export async function topla(mst: Mst, basit: boolean, bekleyenler: Map<number, number>, simdi: number) {
  const gemiler = new Map<number, N>(), hatalar: string[] = [];
  let mesaj = 0;
  const ekle = (g: N) => {
    mesaj++;
    const e = gemiler.get(g.mmsi) || {}, yeni = !e.mmsi || g.zaman >= e.zaman;
    for (const [a, v] of Object.entries(g)) if ((yeni && (a === "hiz" || a === "nav_durum")) || (v !== null && (yeni || bos(e[a])))) e[a] = v;
    gemiler.set(g.mmsi, e);
  };
  try {
    for (const k of kutular()) {
      const yer = `${k[0].toFixed(1)},${k[1].toFixed(1)}`;
      try {
        const [minlat, minlon, maxlat, maxlon] = k.map((x) => String(yuv(x, 4)));
        const l = await mst.al("vessel/zone", { minlat, minlon, maxlat, maxlon, response: basit ? "simple" : "extended" });
        if (l.length >= KAYIT_SINIRI) hatalar.push(`alan ${yer}: 500 kayit siniri doldu, liste eksik`);
        for (const x of l) { const g = coz(x, simdi); if (g) ekle(g); }
      } catch (e) { if (e instanceof Durdurucu) throw e; hatalar.push(`alan sorgusu ${yer}: ${(e as Error).message}`); }
    }
    const eksik = [...bekleyenler.keys()].filter((m) => !gemiler.has(m)).sort((a, b) => a - b);
    for (let i = 0; i < eksik.length; i += TOPLU_SINIR) {
      try {
        const l = await mst.al("vessel/bulk", { mmsi: eksik.slice(i, i + TOPLU_SINIR).join(","), response: basit ? "simple" : "extended" });
        for (const x of l) { const g = coz(x, simdi); if (g && g.zaman > (bekleyenler.get(g.mmsi) ?? Infinity)) ekle(g); }
      } catch (e) { if (e instanceof Durdurucu) throw e; hatalar.push(`toplu gemi sorgusu: ${(e as Error).message}`); }
    }
  } catch (e) {
    if (!(e instanceof Durdurucu)) throw e;
    hatalar.push(`MyShipTracking istegi reddetti: ${e.message}`);
  }
  return { gozlemler: [...gemiler.values()], mesaj, hata: hatalar.join("; ") || null };
}
// Limanlara beklenen gemiler, gunde bir kez. Hata alinan limanin eski bilgisi korunur.
export async function gelenleriSor(mst: Mst, tahminler: N, simdi: number) {
  for (const l of LIMANLAR) {
    if (tahminler[l.ad] && simdi - tahminler[l.ad].zaman <= 20 * SAAT) continue;
    const gemiler = new Map<number, N>();
    let taninan = false;
    try {
      for (const unloco of l.kodlar) {
        try { for (const x of await mst.al("port/estimate", { unloco })) { const v = varisCoz(x); if (v) gemiler.set(v.mmsi, v); } taninan = true; }
        catch (e) { if (!(e instanceof LimanYok)) throw e; }
      }
      tahminler[l.ad] = { zaman: simdi, sonuc: taninan ? "tamam" : "bulunamadi", gemiler: [...gemiler.values()] };
    } catch (e) {
      console.warn(`beklenen varis ${l.ad}: ${(e as Error).message}`);
      if (e instanceof Durdurucu) return;
    }
  }
}
// Kredi donem sonuna yetsin diye siklik harcamaya gore ayarlanir (4 ile 24 saat arasi).
export function siradakiBekleme(hesap: N, harcanan: number, simdi: number) {
  if (hesap.is_trial) return EN_SEYREK;
  const kalan = sayi(hesap.available_coins), bitis = tarih(hesap.expire_date);
  if (kalan === null || !harcanan) return EN_SIK;
  const sure = Math.max((bitis ?? simdi + 30 * GUN) - simdi, GUN);
  return Math.min(EN_SEYREK, Math.max(EN_SIK, kalan > 0 ? 1.1 * harcanan * sure / kalan : EN_SEYREK));
}

// --- Veritabani ve calistirma ---
function vtAnahtari() {
  try { const k = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || ""); if (k.default) return k.default; } catch { /* eski tip anahtar */ }
  return Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "";
}
async function vt(yol: string, govde?: N, tercih = "") {
  const a = vtAnahtari(), h: N = { apikey: a, "Content-Type": "application/json" };
  if (a.startsWith("eyJ")) h.Authorization = "Bearer " + a;
  if (tercih) h.Prefer = tercih;
  const c = await fetch(Deno.env.get("SUPABASE_URL") + "/rest/v1/" + yol, govde === undefined ? { headers: h } : { method: "POST", headers: h, body: yazJson(govde) });
  const t = await c.text();
  if (!c.ok) throw new Error(`Supabase ${yol.split("?")[0]}: HTTP ${c.status} ${t.slice(0, 300)}`);
  return t ? okuJson(t) : null;
}
async function hepsiniOku(yol: string) {
  const l: N[] = [];
  for (;;) { const s = await vt(`${yol}&limit=1000&offset=${l.length}`); if (!s.length) return l; l.push(...s); }
}
async function yaz(tablo: string, satirlar: N[], cakisma: string, cozum = "merge") {
  for (let i = 0; i < satirlar.length; i += 500) {
    await vt(`${tablo}?on_conflict=${cakisma}`, satirlar.slice(i, i + 500), `resolution=${cozum}-duplicates,return=minimal`);
  }
}
export async function calistir(adres: string, anahtar: string) {
  const simdi = Date.now(), mst = new Mst(adres, anahtar);
  const [gemiler, son, panel, lineup] = await Promise.all([
    hepsiniOku(`gt_gemiler?select=${ALANLAR}&order=mmsi`), vt("gt_calismalar?select=zaman,liman_sinyalleri&order=zaman.desc&limit=1"),
    vt("gt_panel?select=icerik"), hepsiniOku(`gt_lineup?select=*&order=id&rapor_tarihi=gte.${gunu(simdi - 46 * GUN)}`)]);
  const eski = new Map<number, N>(gemiler.map((g) => [g.mmsi, g]));
  // Arada uzun bosluk varsa gelis ani bilinemez.
  const oncekiVeri = new Set<string>(son[0] && simdi - son[0].zaman <= 9 * SAAT ? Object.keys(son[0].liman_sinyalleri).filter((k) => son[0].liman_sinyalleri[k]) : []);
  let hesap: N = {}, hesapHatasi = "";
  try { hesap = await mst.al("account/info"); } catch (e) { hesapHatasi = (e as Error).message; }
  const bekleyenler = new Map<number, number>(gemiler.filter((g) => g.bekleme_baslangic || (durduMu(g.sefer) && acikMi(g.sefer))).map((g) => [g.mmsi, g.son_sinyal]));
  // Denemede kredi az: gemi basina 1 kredilik basit yanit; varis ve draft bu yanitta yoktur.
  const t = await topla(mst, !!hesap.is_trial, bekleyenler, simdi);
  const alanKredisi = mst.harcanan, sinyaller = sinyalSay(t.gozlemler);
  const r = isle(eski, t.gozlemler, sinyaller, simdi, oncekiVeri), liste = () => [...r.hepsi.values()];
  const eslesen = eslestir(liste(), lineup, gunu(simdi + 3 * SAAT));
  yukleriIsle(r, eslesen);
  const tahminler = panel[0]?.icerik.tahminler || {};
  if (!t.hata?.includes("reddetti")) await gelenleriSor(mst, tahminler, simdi);
  const bekleme = t.hata?.includes("reddetti") ? SAAT : siradakiBekleme(hesap, alanKredisi + (mst.harcanan - alanKredisi) / 6, simdi);
  const not = t.hata || (t.mesaj ? "AIS baglantisi sorunsuz tamamlandi" : "AIS kaynagindan hic mesaj gelmedi");
  const seferler = new Map(r.seferler.map((s) => [`${s.mmsi}|${s.liman}|${s.yaklasma}`, s]));
  // Gemi durumu gecmisten sonra: yarida kalirsa sonraki calisma ayni satirlari yeniden uretir.
  await yaz("gt_olaylar", r.olaylar, "mmsi,tur,zaman", "ignore");
  await yaz("gt_seferler", [...seferler.values()], "mmsi,liman,yaklasma");
  await yaz("gt_gemiler", [...r.degisen.values()], "mmsi");
  await yaz("gt_calismalar", [{ zaman: simdi, mesaj_sayisi: t.mesaj, liman_sinyalleri: sinyaller }], "zaman");
  await yaz("gt_panel", [{ id: 1, zaman: simdi, icerik: { not, kaynak: new URL(adres).hostname,
    ...ozetle(liste(), sinyaller, new Set(t.gozlemler.map((g) => g.mmsi)), eslesen),
    gelenler: gelenler(liste(), tahminler, eslesen, simdi), tahminler,
    deneme: !!hesap.is_trial, kalan_kredi: sayi(hesap.available_coins), harcanan_kredi: mst.harcanan, siradaki: new Date(simdi + bekleme).toISOString() } }], "id");
  await vt("rpc/gt_siradaki", { p_dakika: Math.round(bekleme / 6e4) });
  return { gemi: t.gozlemler.length, degisen: r.degisen.size, olay: r.olaylar.length, sefer: seferler.size, kredi: mst.harcanan, hesap: hesapHatasi || "tamam", not };
}

export async function karsila(istek: Request) {
  const yanit = (kod: number, durum: N) => Response.json(durum, { status: kod });
  const anahtar = (Deno.env.get("AIS_ANAHTARI") || "").trim(), adres = (Deno.env.get("AIS_ADRESI") || "https://api.myshiptracking.com").replace(/\/+$/, "");
  try {
    // Parola veritabanindaki zamanlayicida durur; bilmeyen calistiramaz ve kredi harcatamaz.
    const parola = istek.headers.get("x-gt-parola") || "";
    if (istek.method !== "POST" || !parola) return yanit(401, { durum: "yetkisiz" });
    const sira = await vt("rpc/gt_sira_al", { p_parola: parola, p_anahtar_var: !!anahtar });
    if (sira !== "calis") return yanit(sira === "yetkisiz" ? 401 : 200, { durum: sira });
    const sonuc = await calistir(adres, anahtar);
    console.log(JSON.stringify(sonuc));
    return yanit(200, sonuc);
  } catch (e) {
    const m = String((e as Error).message);
    console.error(anahtar ? m.replaceAll(anahtar, "***") : m);
    return yanit(500, { durum: "hata" });
  }
}
