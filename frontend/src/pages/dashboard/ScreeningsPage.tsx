import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import { Button } from "../../components/common/Button";
import { ScreeningDrawer } from "../../components/dashboard/ScreeningDrawer";
import { Chip } from "../../components/shared/Chip";
import { ConfidenceMeter } from "../../components/shared/ConfidenceMeter";
import { IndicatorBand } from "../../components/shared/IndicatorBand";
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
          <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
            <p className="text-body text-ink-2">Couldn't load this.</p>
            <Button variant="ghost" onClick={() => setReloadToken((t) => t + 1)}>
              Try again
            </Button>
          </div>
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
                <tr className="border-b border-line-soft text-hint text-ink-3">
                  <th className="pb-2 font-normal">Reference</th>
                  <th className="pb-2 font-normal">Submitted by</th>
                  <th className="pb-2 font-normal">Result</th>
                  <th className="pb-2 font-normal">Indicator</th>
                  <th className="pb-2 font-normal">Confidence</th>
                  <th className="pb-2 font-normal">Status</th>
                  <th className="pb-2 font-normal">Observations</th>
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
                      <td className="py-3">
                        <div className="flex flex-col">
                          <span className="font-mono text-hint text-ink-3">{screening.id.slice(0, 8)}</span>
                          <span className="text-ink">{screening.reference}</span>
                        </div>
                      </td>
                      <td className="py-3 text-ink-2">{screening.createdByName}</td>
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
                      <td className="py-3">
                        {screening.reviewedAt ? (
                          // neutral, not pulse -- "reviewed" is a settled
                          // state, not a "good" one, per docs/progress.md.
                          <Chip tone="neutral">Reviewed</Chip>
                        ) : (
                          <Chip tone="sig">Awaiting</Chip>
                        )}
                      </td>
                      <td className="max-w-xs py-3">
                        {/* Deliberately not truncated -- the point of this
                            column right now is to see how real observation
                            text actually behaves in a table cell (a single
                            ~400-character entry vs. three shorter ones),
                            not to make every row a uniform height. Wraps
                            within max-w-xs; the row grows to fit. */}
                        {screening.observations.length > 0 ? (
                          <div className="flex flex-col gap-1 text-ink-2">
                            {screening.observations.map((observation, i) => (
                              <p key={i}>{observation}</p>
                            ))}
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
