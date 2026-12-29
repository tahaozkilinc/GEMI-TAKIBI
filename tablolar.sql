-- Supabase > SQL Editor icinde bir kez calistirin. Tekrar calistirmak zarar vermez.

create table if not exists public.gt_gemiler (
  mmsi               bigint primary key,
  imo                bigint,
  ad                 text,
  tip                integer,
  draft              double precision,
  draft_referans     double precision,
  varis              text,
  eta                text,
  lat                double precision,
  lon                double precision,
  hiz                double precision,
  nav_durum          integer,
  son_sinyal         timestamptz not null,
  liman              text,
  bolge              text,
  bekleme_liman      text,
  bekleme_baslangic  timestamptz,
  sinyal_kaybi       boolean not null default false,
  sefer              jsonb
);
alter table public.gt_gemiler add column if not exists sefer jsonb;

-- Gecmis: her satir bir geminin bir limandaki tek ugrayisidir. Silinmez.
create table if not exists public.gt_seferler (
  mmsi              bigint not null,
  liman             text not null,
  yaklasma          timestamptz not null,
  bolge             text not null,
  ad                text,
  imo               bigint,
  tip               integer,
  gelis_belirsiz    boolean not null,
  nereden           text,
  demir_baslangic   timestamptz,
  demir_saat        double precision not null,
  rihtim_baslangic  timestamptz,
  rihtim_saat       double precision not null,
  son_gorulme       timestamptz not null,
  ayrilis           timestamptz,
  ayrilis_nedeni    text,
  draft_gelis       double precision,
  draft_gidis       double precision,
  varis_gidis       text,
  sonraki_liman     text,
  sonraki_zaman     timestamptz,
  urun              text,
  tonaj             text,
  yuk_bilgi         text,
  turkiyeye         boolean not null default false,
  primary key (mmsi, liman, yaklasma)
);
create index if not exists gt_seferler_yaklasma on public.gt_seferler (yaklasma desc);

create table if not exists public.gt_olaylar (
  id      bigint generated always as identity primary key,
  mmsi    bigint not null,
  tur     text not null,
  zaman   timestamptz not null,
  liman   text,
  ad      text,
  detay   jsonb not null default '{}'::jsonb,
  unique (mmsi, tur, zaman)
);
create index if not exists gt_olaylar_zaman on public.gt_olaylar (zaman desc);

-- Her calismada hangi limandan kac gemi sinyali geldigi. 0 = "veri yok".
create table if not exists public.gt_calismalar (
  zaman            timestamptz primary key,
  mesaj_sayisi     integer not null,
  liman_sinyalleri jsonb not null
);

-- Bekleme suresi son sinyale kadar sayilir; sinyal kesildikten sonrasi bilinmez.
create or replace view public.gt_bekleyen with (security_invoker = true) as
select bekleme_liman as liman, ad as gemi, imo, mmsi,
       round((extract(epoch from (son_sinyal - bekleme_baslangic)) / 3600)::numeric, 1)
         as bekleme_saat,
       draft, varis, eta, son_sinyal, sinyal_kaybi
from public.gt_gemiler
where bekleme_baslangic is not null
order by bekleme_liman, bekleme_baslangic;

-- Tablolar disariya kapali: yalnizca gizli (secret / service_role) anahtar erisir.
alter table public.gt_gemiler    enable row level security;
alter table public.gt_olaylar    enable row level security;
alter table public.gt_calismalar enable row level security;
alter table public.gt_seferler   enable row level security;
revoke all on public.gt_gemiler, public.gt_olaylar, public.gt_calismalar, public.gt_seferler,
  public.gt_bekleyen
  from anon, authenticated;
grant select, insert, update on public.gt_gemiler, public.gt_olaylar, public.gt_calismalar,
  public.gt_seferler
  to service_role;
grant select on public.gt_bekleyen to service_role;

-- ---------------------------------------------------------------------------
-- Web sayfasi (web/index.html)
-- ---------------------------------------------------------------------------

-- Son calismanin ozeti; her calismada ustune yazilir. Tek satirdir.
create table if not exists public.gt_panel (
  id      integer primary key check (id = 1),
  zaman   timestamptz not null,
  icerik  jsonb not null
);

-- Sayfayi gorebilecek kullanicilar. Hesabi olup burada olmayan hicbir sey goremez.
create table if not exists public.gt_kullanicilar (
  user_id uuid primary key references auth.users (id) on delete cascade
);

alter table public.gt_panel        enable row level security;
alter table public.gt_kullanicilar enable row level security;
revoke all on public.gt_panel, public.gt_kullanicilar from anon, authenticated;
grant select, insert, update on public.gt_panel to service_role;
grant select on public.gt_panel, public.gt_olaylar, public.gt_seferler, public.gt_kullanicilar to authenticated;

drop policy if exists gt_kendi_kaydi on public.gt_kullanicilar;
create policy gt_kendi_kaydi on public.gt_kullanicilar for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists gt_izinli_okur on public.gt_panel;
create policy gt_izinli_okur on public.gt_panel for select to authenticated
  using (exists (select 1 from public.gt_kullanicilar where user_id = (select auth.uid())));

drop policy if exists gt_izinli_okur on public.gt_olaylar;
create policy gt_izinli_okur on public.gt_olaylar for select to authenticated
  using (exists (select 1 from public.gt_kullanicilar where user_id = (select auth.uid())));

drop policy if exists gt_izinli_okur on public.gt_seferler;
create policy gt_izinli_okur on public.gt_seferler for select to authenticated
  using (exists (select 1 from public.gt_kullanicilar where user_id = (select auth.uid())));

-- Liman bazinda son 30 gun. Gelis veya bitis ani belirsiz seferler sureye katilmaz.
create or replace view public.gt_liman_ozeti with (security_invoker = true) as
select bolge, liman, count(*) as gelen,
       count(*) filter (where ayrilis is not null) as ayrilan,
       count(*) filter (where turkiyeye) as turkiyeye,
       percentile_cont(0.5) within group (order by demir_saat) filter (where demirde)
         as demir_ortanca,
       count(*) filter (where demirde) as demir_sayi,
       percentile_cont(0.5) within group (order by rihtim_saat) filter (where rihtimda)
         as rihtim_ortanca,
       count(*) filter (where rihtimda) as rihtim_sayi
from (select *,
        demir_baslangic is not null and not gelis_belirsiz
          and (rihtim_baslangic is not null or ayrilis_nedeni = 'baska yerde goruldu') as demirde,
        rihtim_baslangic is not null and ayrilis_nedeni = 'baska yerde goruldu'
          and (demir_baslangic is not null or not gelis_belirsiz) as rihtimda
      from public.gt_seferler where yaklasma > now() - interval '30 days') s
group by bolge, liman;
revoke all on public.gt_liman_ozeti from anon, authenticated;
grant select on public.gt_liman_ozeti to authenticated;
