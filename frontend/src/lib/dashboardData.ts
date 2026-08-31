import type { StaffRole, AccountStatus } from "../context/AuthContext";
import type { LLMConfidence, LLMRiskLevel, LLMVisionAssessment } from "../types/assessment";
import { supabase } from "./supabaseClient";

// One module, every dashboard query. No component may query Supabase
// directly -- see Phase 3B. Aggregates are computed in Postgres (see
// supabase/migrations/20260826000000_...) rather than fetched row-by-row
// and reduced here: that works at ten records and falls over at ten
// thousand.
//
// saveScreening() (step 13) is the one exception to "dashboard" in this
// module's name -- it's called from the assessment flow (useAssessment.ts),
// not a dashboard page. Same table, same column shapes, same "no component
// queries Supabase directly" discipline, so it lives here rather than
// fragmenting screenings-table knowledge across two files.
//
// This project has no generated Database types (no linked Supabase CLI
// project), so .rpc() calls are untyped ({}) by default -- every call
// below is explicitly typed via .returns<T>() against a Row interface
// matching the migration's actual column names, rather than left as `any`.

export interface Screening {
  id: string;
  reference: string;
  verdict: LLMRiskLevel;
  score: number;
  confidence: LLMConfidence;
  inputs: string[];
  flags: string[];
  possibleIndicators: string[];
  observations: string[];
  limitations: string[];
  model: string;
  reviewedAt: string | null;
  reviewedBy: string | null;
  createdAt: string;
}

// Now genuinely "extends Screening": search_screenings() and get_screening()
// (20260829000000) both widened their RETURNS TABLE to the full set of
// columns Screening already carries, plus created_by_name. Before that
// migration this type was deliberately narrower than Screening -- it isn't
// anymore, and claiming a subset of fields the RPC actually returns would
// be its own kind of lie.
export interface ScreeningWithSubmitter extends Screening {
  createdByName: string;
}

export interface OverviewStats {
  submitted: number;
  awaitingReview: number;
  suggestFollowUp: number;
  qualityFlags: number;
}

export interface WeeklyTrendPoint {
  weekStart: string;
  submissions: number;
}

export interface ConfidenceAndFlagSummary {
  lowConfidence: number;
  moderateConfidence: number;
  highConfidence: number;
  qualityFlagged: number;
  total: number;
}

export interface StaffMember {
  id: string;
  username: string;
  fullName: string | null;
  email: string;
  role: StaffRole;
  status: AccountStatus;
  requestedRole: StaffRole | null;
  lastActiveAt: string | null;
}

// What admin_update_staff() actually returns -- a profiles row, which does
// not carry email (that lives on auth.users, joined only inside
// get_staff()). Callers that need the fresh email alongside the update
// should re-fetch getStaff() rather than treat this as a StaffMember.
export interface AdminUpdatedProfile {
  id: string;
  username: string;
  fullName: string | null;
  role: StaffRole;
  status: AccountStatus;
  requestedRole: StaffRole | null;
  schoolId: string;
}

export type ScreeningStatusFilter = "all" | "awaiting" | "flagged";

const EMPTY_OVERVIEW_STATS: OverviewStats = { submitted: 0, awaitingReview: 0, suggestFollowUp: 0, qualityFlags: 0 };
const EMPTY_CONFIDENCE_SUMMARY: ConfidenceAndFlagSummary = {
  lowConfidence: 0,
  moderateConfidence: 0,
  highConfidence: 0,
  qualityFlagged: 0,
  total: 0,
};

// Raw row shapes exactly matching the SQL functions'/tables' column names.
// bigint columns (every count(*)/count(*) filter result) come back from
// PostgREST as JSON strings, not numbers -- Postgres's int8 exceeds JSON's
// safe integer precision, so PostgREST serialises it as text. Number(...)
// below handles either representation.

interface ScreeningRow {
  id: string;
  reference: string;
  verdict: LLMRiskLevel;
  score: number;
  confidence: LLMConfidence;
  inputs: string[];
  flags: string[];
  possible_indicators: string[];
  observations: string[];
  limitations: string[];
  model: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
  created_at: string;
}

// Now genuinely "extends ScreeningRow" -- search_screenings() and
// get_screening() both return every ScreeningRow column plus this one.
interface ScreeningWithSubmitterRow extends ScreeningRow {
  created_by_name: string;
}

interface OverviewStatsRow {
  submitted: string;
  awaiting_review: string;
  suggest_follow_up: string;
  quality_flags: string;
}

interface WeeklyTrendRow {
  week_start: string;
  submissions: string;
}

interface ConfidenceSummaryRow {
  low_confidence: string;
  moderate_confidence: string;
  high_confidence: string;
  quality_flagged: string;
  total: string;
}

interface StaffRow {
  id: string;
  username: string;
  full_name: string | null;
  email: string;
  role: StaffRole;
  status: AccountStatus;
  requested_role: StaffRole | null;
  last_active_at: string | null;
}

interface AdminUpdatedProfileRow {
  id: string;
  username: string;
  full_name: string | null;
  role: StaffRole;
  status: AccountStatus;
  requested_role: StaffRole | null;
  school_id: string;
}

function toScreening(row: ScreeningRow): Screening {
  return {
    id: row.id,
    reference: row.reference,
    verdict: row.verdict,
    score: row.score,
    confidence: row.confidence,
    inputs: row.inputs,
    flags: row.flags,
    possibleIndicators: row.possible_indicators,
    observations: row.observations,
    limitations: row.limitations,
    model: row.model,
    reviewedAt: row.reviewed_at,
    reviewedBy: row.reviewed_by,
    createdAt: row.created_at,
  };
}

function toScreeningWithSubmitter(row: ScreeningWithSubmitterRow): ScreeningWithSubmitter {
  return {
    ...toScreening(row),
    createdByName: row.created_by_name,
  };
}

const SCREENING_COLUMNS =
  "id, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at";

// TEMPORARY -- flip to true, reload the dashboard, and verify every one of
// the six surfaces below (Overview's four cards, both Sidebar counts,
// Settings' model chip) independently shows "Couldn't load this" / a
// visibly-not-a-number sidebar count, rather than a quietly empty
// dashboard. Set back to false (or delete this block and the six checks
// that reference it) once verified -- never leave this true.
const FORCE_DASHBOARD_READ_FAILURES = false;

function throwIfForced(): void {
  if (FORCE_DASHBOARD_READ_FAILURES) throw new Error("Forced failure (FORCE_DASHBOARD_READ_FAILURES)");
}

// 2026-08-31: this and the next five functions used to swallow a real
// query error to an empty/zero value -- the exact shape that already
// caused the get_staff() incident, just not yet reported here. A genuinely
// empty school (no screenings yet) and a failed request both rendered as
// "00" tiles / an empty queue / "no aggregate signal yet", indistinguishable
// to the person looking at it. All six now throw on a real error instead,
// same convention as getStaff()/getScreenings() -- callers are responsible
// for a loading/empty/failed three-way state, not just loading/empty.
export async function getOverviewStats(signal?: AbortSignal): Promise<OverviewStats> {
  if (!supabase) return EMPTY_OVERVIEW_STATS;
  throwIfForced();
  let query = supabase.rpc("get_overview_stats");
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query.single().returns<OverviewStatsRow>();
  throwIfError(error, signal);
  if (!data) throw new Error("get_overview_stats returned no row");
  return {
    submitted: Number(data.submitted),
    awaitingReview: Number(data.awaiting_review),
    suggestFollowUp: Number(data.suggest_follow_up),
    qualityFlags: Number(data.quality_flags),
  };
}

// All-time count, for the Screenings nav item -- distinct from
// getOverviewStats(), whose fields are either unreviewed-backlog or
// current-week. A plain count-only select: RLS (screenings_select_school)
// scopes it to the caller's school, and Postgres computes the count
// server-side (count: "exact", head: true fetches no rows). A real,
// successful zero is a valid `count` value -- only `error` means failure.
export async function getScreeningsCount(signal?: AbortSignal): Promise<number> {
  if (!supabase) return 0;
  throwIfForced();
  let query = supabase.from("screenings").select("id", { count: "exact", head: true });
  if (signal) query = query.abortSignal(signal);
  const { count, error } = await query;
  throwIfError(error, signal);
  return count ?? 0;
}

// The model name shown on the Settings page's "Model" card. There is no
// standing config endpoint exposing the backend's currently-configured
// vision model (see backend/app/services/vision_assessment_service.py,
// settings.vision_model) -- rather than invent one for a single read-only
// display, this sources the name from the most recent real screening,
// which is the actual model that most recently ran. RLS
// (screenings_select_school, current_user_is_active()) scopes it exactly
// like getScreeningsCount(). maybeSingle() returns { data: null, error: null }
// for a genuinely empty school (zero screenings, not a failure) -- only a
// truthy `error` means the query itself failed.
export async function getCurrentModel(signal?: AbortSignal): Promise<string | null> {
  if (!supabase) return null;
  throwIfForced();
  let query = supabase.from("screenings").select("model").order("created_at", { ascending: false }).limit(1);
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query.maybeSingle<{ model: string }>();
  throwIfError(error, signal);
  return data?.model ?? null;
}

// Unreviewed records only, no staff-name join -- the Overview's queue
// table doesn't show a submitter column (unlike the Screenings page's
// table, which does -- see getScreenings below).
export async function getReviewQueue(signal?: AbortSignal): Promise<Screening[]> {
  if (!supabase) return [];
  throwIfForced();
  let query = supabase
    .from("screenings")
    .select(SCREENING_COLUMNS)
    .is("reviewed_at", null)
    .order("created_at", { ascending: false });
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query.returns<ScreeningRow[]>();
  throwIfError(error, signal);
  return (data ?? []).map(toScreening);
}

// Calls get_screening() (20260829000000), not a plain .select() -- a plain
// select's join to profiles for the submitter's name would be silently
// filtered by the CALLER's own RLS on profiles, same reasoning as
// search_screenings() being SECURITY DEFINER in the first place. Returns
// null for a missing id or one outside the caller's school (the function
// itself returns zero rows rather than raising -- see the migration).
// Still swallows a real query error to null rather than throwing, matching
// this file's other unconsumed-as-yet read functions; whoever wires this
// into the step 12 drawer should decide whether it needs the throw-on-
// error treatment getStaff()/getScreenings() have, based on what error UI
// the drawer actually needs.
export async function getScreening(id: string): Promise<ScreeningWithSubmitter | null> {
  if (!supabase) return null;
  const { data, error } = await supabase
    .rpc("get_screening", { screening_id: id })
    .maybeSingle()
    .returns<ScreeningWithSubmitterRow>();
  if (error || !data) return null;
  return toScreeningWithSubmitter(data);
}

// supabase-js does not reject on an aborted request by default (only with
// .throwOnError(), which this module doesn't use) -- it resolves with
// { data: null, error: { message: "AbortError: ...", ... } }, an ordinary
// object with no .name, so a caller checking `err?.name === "AbortError"`
// (the normal way to tell "I cancelled this on purpose" apart from "this
// really failed") would never match it. Checking signal.aborted directly,
// rather than inspecting the error's shape, works regardless of exactly how
// the library wraps it.
function throwIfError(error: unknown, signal?: AbortSignal): void {
  if (!error) return;
  if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  throw error;
}

// Throws on a real query failure (a 42703-class schema mismatch, an RLS
// denial, a network error) rather than swallowing it to [] the way most of
// this module's read functions do -- ScreeningsPage has a real "Couldn't
// load this / Try again" state that depends on being able to tell "the
// query failed" apart from "the query succeeded with zero rows", and a
// silently-swallowed failure would render as an empty table instead.
// Accepts an AbortSignal so the caller can cancel an in-flight request
// (see ScreeningsPage's effect) instead of letting every mount/re-run leave
// its own request running uncancelled.
export async function getScreenings(
  searchTerm: string,
  statusFilter: ScreeningStatusFilter,
  signal?: AbortSignal,
): Promise<ScreeningWithSubmitter[]> {
  if (!supabase) return [];
  let query = supabase.rpc("search_screenings", {
    search_term: searchTerm.trim().length > 0 ? searchTerm.trim() : null,
    status_filter: statusFilter,
  });
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query;
  throwIfError(error, signal);
  // .returns<T[]>() rejects this: without generated Database types, the
  // builder's default Result isn't recognised as array-shaped, and its
  // CheckMatchingArrayTypes guard refuses to wrap it. Casting the resolved
  // value directly (rather than fighting the builder's generic) sidesteps
  // that without losing the actual runtime shape, which the migration's
  // `returns table (...)` guarantees.
  return (data as ScreeningWithSubmitterRow[]).map(toScreeningWithSubmitter);
}

export async function markReviewed(id: string): Promise<Screening | null> {
  if (!supabase) return null;
  const { data, error } = await supabase.rpc("mark_reviewed", { screening_id: id }).single().returns<ScreeningRow>();
  if (error || !data) return null;
  return toScreening(data);
}

// Gemini vision pathway only -- see docs/progress.md's 2026-08-31 entry for
// why the CNN/text/combined pathway is deliberately not persisted here (its
// response shape doesn't map onto this table without inventing values).
// Field-by-field mapping, approved 2026-08-31:
//   verdict              <- assessment.risk_level (exact enum match)
//   score                <- Math.round(assessment.risk_score * 100)
//   confidence           <- assessment.confidence (exact enum match)
//   flags                <- assessment.image_quality.issues, NOT a
//                           top-level field on the response
//   observations/
//   possible_indicators/
//   limitations          <- same-named fields, direct array copies
//   model                <- assessment.model_name, NOT .provider
// provider, model_status, and disclaimer have no column and are dropped on
// purpose (disclaimer is already hardcoded verbatim in ResultCard.tsx --
// storing a copy per row would incorrectly imply it varies).
//
// A plain client-side .insert(), not an RPC -- screenings_insert_own_school
// (the live RLS policy) is the actual enforcement: school_id must equal the
// caller's own school, created_by must equal auth.uid(), and the caller
// must be active. This runs as the signed-in user via their own session,
// not SECURITY DEFINER, so a tampered school_id/created_by is rejected by
// Postgres itself, not just assumed correct because the app sent it.
//
// Swallows a real insert failure to null, same convention as
// markReviewed()/updateStaffMember() -- the caller (AssessmentContext's
// attemptSave()) is responsible for making sure this failing never blocks
// or taints the result the user already has; see its own comment for why.
export interface SaveScreeningInput {
  reference: string;
  assessment: LLMVisionAssessment;
  inputs: string[];
  schoolId: string;
  createdBy: string;
}

export async function saveScreening(input: SaveScreeningInput): Promise<Screening | null> {
  if (!supabase) return null;
  const { assessment } = input;
  const { data, error } = await supabase
    .from("screenings")
    .insert({
      school_id: input.schoolId,
      created_by: input.createdBy,
      reference: input.reference,
      verdict: assessment.risk_level,
      score: Math.round(assessment.risk_score * 100),
      confidence: assessment.confidence,
      inputs: input.inputs,
      flags: assessment.image_quality.issues,
      observations: assessment.observations,
      possible_indicators: assessment.possible_indicators,
      limitations: assessment.limitations,
      model: assessment.model_name,
    })
    .select(SCREENING_COLUMNS)
    .single()
    .returns<ScreeningRow>();
  if (error || !data) return null;
  return toScreening(data);
}

export async function getWeeklyTrend(signal?: AbortSignal): Promise<WeeklyTrendPoint[]> {
  if (!supabase) return [];
  throwIfForced();
  let query = supabase.rpc("get_weekly_trend");
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query;
  throwIfError(error, signal);
  return (data as WeeklyTrendRow[]).map((row) => ({ weekStart: row.week_start, submissions: Number(row.submissions) }));
}

export async function getConfidenceAndFlagSummary(signal?: AbortSignal): Promise<ConfidenceAndFlagSummary> {
  if (!supabase) return EMPTY_CONFIDENCE_SUMMARY;
  throwIfForced();
  let query = supabase.rpc("get_confidence_and_flag_summary");
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query.single().returns<ConfidenceSummaryRow>();
  throwIfError(error, signal);
  if (!data) throw new Error("get_confidence_and_flag_summary returned no row");
  return {
    lowConfidence: Number(data.low_confidence),
    moderateConfidence: Number(data.moderate_confidence),
    highConfidence: Number(data.high_confidence),
    qualityFlagged: Number(data.quality_flagged),
    total: Number(data.total),
  };
}

// Administrators only -- enforced inside get_staff() itself (see the
// migration), not just by this function's caller being gated behind
// RequireRole in the router.
//
// Throws on a real query failure instead of swallowing it to [] -- same
// reasoning as getScreenings() above. This is the function that surfaced
// "column p.requested_role does not exist" (42703) when get_staff() was
// applied against a database that never ran the requested_role migration;
// swallowing that to an empty array would have rendered as "no staff
// members" instead of a visible error, which is worse, not safer.
export async function getStaff(signal?: AbortSignal): Promise<StaffMember[]> {
  if (!supabase) return [];
  let query = supabase.rpc("get_staff");
  if (signal) query = query.abortSignal(signal);
  const { data, error } = await query;
  throwIfError(error, signal);
  return (data as StaffRow[]).map((row) => ({
    id: row.id,
    username: row.username,
    fullName: row.full_name,
    email: row.email,
    role: row.role,
    status: row.status,
    requestedRole: row.requested_role,
    lastActiveAt: row.last_active_at,
  }));
}

// Calls admin_update_staff() -- never a raw .update() on profiles. Both
// role and status are required (not a partial patch): the RPC's own
// signature takes both, and profiles_update_own's column grant means a
// direct client update couldn't reach these columns at all even if this
// function tried.
export async function updateStaffMember(
  id: string,
  patch: { role: StaffRole; status: AccountStatus },
): Promise<AdminUpdatedProfile | null> {
  if (!supabase) return null;
  const { data, error } = await supabase
    .rpc("admin_update_staff", { target_id: id, new_role: patch.role, new_status: patch.status })
    .single()
    .returns<AdminUpdatedProfileRow>();
  if (error || !data) return null;
  return {
    id: data.id,
    username: data.username,
    fullName: data.full_name,
    role: data.role,
    status: data.status,
    requestedRole: data.requested_role,
    schoolId: data.school_id,
  };
}
