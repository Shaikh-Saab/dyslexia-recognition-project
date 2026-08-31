import { useCallback, useEffect, useState } from "react";

// One hook, every independently-failing dashboard read -- Overview's four
// cards, Sidebar's two counts, Settings' model chip. Each of these used to
// hand-roll its own fetch effect, and dashboardData.ts's read functions
// used to swallow a real error into an empty/zero value, so every one of
// them rendered a genuine failure identically to a genuine empty state.
// This hook gives every caller the same three-way loading/empty/failed
// shape (loading: data === null && !error; empty: data has its own
// zero-length/zero-value meaning, decided by the caller, same as before;
// failed: error === true) plus cancel-on-cleanup and a stable retry, for
// free, rather than each surface reimplementing (or forgetting to
// reimplement) the same thing.
//
// `fetcher` must be a stable reference -- every real caller here is a
// plain top-level function from dashboardData.ts (getOverviewStats,
// getReviewQueue, ...), never a fresh closure, so it's deliberately NOT in
// the effect's own dependency array (matching the same
// exhaustive-deps-disabled pattern already used in ScreeningsPage's own
// fetch effect, for the same reason).
export function useDashboardResource<T>(fetcher: (signal: AbortSignal) => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    fetcher(controller.signal)
      .then((result) => setData(result))
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setError(true);
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadToken]);

  const retry = useCallback(() => setReloadToken((t) => t + 1), []);

  // Exposed for optimistic local updates after a related action succeeds
  // (e.g. Overview's review queue removing a row once mark_reviewed()
  // actually succeeds) -- not every caller needs this, but it costs
  // nothing to expose and saves a second, parallel piece of state.
  return { data, setData, error, retry } as const;
}
