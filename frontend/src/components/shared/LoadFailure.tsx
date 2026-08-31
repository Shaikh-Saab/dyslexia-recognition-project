import { Button } from "../common/Button";

// The one "Couldn't load this / Try again" treatment for every dashboard
// surface that reads from Supabase -- Staff and Screenings had it inline,
// duplicated; Overview's four cards and Settings' model card need the
// exact same thing, not a sixth slightly-different variant. Sidebar's two
// nav counts do NOT use this (no room for a retry button in a nav item) --
// see Sidebar.tsx's own inline treatment for that narrower case.
export function LoadFailure({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
      <p className="text-body text-ink-2">Couldn't load this.</p>
      <Button variant="ghost" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
