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
  sinyal_kaybi       boolean not null default false
);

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
revoke all on public.gt_gemiler, public.gt_olaylar, public.gt_calismalar, public.gt_bekleyen
  from anon, authenticated;
grant select, insert, update on public.gt_gemiler, public.gt_olaylar, public.gt_calismalar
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
grant select on public.gt_panel, public.gt_olaylar, public.gt_kullanicilar to authenticated;

drop policy if exists gt_kendi_kaydi on public.gt_kullanicilar;
create policy gt_kendi_kaydi on public.gt_kullanicilar for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists gt_izinli_okur on public.gt_panel;
create policy gt_izinli_okur on public.gt_panel for select to authenticated
  using (exists (select 1 from public.gt_kullanicilar where user_id = (select auth.uid())));

drop policy if exists gt_izinli_okur on public.gt_olaylar;
create policy gt_izinli_okur on public.gt_olaylar for select to authenticated
  using (exists (select 1 from public.gt_kullanicilar where user_id = (select auth.uid())));
