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

commit;
