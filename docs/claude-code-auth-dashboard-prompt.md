# Claude Code prompt — ERAS auth + practitioner dashboard

**How to use this file**

1. Copy `screening-dashboard-v3.jsx` into your repo at `reference/screening-dashboard-v3.jsx`. Do not import it — it is a specification, not a component.
2. Copy everything inside the fenced block below and paste it into Claude Code.
3. Replace `<<<REFERENCE_PATH>>>` with the actual path where you saved the reference file.
4. Answer the discovery questions before letting it write anything.

---

````
# TASK

Refactor this project to add a dark-mode authentication flow and a practitioner
dashboard, and restyle the existing public pages onto the same design system.

A complete visual and behavioural reference implementation exists in this repo at:

  C:\Suhayb PC\Dylexia_Recognition_Project\frontend\reference\screening-dashboard-v3.jsx

That file is a SPECIFICATION. Read it in full before writing anything. Do not
import it, do not copy it wholesale into the app, and do not treat it as a
component library. It is a single-file demo using inline styles and an injected
stylesheet. Your job is to reimplement its design, layout, motion and copy
using THIS project's actual conventions — its router, its component structure,
its styling approach, its state management.

Use the UI/UX pro max skill for all visual decisions in this task.

# PHASE 0 — DISCOVERY (do this first, write no code)

Report back with:

1. Framework and version. Next.js App Router, Next.js Pages Router, Vite +
   React, or something else. Quote the relevant lines of package.json.
2. Styling approach currently in use. Tailwind, CSS Modules, styled-components,
   plain CSS. If Tailwind, report the config and whether a theme is customised.
3. Existing route/page files and their paths.
4. Where the Gemini call lives — file path and whether it runs on the server or
   in the browser.
5. Whether any auth library is already installed.
6. Whether the existing hero/background component renders and where it is
   imported. Report its file path.
7. Existing type definitions or interfaces for the assessment result shape.

Then propose a file plan — every file you intend to create or modify, one line
each — and STOP. Wait for approval before Phase 1.

If any answer is "I could not find it", say so plainly. Do not guess.

# HARD CONSTRAINTS

These are not negotiable. Violating any one of them means the work is wrong.

1. DO NOT MODIFY the model/API layer. The Gemini call, the prompt sent to it,
   the response parsing, and the result schema are out of scope. This task is
   presentation only. If the dashboard needs data the API does not return, mock
   it at the UI boundary and leave a `// TODO: wire to API` comment. Do not
   change the API to suit the UI.

2. NO RED, NO GREEN, ANYWHERE IN RESULT PRESENTATION. A screening tool that
   shows a red badge alarms a parent about something that is not a diagnosis. A
   green badge implies an all-clear the tool cannot give. Verdicts are stated in
   words only. The single permitted warm colour is amber (#C2974E) and it is
   reserved for SAMPLE QUALITY problems — bad photo, no handwriting found —
   which are facts about the image, never about the child.

3. NO SCORE GAUGES, DIALS, RINGS, OR PERCENTAGE CIRCLES. The score is
   uncalibrated and is not a probability. Render it as the ten-segment
   ascending bar defined below, paired with the raw integer in monospace. A
   confident-looking dial claims a calibration this system does not have.

4. LIMITATIONS GET EQUAL VISUAL WEIGHT TO OBSERVATIONS. Same heading style, same
   list style, same text size. Never a footnote, never smaller, never collapsed
   behind a disclosure.

5. THE NON-DIAGNOSTIC DISCLAIMER APPEARS ON EVERY SURFACE THAT SHOWS A RESULT.
   Full text is in the copy deck below. Do not paraphrase it, shorten it, or
   move it below the fold.

6. NO BRAIN IMAGERY, PUZZLE PIECES, MEDICAL CROSSES, WARNING TRIANGLES ON
   RESULTS, OR SAD-PERSON ILLUSTRATIONS. Dyslexia is a learning difference, not
   a mental illness. The visual language is network and signal, not pathology.

7. ALL MOTION MUST COLLAPSE UNDER `prefers-reduced-motion: reduce`. Not degrade
   — collapse to a correct static state. Content must never depend on an
   animation completing in order to become visible. See the motion section.

# PHASE 1 — DESIGN SYSTEM

Establish these as real tokens in whatever system this project uses: CSS custom
properties on a root class, Tailwind theme extension, or a tokens module.
Nothing downstream may hardcode a hex value.

## Colour

    --void       #06070A   full-bleed backdrop behind the auth screen
    --base       #0A0C10   page background
    --surface    #111419   cards, sidebar, drawer
    --raised     #181C22   buttons, chips, hover states
    --line       #262C34   visible borders
    --line-soft  #1C2129   hairline dividers

    --ink        #E8EBEF   primary text
    --ink-2      #A2ABB5   secondary text, body copy in cards
    --ink-3      #69727C   labels, metadata, hints

    --sig        #7B96D4   primary accent (periwinkle)
    --sig-dim    #2C3750   accent background fill
    --pulse      #6FC7BE   live/active accent (aqua)
    --pulse-dim  #1E3A38
    --flag       #C2974E   amber, sample-quality flags ONLY
    --flag-dim   #362D1C

The whole site converts to dark mode. Remove the existing light theme rather
than adding a toggle — a half-converted site is worse than either.

## Typography

Three families, loaded from Google Fonts:

    Display  Space Grotesk    600, 700   headings only
    Body     IBM Plex Sans    400, 450, 500, 600
    Data     IBM Plex Mono    400, 500, 600   scores, IDs, timestamps, labels

IBM Plex is chosen deliberately: its letterforms differentiate clearly between
characters that are commonly confused. On a dyslexia tool this is a
justification, not a preference. Do not substitute Inter or a system stack.

Scale: page heading 28px display / section heading 20px display / body 15px /
secondary 14px / small 13px / hint 12.5px. Line height 1.65 on body, 1.12 on
display.

The "eyebrow" label style recurs throughout: IBM Plex Mono, 10.5px, weight 500,
letter-spacing 0.16em, uppercase, colour `--ink-3`.

Never justify text. Never centre body copy longer than one line.

## Shape and depth

Cards 12px radius, controls 8px, chips 5px. Borders are 1px `--line-soft` on
cards and `--line` on interactive controls. Cards use
`background: rgba(17,20,25,.78)` with `backdrop-filter: blur(10px)` so the
ambient backdrop reads through them. No drop shadows except on the modal and
the account menu.

# PHASE 2 — ROUTES

Create these. Adapt the paths to whichever router this project uses.

    /                    public home. Existing hero and content, restyled onto
                         the dark system. Add a "Practitioner sign in" link in
                         the header.
    /assessment          existing input page, restyled. REQUIRES A SESSION.
    /result              existing result page, restyled, and updated to use the
                         new result components below.

## The primary call to action

There is now exactly ONE primary action across the whole product, labelled
"Run a screening". It replaces the existing "Start assessment" button on the
home page, and it is the same label used on the dashboard overview.

Both instances route to `/assessment`. Do not keep two differently-named buttons
that do the same thing.

Because screenings are now owned by a user and written to the database, the
assessment flow requires a session. A signed-out visitor who clicks "Run a
screening" goes to `/sign-in` with a return path, and lands on `/assessment`
after signing in.

The existing "Before you continue" consent section stays exactly where it is and
keeps its current copy. Consent to AI screening is a separate act from signing
in, and collapsing the two would be wrong. The consent checkbox still gates the
button.

Check the codebase for other links pointing at the old assessment entry point —
navigation, footer, the results page's "run another" action if one exists — and
update every one. Report the full list of files you changed.
    /sign-in             auth screen. Three states in one route: sign in,
                         request access, reset password.
    /dashboard           overview
    /dashboard/screenings
    /dashboard/staff     administrator role only
    /dashboard/settings

Everything under `/dashboard` requires a session. Unauthenticated visitors are
redirected to `/sign-in`. Everything above it stays public — a parent or teacher
must be able to run a screening without an account.

# PHASE 3 — AUTHENTICATION (SUPABASE)

Auth is real, backed by Supabase. Install `@supabase/supabase-js` and, if this
is a Next.js project, `@supabase/ssr`.

Environment variables. Read them from the existing `.env.local` if the keys are
already present; otherwise add them and tell me what to paste in:

    NEXT_PUBLIC_SUPABASE_URL          project URL, safe to expose
    NEXT_PUBLIC_SUPABASE_ANON_KEY     anon key, safe to expose, RLS protects it
    SUPABASE_SERVICE_ROLE_KEY         server only — NEVER referenced in any file
                                      that ships to the browser

Confirm `.env.local` is listed in `.gitignore` before writing anything to it.
If the service role key ever appears in a client component, that is a critical
bug — stop and report it.

Create two clients: a browser client for components, and a server client for
route handlers and server components. Do not create a client at module scope in
a shared file; create it per request on the server.

Sessions live in httpOnly cookies via the Supabase SSR helpers. Do not store
tokens in `localStorage`.

Wrap Supabase behind this interface so components never import the SDK directly:

    interface AuthProvider {
      signIn(email: string, password: string): Promise<Session>
      signUp(input: SignUpInput): Promise<Session>
      requestReset(email: string): Promise<void>
      signOut(): Promise<void>
      getSession(): Promise<Session | null>
    }

    interface Session {
      id: string
      name: string
      email: string
      role: 'Teacher' | 'Counsellor' | 'Administrator'
      schoolId: string
    }

`role` and `schoolId` are NOT Supabase auth fields. They live in a `profiles`
table keyed by the auth user id, defined in Phase 3B. `getSession` joins them.

Map Supabase's error codes to the human error strings in the copy deck. Never
surface a raw Supabase error message to the user — `invalid_credentials` becomes
"That email and password do not match an account."

Sign-up creates the auth user AND its profile row. If the profile insert fails,
the account is unusable, so do it in a Postgres function or a server action that
handles both, not two client calls.

New accounts are created with `status = 'pending'`. A pending user can sign in
but sees a holding screen instead of the dashboard, reading "Your account is
waiting for approval from an administrator." An administrator approves them from
the Staff accounts page. This is what the "Request access" wording promises, so
it has to be real.

Route protection is enforced in middleware (or the server-side equivalent),
reading the session from cookies. A client-side redirect is not access control.

## Auth screen layout

Full viewport, no app chrome. Horizontal split.

LEFT PANEL, 54% width. The ambient field canvas fills it edge to edge. Three
content blocks positioned with `justify-content: space-between`:
  - top: node icon + "Early Risk Assessment System", with "Practitioner
    console" beneath in the eyebrow style
  - middle, max-width 380px: display heading at 32px reading
    "A signal, not a verdict." — then the body paragraph from the copy deck —
    then a pulsing dot with "Model idle · gemini-3.5-flash"
  - bottom: eyebrow reading "Aligned with UN SDG 4 · Quality Education"

RIGHT PANEL, 46% width, `background: rgba(10,12,16,.55)` with
`backdrop-filter: blur(20px)`. Form column, max-width 376px, vertically centred.

Below 980px viewport width the left panel is hidden entirely and the form
panel goes full width. Do not try to stack them.

## Form states

SIGN IN — segmented two-tab control (Sign in / Request access), email field,
password field, submit button, "Forgot your password?" ghost button below, and
a dashed-border box listing the demo credentials.

REQUEST ACCESS — adds a full name field above email; adds a four-segment
password strength meter below the password field with the labels "Too short to
be useful." / "Add mixed case or a number." / "Acceptable." / "Strong."; adds a
three-button role selector (Teacher / Counsellor / Administrator) with the hint
"Administrators can manage staff accounts and export records."; adds a required
consent checkbox with the copy in the deck below.

RESET — email field only, submit, and a "Back to sign in" button. On submit,
replace the form with a confirmation card that does not reveal whether the
address exists.

Validation runs on submit, not on keystroke. Errors appear as a single amber
line beneath the form with a small alert icon. Enter submits from any field.
The submit button shows a spinner and the label "Working…" while pending.

Strength scoring: one point each for length ≥ 8, length ≥ 12, mixed case, and
containing a digit or symbol. Require 3 to proceed.

# PHASE 3B — DATABASE, ROW-LEVEL SECURITY, DATA LAYER

Every figure on every dashboard surface must come from the database, scoped to
the signed-in user. There is no seed data in the shipped application. The
records in the reference file exist only to show what a populated screen looks
like — do not port them into the app.

## Schema

Write this as a migration file, not as ad-hoc SQL run by hand.

    schools
      id            uuid pk default gen_random_uuid()
      name          text not null
      created_at    timestamptz default now()

    profiles
      id            uuid pk references auth.users(id) on delete cascade
      school_id     uuid not null references schools(id)
      full_name     text not null
      role          text not null check (role in
                      ('Teacher','Counsellor','Administrator'))
      status        text not null default 'pending'
                      check (status in ('pending','active','disabled'))
      last_active_at timestamptz
      created_at    timestamptz default now()

    screenings
      id            uuid pk default gen_random_uuid()
      school_id     uuid not null references schools(id)
      created_by    uuid not null references profiles(id)
      reference     text not null          -- year group / pupil code, e.g. "Y4 / 11"
      verdict       text not null check (verdict in
                      ('insufficient','low','some','multiple'))
      score         int  not null check (score between 0 and 100)
      confidence    text not null check (confidence in ('low','moderate','high'))
      inputs        text[] not null default '{}'
      flags         text[] not null default '{}'
      domains       jsonb not null default '{}'::jsonb
      observations  text[] not null default '{}'
      limitations   text[] not null default '{}'
      model         text not null
      reviewed_at   timestamptz
      reviewed_by   uuid references profiles(id)
      created_at    timestamptz default now()

Index `screenings (school_id, created_at desc)` and
`screenings (school_id, reviewed_at)` — both dashboard queries filter on these.

Store no pupil names, no dates of birth, no images. `reference` is a code the
school maps to a pupil on its own systems. This keeps the identifying link
outside the application, which is the right posture for a system holding
inferences about children.

## Row-level security

Enable RLS on all three tables. Without it the anon key reads the entire
database from any browser. This is the single most important step in this phase.

Policies:

  - `profiles` select: a user reads their own row, plus any row in the same
    school if their own role is 'Administrator'.
  - `profiles` update: administrators may update `role` and `status` for rows in
    their own school. Nobody may update their own role — that is privilege
    escalation.
  - `screenings` select: rows where `school_id` matches the caller's school.
  - `screenings` insert: `school_id` and `created_by` must match the caller.
  - `screenings` update: same school; only `reviewed_at` and `reviewed_by` may
    change after insert.

Write a helper SQL function `current_school_id()` reading from `profiles` and
use it in the policies rather than repeating the subquery.

After writing the policies, verify them by signing in as a Counsellor and
attempting to read another school's rows. Report the result. A policy you have
not tested is a policy you have not written.

## Data layer

One module exposing typed functions. No component may query Supabase directly.

    getOverviewStats()      counts for the four tiles, current week
    getReviewQueue()        screenings where reviewed_at is null
    getScreenings(filters)  search string, status filter
    getScreening(id)
    markReviewed(id)
    getWeeklyTrend()        submission counts for the trend chart
    getAggregateDomains()   averaged domain values for the radar
    getStaff()              administrators only
    updateStaffMember(id, patch)

Compute the aggregates in Postgres, not in JavaScript. Fetching every row to
count them will work at ten records and fall over at ten thousand.

## Empty and loading states — REQUIRED, NOT OPTIONAL

A new account has zero screenings. That is the first thing you will see after
signing in, so it must look deliberate rather than broken.

  - Four stat tiles render `00` with their normal captions. Do not hide them.
  - Trend chart: replace with a centred line reading "No submissions yet." plus
    "The chart appears once screenings start coming in."
  - Radar chart: replace with "No aggregate signal yet." plus "This averages
    across your school's screenings."
  - Review queue: "The queue is clear." plus "New screenings appear here as
    staff submit them."
  - Screenings page with no records at all: "No screenings yet." plus a primary
    button reading "Run a screening".

Never render a chart with fabricated or placeholder values. An empty chart is
honest; a chart of invented numbers on a screening tool is not.

Loading: skeleton blocks matching each component's final dimensions, in
`--raised`, with a slow opacity pulse. Never a centred spinner over the whole
page, and never a layout that jumps when data arrives.

Errors: if a query fails, the affected card shows "Couldn't load this." with a
"Try again" ghost button. One failing card must not blank the page.

# PHASE 4 — DASHBOARD SHELL

## Sidebar

240px fixed width, sticky full height, `background: rgba(17,20,25,.82)` with
`backdrop-filter: blur(14px)`, 1px right border in `--line-soft`. Three regions
top to bottom.

Brand block, 21px 18px padding, bottom border: node icon in `--sig` beside
"ERAS" in display 15px/700, then "Practitioner console" in the eyebrow style.

Nav list. Each item is a full-width button: icon, label, and a right-aligned
count in monospace 11px `--ink-3`. Overview counts unreviewed records;
Screenings counts all records; Staff and Settings have no count. The active
item gets `--sig-dim` background, `--ink` text, a `--sig` icon, and a 2px
`--sig` bar flush against the sidebar's left edge. Hover shifts the item 2px
right and lightens the background. "Staff accounts" renders only when
`session.role === 'Administrator'` — hide it, do not disable it.

Footer block, top border: initials avatar, name, role.

Below 980px the sidebar is hidden. A mobile nav is out of scope for this task —
leave a comment marking it.

## Top bar

60px tall, sticky, `background: rgba(10,12,16,.7)` with
`backdrop-filter: blur(14px)`, 1px bottom border. Left: breadcrumb reading
"Screening / **Current page**" with the trailing segment in `--ink`. Beside it,
a pulsing aqua dot with "model ready" in the eyebrow style. Right: a ghost
button showing a 24px avatar and the user's name, opening a dropdown containing
their email, a Settings item, and a Sign out item. Clicking outside closes it.

## Content region

Max-width 1200px, padding 30px 26px 72px.

# PHASE 5 — SHARED COMPONENTS

Build these once and reuse them. Everything below appears on more than one
surface.

## IndicatorBand — the signature element

Ten vertical segments, 4px wide, 2px gap, 1px radius, bottom-aligned. Segment
heights ascend linearly: `5 + index * 1.15` px, so the first is 5px and the
last is about 15px. Filled count is `Math.round(score / 10)`. Filled segments
are `--ink-2`; unfilled are `--line`. When the verdict is "insufficient", the
filled segments drop to `--ink-3` — a muted reading rather than a confident one.

On mount, segments fill left to right at 42ms intervals. Under reduced motion
they are simply present. The band carries a `title` attribute reading
"{score} of 100, uncalibrated".

Always paired with the raw integer in monospace, never shown alone.

## DomainProfile — radar chart

220×220 SVG viewBox, five axes at 78px radius. Four concentric pentagon grid
rings at 25/50/75/100 percent in `--line`, spokes in `--line-soft`. The data
polygon is filled with a radial gradient from `--sig` at 30% opacity to 7%,
stroked 1.6px in `--sig`. A 2.8px `--pulse` dot sits at each vertex. Axis
labels sit at 128px radius in IBM Plex Mono 8.5px `--ink-3`, anchored start or
end depending on which side of centre they fall.

Axes: FORM, SPACING, REVERSALS, SPELLING, FLUENCY.

The polygon scales from centre outward over 1000ms with a cubic ease-out. Under
reduced motion it renders at full scale immediately.

A domain at zero means the sample carried no information about it — not that
the pupil scored zero. Always accompany the chart with the caption from the
copy deck saying so.

## Trend — area chart

560×130 viewBox. Path built from the series, y-axis scaled to
`max(series) * 1.25`. Area fill is a vertical linear gradient from `--sig` at
30% to transparent. Line is 1.8px `--sig`, round caps and joins. Each data
point is a 2.4px circle filled `--base` and stroked 1.4px `--pulse`.

Animate by revealing points progressively over 1250ms — slice the point array
to `ceil(length * progress)` and rebuild the path each frame. Do NOT animate
`stroke-dashoffset`; that approach leaves the chart invisible if the animation
fails to start.

## StatTile

Eyebrow label, then the value in IBM Plex Mono 27px weight 500, zero-padded to
two digits, then a caption in 12.5px `--ink-3`. Values count up from zero over
950ms with a cubic ease-out. Four tiles sit in a grid with 1px gaps over a
`--line-soft` background so the gaps read as hairlines. Rounded 12px, clipped.

## Chip

Inline flex, IBM Plex Mono 10.5px, uppercase, 0.06em tracking, 3px 8px padding,
5px radius. Default is `--ink-3` on `--raised`. Tone variants: `sig` for status,
`pulse` for completion, `flag` for sample-quality problems.

## ResultCard

The full result presentation, reused by both the drawer and `/result`. Order,
top to bottom, no exceptions:

  1. Record ID and reference in the eyebrow style
  2. Verdict label in display 20px, plus its one-line note beneath in `--ink-3`
  3. Metrics row: score integer + IndicatorBand + the hint "Uncalibrated. Not a
     probability, and not comparable between pupils."; model confidence;
     input-type chips
  4. DomainProfile in its own bordered card with the caption
  5. Quality flags as amber chips, only if present
  6. Observations, bulleted
  7. Limitations, bulleted, identical styling to observations
  8. The disclaimer box
  9. Actions
 10. Provenance footnote — who submitted it, when, and the retention statement

# PHASE 6 — PAGES

## Overview

Header with page title and a primary "Run a screening" button.
Then four StatTiles: Submitted / Awaiting review / Suggest follow-up / Quality
flags, with captions "since Monday" / "assigned to you" / "one or more
indicators" / "sample unusable or degraded".
Then a two-column row at `1.35fr 1fr`: Trend on the left titled "Submissions
over the term" with a live indicator in its header; DomainProfile on the right
titled "Aggregate signal".
Then the review queue — a card containing a table of unreviewed records only,
with an "{n} open" chip in the header. Columns: Reference (ID above year group),
Result (verdict, plus a flag chip if present), Indicator (band + integer),
Confidence, Submitted. Rows are keyboard focusable and open the detail drawer on
click or Enter.
Then the closing caveat from the copy deck.

Empty state when the queue is clear: "The queue is clear." with "New screenings
appear here as staff submit them." beneath.

## Screenings

Header, then a filter row: search input with a leading icon, and a three-way
segmented control (All / Awaiting / Flagged). Search matches record ID, year
group reference, or submitting staff name, case-insensitively. Then the full
table with a Status column showing a chip reading "Reviewed" or "Awaiting".

Empty state: "No screenings match that." / "Try a shorter search, or clear the
filter."

## Staff accounts

Administrator only. Table of staff: avatar and name with email beneath, role,
status chip, last active in monospace, and a right-aligned ghost button reading
"Manage" for active accounts or "Approve" for pending ones. Below the table, a
line naming the signed-in user and stating that only administrators can approve
accounts or change roles.

Guard this route in the router as well as hiding the nav item. A hidden link is
not access control.

## Settings

Three cards. Sample retention with two radio options — "Discard immediately"
("Images exist only in memory during analysis. The default.") and "Keep for 30
days" ("Allows a second opinion on the same sample. Requires a lawful basis.").
Motion with an on/off toggle for the ambient backdrop. Model showing the model
name in a monospace chip.

## Detail drawer

Fixed right, `min(580px, 100%)` wide, over a blurred scrim. Slides 28px from the
right and fades in over 280ms. Escape closes it; clicking the scrim closes it.
Contains ResultCard plus a close button, and three actions: "Mark as reviewed"
(disabled and relabelled "Already reviewed" once done), "Export as PDF", and
"Add a note". The latter two may be non-functional stubs in this task.

## Analysis modal

This is NOT a demo sequence and it is NOT triggered from the dashboard. It
renders on `/assessment` while a real submission is being analysed, from the
moment the request is sent until the result comes back.

Drive the steps from the actual request lifecycle where you can — upload
complete, request sent, response received, result written to the database. Where
a step has no real signal behind it, advance it on a timer but keep the total
honest: the modal must not report "complete" before the API has returned, and
must not sit at step three for thirty seconds in silence. If the request fails,
the modal shows the failure and offers a retry; it does not keep animating.

The streamed first observation uses the real first observation from the
response. If the response has none, skip that block entirely rather than
inventing text.

Centred dialog, 520px max. Five pipeline steps
render as a vertical timeline with connecting rule: "Reading sample",
"Checking image quality", "Segmenting letterforms", "Comparing against
year-group range", "Assembling observations". Each completes in turn — the
active dot pulses in `--pulse`, completed dots fill solid `--sig` and gain an
"ok" label. After the last step, the first observation types out one character
every 16ms with a blinking caret. The primary button stays disabled until the
stream finishes.

Implement the sequence with an array of `setTimeout` handles cleared on unmount,
not a chain of awaited promises — an unmount mid-sequence must not set state on
a dead component.

# PHASE 7 — AMBIENT BACKDROP

One canvas component, two intensity modes. `full` on the auth screen, `soft` at
about a third intensity behind the dashboard, controlled by the Settings toggle.

Six layers, back to front:
  0. Three radial aurora blooms drifting on slow sine paths — indigo
     `70,95,165`, teal `44,120,116`, violet `92,78,150`. Peak alpha 0.13.
  1. Far particles. Small, dim, drifting upward, twinkling on a sine.
  2. Hexagonal lattice. Nodes displace away from the pointer within a 175px
     radius, falling off quadratically. Edges brighten toward `--sig` near the
     pointer. Excited nodes get a radial glow.
  3. Signal pulses travelling along randomly chosen edges, `--pulse`, fading in
     and out on a sine over their traversal.
  4. Near bokeh — large soft radial orbs, low alpha, drifting upward.
  5. Vignette — radial darkening toward `rgba(6,7,10,0.62)` at the edges so
     centre content stays legible.

PARALLAX IS WHAT CREATES THE DEPTH. Each layer offsets by a different multiple
of the pointer position: far particles 0.18, lattice 0.6, near bokeh 1.5. The
pointer position itself is eased toward its target at 0.14 per frame, and the
parallax offset at 0.045, so the field lags behind the cursor and feels weighted.

Implementation requirements, all of which have broken previous attempts:
  - The pointer listener goes on `window`, not on the canvas.
  - The canvas gets `pointer-events: none` so it never swallows clicks.
  - Scale for device pixel ratio, capped at 1.75.
  - Cap the frame rate at 40fps.
  - Cancel the loop on `visibilitychange` when the document is hidden.
  - Particle counts scale with viewport area, not fixed.
  - Under reduced motion, render one static frame and redraw only on pointer
    move. Do not render nothing — a black rectangle is a bug, not an
    accessibility feature.
  - Clean up every listener and cancel the animation frame on unmount.

# PHASE 8 — MOTION

    Reveals        state-driven opacity and translateY, 550ms, ease
                   cubic-bezier(.19,1,.22,1), staggered 60-70ms per block
    Counters       950ms cubic ease-out
    Band fill      42ms per segment, sequential
    Radar          1000ms scale from centre
    Trend          1250ms progressive point reveal
    Drawer         280ms slide 28px + fade
    Modal          300ms rise 4% + fade
    Nav hover      150ms background + 2px translate
    Button press   120ms 1px translateY

CRITICAL: reveal animations must be driven by React state with inline
transitions, NOT by CSS keyframes starting from `opacity: 0`. If a keyframe
fails to fire for any reason, keyframe-based reveals leave the page permanently
blank. State-driven transitions degrade to visible content. This exact failure
has already happened once on this project.

# PHASE 9 — ACCESSIBILITY

  - Every interactive element reachable by keyboard. Table rows get
    `tabIndex={0}` and an Enter handler.
  - Focus visible everywhere: 2px `--sig` outline, 2px offset.
  - Drawer and modal use `role="dialog"` with `aria-label`; Escape closes.
  - Every form input has a real `<label>` bound by `htmlFor`.
  - Colour never carries meaning alone. Every flag chip has an icon and text.
  - Body text at 15px minimum. Nothing below 12.5px except monospace labels.
  - Line height 1.65 or greater on all body copy.
  - Text left-aligned, never justified.
  - The full reduced-motion behaviour above.

# PHASE 10 — RESILIENCE

Wrap the dashboard tree in an error boundary that renders the caught error
message in monospace against the dark background. A blank white screen tells
nobody anything; the error text is the difference between a five-minute fix and
an evening lost. Take the implementation from the reference file.

Guard every `document` and `window` access. If this project pre-renders on the
server, the canvas component needs `"use client"` as its first line, and if it
still fails, a dynamic import with `ssr: false`.

# COPY DECK — use these strings verbatim

Auth headline:
  A signal, not a verdict.

Auth body:
  Results are preliminary indicators drawn from handwriting and writing
  samples. Each one exists to start a conversation with a qualified educational
  psychologist — never to replace it.

Consent checkbox:
  I understand results are preliminary screening signals, not diagnoses, and
  that samples are handled under the school's data policy.

Verdict labels and their notes:
  Insufficient evidence  — Sample could not be analysed
  Few indicators         — No follow-up flagged
  Some indicators        — Consider a second sample
  Multiple indicators    — Referral discussion suggested

Score hint:
  Uncalibrated. Not a probability, and not comparable between pupils.

Radar caption:
  Relative strength of each signal within this sample only. A domain at zero
  means the sample carried no information about it.

Overview caveat:
  Scores are uncalibrated and are not comparable between pupils. Treat a high
  indicator as a prompt to look more closely, and a low one as no evidence
  either way.

Disclaimer, verbatim on every result surface:
  This is an experimental, non-diagnostic screening signal generated by a
  general-purpose multimodal model, not a clinically validated tool. It is not
  a medical or clinical diagnosis and must not be treated as one. Please
  consult a qualified educational psychologist or medical professional for a
  formal evaluation.

Provenance footnote:
  Submitted {date} by {name}. Sample images are processed in memory and are not
  retained after the result is generated.

# ORDER OF WORK

Complete each step and report before starting the next. Do not batch.

  1. Discovery report and file plan. STOP for approval.
  2. Design tokens and font loading. Verify a token resolves in the browser.
  3. Supabase clients, environment variables, migration with schema and RLS.
     STOP — I will run the migration and confirm before you continue.
  4. RLS verification. Prove cross-school reads are blocked. Report the result.
  5. Auth provider, session context, middleware route protection.
  6. Auth screen with all three states, plus the pending-approval screen. No
     backdrop yet — plain background.
  7. Data layer module with every query, typed, returning real rows.
  8. Dashboard shell: sidebar, top bar, routing, role gating.
  9. Shared components: Chip, IndicatorBand, StatTile, DomainProfile, Trend,
     plus a skeleton and an empty state for each data-bearing component.
 10. Overview page against live data.
 11. Screenings, Staff, Settings pages.
 12. Detail drawer and ResultCard.
 13. Wire the assessment flow: gate it, write results to the database, render
     the analysis modal against the real request.
 14. Rename the home page CTA and update every link pointing at it.
 15. Ambient backdrop, on the auth screen first, then soft mode behind the
     dashboard.
 16. Motion pass across everything.
 17. Restyle the remaining public pages onto the dark system.
 18. Accessibility and reduced-motion audit.

Steps 3 and 4 come before any UI because a schema change after the components
are built means rewriting both. Get the data shape right while it is cheap.

The backdrop is step 11 for a reason. It is the most likely thing to fail, and
if it is built first, its failure is indistinguishable from every other problem.

# ACCEPTANCE CHECKLIST

Run `npm run build` and confirm it passes. Then verify each of these by hand
and report the result of every line:

  [ ] A real account signs up, appears as pending, and is approved by an admin
  [ ] A pending account sees the holding screen, not the dashboard
  [ ] Wrong password shows the mapped human error, never a raw Supabase message
  [ ] Request access validates name, email, password strength and consent
  [ ] Reset flow shows the same confirmation regardless of address
  [ ] /dashboard redirects to /sign-in with no session, enforced server-side
  [ ] /dashboard/staff is unreachable by URL as a Counsellor
  [ ] A Counsellor cannot read another school's screenings — tested, not assumed
  [ ] No user can change their own role
  [ ] A brand-new account shows correct empty states everywhere, no fake data
  [ ] Running a screening writes a row and it appears in the queue on return
  [ ] Every figure on screen traces to a database query, not a constant
  [ ] The service role key appears in no file that ships to the browser
  [ ] Signed-out visitors clicking "Run a screening" reach it after signing in
  [ ] No button labelled "Start assessment" remains anywhere
  [ ] Nav counts match the underlying data
  [ ] Sign out returns to /sign-in and clears the session
  [ ] Every table row opens the drawer by click and by Enter
  [ ] Escape closes the drawer; the scrim closes it
  [ ] "Mark as reviewed" moves a record out of the queue and updates counts
  [ ] Search and all three filters work together
  [ ] The analysis modal completes and its button enables only at the end
  [ ] The backdrop responds to the pointer and does not block any click
  [ ] With reduced motion enabled at OS level, every page renders fully with no
      animation and nothing is invisible
  [ ] No red or green appears anywhere in result presentation
  [ ] The disclaimer is present on the drawer and on /result
  [ ] Keyboard tab order is sensible on every page
  [ ] The layout holds at 1440px, 1024px and 390px viewport widths

# WHAT NOT TO DO

  - Do not add a state management library. Context and hooks are sufficient.
  - Do not add a component library. Build against the tokens.
  - Do not add a charting library. The two charts are hand-built SVG and are
    small; a library would be more code, not less.
  - Do not add an animation library. The motion spec is achievable with CSS
    transitions and requestAnimationFrame.
  - Do not use `localStorage` or `sessionStorage` for the session or for any
    Supabase token. Cookies only, via the SSR helpers.
  - Do not query Supabase from a component. Everything goes through the data
    layer module.
  - Do not ship seed, sample, demo or placeholder records in the application.
    An empty dashboard is correct for a new account.
  - Do not invent clinical claims, score thresholds, accuracy figures, or
    citations. If a number is needed and does not exist, show the empty state.
  - Do not rename or restructure the existing assessment flow beyond restyling.
  - Do not delete the reference file.
