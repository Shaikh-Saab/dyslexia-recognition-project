-- Adds practitioner-dashboard support: schools, role/status/school_id on
-- profiles, the screenings table, RLS, and the triggers/grants that enforce
-- what RLS policies alone cannot.
--
-- Additive only. Does not touch public.assessments (see the separate
-- 20260825010000_drop_assessments_table.sql -- reviewed independently).
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run.
--
-- Wrapped in an explicit transaction: Postgres DDL is transactional, but
-- without a BEGIN each statement in a pasted script commits independently,
-- so a failure partway through would leave a half-applied schema. This way
-- a failure anywhere rolls back everything that ran before it. It also
-- means schools never exists without RLS from any other session's point of
-- view -- the CREATE TABLE and the ENABLE ROW LEVEL SECURITY commit
-- together or not at all.
begin;

-- ============================================================================
-- schools
-- ============================================================================

create table public.schools (
  id uuid primary key default gen_random_uuid (),
  name text not null,
  created_at timestamptz not null default now()
);

-- Fixed sentinel id, not looked up by name. A rename of this row's `name`
-- must never break signups -- handle_new_user() and the backfill below
-- reference this exact literal, not a `where name = ...` lookup.
insert into
  public.schools (id, name)
values
  (
    '00000000-0000-0000-0000-000000000001',
    'Default School'
  );

-- RLS and the select policy for schools are deliberately NOT here -- the
-- policy needs current_school_id(), and current_school_id() needs
-- profiles.school_id to exist first (it's a LANGUAGE sql function, which
-- Postgres validates against the catalog at CREATE FUNCTION time, unlike
-- plpgsql -- confirmed empirically before writing this). See the "schools
-- RLS" section below, after both the profiles columns and the helpers.

-- ============================================================================
-- profiles: add school_id, role, status, last_active_at
-- ============================================================================

-- role/status get real column defaults so any insert path that doesn't go
-- through handle_new_user() (e.g. a row created directly in the SQL editor)
-- still lands in a valid, safe state instead of violating the check
-- constraint or silently having role = null.
alter table public.profiles
add column role text not null default 'Teacher' check (role in ('Teacher', 'Counsellor', 'Administrator'));

alter table public.profiles
add column status text not null default 'pending' check (status in ('pending', 'active', 'disabled'));

-- No default here on purpose: which school a brand-new signup belongs to is
-- a real decision (handle_new_user() makes it below), not something a
-- constant column default can express. NOT NULL is added only after the
-- backfill below, so this is safe even if profiles already has rows.
alter table public.profiles
add column school_id uuid references public.schools (id);

alter table public.profiles
add column last_active_at timestamptz;

-- Backfill: on this database this touches 0 rows (profiles is empty), but
-- it's correct and required if this migration ever runs against an
-- environment that already has accounts. Existing users predate the
-- approval concept, so they're backfilled straight to 'active' -- only
-- accounts created AFTER this migration (via handle_new_user()'s 'pending'
-- default) go through the approval flow.
update public.profiles
set
  school_id = '00000000-0000-0000-0000-000000000001',
  status = 'active',
  role = 'Teacher'
where
  school_id is null;

alter table public.profiles
alter column school_id
set not null;

-- ============================================================================
-- current_school_id() / current_user_role() -- SECURITY DEFINER helpers
-- ============================================================================
--
-- Both read from profiles and are then used INSIDE policies defined ON
-- profiles. A plain subquery here (instead of a SECURITY DEFINER function)
-- would make Postgres re-evaluate the same profiles policy for the
-- subquery's own row, which is the classic "infinite recursion detected in
-- policy for relation profiles" trap. SECURITY DEFINER makes the inner
-- query run as the function owner (the table owner), and table owners are
-- exempt from their own table's RLS by default -- that's what breaks the
-- recursion. Same pattern this codebase already uses for
-- is_username_available().
--
-- EXECUTE is revoked from PUBLIC and re-granted to authenticated only --
-- this project's advisors already flag two existing functions
-- (handle_new_user, is_username_available) as callable by anon via
-- /rest/v1/rpc/..., so new functions get this hygiene from the start.

create or replace function public.current_school_id () returns uuid language sql security definer stable
set
  search_path = public as $$
  select school_id from public.profiles where id = auth.uid();
$$;

create or replace function public.current_user_role () returns text language sql security definer stable
set
  search_path = public as $$
  select role from public.profiles where id = auth.uid();
$$;

revoke execute on function public.current_school_id () from public;

revoke execute on function public.current_user_role () from public;

grant
execute on function public.current_school_id () to authenticated;

grant
execute on function public.current_user_role () to authenticated;

-- ============================================================================
-- schools RLS -- now that current_school_id() exists
-- ============================================================================

alter table public.schools enable row level security;

-- No insert/update/delete policy for authenticated users at all --
-- default-deny. Writable only by the table owner (migrations) or a future
-- SECURITY DEFINER function, should one ever be needed.
create policy "schools_select_own" on public.schools for select using (
  id = public.current_school_id ()
);

-- ============================================================================
-- profiles RLS: add school-admin read; narrow self-update to two columns
-- ============================================================================

-- profiles_select_own (auth.uid() = id) already exists and is kept as-is.
-- New: an Administrator can also read every profile in their own school.
create policy "profiles_select_school_admin" on public.profiles for select using (
  school_id = public.current_school_id ()
  and public.current_user_role () = 'Administrator'
);

-- profiles_update_own (auth.uid() = id) already exists and is kept as-is
-- for the ROW dimension -- it still correctly says "only your own row".
-- But a USING/WITH CHECK policy cannot restrict which COLUMNS an UPDATE
-- touches (that clause only evaluates whole-row visibility); the only
-- mechanism Postgres has for that is column-level privileges. Confirmed
-- empirically that authenticated currently holds blanket table-level
-- UPDATE on profiles (no column restriction exists today) -- this closes
-- that gap for real, rather than continuing to rely on the trigger alone.
--
-- This is opt-in by construction: a future self-editable column needs an
-- explicit column added to this grant list, or authenticated cannot write
-- it at all, regardless of any policy.
revoke
update on public.profiles
from authenticated;

grant
update (username, full_name) on public.profiles to authenticated;

-- Administrator-updates-a-school-mate's role/status no longer goes through
-- a raw-table policy (the revoke above would block it identically for
-- everyone, admin included) -- it goes through admin_update_staff() below
-- instead, which is SECURITY DEFINER and so isn't subject to the
-- authenticated role's column grant.

-- ============================================================================
-- self-role-escalation guard -- a BEFORE UPDATE trigger, not a policy
-- ============================================================================
--
-- "Nobody may update their own role" cannot be expressed as a row policy:
-- the row IS theirs, so profiles_update_own's auth.uid() = id check passes
-- trivially regardless of what they're changing. This trigger inspects the
-- actual column diff and rejects it if the caller is changing their OWN
-- role or status, no matter which path reached the UPDATE (the column
-- grant above already blocks this for a direct client update; this is the
-- backstop for admin_update_staff() and any future code path).
--
-- Recovery note (deliberately not special-cased here): auth.uid() reads
-- request.jwt.claims, which only PostgREST sets. A statement run directly
-- in the Supabase SQL Editor has no JWT context, so auth.uid() is NULL
-- there and this trigger's condition never fires true -- that is the
-- intended way to recover a locked-out sole Administrator, and does not
-- require the service_role key.

create or replace function public.prevent_profile_self_privilege_change () returns trigger language plpgsql as $$
begin
  if auth.uid() = old.id
     and (new.role is distinct from old.role or new.status is distinct from old.status) then
    raise exception 'You cannot change your own role or status.' using errcode = '42501';
  end if;
  return new;
end;
$$;

create trigger prevent_profile_self_privilege_change_trigger before
update on public.profiles for each row
execute function public.prevent_profile_self_privilege_change ();

-- ============================================================================
-- handle_new_user(): now also assigns the default school
-- ============================================================================
--
-- role/status are deliberately left out of the explicit INSERT column list
-- below so they fall through to the column defaults added above
-- ('Teacher' / 'pending') -- one source of truth for "what a brand-new
-- account looks like" instead of repeating the values here too. Uses the
-- same fixed sentinel id as the schools insert and the backfill above --
-- not a `where name = ...` lookup -- so renaming that row's name can never
-- break signups.

create or replace function public.handle_new_user () returns trigger language plpgsql security definer
set
  search_path = public as $$
begin
  insert into public.profiles (id, username, full_name, school_id)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'username', 'user_' || substr(new.id::text, 1, 8)),
    new.raw_user_meta_data->>'full_name',
    '00000000-0000-0000-0000-000000000001'
  );
  return new;
exception
  when unique_violation then
    raise exception 'username_taken' using errcode = '23505';
end;
$$;

-- Bonus fix while already replacing this function: this project's advisors
-- flag handle_new_user() as directly callable by anon/authenticated via
-- /rest/v1/rpc/handle_new_user. Revoking does not affect the trigger --
-- Postgres invokes trigger functions directly as part of statement
-- execution, not through a caller's EXECUTE grant.
revoke execute on function public.handle_new_user () from public,
anon,
authenticated;

-- ============================================================================
-- admin_update_staff() -- the only path that may change role/status on
-- someone else's profile
-- ============================================================================
--
-- SECURITY DEFINER so it isn't subject to the authenticated role's
-- column-level revoke above. Phase 3B's updateStaffMember(id, patch) data-
-- layer function must call this RPC, not a raw .update() on profiles.

create or replace function public.admin_update_staff (target_id uuid, new_role text, new_status text) returns public.profiles language plpgsql security definer
set
  search_path = public as $$
declare
  target_school_id uuid;
  updated_row public.profiles;
begin
  if public.current_user_role() <> 'Administrator' then
    raise exception 'Only an Administrator can update a staff member.' using errcode = '42501';
  end if;

  if target_id = auth.uid() then
    raise exception 'Use a different Administrator account to change your own role or status.' using errcode = '42501';
  end if;

  select school_id into target_school_id from public.profiles where id = target_id;

  if target_school_id is null then
    raise exception 'No such staff member.' using errcode = 'P0002';
  end if;

  if target_school_id <> public.current_school_id() then
    raise exception 'That staff member is not in your school.' using errcode = '42501';
  end if;

  update public.profiles
  set role = new_role, status = new_status
  where id = target_id
  returning * into updated_row;

  return updated_row;
end;
$$;

revoke execute on function public.admin_update_staff (uuid, text, text)
from
  public;

grant
execute on function public.admin_update_staff (uuid, text, text) to authenticated;

-- ============================================================================
-- screenings
-- ============================================================================
--
-- verdict's check constraint uses the API's real risk_level values
-- (low/moderate/high/insufficient_evidence), NOT the original spec's
-- invented enum (insufficient/low/some/multiple) -- storage has to match
-- what the backend actually returns, per "do not change the backend or the
-- response types." No domains column: cut per instruction, since the API
-- returns no domain breakdown and a stored column implies data that
-- doesn't exist.

create table public.screenings (
  id uuid primary key default gen_random_uuid (),
  school_id uuid not null references public.schools (id),
  created_by uuid not null references public.profiles (id),
  reference text not null, -- year group / pupil code, e.g. "Y4 / 11"
  verdict text not null check (
    verdict in ('low', 'moderate', 'high', 'insufficient_evidence')
  ),
  score int not null check (
    score between 0 and 100
  ),
  confidence text not null check (confidence in ('low', 'moderate', 'high')),
  inputs text[] not null default '{}',
  flags text[] not null default '{}',
  observations text[] not null default '{}',
  limitations text[] not null default '{}',
  model text not null,
  reviewed_at timestamptz,
  reviewed_by uuid references public.profiles (id),
  created_at timestamptz not null default now()
);

create index screenings_school_created_idx on public.screenings (school_id, created_at desc);

create index screenings_school_reviewed_idx on public.screenings (school_id, reviewed_at);

alter table public.screenings enable row level security;

create policy "screenings_select_school" on public.screenings for select using (
  school_id = public.current_school_id ()
);

create policy "screenings_insert_own_school" on public.screenings for insert
with
  check (
    school_id = public.current_school_id ()
    and created_by = auth.uid ()
  );

create policy "screenings_update_school" on public.screenings for update using (
  school_id = public.current_school_id ()
)
with
  check (
    school_id = public.current_school_id ()
  );

-- ============================================================================
-- screenings field-lock guard -- same reasoning as the profiles trigger
-- ============================================================================
--
-- "Only reviewed_at and reviewed_by may change after insert" is also not
-- expressible as a row policy (the row matching school_id is exactly the
-- row an authorised reviewer is allowed to touch -- the restriction is on
-- which COLUMNS change, not which rows). Added beyond this round's ask,
-- carried over from the original spec's written requirement, which a bare
-- USING/WITH CHECK policy silently fails to enforce -- strike it if you'd
-- rather rely on the data layer alone.

create or replace function public.prevent_screening_tamper () returns trigger language plpgsql as $$
begin
  if new.school_id is distinct from old.school_id
     or new.created_by is distinct from old.created_by
     or new.reference is distinct from old.reference
     or new.verdict is distinct from old.verdict
     or new.score is distinct from old.score
     or new.confidence is distinct from old.confidence
     or new.inputs is distinct from old.inputs
     or new.flags is distinct from old.flags
     or new.observations is distinct from old.observations
     or new.limitations is distinct from old.limitations
     or new.model is distinct from old.model
     or new.created_at is distinct from old.created_at
  then
    raise exception 'Only reviewed_at and reviewed_by may be changed after a screening is created.' using errcode = '42501';
  end if;
  return new;
end;
$$;

create trigger prevent_screening_tamper_trigger before
update on public.screenings for each row
execute function public.prevent_screening_tamper ();

commit;
