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
-- Self-resolving, not hardcoded: created_by is looked up by your email at
-- run time rather than a UUID I can't currently re-verify (no live DB
-- access this session). school_id uses the fixed sentinel from
-- handle_new_user() ('00000000-0000-0000-0000-000000000001'), which is
-- stable by construction, not looked up.
--
-- All nine rows use your own Administrator account as created_by --
-- simplicity, not an attempt to simulate multiple staff members.
--
-- Applied manually: Supabase dashboard > SQL Editor > New query > paste and
-- run. Review before running -- this is real data insertion, not a dry run.

begin;

do $$
declare
  v_creator uuid;
  v_school uuid := '00000000-0000-0000-0000-000000000001';
begin
  select id into v_creator from auth.users where email = 'owner@example.com';

  if v_creator is null then
    raise exception 'No auth.users row for that email -- check the address before running this.';
  end if;

  -- This week, unreviewed, moderate verdict with a follow-up indicator.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y4 · 03', 'moderate', 45, 'moderate', '{image}', '{}', '{"letter reversal"}',
     '{"Some reversal of b/d observed in short words.","Letter spacing is uneven across the sample."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '1 hour');

  -- This week, unreviewed, high verdict, flagged for image quality.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y6 · 11', 'high', 68, 'high', '{image}', '{"low image quality"}', '{spacing,reversal}',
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
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y4 · 09', 'moderate', 50, 'moderate', '{image,text}', '{}', '{fluency}',
     '{"Writing fluency appears slower than typical for stated year group."}',
     '{"Text sample was brief -- limited basis for fluency assessment."}', 'gemini-3.5-flash', now() - interval '20 days');

  -- 4 weeks ago, reviewed, low verdict.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y3 · 14', 'low', 20, 'high', '{image}', '{}', '{}',
     '{"Letter formation is consistent and age-appropriate."}',
     '{"Single sample only -- not compared against prior submissions."}', 'gemini-3.5-flash', now() - interval '27 days', v_creator, now() - interval '29 days');

  -- 6 weeks ago, reviewed, high verdict.
  insert into public.screenings
    (school_id, created_by, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at)
  values
    (v_school, v_creator, 'SEED-TEST / Y6 · 05', 'high', 72, 'moderate', '{image}', '{}', '{reversal,spelling}',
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
end $$;

commit;

-- To remove this test data later:
-- delete from public.screenings where reference like 'SEED-TEST%';
