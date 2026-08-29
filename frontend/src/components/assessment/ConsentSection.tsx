import { useState } from "react";
import { Button } from "../common/Button";

interface ConsentSectionProps {
  ctaLabel: string;
  onSubmit: () => void;
}

// The single source of the consent copy and checkbox -- rendered by both
// LandingPage (before /input) and RequireConsent (inline at /input, for a
// visitor who reaches it without going through the landing page first --
// e.g. from the dashboard). Never fork this text: two copies of the same
// consent/disclaimer language are exactly how they end up saying two
// different things once one is edited and the other isn't. See
// docs/progress.md for why this stays a fresh, per-screening checkbox
// rather than a stored/expiring consent record.
//
// Owns its own checked state -- the only thing either consumer needs is
// "the box was checked and the button was pressed" (onSubmit), not the
// intermediate checkbox state itself.
export function ConsentSection({ ctaLabel, onSubmit }: ConsentSectionProps) {
  const [checked, setChecked] = useState(false);

  return (
    <div className="rounded-2xl border border-border bg-surface-elevated/80 p-8 backdrop-blur-md">
      <h2 className="text-2xl font-bold text-text-primary">Before you continue</h2>
      <div className="mt-4 space-y-3 rounded-lg border border-line bg-raised p-4 text-sm text-ink-2">
        <p>
          This tool provides an <strong>AI-generated preliminary risk screening</strong>, based on handwriting
          and/or writing-sample patterns. It is <strong>not a medical or clinical diagnosis</strong>.
        </p>
        <p>
          Results should be treated as an early indicator only. Please consult a qualified educational psychologist
          or medical professional for a formal evaluation.
        </p>
        <p>
          Uploaded samples are processed in memory to generate your result and are <strong>not stored</strong> by
          default.
        </p>
      </div>
      <label className="mt-6 flex items-start gap-2 text-sm text-text-secondary">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
          className="mt-1 h-5 w-5 rounded border-border bg-surface text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        />
        I understand this is not a diagnosis, and I consent to submitting a sample for AI-based screening.
      </label>
      <Button className="mt-6 self-start" disabled={!checked} onClick={onSubmit}>
        {ctaLabel}
      </Button>
      {!checked && <p className="mt-2 text-xs text-text-muted">Check the box above to enable the {ctaLabel} button.</p>}
    </div>
  );
}
