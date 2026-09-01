import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import { Button } from "../../components/common/Button";
import { ScreeningDrawer } from "../../components/dashboard/ScreeningDrawer";
import { Chip } from "../../components/shared/Chip";
import { ConfidenceMeter } from "../../components/shared/ConfidenceMeter";
import { IndicatorBand } from "../../components/shared/IndicatorBand";
import { LoadFailure } from "../../components/shared/LoadFailure";
import {
  getScreenings,
  type Screening,
  type ScreeningStatusFilter,
  type ScreeningWithSubmitter,
} from "../../lib/dashboardData";
import { getVerdictLabel } from "../../lib/verdictLabels";

const SEARCH_DEBOUNCE_MS = 300;

const STATUS_OPTIONS: { value: ScreeningStatusFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "awaiting", label: "Awaiting" },
  { value: "flagged", label: "Flagged" },
];

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function ScreeningsPage() {
  const navigate = useNavigate();
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<ScreeningStatusFilter>("all");
  const [screenings, setScreenings] = useState<ScreeningWithSubmitter[] | null>(null);
  const [error, setError] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);
  const [openScreeningId, setOpenScreeningId] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput.trim()), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    // Aborts the in-flight request on cleanup (a new search/filter value, or
    // this component unmounting) instead of merely ignoring its result --
    // otherwise every keystroke or StrictMode remount leaves its own real,
    // uncancelled request running against the API. See the identical
    // comment on StaffPage's effect, which is where this was first caught.
    const controller = new AbortController();
    setScreenings(null);
    setError(false);
    getScreenings(debouncedSearch, statusFilter, controller.signal)
      .then((rows) => setScreenings(rows))
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setError(true);
      });
    return () => controller.abort();
  }, [debouncedSearch, statusFilter, reloadToken]);

  const isUnfiltered = debouncedSearch === "" && statusFilter === "all";

  // Unlike Overview's queue, a screening doesn't leave this list just for
  // being reviewed -- this page shows every status, not only unreviewed
  // ones. Update the row in place so its Status chip flips immediately;
  // only actually remove it if the active filter is specifically
  // "awaiting", since a just-reviewed row no longer matches that filter
  // and leaving it visible would contradict the filter it's supposedly
  // narrowed to.
  const handleReviewed = (updated: Screening) => {
    setScreenings((prev) => {
      if (!prev) return prev;
      if (statusFilter === "awaiting") {
        return prev.filter((s) => s.id !== updated.id);
      }
      return prev.map((s) =>
        s.id === updated.id ? { ...s, reviewedAt: updated.reviewedAt, reviewedBy: updated.reviewedBy } : s,
      );
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-heading-page font-bold text-ink">Screenings</h1>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-3" aria-hidden="true" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by record, reference, or staff name"
            aria-label="Search screenings"
            className="w-full rounded-control border border-line bg-raised py-2 pl-9 pr-3 text-small text-ink placeholder:text-ink-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
          />
        </div>

        <div aria-label="Filter by status" className="inline-flex gap-1 rounded-control bg-raised p-1">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              aria-pressed={statusFilter === option.value}
              onClick={() => setStatusFilter(option.value)}
              className={`rounded-control px-3 py-1.5 text-small transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig ${
                statusFilter === option.value ? "bg-sig-dim text-sig" : "text-ink-2 hover:text-ink"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <div className="card-surface p-5">
        {error ? (
          <LoadFailure onRetry={() => setReloadToken((t) => t + 1)} />
        ) : !screenings ? (
          <div className="flex flex-col gap-2" aria-hidden="true">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="h-12 w-full animate-pulse rounded-[2px] bg-raised" />
            ))}
          </div>
        ) : screenings.length === 0 && isUnfiltered ? (
          <div className="flex flex-col items-center justify-center gap-3 py-14 text-center">
            <p className="text-body text-ink-2">No screenings yet.</p>
            <Button onClick={() => navigate("/input")}>Run a screening</Button>
          </div>
        ) : screenings.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-1 py-14 text-center">
            <p className="text-body text-ink-2">No screenings match that.</p>
            <p className="text-hint text-ink-3">Try a shorter search, or clear the filter.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-small">
              <thead>
                {/* 2026-09-01: pb-2 alone left zero horizontal gap between
                    adjacent <th> cells -- harmless wherever a column's own
                    body content (IndicatorBand, a Chip) is wide enough to
                    force the table's auto layout apart regardless, but
                    Confidence and Status both render short, narrow content
                    (ConfidenceMeter with label="" is just "Moderate"; a
                    Chip is a few characters), so nothing forced a gap
                    between those two specifically -- rendered as
                    "ConfidenceStatus" with no space. pr-4 on every header
                    guarantees a minimum gap regardless of what's under any
                    given column; checked all eight pairs at 1440/1024/390. */}
                <tr className="border-b border-line-soft text-hint text-ink-3">
                  <th className="pb-2 pr-4 font-normal">Reference</th>
                  <th className="pb-2 pr-4 font-normal">Submitted by</th>
                  <th className="pb-2 pr-4 font-normal">Result</th>
                  <th className="pb-2 pr-4 font-normal">Indicator</th>
                  <th className="pb-2 pr-4 font-normal">Confidence</th>
                  <th className="pb-2 pr-4 font-normal">Status</th>
                  <th className="pb-2 pr-4 font-normal">Observations</th>
                  <th className="pb-2 font-normal">Submitted</th>
                </tr>
              </thead>
              <tbody>
                {screenings.map((screening) => {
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
                      <td className="py-3 pr-4">
                        <div className="flex flex-col">
                          <span className="font-mono text-hint text-ink-3">{screening.id.slice(0, 8)}</span>
                          <span className="text-ink">{screening.reference}</span>
                        </div>
                      </td>
                      <td className="py-3 pr-4 text-ink-2">{screening.createdByName}</td>
                      <td className="py-3 pr-4">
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
                      {/* 2026-09-01: pr-4 added to every data cell below,
                          matching the header row fix above -- the header fix
                          alone wasn't enough. At 390px specifically, the
                          Indicator column's IndicatorBand (fixed-width bars
                          + a flex-laid-out number, not wrappable text) got
                          squeezed by the table's auto layout until its own
                          content overflowed into Confidence's column,
                          rendering as "55Moderate"/"70High" with zero visible
                          gap -- a body-row instance of the same "nothing
                          guarantees a minimum gap between columns" root
                          cause as the header collision, just needing a
                          tighter column squeeze to actually show up.
                          Confirmed fixed at 390px in an isolated
                          reproduction before applying here. */}
                      <td className="py-3 pr-4">
                        <IndicatorBand score={screening.score} verdict={screening.verdict} />
                      </td>
                      <td className="py-3 pr-4">
                        <ConfidenceMeter value={screening.confidence} label="" />
                      </td>
                      <td className="py-3 pr-4">
                        {screening.reviewedAt ? (
                          // neutral, not pulse -- "reviewed" is a settled
                          // state, not a "good" one, per docs/progress.md.
                          <Chip tone="neutral">Reviewed</Chip>
                        ) : (
                          <Chip tone="sig">Awaiting</Chip>
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        {/* 2026-09-01: was unclamped -- deliberately so at
                            first, to see how real observation text actually
                            behaves in a table cell (this is where the
                            ~400-char seed row and the three-observations
                            seed row were built specifically to check that).
                            Confirmed the answer: badly -- one cell forced a
                            ~500px row height while every other column sat
                            nearly empty. The drawer this row already opens
                            shows every observation in full, so a second
                            place to read them in full (a popup) would just
                            be a redundant, nested click target -- this is a
                            preview only. First observation, clamped to two
                            lines; "+N more" (styled as ink-3 metadata, not
                            a link, since it isn't independently clickable --
                            the row it's in already opens the drawer) covers
                            the rest. max-w-[220px] on the wrapper, not just
                            the <td>, since max-width on a table cell isn't
                            reliably what constrains column width under auto
                            layout -- a div is. */}
                        {screening.observations.length > 0 ? (
                          <div className="max-w-[220px] text-ink-2">
                            <p className="line-clamp-2">{screening.observations[0]}</p>
                            {screening.observations.length > 1 && (
                              <p className="mt-0.5 text-hint text-ink-3">
                                +{screening.observations.length - 1} more
                              </p>
                            )}
                          </div>
                        ) : (
                          <span className="text-ink-3">None noted.</span>
                        )}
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

      <ScreeningDrawer
        screeningId={openScreeningId}
        onClose={() => setOpenScreeningId(null)}
        onReviewed={handleReviewed}
      />
    </div>
  );
}
