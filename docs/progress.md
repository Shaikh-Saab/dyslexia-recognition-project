# Progress & decisions log

Decisions that aren't obvious from the code alone, recorded here so they
survive between sessions and don't get quietly "simplified" away by someone
who wasn't in the room for the reasoning.

## 2026-08-27 — Screening consent stays per-submission, never persisted or given an expiry

**Decision**: consent to AI screening ("I understand this is not a
diagnosis, and I consent to submitting a sample for AI-based screening")
stays a fresh, in-memory, per-screening acknowledgment. It is not stored in
the database against a user, and it must never be given an expiry window
("valid for 30 days" or similar).

**Why this isn't just an implementation detail**: "I consent to submitting
*this* sample, right now" and "my consent from N days ago is still
considered valid" are different claims, not two ways of writing the same
thing. Only the first is honest about what's actually happening at the
moment of submission -- a specific, different child's handwriting, sent to
a third-party AI service (Gemini), on this occasion. A persisted consent
record with an expiry would let a real, separate act -- submitting *this*
child's sample -- ride on an acknowledgment the staff member gave in a
completely different context, possibly about a different child, weeks
earlier. That is a reduction in what the tool can honestly claim about
consent, not a UX simplification, and it should be treated as a regression
if anyone proposes it -- including a future version of the assistant
working on this codebase.

**What the code actually does, and why it already gets this right**:
`consentAcknowledged` lives in `AssessmentContext` (`frontend/src/context/
AssessmentContext.tsx`) as plain in-memory `useState`, not persisted
anywhere. That provider is mounted only around `AppShell`'s routes (`/`,
`/input`, `/analysis`, `/results`, ...) -- navigating to `/dashboard` or
`/sign-in` unmounts it entirely, and it remounts fresh (`consentAcknowledged
= false`) on return. `reset()` (called by `ResultsPage`'s "start over")
already clears it between screenings even within one continuous session
that never leaves those routes. None of this is incidental -- it is the
existing, deliberate shape of "consent per screening episode," and it
should be preserved exactly when touching this code, not "cleaned up" into
something that persists across sessions or submissions.

**Where the UI decision landed**: the consent copy and checkbox exist in
exactly one place, `frontend/src/components/assessment/ConsentSection.tsx`.
It is rendered by both `LandingPage` (the public entry point) and
`RequireConsent` (`frontend/src/App.tsx`), which renders it inline at
`/input` instead of redirecting to `/` when consent hasn't been given yet --
needed because a signed-in dashboard user clicking "Run a screening" has no
reason to be sent to the public marketing page to find a checkbox. Both
call sites end by calling the same `setConsentAcknowledged(true)` from
`AssessmentContext`, so the lifecycle above is identical regardless of
which one the visitor went through. If this component is ever duplicated
instead of shared, or if the acknowledgment is moved out of
`AssessmentContext` into something with its own lifecycle, stop and
reconsider against this entry first.
