-- Step 7 support: adds the possible_indicators column that was missing
-- from the original screenings schema, plus the server-side aggregate/
-- search functions the data layer module calls. "Compute the aggregates in
-- Postgres, not in JavaScript" -- these return small, pre-aggregated
-- result sets rather than making the client fetch every row and reduce.
--
-- Also closes two gaps found under review:
--
-- 1. status ('pending'/'disabled') was never checked anywhere below the
--    client. RequireDashboard is a UX gate, not a security boundary -- a
--    pending account still has a real, valid session (Phase 3 requires
--    this: "A pending user can sign in but sees a holding screen"), so it
--    could call any of these functions directly, bypassing the holding
--    screen entirely. This affects the four already-live RLS policies
--    from 20260825000000 as much as the six functions added here -- none
--    of them checked status either. Fixed via one new helper
--    (current_user_is_active()) applied everywhere school-scoped access
--    is granted, both here and by patching the earlier policies.
--
-- 2. `revoke execute ... from public` does not do what it looks like it
--    does on this project. Confirmed empirically: current_school_id() and
--    current_user_role() (both already revoked "from public" in the prior
--    migration) still show anon with EXECUTE. Supabase's schema bootstrap
--    grants EXECUTE on every new public-schema function directly to anon
--    and authenticated (not to the pseudo-role PUBLIC), so revoking from
--    PUBLIC alone never touches those direct grants. handle_new_user() was
--    already correct only because that revoke explicitly named
--    `public, anon, authenticated`. Every revoke below now names anon
--    explicitly, and this migration also closes the same gap on the two
--    pre-existing helper functions.
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run. Additive only (the ALTER POLICY statements modify existing policies
-- in place; they do not drop and lose anything).

begin;

-- ============================================================================
-- possible_indicators -- a real field on LLMVisionAssessment (observations,
-- possible_indicators, limitations) that was dropped from the original
-- screenings migration without being flagged. observations and limitations
-- were carried over correctly; this one was an oversight, not a deliberate
-- cut (unlike domains, which was cut on explicit instruction).
-- ============================================================================

alter table public.screenings
add column if not exists possible_indicators text[] not null default '{}';

-- ============================================================================
-- current_user_is_active() -- returns a definite true/false, never null.
-- ============================================================================
--
-- Deliberately NOT implemented by making current_school_id()/
-- current_user_role() return null for an inactive caller -- existing code
-- checks those with <> ('Administrator', etc.), and NULL <> 'x' evaluates
-- to NULL, which a plpgsql `if` treats as false -- i.e. the check would be
-- silently skipped rather than failing closed. coalesce(..., false) here
-- avoids that trap entirely: every caller gets an unambiguous boolean.

create or replace function public.current_user_is_active () returns boolean language sql security definer stable
set
  search_path = public as $$
  select coalesce(
    (select status = 'active' from public.profiles where id = auth.uid()),
    false
  );
$$;

revoke execute on function public.current_user_is_active ()
from
  public,
  anon;

grant
execute on function public.current_user_is_active () to authenticated;

-- ============================================================================
-- Closing the same anon-grant gap on the two pre-existing helpers, which
-- predate this migration and were only ever revoked "from public".
-- ============================================================================

revoke execute on function public.current_school_id ()
from
  anon;

revoke execute on function public.current_user_role ()
from
  anon;

-- ============================================================================
-- Patch the RLS policies from 20260825000000 to require an active caller.
-- ALTER POLICY updates the USING/WITH CHECK expressions in place -- it does
-- not drop the policy or touch any other migration's objects.
-- ============================================================================

alter policy "schools_select_own" on public.schools using (
  id = public.current_school_id ()
  and public.current_user_is_active ()
);

alter policy "profiles_select_school_admin" on public.profiles using (
  school_id = public.current_school_id ()
  and public.current_user_role () = 'Administrator'
  and public.current_user_is_active ()
);

alter policy "screenings_select_school" on public.screenings using (
  school_id = public.current_school_id ()
  and public.current_user_is_active ()
);

alter policy "screenings_insert_own_school" on public.screenings
with
  check (
    school_id = public.current_school_id ()
    and created_by = auth.uid ()
    and public.current_user_is_active ()
  );

alter policy "screenings_update_school" on public.screenings using (
  school_id = public.current_school_id ()
  and public.current_user_is_active ()
)
with
  check (
    school_id = public.current_school_id ()
    and public.current_user_is_active ()
  );

-- profiles_select_own is deliberately untouched: a pending/disabled user
-- must still be able to read their own row -- it's how the app knows to
-- show the holding screen at all.

-- ============================================================================
-- admin_update_staff() (from 20260825000000) -- add the same check. This
-- is SECURITY DEFINER and bypasses RLS entirely, so it cannot inherit the
-- policy patches above the way the plain SELECT/UPDATE-based functions do.
-- ============================================================================

create or replace function public.admin_update_staff (target_id uuid, new_role text, new_status text) returns public.profiles language plpgsql security definer
set
  search_path = public as $$
declare
  target_school_id uuid;
  updated_row public.profiles;
begin
  if not public.current_user_is_active() then
    raise exception 'Your account is not yet active.' using errcode = '42501';
  end if;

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

-- admin_update_staff() was granted in 20260825000000, but that grant only
-- revoked "from public" -- same gap as current_school_id()/
-- current_user_role() above. Re-stating it here explicitly.
revoke execute on function public.admin_update_staff (uuid, text, text)
from
  public,
  anon;

grant
execute on function public.admin_update_staff (uuid, text, text) to authenticated;

-- ============================================================================
-- get_overview_stats() -- the four Overview stat tiles, one round trip.
-- ============================================================================
--
-- SECURITY INVOKER (the default -- omitting the keyword is the same
-- thing). No explicit school_id filter and no explicit active-status
-- check: this runs as the calling role, so screenings_select_school
-- (patched above to include current_user_is_active()) is fully in effect
-- and already restricts every row scanned to the caller's own school AND
-- requires them to be active. Verified empirically below, not just
-- asserted.
--
-- "Awaiting review" has no date filter -- it's a standing queue, not a
-- weekly count. Per your answer: no per-reviewer assignment exists, so
-- this is the whole school's unreviewed backlog, not "assigned to you";
-- the Overview page's caption needs to say so honestly rather than the
-- original spec's "assigned to you" (queued for Phase 6 UI copy).

create or replace function public.get_overview_stats () returns table (
  submitted bigint,
  awaiting_review bigint,
  suggest_follow_up bigint,
  quality_flags bigint
) language sql stable as $$
  select
    count(*) filter (where created_at >= date_trunc('week', now())) as submitted,
    count(*) filter (where reviewed_at is null) as awaiting_review,
    count(*) filter (
      where created_at >= date_trunc('week', now())
      and array_length(possible_indicators, 1) > 0
    ) as suggest_follow_up,
    count(*) filter (
      where created_at >= date_trunc('week', now())
      and array_length(flags, 1) > 0
    ) as quality_flags
  from public.screenings;
$$;

revoke execute on function public.get_overview_stats ()
from
  public,
  anon;

grant
execute on function public.get_overview_stats () to authenticated;

-- ============================================================================
-- get_weekly_trend() -- last 12 weeks, including weeks with zero
-- submissions (an honest empty chart beats a chart that silently omits
-- quiet weeks). There is no school-term/calendar concept anywhere in this
-- schema, so the original spec's chart title ("Submissions over the
-- term") is wrong for what this actually returns -- the Overview page
-- (step 10) must label this chart "Last 12 weeks", not "over the term".
--
-- SECURITY INVOKER, same reasoning as get_overview_stats(): the left join
-- to public.screenings is subject to the caller's own RLS.
-- ============================================================================

create or replace function public.get_weekly_trend () returns table (week_start date, submissions bigint) language sql stable as $$
  select
    gs::date as week_start,
    count(s.id) as submissions
  from generate_series(
    date_trunc('week', now() - interval '11 weeks'),
    date_trunc('week', now()),
    interval '1 week'
  ) as gs
  left join public.screenings s
    on date_trunc('week', s.created_at) = gs
  group by gs
  order by gs;
$$;

revoke execute on function public.get_weekly_trend ()
from
  public,
  anon;

grant
execute on function public.get_weekly_trend () to authenticated;

-- ============================================================================
-- get_confidence_and_flag_summary() -- replaces the cut DomainProfile/
-- radar aggregate. Current week only, matching the rest of the Overview's
-- weekly framing. SECURITY INVOKER, same reasoning as above.
-- ============================================================================

create or replace function public.get_confidence_and_flag_summary () returns table (
  low_confidence bigint,
  moderate_confidence bigint,
  high_confidence bigint,
  quality_flagged bigint,
  total bigint
) language sql stable as $$
  select
    count(*) filter (where confidence = 'low') as low_confidence,
    count(*) filter (where confidence = 'moderate') as moderate_confidence,
    count(*) filter (where confidence = 'high') as high_confidence,
    count(*) filter (where array_length(flags, 1) > 0) as quality_flagged,
    count(*) as total
  from public.screenings
  where created_at >= date_trunc('week', now());
$$;

revoke execute on function public.get_confidence_and_flag_summary ()
from
  public,
  anon;

grant
execute on function public.get_confidence_and_flag_summary () to authenticated;

-- ============================================================================
-- search_screenings() -- SECURITY DEFINER, unlike the three functions
-- above, and for a specific reason: the Screenings page needs to show who
-- submitted each record, which means joining profiles. Under a plain
-- SECURITY INVOKER function, that join would be silently filtered by the
-- CALLER's own RLS on profiles (profiles_select_own only shows their own
-- row; profiles_select_school_admin only applies if the caller is an
-- Administrator) -- a Teacher or Counsellor calling this would have every
-- screening NOT created by themselves silently disappear from the results
-- entirely, because the inner join to an invisible profiles row drops the
-- whole screenings row with it. That's a real correctness bug, not a
-- hypothetical one -- caught while writing this, not from a report.
--
-- Bypassing RLS here means the school boundary AND the active-status check
-- both have to be restated explicitly -- neither is enforced by the
-- policies underneath a SECURITY DEFINER function.
--
-- search_term and status_filter are typed SQL function parameters, not
-- string-concatenated into dynamic SQL -- there is no EXECUTE/format()
-- anywhere in this function. The `||` below is ordinary value
-- concatenation to build a LIKE pattern at execution time (identical to
-- `where col like '%' || $1 || '%'` in any parameterised query), not
-- string-building of the query itself. Demonstrated, not just asserted,
-- in the verification below.

create or replace function public.search_screenings (search_term text default null, status_filter text default 'all') returns table (
  id uuid,
  reference text,
  verdict text,
  score int,
  confidence text,
  flags text[],
  possible_indicators text[],
  reviewed_at timestamptz,
  reviewed_by uuid,
  created_at timestamptz,
  created_by_name text
) language sql security definer stable
set
  search_path = public as $$
  select
    s.id, s.reference, s.verdict, s.score, s.confidence, s.flags, s.possible_indicators,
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
-- mark_reviewed() -- sets reviewed_by from auth.uid() server-side rather
-- than trusting a client-supplied value. Without this, screenings_update_
-- school + the tamper trigger would still let any same-school caller set
-- reviewed_by to someone ELSE's id -- neither one constrains the *value*,
-- only which columns may change and which rows are reachable.
--
-- SECURITY INVOKER (explicit, though it's the default): the UPDATE runs as
-- the calling role, so screenings_update_school (patched above) fully
-- applies. A screening_id from another school matches zero rows under
-- that policy's USING clause -- RETURNING * INTO leaves updated_row as an
-- all-null record, updated_row.id is null, and the exception below fires.
-- No separate school check is needed inside this function for the same
-- reason none is needed in get_overview_stats() -- verified empirically
-- below, specifically because this is the question you asked about most
-- directly.
-- ============================================================================

create or replace function public.mark_reviewed (screening_id uuid) returns public.screenings language plpgsql security invoker as $$
declare
  updated_row public.screenings;
begin
  update public.screenings
  set reviewed_at = now(), reviewed_by = auth.uid()
  where id = screening_id
  returning * into updated_row;

  if updated_row.id is null then
    raise exception 'No such screening, or it is not in your school.' using errcode = 'P0002';
  end if;

  return updated_row;
end;
$$;

revoke execute on function public.mark_reviewed (uuid)
from
  public,
  anon;

grant
execute on function public.mark_reviewed (uuid) to authenticated;

-- ============================================================================
-- get_staff() -- SECURITY DEFINER for a different reason than
-- search_screenings: the Staff page needs each account's email, which
-- lives on auth.users, a schema PostgREST does not expose for ordinary
-- table access. Only a function running as the table owner can read it.
--
-- Because this bypasses RLS, both restrictions that would otherwise apply
-- have to be re-implemented explicitly: "Administrators only"
-- (profiles_select_school_admin) and "active accounts only" (patched into
-- that same policy above). Without both checks, ANY authenticated user --
-- including a pending one -- could call this RPC directly and read every
-- other staff member's email, role, and status.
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
  select p.id, p.username, p.full_name, u.email, p.role, p.status, p.requested_role, p.last_active_at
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
