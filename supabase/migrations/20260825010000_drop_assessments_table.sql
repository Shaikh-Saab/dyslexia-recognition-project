-- Drops public.assessments. Kept as its own migration, separate from
-- 20260825000000_schools_roles_screenings.sql, specifically so this
-- destructive statement isn't buried inside an additive one.
--
-- public.assessments has never been written to by the app (frontend/src/api/
-- client.ts talks only to the FastAPI backend; nothing inserts into this
-- table) and its shape doesn't carry what the dashboard needs (no school
-- scoping, bare-text risk_level). public.screenings replaces it.
--
-- Before running this: re-verify it's still empty. Confirmed 0 rows via a
-- live read-only query against this project on 2026-08-25 --
-- select count(*) from public.assessments; -- re-run that yourself in the
-- SQL editor first if any time has passed since then. Do not run the
-- statement below until you've confirmed the count yourself.

drop table public.assessments;
