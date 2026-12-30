-- Snapgram backend: email-first accounts, generated numbers, chats, messages.
-- Apply with: supabase db push   (or paste into the SQL editor of your project)

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------------
-- Number derivation. Must stay identical to SnapgramId.numberFor on the
-- clients: FNV-1a over the lowercased email, two seeds, XOR, mod 9000.
-- ---------------------------------------------------------------------------
create or replace function public.snapgram_number_for(p_email text)
returns text
language plpgsql
immutable
as $$
declare
  norm text := lower(btrim(coalesce(p_email, '')));
  salt constant text := 'sg:';
  h1 bigint := 2166136261;
  h2 bigint := 2654435769;
  h3 bigint := 2166136261;
  i int;
begin
  for i in 1..length(salt) loop
    h3 := ((h3 # ascii(substr(salt, i, 1))) * 16777619) & 4294967295;
  end loop;
  for i in 1..length(norm) loop
    h1 := ((h1 # ascii(substr(norm, i, 1))) * 16777619) & 4294967295;
    h2 := ((h2 # ascii(substr(norm, i, 1))) * 16777619) & 4294967295;
    h3 := ((h3 # ascii(substr(norm, i, 1))) * 16777619) & 4294967295;
  end loop;
  return lpad((1000 + (h1 % 9000))::text, 4, '0')
      || ' '
      || lpad((1000 + ((h2 # h3) % 9000))::text, 4, '0');
end;
$$;

create or replace function public.snapgram_handle_for(p_name text, p_email text, p_number text)
returns text
language plpgsql
immutable
as $$
declare
  base text;
begin
  base := regexp_replace(
    lower(coalesce(nullif(btrim(p_name), ''), split_part(coalesce(p_email, ''), '@', 1))),
    '[^a-z0-9]+', '.', 'g');
  base := btrim(base, '.');
  if base = '' then
    base := 'you';
  end if;
  return '@' || left(base, 14) || '.' || right(p_number, 4);
end;
$$;

-- ---------------------------------------------------------------------------
-- Tables
-- ---------------------------------------------------------------------------
-- Email lives in auth.users only: profiles is readable by every signed-in
-- user (that is how you find somebody by number), so it must not carry it.
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  display_name text not null default '',
  number text not null unique,
  handle text not null unique,
  created_at timestamptz not null default now()
);

create table if not exists public.chats (
  id uuid primary key default gen_random_uuid(),
  title text,
  is_group boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.chat_members (
  chat_id uuid not null references public.chats (id) on delete cascade,
  profile_id uuid not null references public.profiles (id) on delete cascade,
  primary key (chat_id, profile_id)
);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  chat_id uuid not null references public.chats (id) on delete cascade,
  sender_id uuid not null references public.profiles (id) on delete cascade,
  body text not null check (char_length(body) between 1 and 4000),
  created_at timestamptz not null default now()
);

create index if not exists messages_chat_created_idx on public.messages (chat_id, created_at desc);
create index if not exists chat_members_profile_idx on public.chat_members (profile_id);

-- ---------------------------------------------------------------------------
-- Access rules
-- ---------------------------------------------------------------------------
create or replace function public.is_chat_member(p_chat uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.chat_members
    where chat_id = p_chat and profile_id = auth.uid()
  );
$$;

alter table public.profiles enable row level security;
alter table public.chats enable row level security;
alter table public.chat_members enable row level security;
alter table public.messages enable row level security;

drop policy if exists profiles_read on public.profiles;
create policy profiles_read on public.profiles
  for select to authenticated using (true);

drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update to authenticated using (id = auth.uid()) with check (id = auth.uid());

drop policy if exists chats_read on public.chats;
create policy chats_read on public.chats
  for select to authenticated using (public.is_chat_member(id));

drop policy if exists members_read on public.chat_members;
create policy members_read on public.chat_members
  for select to authenticated using (public.is_chat_member(chat_id));

drop policy if exists messages_read on public.messages;
create policy messages_read on public.messages
  for select to authenticated using (public.is_chat_member(chat_id));

drop policy if exists messages_insert on public.messages;
create policy messages_insert on public.messages
  for insert to authenticated
  with check (sender_id = auth.uid() and public.is_chat_member(chat_id));

-- ---------------------------------------------------------------------------
-- Profile creation on signup
-- ---------------------------------------------------------------------------
create or replace function public.snapgram_on_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_number text;
  v_base text;
  v_handle text;
  v_name text;
  bump int := 0;
begin
  v_name := coalesce(
    nullif(btrim(new.raw_user_meta_data ->> 'display_name'), ''),
    split_part(coalesce(new.email, 'you@snapgram.app'), '@', 1));

  v_number := public.snapgram_number_for(new.email);
  v_base := v_number;

  -- hash collisions are rare but real: keep the first block, walk the second
  while exists (select 1 from public.profiles where number = v_number) loop
    bump := bump + 1;
    if bump >= 9000 then
      raise exception 'snapgram: number space exhausted for %', new.email;
    end if;
    v_number := split_part(v_base, ' ', 1) || ' '
      || lpad((1000 + ((split_part(v_base, ' ', 2)::int - 1000 + bump) % 9000))::text, 4, '0');
  end loop;

  v_handle := public.snapgram_handle_for(v_name, new.email, v_number);
  bump := 0;
  while exists (select 1 from public.profiles where handle = v_handle) loop
    bump := bump + 1;
    v_handle := public.snapgram_handle_for(v_name, new.email, v_number) || '.' || bump;
  end loop;

  insert into public.profiles (id, display_name, number, handle)
  values (new.id, v_name, v_number, v_handle)
  on conflict (id) do nothing;

  return new;
end;
$$;

drop trigger if exists snapgram_on_new_user on auth.users;
create trigger snapgram_on_new_user
  after insert on auth.users
  for each row execute function public.snapgram_on_new_user();

-- ---------------------------------------------------------------------------
-- Opening a chat by number
-- ---------------------------------------------------------------------------
create or replace function public.snapgram_open_chat(p_number text)
returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  v_me uuid := auth.uid();
  v_other uuid;
  v_chat uuid;
begin
  if v_me is null then
    raise exception 'snapgram: not authenticated';
  end if;
  select id into v_other from public.profiles where number = btrim(p_number);
  if v_other is null then
    raise exception 'snapgram: no account with that number';
  end if;
  if v_other = v_me then
    raise exception 'snapgram: that is your own number';
  end if;

  select c.id into v_chat
  from public.chats c
  join public.chat_members a on a.chat_id = c.id and a.profile_id = v_me
  join public.chat_members b on b.chat_id = c.id and b.profile_id = v_other
  where c.is_group = false
  limit 1;

  if v_chat is null then
    insert into public.chats (is_group) values (false) returning id into v_chat;
    insert into public.chat_members (chat_id, profile_id)
    values (v_chat, v_me), (v_chat, v_other);
  end if;
  return v_chat;
end;
$$;

-- ---------------------------------------------------------------------------
-- Chat list (respects RLS through security_invoker)
-- ---------------------------------------------------------------------------
create or replace view public.chat_list
with (security_invoker = true) as
select
  c.id,
  c.is_group,
  c.title,
  c.created_at,
  (select max(m.created_at) from public.messages m where m.chat_id = c.id) as last_at,
  (select m.body from public.messages m where m.chat_id = c.id order by m.created_at desc limit 1) as last_body,
  (select p.display_name from public.chat_members cm join public.profiles p on p.id = cm.profile_id
    where cm.chat_id = c.id and cm.profile_id <> auth.uid() limit 1) as peer_name,
  (select p.number from public.chat_members cm join public.profiles p on p.id = cm.profile_id
    where cm.chat_id = c.id and cm.profile_id <> auth.uid() limit 1) as peer_number
from public.chats c;

-- ---------------------------------------------------------------------------
-- Realtime + API surface
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    begin
      alter publication supabase_realtime add table public.messages;
    exception when duplicate_object then null;
    end;
  end if;
end $$;

grant execute on function public.snapgram_number_for(text) to anon, authenticated;
grant execute on function public.snapgram_open_chat(text) to authenticated;
