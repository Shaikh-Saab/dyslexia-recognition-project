-- Step 7 support: adds the possible_indicators column that was missing
-- from the original screenings schema, plus the server-side aggregate/
-- search functions the data layer module calls. "Compute the aggregates in
-- Postgres, not in JavaScript" -- these return small, pre-aggregated
-- result sets rather than making the client fetch every row and reduce.
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run. Additive only.

begin;

-- ============================================================================
-- possible_indicators -- a real field on LLMVisionAssessment (observations,
-- possible_indicators, limitations) that was dropped from the original
-- screenings migration without being flagged. observations and limitations
-- were carried over correctly; this one was an oversight, not a deliberate
-- cut (unlike domains, which was cut on explicit instruction).
-- ============================================================================

alter table public.screenings
add column possible_indicators text[] not null default '{}';

-- ============================================================================
-- get_overview_stats() -- the four Overview stat tiles, one round trip.
-- ============================================================================
--
-- "Awaiting review" has no date filter -- it's a standing queue, not a
-- weekly count. Per your answer: no per-reviewer assignment exists, so
-- this is the whole school's unreviewed backlog, not "assigned to you";
-- the Overview page's caption needs to say so honestly rather than the
-- original spec's "assigned to you" (queued for Phase 6 UI copy).
--
-- Security invoker (the default -- not stated explicitly is the same
-- thing): screenings_select_school already restricts every row read here
-- to the caller's own school, so no explicit school_id filter is needed.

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

-- ============================================================================
-- get_weekly_trend() -- last 12 weeks, including weeks with zero
-- submissions (an honest empty chart beats a chart that silently omits
-- quiet weeks). There is no school-term/calendar concept anywhere in this
-- schema, so "over the term" (the original spec's chart title) is
-- approximated as a fixed rolling 12-week window -- flagging this rather
-- than pretending the schema knows what a term is.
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

-- ============================================================================
-- get_confidence_and_flag_summary() -- replaces the cut DomainProfile/
-- radar aggregate. Current week only, matching the rest of the Overview's
-- weekly framing.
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

-- ============================================================================
-- search_screenings() -- SECURITY DEFINER, unlike the three functions
-- above, and for a specific reason: the Screenings page needs to show
-- who submitted each record, which means joining profiles. Under a plain
-- SECURITY INVOKER function, that join would be silently filtered by the
-- CALLER's own RLS on profiles (profiles_select_own only shows their own
-- row; profiles_select_school_admin only applies if the caller is an
-- Administrator) -- a Teacher or Counsellor calling this would have every
-- screening NOT created by themselves silently disappear from the results
-- entirely, because the inner join to an invisible profiles row drops the
-- whole screenings row with it. That's a real correctness bug, not a
-- hypothetical one -- caught while writing this, not from a report.
--
-- Bypassing RLS here means the school boundary has to be restated
-- explicitly (s.school_id = current_school_id()) since it's no longer
-- enforced by the policy underneath.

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
  public;

grant
execute on function public.search_screenings (text, text) to authenticated;

-- ============================================================================
-- mark_reviewed() -- sets reviewed_by from auth.uid() server-side rather
-- than trusting a client-supplied value. Without this, screenings_update_
-- school + the tamper trigger would still let any same-school caller set
-- reviewed_by to someone ELSE's id -- neither one constrains the *value*,
-- only which columns may change and which rows are reachable. Security
-- invoker (explicit, though it's the default) -- still subject to RLS and
-- the tamper trigger underneath, which is exactly what should gate this.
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
  public;

grant
execute on function public.mark_reviewed (uuid) to authenticated;

-- ============================================================================
-- get_staff() -- SECURITY DEFINER for a different reason than
-- search_screenings: the Staff page needs each account's email, which
-- lives on auth.users, a schema PostgREST does not expose for ordinary
-- table access. Only a function running as the table owner can read it.
--
-- Because this bypasses RLS, the "Administrators only" restriction that
-- profiles_select_school_admin would otherwise provide has to be
-- re-implemented explicitly inside the function -- without this check,
-- ANY authenticated user could call this RPC directly (bypassing the UI
-- entirely) and read every other staff member's email, role, and status.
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
  public;

grant
execute on function public.get_staff () to authenticated;

commit;
