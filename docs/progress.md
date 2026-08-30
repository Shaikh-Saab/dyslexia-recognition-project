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

## 2026-08-30 — Colour may signal "needs attention", never "good" or "bad"

**Decision**: anywhere this app uses colour to represent a status (an
account's state, a screening's review state, a sample-quality problem --
not just a screening verdict), that colour may only ever mean "this needs
your attention." It may never mean "this is good" or "this is bad." A
state that doesn't need attention gets no colour at all, not a second,
"positive" colour.

**Why this is a rule and not a one-off fix**: the written Hard Constraint
("No red or green appears anywhere in result presentation") is scoped to
screening verdicts -- the risk-level output shown to a practitioner about a
child. It does not, by its letter, cover an account-status chip like
ACTIVE/PENDING/DISABLED, which isn't a result. But the reasoning behind
that constraint is broader than its literal scope: this app has gone out
of its way everywhere else (`ConfidenceMeter`'s rewrite away from a
percentage bar, `IndicatorBand` replacing a gauge, `RiskLevelBadge`'s
permanently-neutral verdict badges) to stop colour from carrying a
judgment. `StaffPage`'s status chip briefly violated that spirit without
violating the letter: ACTIVE rendered in `--color-pulse` (`#6fc7be`, a teal
that reads as green at chip size) sitting next to PENDING in blue was a
traffic light regardless of whether "account status" technically counts as
"a result." `ScreeningsPage`'s "Reviewed" chip had the identical shape --
pulse/green for the settled state, sig/blue for the one needing action.
Neither was a deliberate colour choice; both came from picking a `Chip`
tone by its semantic label ("completion") without checking what hue it
actually rendered as, or asking whether a resting status value should ever
get a "positive" colour at all. Once you've built a whole design system
around colour never being a verdict, an accidental exception reads as a
choice to anyone who notices it later -- so this is written down as a rule
precisely so it doesn't recur the next time someone (including a future
version of the assistant) reaches for a tone by its label instead of its
actual rendered colour and meaning.

**What the code actually does now**: `Chip`'s tone vocabulary
(`frontend/src/components/shared/Chip.tsx`) is `sig` (an accent colour,
reserved for "needs attention" -- a pending account, an open/unreviewed
screening, i.e. `queue.length` on Overview), `flag` (a second accent,
reserved for sample-quality problems specifically -- never a verdict or
anything about the child, per the pre-existing Hard Constraint), and two
colourless tones for anything that doesn't need attention: `neutral`
(filled, for the ordinary/settled case -- an active account, a reviewed
screening) and `ghost` (outlined, for a de-emphasized case that still
needs to read as visually distinct from `neutral` -- a disabled account).
`neutral` vs `ghost` are told apart by weight (filled vs outlined), not
hue, on purpose: inventing a second colour to distinguish two non-
attention-needing states would just relocate the traffic-light problem
rather than remove it. `pulse` (the actual teal/green token) is reserved
for genuinely live or in-progress signals -- the model-ready dot, an
animation actually running -- never a resting status value, no matter how
positive that value sounds. Any new status chip added anywhere in this
app, including the detail drawer, must be chosen against this vocabulary
by what it actually renders as, not by what its label sounds like it
should mean.
