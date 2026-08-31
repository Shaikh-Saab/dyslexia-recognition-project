import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../../components/common/Button";
import { ScreeningDrawer } from "../../components/dashboard/ScreeningDrawer";
import { ConfidenceMeter } from "../../components/shared/ConfidenceMeter";
import { Chip } from "../../components/shared/Chip";
import { IndicatorBand } from "../../components/shared/IndicatorBand";
import { LoadFailure } from "../../components/shared/LoadFailure";
import { StatTile } from "../../components/shared/StatTile";
import { Trend } from "../../components/shared/Trend";
import { useDashboardResource } from "../../hooks/useDashboardResource";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import { getConfidenceAndFlagSummary, getOverviewStats, getReviewQueue, getWeeklyTrend, type Screening } from "../../lib/dashboardData";
import { getVerdictLabel } from "../../lib/verdictLabels";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function LiveDot() {
  const prefersReducedMotion = usePrefersReducedMotion();
  return (
    <span className="flex items-center gap-1.5">
      <span className={`size-1.5 rounded-full bg-pulse ${prefersReducedMotion ? "" : "animate-pulse"}`} aria-hidden="true" />
      <span className="eyebrow">Live</span>
    </span>
  );
}

// Overview is checked here against a genuinely empty database (0
// screenings) -- getOverviewStats() must read as all zeros, getReviewQueue()
// must produce the queue's empty state, getWeeklyTrend() must produce
// Trend's empty state (12 weeks, all zero), and getConfidenceAndFlagSummary()
// needs its own empty state below, reusing the original spec's
// DomainProfile empty copy since it's replacing that slot and the message
// ("no aggregate signal yet") applies just as well to this card. It's also
// checked against a FAILED fetch for each of the four cards below
// (FORCE_DASHBOARD_READ_FAILURES in dashboardData.ts) -- an empty school
// and a failed request must never look the same. Each card here fails
// independently: one failing must not blank the page.
export function OverviewPage() {
  const navigate = useNavigate();
  const { data: stats, error: statsError, retry: retryStats } = useDashboardResource(getOverviewStats);
  const {
    data: queue,
    setData: setQueue,
    error: queueError,
    retry: retryQueue,
  } = useDashboardResource(getReviewQueue);
  const { data: trend, error: trendError, retry: retryTrend } = useDashboardResource(getWeeklyTrend);
  const {
    data: confidenceSummary,
    error: confidenceError,
    retry: retryConfidence,
  } = useDashboardResource(getConfidenceAndFlagSummary);
  const [openScreeningId, setOpenScreeningId] = useState<string | null>(null);

  const handleRunScreening = () => {
    // Straight to /input: RequireConsent (App.tsx) renders the consent
    // gate inline when consentAcknowledged is false, instead of redirecting
    // to "/" -- so a dashboard visitor who hasn't consented yet sees the
    // checkbox right here, not on the public marketing page. This used to
    // navigate to "/" before that inline gate existed; it must not still do
    // that now that /input handles it directly.
    navigate("/input");
  };

  // Marking a screening reviewed removes it from the queue entirely rather
  // than flipping some local "reviewed" flag on it -- getReviewQueue()
  // only ever returns unreviewed rows in the first place, so a row that's
  // now reviewed genuinely doesn't belong in this list anymore. The
  // "{n} open" chip reads queue.length directly, so it updates for free.
  const handleReviewed = (updated: Screening) => {
    setQueue((prev) => (prev ? prev.filter((s) => s.id !== updated.id) : prev));
  };

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-heading-page font-bold text-ink">Overview</h1>
        <Button onClick={handleRunScreening}>Run a screening</Button>
      </div>

      {/* "Awaiting review" used to sit in this row too, but it's a standing,
          all-time backlog count (get_overview_stats() has no date filter on
          it -- no per-reviewer assignment exists, so time-boxing it to
          "this week" would hide older unreviewed items instead of
          surfacing them), and putting an all-time number in a row of
          this-week numbers under one heading reads as a set that should
          arithmetically reconcile even with an honest caption on each --
          "Submitted 07" next to "Awaiting review 09" fails that gut-check
          before anyone reads either caption. Moved to the Review queue
          card below instead, which already needed this exact number for
          its own header -- see the "{n} open" chip, reading the same
          stats.awaitingReview value. These three tiles are now genuinely a
          matched set: all this week, no exceptions. */}
      {statsError ? (
        <div className="card-surface">
          <LoadFailure onRetry={retryStats} />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-[1px] bg-line-soft sm:grid-cols-3">
          <StatTile label="Submitted" value={stats?.submitted ?? 0} caption="since Monday" loading={!stats} />
          <StatTile
            label="Suggest follow-up"
            value={stats?.suggestFollowUp ?? 0}
            caption="this week, one or more indicators"
            loading={!stats}
          />
          <StatTile
            label="Quality flags"
            value={stats?.qualityFlags ?? 0}
            caption="this week, sample unusable or degraded"
            loading={!stats}
          />
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.35fr_1fr]">
        <div className="card-surface p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-heading-section font-bold text-ink">Last 12 weeks</h2>
            <LiveDot />
          </div>
          {trendError ? (
            <LoadFailure onRetry={retryTrend} />
          ) : (
            <Trend
              data={(trend ?? []).map((p) => ({ label: p.weekStart, value: p.submissions }))}
              loading={!trend}
            />
          )}
        </div>

        <div className="card-surface p-5">
          <h2 className="text-heading-section font-bold text-ink">Confidence &amp; flags</h2>
          {confidenceError ? (
            <LoadFailure onRetry={retryConfidence} />
          ) : !confidenceSummary ? (
            <div className="mt-4 flex flex-col gap-3" aria-hidden="true">
              {Array.from({ length: 4 }, (_, i) => (
                <div key={i} className="h-5 w-full animate-pulse rounded-[2px] bg-raised" />
              ))}
            </div>
          ) : confidenceSummary.total === 0 ? (
            <div className="mt-6 flex flex-col items-center justify-center gap-1 py-6 text-center">
              <p className="text-body text-ink-2">No aggregate signal yet.</p>
              <p className="text-hint text-ink-3">This averages across your school's screenings.</p>
            </div>
          ) : (
            <div className="mt-4 flex flex-col">
              <div className="flex items-center justify-between border-b border-line-soft py-2">
                <span className="text-body text-ink-2">Low confidence</span>
                <span className="font-mono text-body text-ink">{confidenceSummary.lowConfidence}</span>
              </div>
              <div className="flex items-center justify-between border-b border-line-soft py-2">
                <span className="text-body text-ink-2">Moderate confidence</span>
                <span className="font-mono text-body text-ink">{confidenceSummary.moderateConfidence}</span>
              </div>
              <div className="flex items-center justify-between border-b border-line-soft py-2">
                <span className="text-body text-ink-2">High confidence</span>
                <span className="font-mono text-body text-ink">{confidenceSummary.highConfidence}</span>
              </div>
              <div className="flex items-center justify-between pt-2">
                <span className="text-body text-ink-2">Quality flags</span>
                <span className="font-mono text-body text-ink">{confidenceSummary.qualityFlagged}</span>
              </div>
              <p className="mt-3 text-hint text-ink-3">Out of {confidenceSummary.total} this week.</p>
            </div>
          )}
        </div>
      </div>

      <div className="card-surface p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-heading-section font-bold text-ink">Review queue</h2>
          {queue && <Chip tone="sig">{queue.length} open</Chip>}
        </div>

        {queueError ? (
          <LoadFailure onRetry={retryQueue} />
        ) : !queue ? (
          <div className="flex flex-col gap-2" aria-hidden="true">
            {Array.from({ length: 3 }, (_, i) => (
              <div key={i} className="h-12 w-full animate-pulse rounded-[2px] bg-raised" />
            ))}
          </div>
        ) : queue.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-1 py-10 text-center">
            <p className="text-body text-ink-2">The queue is clear.</p>
            <p className="text-hint text-ink-3">New screenings appear here as staff submit them.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-small">
              <thead>
                <tr className="border-b border-line-soft text-hint text-ink-3">
                  <th className="pb-2 font-normal">Reference</th>
                  <th className="pb-2 font-normal">Result</th>
                  <th className="pb-2 font-normal">Indicator</th>
                  <th className="pb-2 font-normal">Confidence</th>
                  <th className="pb-2 font-normal">Submitted</th>
                </tr>
              </thead>
              <tbody>
                {queue.map((screening) => {
                  const verdict = getVerdictLabel(screening.verdict);
                  return (
                    <tr
                      key={screening.id}
                      tabIndex={0}
                      onClick={() => setOpenScreeningId(screening.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          setOpenScreeningId(screening.id);
                        }
                      }}
                      className="cursor-pointer border-b border-line-soft transition-colors last:border-b-0 hover:bg-raised/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig focus-visible:ring-inset"
                    >
                      <td className="py-3">
                        <div className="flex flex-col">
                          <span className="font-mono text-hint text-ink-3">{screening.id.slice(0, 8)}</span>
                          <span className="text-ink">{screening.reference}</span>
                        </div>
                      </td>
                      <td className="py-3">
                        <div className="flex flex-col gap-1">
                          <span className="text-ink">{verdict.label}</span>
                          {screening.flags.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {screening.flags.map((flag) => (
                                <Chip key={flag} tone="flag">
                                  {flag}
                                </Chip>
                              ))}
                            </div>
                          )}
                        </div>
                      </td>
                      <td className="py-3">
                        <IndicatorBand score={screening.score} verdict={screening.verdict} />
                      </td>
                      <td className="py-3">
                        <ConfidenceMeter value={screening.confidence} label="" />
                      </td>
                      <td className="py-3 text-ink-2">{formatDate(screening.createdAt)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <p className="text-hint text-ink-3">
        Scores are uncalibrated and are not comparable between pupils. Treat a high indicator as a prompt to look
        more closely, and a low one as no evidence either way.
      </p>

      <ScreeningDrawer
        screeningId={openScreeningId}
        onClose={() => setOpenScreeningId(null)}
        onReviewed={handleReviewed}
      />
    </div>
  );
}
