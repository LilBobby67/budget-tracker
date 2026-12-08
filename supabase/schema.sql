-- Budget Tracker sync. Paste the whole file into Supabase > SQL Editor and run it (safe to run again).
-- Nothing secret belongs in this file.

-- 1. Who may create an account. Add people with:
--      insert into private.invites (email) values ('friend@example.com');
create schema if not exists private;
revoke all on schema private from anon, authenticated;

create table if not exists private.invites (
    email text primary key check (email = lower(email))
);
-- No policies on purpose: only the owner (SQL Editor and the check below) can read it.
alter table private.invites enable row level security;

create or replace function private.require_invite() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
    if not exists (select 1 from private.invites i where i.email = lower(new.email)) then
        raise exception 'not_invited';
    end if;
    return new;
end;
$$;

drop trigger if exists require_invite on auth.users;
create trigger require_invite before insert on auth.users
    for each row execute function private.require_invite();

-- 2. One encrypted budget per user. The database never sees what is inside.
create table if not exists public.vaults (
    user_id       uuid primary key references auth.users (id) on delete cascade,
    version       integer not null default 1,
    key_wrap      text not null,
    recovery_wrap text not null,
    payload       text not null check (length(payload) < 5000000),
    updated_at    timestamptz not null default now()
);

alter table public.vaults enable row level security;

revoke all on public.vaults from anon, authenticated;
grant select, insert, update on public.vaults to authenticated;

drop policy if exists "own row: read" on public.vaults;
create policy "own row: read" on public.vaults for select to authenticated
    using ((select auth.uid()) = user_id);

drop policy if exists "own row: create" on public.vaults;
create policy "own row: create" on public.vaults for insert to authenticated
    with check ((select auth.uid()) = user_id);

drop policy if exists "own row: change" on public.vaults;
create policy "own row: change" on public.vaults for update to authenticated
    using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
