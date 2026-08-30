-- Step 11 support: search_screenings() needs to return the four fields the
-- Screenings page displays but never asked for before (inputs, observations,
-- limitations, model) -- `returns table (...)` is a fixed shape, so widening
-- it needs a drop + recreate, not `create or replace` (which can change a
-- function's body but not its return type).
--
-- Also adds get_screening(id) -- the single-record equivalent of
-- search_screenings(), needed for the same reason that function is SECURITY
-- DEFINER in the first place: a plain .select() joined to profiles would be
-- silently filtered by the CALLER's own RLS on profiles
-- (profiles_select_own / profiles_select_school_admin), so a Teacher
-- fetching a screening they didn't create themselves would get no submitter
-- name back at all. getScreening() (the data-layer function backing a
-- future single-record view) currently does a plain table select with no
-- submitter name at all -- this gives it a real, RLS-safe source for one.
--
-- Also fixes get_staff(): a second, independent bug found only after the
-- requested_role migration landed and unmasked it. get_staff() declares
-- `email text` in its RETURNS TABLE, but auth.users.email (Supabase's own
-- GoTrue schema, not this project's) is `character varying(255)`, not
-- text. RETURN QUERY against a hand-declared RETURNS TABLE requires an
-- exact type match, not an implicit cast, so this was always going to
-- fail at execution time -- it just couldn't get that far while
-- requested_role was still missing and failing at parse time first (error
-- 42703). Once that column existed, the real error underneath it surfaced
-- (42804, "Returned type character varying(255) does not match expected
-- type text in column 4"). Every other column get_staff() selects (id,
-- username, full_name, role, status, requested_role, last_active_at) comes
-- from public.profiles, which really is text/uuid/timestamptz throughout
-- (confirmed against the CREATE TABLE / ALTER TABLE statements) -- email
-- is the only column from a table this project doesn't own, and the only
-- one with a mismatched type. Fixed with an explicit cast, not a change to
-- the declared return shape.
--
-- DRAFT -- NOT APPLIED. Per the standing rule, nothing here runs against
-- the live database until you review it and run it yourself: Supabase
-- dashboard > SQL Editor > New query > paste and run.

begin;

-- ============================================================================
-- search_screenings() -- same security posture as the original (school
-- scope + active-status both restated explicitly, since SECURITY DEFINER
-- bypasses RLS entirely), just a wider return shape.
-- ============================================================================

drop function if exists public.search_screenings (text, text);

create function public.search_screenings (search_term text default null, status_filter text default 'all') returns table (
  id uuid,
  reference text,
  verdict text,
  score int,
  confidence text,
  inputs text[],
  flags text[],
  possible_indicators text[],
  observations text[],
  limitations text[],
  model text,
  reviewed_at timestamptz,
  reviewed_by uuid,
  created_at timestamptz,
  created_by_name text
) language sql security definer stable
set
  search_path = public as $$
  select
    s.id, s.reference, s.verdict, s.score, s.confidence, s.inputs, s.flags, s.possible_indicators,
    s.observations, s.limitations, s.model,
    s.reviewed_at, s.reviewed_by, s.created_at,
    coalesce(p.full_name, p.username) as created_by_name
  from public.screenings s
  join public.profiles p on p.id = s.created_by
  where
    s.school_id = public.current_school_id()
    and public.current_user_is_active()
    and (
      status_filter = 'all'
      or (status_filter = 'awaiting' and s.reviewed_at is null)
      or (status_filter = 'flagged' and array_length(s.flags, 1) > 0)
    )
    and (
      search_term is null or search_term = ''
      or s.id::text ilike '%' || search_term || '%'
      or s.reference ilike '%' || search_term || '%'
      or coalesce(p.full_name, p.username) ilike '%' || search_term || '%'
    )
  order by s.created_at desc;
$$;

revoke execute on function public.search_screenings (text, text)
from
  public,
  anon;

grant
execute on function public.search_screenings (text, text) to authenticated;

-- ============================================================================
-- get_screening(screening_id) -- single-record fetch WITH the submitter's
-- name, for the same join-under-RLS reason as search_screenings(). Returns
-- zero rows (not an exception) for a missing id or one outside the caller's
-- school -- matches search_screenings()'s read-only convention of an empty
-- result rather than mark_reviewed()/admin_update_staff()'s raise-on-miss,
-- which only applies to writes.
-- ============================================================================

create or replace function public.get_screening (screening_id uuid) returns table (
  id uuid,
  reference text,
  verdict text,
  score int,
  confidence text,
  inputs text[],
  flags text[],
  possible_indicators text[],
  observations text[],
  limitations text[],
  model text,
  reviewed_at timestamptz,
  reviewed_by uuid,
  created_at timestamptz,
  created_by_name text
) language sql security definer stable
set
  search_path = public as $$
  select
    s.id, s.reference, s.verdict, s.score, s.confidence, s.inputs, s.flags, s.possible_indicators,
    s.observations, s.limitations, s.model,
    s.reviewed_at, s.reviewed_by, s.created_at,
    coalesce(p.full_name, p.username) as created_by_name
  from public.screenings s
  join public.profiles p on p.id = s.created_by
  where
    s.id = screening_id
    and s.school_id = public.current_school_id()
    and public.current_user_is_active();
$$;

revoke execute on function public.get_screening (uuid)
from
  public,
  anon;

grant
execute on function public.get_screening (uuid) to authenticated;

-- ============================================================================
-- get_staff() -- same declared shape (create or replace only, no drop:
-- the RETURNS TABLE signature itself is unchanged, only the body's SELECT
-- now casts the one mismatched column). Everything else -- the active/
-- Administrator checks, the school scoping, the ordering -- is identical
-- to the version in 20260826000000.
-- ============================================================================

create or replace function public.get_staff () returns table (
  id uuid,
  username text,
  full_name text,
  email text,
  role text,
  status text,
  requested_role text,
  last_active_at timestamptz
) language plpgsql security definer stable
set
  search_path = public as $$
begin
  if not public.current_user_is_active() then
    raise exception 'Your account is not yet active.' using errcode = '42501';
  end if;

  if public.current_user_role() <> 'Administrator' then
    raise exception 'Only an Administrator can view staff accounts.' using errcode = '42501';
  end if;

  return query
  select p.id, p.username, p.full_name, u.email::text, p.role, p.status, p.requested_role, p.last_active_at
  from public.profiles p
  join auth.users u on u.id = p.id
  where p.school_id = public.current_school_id()
  order by (p.status = 'pending') desc, p.full_name nulls last, p.username;
end;
$$;

revoke execute on function public.get_staff ()
from
  public,
  anon;

grant
execute on function public.get_staff () to authenticated;

commit;
