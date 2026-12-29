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

-- 3. Projects shared between accounts (a trip). Names and purchases are sealed with a key that travels in the
--    invite code and never reaches the server.
create table if not exists public.trips (
    id         uuid primary key,
    owner      uuid not null default auth.uid() references auth.users (id) on delete cascade,
    name       text not null check (length(name) < 2000),
    created_at timestamptz not null default now()
);
create table if not exists public.trip_members (
    trip_id uuid not null references public.trips (id) on delete cascade,
    user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
    name    text not null check (length(name) < 2000),
    primary key (trip_id, user_id)
);
create table if not exists public.trip_items (
    trip_id uuid not null,
    owner   uuid not null default auth.uid(),
    uid     text not null check (length(uid) <= 64),
    payload text not null check (length(payload) < 4000),
    primary key (trip_id, owner, uid),
    foreign key (trip_id, owner) references public.trip_members (trip_id, user_id) on delete cascade
);

create or replace function public.is_trip_member(trip uuid) returns boolean
language sql stable security definer set search_path = '' as $$
    select exists (select 1 from public.trip_members m where m.trip_id = trip and m.user_id = auth.uid());
$$;
revoke all on function public.is_trip_member(uuid) from public, anon;
grant execute on function public.is_trip_member(uuid) to authenticated;

-- People the trip's creator has removed: the invite code no longer lets them back in.
create table if not exists public.trip_removed (
    trip_id uuid not null references public.trips (id) on delete cascade,
    user_id uuid not null references auth.users (id) on delete cascade,
    primary key (trip_id, user_id)
);
create or replace function public.is_trip_removed(trip uuid) returns boolean
language sql stable security definer set search_path = '' as $$
    select exists (select 1 from public.trip_removed r where r.trip_id = trip and r.user_id = auth.uid());
$$;
create or replace function public.is_trip_owner(trip uuid) returns boolean
language sql stable security definer set search_path = '' as $$
    select exists (select 1 from public.trips t where t.id = trip and t.owner = auth.uid());
$$;
revoke all on function public.is_trip_removed(uuid), public.is_trip_owner(uuid) from public, anon;
grant execute on function public.is_trip_removed(uuid), public.is_trip_owner(uuid) to authenticated;

alter table public.trips enable row level security;
alter table public.trip_members enable row level security;
alter table public.trip_items enable row level security;
-- A share of one member's purchase that another owes them. The amount and description are sealed like the rest.
create table if not exists public.trip_debts (
    trip_id  uuid not null references public.trips (id) on delete cascade,
    creditor uuid not null default auth.uid() references auth.users (id) on delete cascade,
    debtor   uuid not null references auth.users (id) on delete cascade,
    uid      text not null check (length(uid) <= 64),
    payload  text not null check (length(payload) < 4000),
    paid     boolean not null default false,
    primary key (trip_id, creditor, uid, debtor),
    check (creditor <> debtor)
);
create or replace function public.is_in_trip(trip uuid, person uuid) returns boolean
language sql stable security definer set search_path = '' as $$
    select exists (select 1 from public.trip_members m where m.trip_id = trip and m.user_id = person);
$$;
revoke all on function public.is_in_trip(uuid, uuid) from public, anon;
grant execute on function public.is_in_trip(uuid, uuid) to authenticated;

alter table public.trip_debts enable row level security;
revoke all on public.trip_debts from anon, authenticated;
grant select, insert, delete on public.trip_debts to authenticated;
grant update (paid) on public.trip_debts to authenticated;  -- the only thing that ever changes

alter table public.trip_removed enable row level security;
revoke all on public.trips, public.trip_members, public.trip_items, public.trip_removed from anon, authenticated;
grant select, insert, delete on public.trip_removed to authenticated;
grant select, insert on public.trips to authenticated;
grant select, insert, update, delete on public.trip_members, public.trip_items to authenticated;

drop policy if exists "trip: read" on public.trips;
create policy "trip: read" on public.trips for select to authenticated
    using (owner = (select auth.uid()) or public.is_trip_member(id));
drop policy if exists "trip: create" on public.trips;
create policy "trip: create" on public.trips for insert to authenticated with check (owner = (select auth.uid()));

-- Joining needs the trip's random id, which only the invite code carries.
drop policy if exists "member: read" on public.trip_members;
create policy "member: read" on public.trip_members for select to authenticated
    using (user_id = (select auth.uid()) or public.is_trip_member(trip_id));
drop policy if exists "member: join" on public.trip_members;
create policy "member: join" on public.trip_members for insert to authenticated
    with check (user_id = (select auth.uid()) and not public.is_trip_removed(trip_id));
drop policy if exists "member: rename" on public.trip_members;
create policy "member: rename" on public.trip_members for update to authenticated
    using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists "member: leave" on public.trip_members;
create policy "member: leave" on public.trip_members for delete to authenticated using (user_id = (select auth.uid()));
drop policy if exists "member: remove" on public.trip_members;
create policy "member: remove" on public.trip_members for delete to authenticated using (public.is_trip_owner(trip_id));

-- Only the two people concerned see a debt. A paid one can no longer be changed or taken back.
drop policy if exists "debt: read" on public.trip_debts;
create policy "debt: read" on public.trip_debts for select to authenticated
    using ((select auth.uid()) in (creditor, debtor) and public.is_trip_member(trip_id));
drop policy if exists "debt: ask" on public.trip_debts;
create policy "debt: ask" on public.trip_debts for insert to authenticated
    with check (creditor = (select auth.uid()) and not paid
                and public.is_trip_member(trip_id) and public.is_in_trip(trip_id, debtor));
drop policy if exists "debt: cancel" on public.trip_debts;
create policy "debt: cancel" on public.trip_debts for delete to authenticated
    using (creditor = (select auth.uid()) and not paid);
drop policy if exists "debt: pay" on public.trip_debts;
create policy "debt: pay" on public.trip_debts for update to authenticated
    using (debtor = (select auth.uid()) and not paid and public.is_trip_member(trip_id))
    with check (debtor = (select auth.uid()) and paid);

drop policy if exists "removed: owner" on public.trip_removed;
create policy "removed: owner" on public.trip_removed for all to authenticated
    using (public.is_trip_owner(trip_id)) with check (public.is_trip_owner(trip_id));

drop policy if exists "item: read" on public.trip_items;
create policy "item: read" on public.trip_items for select to authenticated using (public.is_trip_member(trip_id));
drop policy if exists "item: add" on public.trip_items;
create policy "item: add" on public.trip_items for insert to authenticated
    with check (owner = (select auth.uid()) and public.is_trip_member(trip_id));
drop policy if exists "item: change" on public.trip_items;
create policy "item: change" on public.trip_items for update to authenticated
    using (owner = (select auth.uid())) with check (owner = (select auth.uid()) and public.is_trip_member(trip_id));
drop policy if exists "item: remove" on public.trip_items;
create policy "item: remove" on public.trip_items for delete to authenticated using (owner = (select auth.uid()));
