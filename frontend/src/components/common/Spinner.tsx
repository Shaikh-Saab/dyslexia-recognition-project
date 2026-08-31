// Unlike LiveDot/TopBar's pulsing "live" dots (which explicitly omit
// animate-pulse in JS under reduced motion, rendering a static dot
// instead), this doesn't need its own usePrefersReducedMotion() check --
// index.css's reduced-motion media query specifically slows .animate-spin
// (3s instead of the default 1s) rather than freezing it. A spinner is a
// functional liveness signal, not decoration: this is the only indication
// a request that can take up to 90 seconds is still running, and a frozen
// ring reads as a crashed process, not calm motion. See index.css's
// 2026-08-31 comment for the full reasoning.
export function Spinner() {
  return (
    <div
      className="h-10 w-10 animate-spin rounded-full border-4 border-sig/20 border-t-sig"
      role="status"
      aria-label="Loading"
    />
  );
}
