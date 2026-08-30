import type { StaffRole, AccountStatus } from "../context/AuthContext";
import type { LLMConfidence, LLMRiskLevel } from "../types/assessment";
import { supabase } from "./supabaseClient";

// One module, every dashboard query. No component may query Supabase
// directly -- see Phase 3B. Aggregates are computed in Postgres (see
// supabase/migrations/20260826000000_...) rather than fetched row-by-row
// and reduced here: that works at ten records and falls over at ten
// thousand.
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

// Deliberately NOT "extends Screening": search_screenings() (the RPC
// backing getScreenings() below) does not return inputs/observations/
// limitations/model -- its RETURNS TABLE is a stored shape, so widening it
// needs a migration (drop + recreate), unlike the plain .select() paths
// above where those columns already existed live and needed no schema
// change at all. Extending the wider Screening here would claim fields
// this type doesn't actually carry. ResultCard (step 9) takes its full
// data shape as its own explicit prop type for exactly this reason.
export interface ScreeningWithSubmitter {
  id: string;
  reference: string;
  verdict: LLMRiskLevel;
  score: number;
  confidence: LLMConfidence;
  flags: string[];
  possibleIndicators: string[];
  reviewedAt: string | null;
  reviewedBy: string | null;
  createdAt: string;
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

// Not "extends ScreeningRow" -- search_screenings() genuinely returns a
// narrower row than the plain .select() paths do right now (see the
// ScreeningWithSubmitter comment above).
interface ScreeningWithSubmitterRow {
  id: string;
  reference: string;
  verdict: LLMRiskLevel;
  score: number;
  confidence: LLMConfidence;
  flags: string[];
  possible_indicators: string[];
  reviewed_at: string | null;
  reviewed_by: string | null;
  created_at: string;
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
    id: row.id,
    reference: row.reference,
    verdict: row.verdict,
    score: row.score,
    confidence: row.confidence,
    flags: row.flags,
    possibleIndicators: row.possible_indicators,
    reviewedAt: row.reviewed_at,
    reviewedBy: row.reviewed_by,
    createdAt: row.created_at,
    createdByName: row.created_by_name,
  };
}

const SCREENING_COLUMNS =
  "id, reference, verdict, score, confidence, inputs, flags, possible_indicators, observations, limitations, model, reviewed_at, reviewed_by, created_at";

export async function getOverviewStats(): Promise<OverviewStats> {
  if (!supabase) return EMPTY_OVERVIEW_STATS;
  const { data, error } = await supabase.rpc("get_overview_stats").single().returns<OverviewStatsRow>();
  if (error || !data) return EMPTY_OVERVIEW_STATS;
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
// server-side (count: "exact", head: true fetches no rows).
export async function getScreeningsCount(): Promise<number> {
  if (!supabase) return 0;
  const { count, error } = await supabase.from("screenings").select("id", { count: "exact", head: true });
  if (error || count === null) return 0;
  return count;
}

// The model name shown on the Settings page's "Model" card. There is no
// standing config endpoint exposing the backend's currently-configured
// vision model (see backend/app/services/vision_assessment_service.py,
// settings.vision_model) -- rather than invent one for a single read-only
// display, this sources the name from the most recent real screening,
// which is the actual model that most recently ran. RLS
// (screenings_select_school, current_user_is_active()) scopes it exactly
// like getScreeningsCount(). Returns null with zero screenings -- the card
// shows its own empty state rather than a fabricated default.
export async function getCurrentModel(): Promise<string | null> {
  if (!supabase) return null;
  const { data, error } = await supabase
    .from("screenings")
    .select("model")
    .order("created_at", { ascending: false })
    .limit(1)
    .maybeSingle<{ model: string }>();
  if (error || !data) return null;
  return data.model;
}

// Unreviewed records only, no staff-name join -- the Overview's queue
// table doesn't show a submitter column (unlike the Screenings page's
// table, which does -- see getScreenings below).
export async function getReviewQueue(): Promise<Screening[]> {
  if (!supabase) return [];
  const { data, error } = await supabase
    .from("screenings")
    .select(SCREENING_COLUMNS)
    .is("reviewed_at", null)
    .order("created_at", { ascending: false })
    .returns<ScreeningRow[]>();
  if (error || !data) return [];
  return data.map(toScreening);
}

export async function getScreening(id: string): Promise<Screening | null> {
  if (!supabase) return null;
  const { data, error } = await supabase
    .from("screenings")
    .select(SCREENING_COLUMNS)
    .eq("id", id)
    .maybeSingle()
    .returns<ScreeningRow>();
  if (error || !data) return null;
  return toScreening(data);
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

export async function getWeeklyTrend(): Promise<WeeklyTrendPoint[]> {
  if (!supabase) return [];
  const { data, error } = await supabase.rpc("get_weekly_trend");
  if (error || !data) return [];
  return (data as WeeklyTrendRow[]).map((row) => ({ weekStart: row.week_start, submissions: Number(row.submissions) }));
}

export async function getConfidenceAndFlagSummary(): Promise<ConfidenceAndFlagSummary> {
  if (!supabase) return EMPTY_CONFIDENCE_SUMMARY;
  const { data, error } = await supabase
    .rpc("get_confidence_and_flag_summary")
    .single()
    .returns<ConfidenceSummaryRow>();
  if (error || !data) return EMPTY_CONFIDENCE_SUMMARY;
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
