-- Auth: profiles + assessments tables, RLS, and auto-provisioning trigger.
--
-- No Supabase CLI project is linked in this repo, so this is applied
-- manually: Supabase dashboard > SQL Editor > New query > paste and run.

-- ============================================================================
-- profiles
-- ============================================================================

create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  username text not null,
  full_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Case-insensitive uniqueness ("Alice" and "alice" are the same username).
create unique index profiles_username_lower_idx on public.profiles (lower(username));

alter table public.profiles enable row level security;

-- No INSERT policy is defined on purpose: with RLS enabled and no INSERT
-- policy, every role is default-denied on inserts, so a user can never
-- create or spoof a profile row for another user id. The only row-creation
-- path is handle_new_user() below, which runs as SECURITY DEFINER and
-- therefore bypasses RLS entirely. Do not add a permissive INSERT policy
-- here to "fix" this -- there is nothing to fix.

create policy "profiles_select_own"
on public.profiles for select
using (auth.uid () = id);

create policy "profiles_update_own"
on public.profiles for update
using (auth.uid () = id)
with
  check (auth.uid () = id);

-- updated_at auto-touch. SECURITY INVOKER (the default) is correct here --
-- it only ever fires on a row the invoking user is already permitted to
-- update per the policy above, so no elevation is needed.
create or replace function public.set_updated_at () returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger set_profiles_updated_at before update on public.profiles for each row
execute function public.set_updated_at ();

-- ============================================================================
-- auto-provision a profile row whenever a new auth.users row is created
-- ============================================================================

-- username comes from the "username" key in the user metadata passed to
-- supabase.auth.signUp(email, password, { options: { data: { username } } }).
-- Falls back to a generated placeholder if that key is absent (e.g. a user
-- created via the Supabase dashboard, or a future auth path that doesn't
-- pass it) so user creation never hard-fails just because a username wasn't
-- supplied.
create or replace function public.handle_new_user () returns trigger language plpgsql security definer
set
  search_path = public as $$
begin
  insert into public.profiles (id, username, full_name)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'username', 'user_' || substr(new.id::text, 1, 8)),
    new.raw_user_meta_data->>'full_name'
  );
  return new;
exception
  when unique_violation then
    -- Username (case-insensitively) already taken. The frontend pre-checks
    -- availability via is_username_available() below, so this is only a
    -- safety net for the race between check and signup. This exact error
    -- text/code is NOT guaranteed to reach the client -- GoTrue commonly
    -- collapses trigger failures into a generic "Database error saving new
    -- user" instead. The frontend does not depend on this message string;
    -- it shows a generic fallback if signup still fails after the
    -- pre-check.
    raise exception 'username_taken' using errcode = '23505';
end;
$$;

create trigger on_auth_user_created
after insert on auth.users for each row
execute function public.handle_new_user ();

-- ============================================================================
-- username availability check, callable pre-signup (no auth required)
-- ============================================================================

-- SECURITY DEFINER so it can check existence across all profiles despite the
-- select policy above restricting normal reads to one's own row -- but it
-- only ever returns a boolean, never row contents, so this does not leak
-- data past RLS.
create or replace function public.is_username_available (check_username text) returns boolean language sql security definer stable
set
  search_path = public as $$
  select not exists (
    select 1 from public.profiles where lower(username) = lower(check_username)
  );
$$;

grant
execute on function public.is_username_available (text) to anon,
authenticated;

-- ============================================================================
-- assessments (optional future-proofing only -- not written to by the app
-- in this pass; no image bytes are ever stored here, metadata only)
-- ============================================================================

create table public.assessments (
  id uuid primary key default gen_random_uuid (),
  user_id uuid not null references auth.users (id) on delete cascade,
  assessment_type text,
  provider text,
  predicted_label text,
  risk_level text,
  confidence numeric,
  created_at timestamptz not null default now()
);

alter table public.assessments enable row level security;

create policy "assessments_select_own"
on public.assessments for select
using (auth.uid () = user_id);

create policy "assessments_insert_own"
on public.assessments for insert
with
  check (auth.uid () = user_id);

-- No update/delete policy: assessment history is append-only by design.
