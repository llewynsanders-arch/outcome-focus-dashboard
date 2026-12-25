-- Disposable integration fixture only. Production schema and policies are unknown.
create role anon nologin;
create role authenticated nologin;
create role api login noinherit;
grant anon, authenticated to api;
create schema auth;
create function auth.uid() returns uuid language sql stable as $$
 select (current_setting('request.jwt.claims', true)::jsonb->>'sub')::uuid
$$;
grant usage on schema auth to authenticated;
create table public.life_management_data (
 user_id uuid primary key,
 data jsonb not null,
 revision integer not null check (revision > 0),
 updated_at timestamptz not null
);
alter table public.life_management_data enable row level security;
grant select,insert,update on public.life_management_data to authenticated;
create policy own_plans on public.life_management_data to authenticated
 using (user_id = auth.uid()) with check (user_id = auth.uid());
