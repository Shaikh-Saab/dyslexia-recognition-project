-- NOT a migration -- ad-hoc test data, not a schema change. Deliberately
-- kept out of supabase/migrations/ so it's never mistaken for one or
-- auto-applied by any migration-tracking tool.
--
-- Why this exists: the real assessment flow (/input -> /analysis ->
-- /results) does not write to public.screenings yet -- that wiring is
-- separate, not-yet-done work (confirmed by grepping InputPage.tsx,
-- AnalysisPage.tsx, and AssessmentContext.tsx for any Supabase reference:
-- none). So "seed through the actual assessment flow" isn't possible today
-- without also building that wiring. This is the practical alternative:
-- real rows, inserted directly, clearly labelled as test data (every
-- reference starts with "SEED-TEST") so they're never mistaken for a real
-- submission and are trivial to find and remove later.
--
-- Twelve rows, two creators:
--   - 9 rows created_by the real Administrator account, looked up by email
--     the same way as before (self-resolving, not a hardcoded UUID I can't
--     currently re-verify -- no live DB access this session).
--   - 3 rows (originally created_by the Administrator; reassigned here)
--     created_by SuhaybAPU, looked up by username via public.profiles
--     rather than email -- I only have high confidence in the exact
--     spelling of the username you just typed in this conversation, not in
--     an email address I last read several turns ago from a query result.
--     Flagging this deviation from "look it up by email" rather than
--     silently guessing at an email string. SuhaybAPU's account is
--     'pending' -- that only gates what they can read (RLS,
--     current_user_is_active()), not whether their id can be referenced as
--     created_by on a row. Both lookups fail loudly (raise exception) if
--     no match is found, rather than silently inserting a null/wrong id.
--   This gives the review queue a genuine multi-creator mix: of the three
--   currently-unreviewed original rows, two are now SuhaybAPU's and one is
--   the Administrator's.
--
-- Three new rows added on top of the original nine, each isolating one
-- specific rendering case:
--   - One observation string of ~400 characters (real Gemini output runs
--     considerably longer than a single short sentence).
--   - One row with three separate observation strings, not one.
--   - One row with score = 94, to compare a near-full IndicatorBand against
--     the existing mid-range examples.
--
-- school_id uses the fixed sentinel from handle_new_user()
-- ('00000000-0000-0000-0000-000000000001'), stable by construction, not
-- looked up.
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run. Review before running -- this is real data insertion, not a dry run.

begin;

do $$
declare
  v_creator uuid;
  v_second_creator uuid;
  v_school uuid := '00000000-0000-0000-0000-000000000001';
begin
  select id into v_creator from auth.users where email = 'owner@example.com';
  if v_creator is null then
    raise exception 'No auth.users row for that email -- check the address before running this.';
  end if;

  select id into v_second_creator from public.profiles where lower(username) = lower('SuhaybAPU');
  if v_second_creator is null then
    raise exception 'No profiles row for username SuhaybAPU -- check the spelling before running this.';
  end if;

  -- This week, unreviewed, moderate verdict with a follow-up indicator.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y4 · 03', 'moderate', 45, 'moderate', '{image}', '{}', '{"letter reversal"}',
     '{"Some reversal of b/d observed in short words.","Letter spacing is uneven across the sample."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '1 hour');

  -- This week, unreviewed, high verdict, flagged for image quality.
  -- created_by SuhaybAPU (was the Administrator).
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_second_creator, 'SEED-TEST / Y6 · 11', 'high', 68, 'high', '{image}', '{"low image quality"}', '{spacing,reversal}',
     '{"Consistent reversal pattern across multiple letters.","Spacing between words is markedly uneven."}',
     '{"Image resolution was moderate -- some detail may be lost."}', 'gemini-3.5-flash', now() - interval '5 hours');

  -- 1 week ago, reviewed, low verdict.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y3 · 07', 'low', 15, 'high', '{image}', '{}', '{}',
     '{"No notable irregularities in letter formation or spacing."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '6 days', v_creator, now() - interval '8 days');

  -- 2 weeks ago, reviewed, insufficient evidence with a quality flag.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y5 · 02', 'insufficient_evidence', 0, 'low', '{image}', '{"no handwriting found"}', '{}',
     '{}', '{"Sample could not be analysed -- no handwriting detected in the image."}', 'gemini-3.5-flash', now() - interval '13 days', v_creator, now() - interval '15 days');

  -- 3 weeks ago, unreviewed, moderate verdict with a follow-up indicator.
  -- created_by SuhaybAPU (was the Administrator).
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_second_creator, 'SEED-TEST / Y4 · 09', 'moderate', 50, 'moderate', '{image,text}', '{}', '{fluency}',
     '{"Writing fluency appears slower than typical for stated year group."}',
     '{"Text sample was brief -- limited basis for fluency assessment."}', 'gemini-3.5-flash', now() - interval '20 days');

  -- 4 weeks ago, reviewed, low verdict.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y3 · 14', 'low', 20, 'high', '{image}', '{}', '{}',
     '{"Letter formation is consistent and age-appropriate."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '27 days', v_creator, now() - interval '29 days');

  -- 6 weeks ago, reviewed, high verdict. created_by SuhaybAPU (was the
  -- Administrator); reviewed_by stays the Administrator -- a different
  -- person reviewed it, which is the realistic case this is meant to show.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_second_creator, 'SEED-TEST / Y6 · 05', 'high', 72, 'moderate', '{image}', '{}', '{reversal,spelling}',
     '{"Frequent b/d and p/q reversals.","Several common words consistently misspelled."}',
     '{"Single sample only -- not compared against prior submissions.","Image resolution was moderate."}', 'gemini-3.5-flash', now() - interval '41 days', v_creator, now() - interval '43 days');

  -- 8 weeks ago, reviewed, moderate verdict, low confidence, flagged photo.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y5 · 08', 'moderate', 40, 'low', '{image}', '{"blurry photo"}', '{}',
     '{"Some unevenness in spacing, though image quality limits confidence."}',
     '{"Photo was partially out of focus -- findings should be treated cautiously."}', 'gemini-3.5-flash', now() - interval '55 days', v_creator, now() - interval '57 days');

  -- 10 weeks ago, reviewed, low verdict.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y4 · 01', 'low', 10, 'high', '{image}', '{}', '{}',
     '{"No notable irregularities observed."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '69 days', v_creator, now() - interval '71 days');

  -- NEW: ~400-character single observation string.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y4 · 12', 'moderate', 55, 'moderate', '{image}', '{}', '{"letter sizing"}',
     '{"The handwriting sample shows moderate inconsistency in letter sizing, with lowercase letters such as a, o, and e varying noticeably in height across a single line of text. Baseline alignment drifts upward toward the right margin, suggesting possible difficulty maintaining a consistent hand position during extended writing, though spacing between individual words remains generally even throughout."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '2 days');

  -- NEW: three separate observation strings, not one.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y5 · 13', 'high', 70, 'high', '{image}', '{}', '{reversal,spacing,pressure}',
     '{"Multiple instances of b/d reversal observed across the sample.","Letter spacing is inconsistent, with some words tightly compressed and others unusually spread out.","Writing pressure appears heavier at the start of lines and lightens noticeably toward the right margin."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '3 days');

  -- NEW: score = 94, to compare a near-full IndicatorBand against the
  -- existing mid-range examples (highest before this was 72).
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y6 · 15', 'high', 94, 'high', '{image}', '{}', '{reversal,spacing,fluency,spelling}',
     '{"Pronounced and consistent letter reversal across the majority of the sample.","Significant irregularity in spacing and baseline alignment throughout."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '1 day');
end $$;

commit;

-- To remove this test data later:
-- delete from public.screenings where reference like 'SEED-TEST%';
