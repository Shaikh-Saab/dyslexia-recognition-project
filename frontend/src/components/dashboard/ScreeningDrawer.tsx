import { useEffect, useRef, useState } from "react";
import { Button } from "../common/Button";
import { ResultCard, type ResultCardData } from "../shared/ResultCard";
import { usePrefersReducedMotion } from "../../hooks/usePrefersReducedMotion";
import { getScreening, markReviewed, type Screening, type ScreeningWithSubmitter } from "../../lib/dashboardData";

// Placeholder passed to ResultCard's own loading skeleton -- that branch
// never reads `data` (it returns before touching it), so this only exists
// to satisfy the required prop without inventing a second loading UI here.
const LOADING_PLACEHOLDER: ResultCardData = {
  id: "",
  reference: "",
  verdict: "insufficient_evidence",
  score: 0,
  confidence: "low",
  inputs: [],
  flags: [],
  observations: [],
  limitations: [],
  reviewedAt: null,
  createdAt: new Date().toISOString(),
  submittedByName: "",
};

function toResultCardData(screening: ScreeningWithSubmitter): ResultCardData {
  return {
    id: screening.id,
    reference: screening.reference,
    verdict: screening.verdict,
    score: screening.score,
    confidence: screening.confidence,
    inputs: screening.inputs,
    flags: screening.flags,
    observations: screening.observations,
    limitations: screening.limitations,
    reviewedAt: screening.reviewedAt,
    createdAt: screening.createdAt,
    submittedByName: screening.createdByName,
  };
}

interface ScreeningDrawerProps {
  // null means closed. Opening/closing is driven entirely by this prop
  // rather than the drawer's own state, so Overview and Screenings can
  // each own "which row is open" without the drawer caring which page
  // it's rendered from.
  screeningId: string | null;
  onClose: () => void;
  // Fired once mark_reviewed() actually succeeds, so the page that opened
  // this row can update its own list (Overview drops the row from the
  // queue; Screenings flips its Status chip in place) without a page
  // reload.
  onReviewed: (updated: Screening) => void;
}

export function ScreeningDrawer({ screeningId, onClose, onReviewed }: ScreeningDrawerProps) {
  const [data, setData] = useState<ScreeningWithSubmitter | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [marking, setMarking] = useState(false);
  // 2026-08-31: handleMarkReviewed used to do `if (!updated) return;` here
  // -- the same swallowed-error shape flagged project-wide this same day.
  // A failed mark-as-reviewed looked identical to a slow-but-successful
  // one: "Marking…" just reverted to "Mark as reviewed" with no
  // indication it hadn't actually worked.
  const [markError, setMarkError] = useState<string | null>(null);
  const [entered, setEntered] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const prefersReducedMotion = usePrefersReducedMotion();

  // Data fetch -- always via getScreening() (get_screening() under the
  // hood), never reused from whatever row triggered this, per the explicit
  // requirement that provenance comes from that RLS-safe join and not from
  // a name passed down from a list row.
  useEffect(() => {
    if (!screeningId) return;
    let cancelled = false;
    setData(null);
    setLoadFailed(false);
    getScreening(screeningId).then((result) => {
      if (cancelled) return;
      if (!result) setLoadFailed(true);
      else setData(result);
    });
    return () => {
      cancelled = true;
    };
  }, [screeningId]);

  // Focus moves into the drawer on open, and back to whatever triggered it
  // on close. The triggering row is whatever document.activeElement
  // already is at the moment this effect runs -- both pages make their
  // rows keyboard-focusable (tabIndex=0) and clicking a tabIndex=0 element
  // focuses it natively, so this doesn't need the pages to pass a ref down
  // themselves.
  useEffect(() => {
    if (!screeningId) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    panelRef.current?.focus();
    return () => {
      previouslyFocused?.focus?.();
    };
  }, [screeningId]);

  // Slide-28px + fade over 280ms on open, skipped entirely under reduced
  // motion (Phase 8). No matching exit animation -- not asked for here,
  // and every other conditionally-rendered overlay in this codebase
  // (StaffManageDialog) closes the same way.
  useEffect(() => {
    if (!screeningId) {
      setEntered(false);
      return;
    }
    if (prefersReducedMotion) {
      setEntered(true);
      return;
    }
    const raf = requestAnimationFrame(() => setEntered(true));
    return () => cancelAnimationFrame(raf);
  }, [screeningId, prefersReducedMotion]);

  // Escape closes; Tab/Shift+Tab is trapped inside the panel. Without the
  // trap, tabbing past the last control (or back past the first) lands on
  // whatever's behind the overlay -- the underlying table is still live in
  // the DOM, just visually covered, so a keyboard user could reach and
  // activate rows/buttons they can't see. Queried fresh on every keypress
  // rather than cached once, since the panel's content genuinely changes
  // (loading skeleton -> loaded ResultCard with its own action buttons, or
  // the load-failed card's single "Close" button) and a stale element list
  // would silently stop trapping correctly after that swap.
  useEffect(() => {
    if (!screeningId) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if (e.key !== "Tab") return;
      const panel = panelRef.current;
      if (!panel) return;
      const focusable = Array.from(
        panel.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((el) => el.offsetParent !== null);
      if (focusable.length === 0) {
        e.preventDefault();
        panel.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [screeningId, onClose]);

  if (!screeningId) return null;

  const handleMarkReviewed = async () => {
    if (!data) return;
    setMarking(true);
    setMarkError(null);
    const updated = await markReviewed(data.id);
    setMarking(false);
    if (!updated) {
      setMarkError("Couldn't mark this as reviewed. Try again.");
      return;
    }
    setData((prev) => (prev ? { ...prev, reviewedAt: updated.reviewedAt, reviewedBy: updated.reviewedBy } : prev));
    onReviewed(updated);
  };

  return (
    <div
      className={`fixed inset-0 z-50 flex justify-end bg-base/70 backdrop-blur-sm transition-opacity duration-[280ms] ${
        entered ? "opacity-100" : "opacity-0"
      }`}
      onClick={onClose}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={data ? `${data.reference} result` : "Screening result"}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className={`h-full w-full max-w-[580px] overflow-y-auto bg-base p-6 outline-none transition-[transform,opacity] duration-[280ms] ${
          entered ? "translate-x-0 opacity-100" : "translate-x-[28px] opacity-0"
        }`}
      >
        <div className="mb-4 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-control px-2 py-1 text-heading-section text-ink-3 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
          >
            ×
          </button>
        </div>

        {loadFailed ? (
          <div className="card-surface flex flex-col items-center justify-center gap-2 p-12 text-center">
            <p className="text-body text-ink-2">Couldn't load this.</p>
            <Button variant="ghost" onClick={onClose}>
              Close
            </Button>
          </div>
        ) : !data ? (
          <ResultCard data={LOADING_PLACEHOLDER} loading />
        ) : (
          <ResultCard
            data={toResultCardData(data)}
            actions={
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap gap-2">
                  <Button onClick={handleMarkReviewed} disabled={Boolean(data.reviewedAt) || marking}>
                    {data.reviewedAt ? "Already reviewed" : marking ? "Marking…" : "Mark as reviewed"}
                  </Button>
                  {/* Explicitly allowed as non-functional stubs in this task
                      (Phase 6's Detail drawer spec). */}
                  <Button variant="ghost" disabled title="Not implemented in this task">
                    Export as PDF
                  </Button>
                  <Button variant="ghost" disabled title="Not implemented in this task">
                    Add a note
                  </Button>
                </div>
                {markError && <p className="text-hint text-flag">{markError}</p>}
              </div>
            }
          />
        )}
      </div>
    </div>
  );
}
