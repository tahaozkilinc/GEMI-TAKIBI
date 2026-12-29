-- Supabase zamanlayicisi: 15 dakikada bir "sira geldi mi" diye bakar, geldiyse gemi-takibi
-- islevini calistirir. Once tablolar.sql calismis olmali. Tekrar calistirmak zarar vermez.
-- Proje adresi ve parola Vault'ta durur (gt_adres, gt_parola); bu dosyada yazmaz.
create extension if not exists pg_cron;
create extension if not exists pg_net;

-- Yuk listeleri (acenta line-up'lari). Urun bilgisi yalnizca buradan gelir.
create table if not exists public.gt_lineup (
  id            bigint generated always as identity primary key,
  rapor_tarihi  date not null,
  liman         text not null default '',
  gemi          text not null,
  imo           bigint,
  urun          text not null default 'bilinmiyor',
  tonaj         double precision,
  islem         text not null default '',
  eta           text not null default '',
  varis         text not null default '',
  kaynak        text not null default ''
);
create index if not exists gt_lineup_tarih on public.gt_lineup (rapor_tarihi);

create table if not exists public.gt_zamanlayici (
  id        integer primary key check (id = 1),
  siradaki  timestamptz not null default now(),
  son_durum text
);
insert into public.gt_zamanlayici (id) values (1) on conflict do nothing;

alter table public.gt_lineup      enable row level security;
alter table public.gt_zamanlayici enable row level security;
revoke all on public.gt_lineup, public.gt_zamanlayici from anon, authenticated;
grant select, insert on public.gt_lineup to service_role;

-- Parolayi denetler ve sirayi tek adimda ayirir: iki calisma ayni anda kredi harcayamaz.
create or replace function public.gt_sira_al(p_parola text, p_anahtar_var boolean) returns text
language plpgsql security definer set search_path = '' as $$
declare v_durum text;
begin
  if not exists (select 1 from vault.decrypted_secrets
                 where name = 'gt_parola' and decrypted_secret = p_parola) then
    return 'yetkisiz';
  end if;
  if not p_anahtar_var then
    v_durum := 'anahtar bekleniyor';
  else
    update public.gt_zamanlayici set siradaki = now() + interval '4 hours', son_durum = 'calis'
      where id = 1 and siradaki <= now() returning 'calis' into v_durum;
    return coalesce(v_durum, 'erken');
  end if;
  update public.gt_zamanlayici set son_durum = v_durum where id = 1;
  return v_durum;
end $$;

create or replace function public.gt_siradaki(p_dakika integer) returns void
language sql security definer set search_path = '' as $$
  update public.gt_zamanlayici
    set siradaki = now() + make_interval(mins => least(greatest(p_dakika, 15), 1440) - 5),
        son_durum = 'tamam'
    where id = 1;
$$;
revoke all on function public.gt_sira_al(text, boolean) from public, anon, authenticated;
revoke all on function public.gt_siradaki(integer) from public, anon, authenticated;
grant execute on function public.gt_sira_al(text, boolean), public.gt_siradaki(integer) to service_role;

select cron.schedule('gemi-takibi', '*/15 * * * *', $$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'gt_adres')
           || '/functions/v1/gemi-takibi',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-gt-parola',
      (select decrypted_secret from vault.decrypted_secrets where name = 'gt_parola')),
    body := '{}'::jsonb,
    timeout_milliseconds := 150000);
$$);
select cron.schedule('gemi-takibi-temizlik', '17 3 * * *',
  $$delete from cron.job_run_details where end_time < now() - interval '7 days'$$);
