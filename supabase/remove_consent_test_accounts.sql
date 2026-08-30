-- Ad-hoc cleanup, not a migration -- removes two throwaway accounts I
-- created against your database while testing the /input consent gate
-- (consent-verify-1788006536680@gmail.com, consent-verify2-1788006596291@gmail.com).
-- Both are stuck 'pending': they never received/clicked a confirmation
-- link, so they're real auth.users rows with no path to becoming usable.
--
-- Cascade confirmed, not assumed: public.profiles.id is declared
-- `references auth.users (id) on delete cascade` (20260824000000, line
-- 11) -- deleting the auth.users row removes the matching profiles row
-- automatically. public.screenings.created_by and .reviewed_by both
-- reference public.profiles(id) with NO cascade (plain references, no ON
-- DELETE clause -- 20260825000000, lines 317/332), which defaults to
-- Postgres's NO ACTION: if either test account is attached to any
-- screening as creator or reviewer, this delete fails loudly with a
-- foreign-key violation instead of silently orphaning or cascading into
-- real data. Given what these accounts actually did (signed up, then sat
-- on the pending holding screen -- they never reached an active,
-- screening-capable state), that should never trigger, but the query
-- doesn't assume it.
--
-- Scoped by exact email match, not by pattern -- deletes exactly these
-- two rows or none at all. Not applied. Review, then run yourself:
-- Supabase dashboard > SQL Editor > New query > paste and run.

begin;

do $$
declare
  v_ids uuid[];
begin
  select array_agg(id) into v_ids
  from auth.users
  where email in (
    'consent-verify-1788006536680@gmail.com',
    'consent-verify2-1788006596291@gmail.com'
  );

  if v_ids is null or array_length(v_ids, 1) <> 2 then
    raise exception 'Expected exactly 2 matching auth.users rows, found % -- check the addresses before proceeding.',
      coalesce(array_length(v_ids, 1), 0);
  end if;

  delete from auth.users where id = any(v_ids);
end $$;

commit;
