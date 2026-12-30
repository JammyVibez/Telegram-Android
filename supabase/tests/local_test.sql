-- Runs the migration against a stock Postgres by stubbing the pieces Supabase
-- provides (auth schema, auth.uid(), roles, realtime publication), then
-- asserts the number algorithm, the signup trigger and the RLS rules.
--
--   psql -v ON_ERROR_STOP=1 -f supabase/tests/local_test.sql

\set ON_ERROR_STOP on

-- ------------------------------------------------------------------ stubs
create schema if not exists auth;

create table if not exists auth.users (
  id uuid primary key default gen_random_uuid(),
  email text,
  raw_user_meta_data jsonb not null default '{}'::jsonb
);

create or replace function auth.uid()
returns uuid language sql stable as $$
  select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
$$;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin;
  end if;
end $$;

grant usage on schema public to anon, authenticated;
grant usage on schema auth to anon, authenticated;
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;

do $$
begin
  if not exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    create publication supabase_realtime;
  end if;
end $$;

-- -------------------------------------------------------------- migration
\i /tmp/supabase/migrations/0001_snapgram.sql

grant select, insert, update, delete on all tables in schema public to anon, authenticated;
grant execute on all functions in schema public to anon, authenticated;

-- ------------------------------------------------------------------ tests
do $$
declare
  cases text[][] := array[
    ['alex@snapgram.app', '8921 4270'],
    ['you@example.com',   '4521 1042'],
    ['a@b.co',            '4350 6202'],
    ['test@test.io',      '6007 6818'],
    ['  Alex@Snapgram.app ', '8921 4270']
  ];
  i int;
  got text;
begin
  for i in 1..array_length(cases, 1) loop
    got := public.snapgram_number_for(cases[i][1]);
    if got <> cases[i][2] then
      raise exception 'number mismatch for %: got %, want %', cases[i][1], got, cases[i][2];
    end if;
  end loop;
  raise notice 'ok: number derivation matches the clients';
end $$;

do $$
declare
  v_num text := public.snapgram_number_for('alex@snapgram.app');
begin
  if public.snapgram_handle_for('Alex Rivera', 'alex@snapgram.app', v_num) <> '@alex.rivera.4270' then
    raise exception 'handle mismatch: %', public.snapgram_handle_for('Alex Rivera', 'alex@snapgram.app', v_num);
  end if;
  if public.snapgram_handle_for('', 'alex@snapgram.app', v_num) <> '@alex.4270' then
    raise exception 'handle fallback mismatch';
  end if;
  if public.snapgram_handle_for('A Very Long Display Name Here', 'x@y.co', '1111 2222') <> '@a.very.long.di.2222' then
    raise exception 'handle truncation mismatch: %', public.snapgram_handle_for('A Very Long Display Name Here', 'x@y.co', '1111 2222');
  end if;
  raise notice 'ok: handles';
end $$;

-- signup trigger
insert into auth.users (id, email, raw_user_meta_data) values
  ('11111111-1111-1111-1111-111111111111', 'alex@snapgram.app', '{"display_name":"Alex Rivera"}'),
  ('22222222-2222-2222-2222-222222222222', 'maya@snapgram.app', '{"display_name":"Maya Chen"}');

do $$
declare
  v_number text;
  v_handle text;
begin
  select number, handle into v_number, v_handle
  from public.profiles where id = '11111111-1111-1111-1111-111111111111';
  if v_number <> '8921 4270' or v_handle <> '@alex.rivera.4270' then
    raise exception 'profile not provisioned: %, %', v_number, v_handle;
  end if;
  if (select count(*) from public.profiles) <> 2 then
    raise exception 'expected 2 profiles';
  end if;
  raise notice 'ok: signup trigger provisions the profile';
end $$;

-- chat creation by number
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select public.snapgram_open_chat('6609 4886') as chat_id \gset

do $$
begin
  if (select count(*) from public.chats) <> 1 then
    raise exception 'expected one chat';
  end if;
  if (select count(*) from public.chat_members) <> 2 then
    raise exception 'expected two members';
  end if;
  raise notice 'ok: chat opened by number';
end $$;

-- opening the same chat again must not duplicate it
select public.snapgram_open_chat('6609 4886') as chat_id_again \gset
do $$
begin
  if (select count(*) from public.chats) <> 1 then
    raise exception 'chat duplicated on reopen';
  end if;
  raise notice 'ok: chat lookup is idempotent';
end $$;

insert into public.messages (chat_id, sender_id, body)
values (:'chat_id', '11111111-1111-1111-1111-111111111111', 'hey maya');

-- RLS: outsider sees nothing
insert into auth.users (id, email, raw_user_meta_data)
values ('33333333-3333-3333-3333-333333333333', 'noah@snapgram.app', '{"display_name":"Noah Silva"}');

set role authenticated;
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
do $$
begin
  if (select count(*) from public.messages) <> 0 then
    raise exception 'RLS leak: outsider can read messages';
  end if;
  if (select count(*) from public.chat_list) <> 0 then
    raise exception 'RLS leak: outsider can read the chat list';
  end if;
  raise notice 'ok: outsiders are blocked';
end $$;

-- RLS: member sees the conversation
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
do $$
begin
  if (select count(*) from public.messages) <> 1 then
    raise exception 'member cannot read own messages';
  end if;
  if (select peer_name from public.chat_list limit 1) <> 'Alex Rivera' then
    raise exception 'chat_list peer mismatch';
  end if;
  raise notice 'ok: members read their chat';
end $$;

-- RLS: cannot post as somebody else
do $$
begin
  begin
    insert into public.messages (chat_id, sender_id, body)
    values ((select id from public.chats limit 1), '11111111-1111-1111-1111-111111111111', 'spoofed');
    raise exception 'RLS leak: message spoofing allowed';
  exception when insufficient_privilege then
    raise notice 'ok: spoofed sender rejected';
  end;
end $$;

reset role;

do $$ begin raise notice 'ALL SCHEMA TESTS PASSED'; end $$;
