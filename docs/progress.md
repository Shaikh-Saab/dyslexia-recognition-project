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

## 2026-08-31 — Screening writes happen in the browser; the tamper gap this accepts is deliberate, not overlooked

**Decision**: when the assessment flow persists a screening (step 13), the
insert happens client-side, using the signed-in staff member's own
Supabase session -- not server-side from FastAPI. This was a real choice
between two options, not the only way to do it, and the trade-off it
accepts needs to be on record because it will be asked about.

**Why the browser, not FastAPI**: FastAPI has zero session/identity context
today -- `postVision()`/`postCombined()` (frontend/src/api/client.ts) send
no auth header at all, so it doesn't know who is calling or which school
they belong to. Writing server-side would mean either forwarding the
Supabase JWT to FastAPI and verifying it there (new middleware, a new
dependency, new surface area, just to reconstruct what the browser's
session already provides), or trusting a frontend-supplied user/school id
in the request body, which is strictly worse than RLS since nothing would
stop a client from lying about it. The browser path reuses the same
authenticated client and the same tested RLS policy
(`screenings_insert_own_school`) every other dashboard write already goes
through.

**The accepted limitation, stated plainly**: RLS constrains *who* can
write and *for which school* -- it cannot and does not constrain *what*
gets written. `screenings_insert_own_school`'s `with_check` verifies
`school_id = current_school_id()` and `created_by = auth.uid()`; it says
nothing about whether `verdict`/`score`/`observations` actually match what
the model returned. A client could, in principle, alter the response in
the browser before it's saved -- inserting a fabricated result about a
real pupil under a real reference code. Closing that gap for real would
require the write to happen somewhere the client can't touch it (i.e.
server-side, with a service-role key that bypasses RLS project-wide, not
just for this one table). That credential is a materially bigger risk
(project-wide RLS bypass, plus a new secret to provision, rotate, and
protect in an app that currently has no secrets-management practice at
all beyond `.env` files) than the tampering scenario it would close, for a
single-school pilot tool. Accepted as the right trade-off for now, not
missed -- if this tool's deployment shape changes (multiple schools with
adversarial incentives toward each other, or any context where a
falsified screening result has higher stakes than it does today), this
decision should be the first thing revisited.

## 2026-08-31 — The CNN/text assessment pathway is deliberately not persisted

**Decision**: only the Gemini vision pathway's results (`/assess/vision`,
`LLMVisionAssessment`) are written to `public.screenings`. The CNN/text/
combined pathway (`/assess/combined`, `CombinedAssessmentResponse`) is not
persisted anywhere, on purpose -- this is not an oversight to "finish
later" by whoever next touches this code.

**Why it can't just be mapped the same way**: `CombinedAssessmentResponse`
is a genuinely different shape, not a relabelling of the same fields.
`confidence` is a raw float with no low/moderate/high category (`screenings.
confidence` has a check constraint on exactly those three values);
`risk_level` has no `insufficient_evidence` option; there is no
`observations`, `limitations`, or `possible_indicators` anywhere in the
response; and its `indicators: IndicatorDetail[]` (name/value/contribution/
description, see frontend/src/types/assessment.ts) doesn't correspond to
anything `screenings` has a column for. Persisting it honestly would mean
first designing a real float-to-category bucketing scheme for confidence
and deciding what, if anything, `possible_indicators` should contain for a
pathway that never generates that concept -- both real product decisions,
not implementation details to improvise inside an unrelated migration.
Until that design work happens deliberately, a screening created through
the CNN/text pathway simply isn't recorded in the dashboard at all -- the
practitioner still sees their full result on `/results`, it just never
reaches the Screenings page or the Review queue.

## 2026-08-31 — The Analysis modal's five-step pipeline is cut; the real spinner stays and gets improved instead

**Decision**: the original spec's "Analysis modal" describes a five-step
vertical timeline ("Reading sample", "Checking image quality", "Segmenting
letterforms", "Comparing against year-group range", "Assembling
observations") that advances as a real submission is analysed, plus the
first real observation typing out character by character once the result
returns. This is deliberately **not built**, and should not be picked up
as a leftover spec item later -- it was cut on purpose, not missed.

**Why**: the backend does not have five stages to report. `/analysis`
makes exactly one API call (`postVision()` or `postCombined()` in
`frontend/src/api/client.ts`) and waits for one response; there is no
server-side signal for "now segmenting letterforms" versus "now comparing
against year-group range" -- those five labels don't correspond to
anything the backend actually does in that shape. Animating them on a
fixed timer regardless would mean narrating work that isn't happening,
exactly the kind of fabricated-progress pattern this project has
consistently refused elsewhere (no invented chart values, no synthetic
confidence buckets for a pathway that doesn't produce them -- see the
CNN/text entry above). A five-step timeline that always completes on a
timer, disconnected from whether the request has actually returned, is a
lie about the tool's own internals, not an interface nicety.

**What stays, and what's changing instead**: the existing single real
spinner (`AnalysisPage.tsx`) is honest -- one call, one wait, one visible
state -- and stays exactly that shape. What's being improved is how well
that one honest wait state communicates during a genuinely long request:
a real elapsed-time indicator (not a fabricated progress percentage), copy
that describes what's actually happening rather than implying discrete
sub-steps, and a real timeout with retry on the analysis call itself,
which currently has none (`waitForBackendReady()` already times out at
180s for the separate server-startup wait; `postVision()`/`postCombined()`
do not time out at all). Proposed 2026-08-31, implementation to follow
once confirmed.

## 2026-08-31 — `--color-ink-3` on `--color-sig-dim` is a known-unsafe token pairing

**Decision**: don't pair `text-ink-3` with `bg-sig-dim`. Measured contrast
is 3.66:1 -- below the 4.5:1 body-text threshold (it clears the 3.0 floor
for large text/UI components only). This is not a defect in anything
currently built: grepped `Chip.tsx`, `Sidebar.tsx`, and everywhere else
`sig-dim` backs text, and nothing pairs it with `ink-3` today -- every
current use of `sig-dim` as a background pairs it with `text-sig` (4.61:1,
fixed alongside `text-ink-3` itself in the 2026-08-31 token pass below) or
`text-ink` (11.33:1). This entry exists so it stays that way: `ink-3` reads
as a safe default against every *flat* surface token (`base`/`surface`/
`raised`, all >=4.51:1 as of the same pass), which makes it easy to assume
it's safe against any dim/tinted background too. It isn't -- `sig-dim` is
darker than those three, and `ink-3`'s new lightness was tuned against the
surfaces it's actually used on, not against every token in the palette.

**Why it wasn't just fixed instead**: darkening `sig-dim` further (to bring
`ink-3` up to 4.5:1 against it) would overshoot what `text-sig` on the same
background needs, and lightening `ink-3` further to compensate would start
closing the gap with `--color-ink-2` (7.35:1 on `raised`) that the
2026-08-31 contrast pass deliberately preserved so the text hierarchy
(ink > ink-2 > ink-3) stays legible as a hierarchy, not just individually
AA-compliant. Fixing a pairing nothing uses would trade a real, checked
property (the hierarchy) for a hypothetical one. If a future component
does need `ink-3` text on a `sig-dim` background, treat it as a new
constraint to solve then -- likely a one-off darker text color for that
spot, not another global token change.
