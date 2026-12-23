# VUEDA Default Theme

Design canon for the VUEDA default theme. The audience is contributors:
anyone editing CSS tokens, theme keys, or primitive SFCs in this folder.

The default theme is the visual expression of the VUEDA brand. Brand
details (mark, accent-blue origin, font choices) live in
[brand/README.md](../../../../brand/README.md) at the repo root; the rules
below are how those brand choices land in the running UI.

Realized canon only: every rule below is in effect in this folder and the
SFC tree today. Where a slot ships deliberately empty or a recipe stops short
of what a surface needs, its own JSDoc says so. Settled-but-unrealized design
work is tracked outside the package, so nothing here points at a plan a reader
of the shipped code cannot see.

Token _values_ live authoritatively in `base.css` and the theme JS files.
This document references token _names_ and section headers; it never
restates values. References use the section-header form (e.g. `see base.css
§ Control sizing`) so they survive file edits.

<!-- prettier-ignore-start -->
<!--TOC-->

- [VUEDA Default Theme](#vueda-default-theme)
  - [1. Overview](#1-overview)
    - [1.1 Audience](#11-audience)
    - [1.2 Posture](#12-posture)
    - [1.3 Relationship to shadcn-vue / Reka UI](#13-relationship-to-shadcn-vue--reka-ui)
    - [1.4 Brand lineage](#14-brand-lineage)
  - [2. Colors](#2-colors)
    - [2.1 Identity, surfaces, and readable text](#21-identity-surfaces-and-readable-text)
    - [2.2 Selection vs CTA: `--accent` vs `--primary`](#22-selection-vs-cta---accent-vs---primary)
    - [2.3 Mix recipes](#23-mix-recipes)
    - [2.4 Status colors](#24-status-colors)
    - [2.5 Interactive state steps](#25-interactive-state-steps)
  - [3. Typography](#3-typography)
    - [3.1 Scale](#31-scale)
    - [3.2 Mono usage](#32-mono-usage)
    - [3.3 Eyebrow micro-text](#33-eyebrow-micro-text)
  - [4. Layout](#4-layout)
    - [4.1 Spacing: 4px grid](#41-spacing-4px-grid)
    - [4.2 Control sizing](#42-control-sizing)
    - [4.3 Density](#43-density)
    - [4.4 Sidebar](#44-sidebar)
    - [4.5 Breakpoints](#45-breakpoints)
    - [4.6 Motion](#46-motion)
  - [5. Elevation](#5-elevation)
    - [5.1 Stacking order (z-index)](#51-stacking-order-z-index)
  - [6. Shapes: radius scale](#6-shapes-radius-scale)
    - [6.1 Slab vs pill](#61-slab-vs-pill)
  - [7. Hairlines and DPR](#7-hairlines-and-dpr)
    - [7.1 Why not `border`](#71-why-not-border)
    - [7.2 Focus ring contract](#72-focus-ring-contract)
    - [7.3 Directional `border-*-hairline` utilities](#73-directional-border--hairline-utilities)
    - [7.4 Floating-surface edges: `overlay-hairline`](#74-floating-surface-edges-overlay-hairline)
    - [7.5 Editable fields: `field-line`](#75-editable-fields-field-line)
    - [7.6 Disabled controls: `--disabled`](#76-disabled-controls---disabled)
    - [7.7 When a real `border` is still correct](#77-when-a-real-border-is-still-correct)
  - [8. Cross-cutting attributes](#8-cross-cutting-attributes)
  - [9. Components](#9-components)
    - [9.1 Theme-key class authoring: each token appears once](#91-theme-key-class-authoring-each-token-appears-once)
    - [9.2 Button tone and emphasis: placement vs meaning](#92-button-tone-and-emphasis-placement-vs-meaning)
  - [10. Copy voice](#10-copy-voice)
  - [11. Iconography](#11-iconography)
  - [12. Dos and Don'ts](#12-dos-and-donts)
    - [Do](#do)
    - [Don't](#dont)

<!--TOC-->
<!-- prettier-ignore-end -->

## 1. Overview

### 1.1 Audience

VUEDA serves two audiences simultaneously, and the design respects both:

1. **Developers evaluating adoption.** Reading the landing page, skimming
   docs, wiring it into their project. They judge the framework by the
   default theme they see in screenshots.
2. **Business users doing transactional data work.** Invoicing, AR,
   inventory, correspondence. They live in this UI 6+ hours a day. Every
   pixel of chrome is a pixel of data they did not get to see.

The design resolves the tension in favour of the operator. The framework
looks serious because it is serious. Developers should feel they are
looking at a purpose-built instrument, not a generic SaaS dashboard.

### 1.2 Posture

| Reference                | What VUEDA takes                                                     |
| ------------------------ | -------------------------------------------------------------------- |
| IBM Carbon (condensed)   | Density, table/form patterns, type discipline, stepped neutral scale |
| Uber Base                | Near-monochrome discipline; one functional accent, earned            |
| Siemens iX               | Operator-facing component thinking, no decorative whitespace         |
| Porsche design principle | No element without function                                          |

**Not:** Material Design, Apple HIG, Salesforce Lightning, Mailchimp. No
gradients, no pillow radii, no floating action buttons, no decorative
illustrations inside the UI, no emoji as UI affordance.

### 1.3 Relationship to shadcn-vue / Reka UI

VUEDA's control layer is built on top of **shadcn-vue** (which wraps **Reka
UI** / Radix primitives). That lineage gives accessibility defaults,
sensible state machines, and a familiar component vocabulary. It is a
starting point, **not a style guide**.

- Treat shadcn-vue / Reka defaults as raw material. Use them as-is where
  they already match VUEDA's posture; override freely (radius, height,
  colour, density, motion, focus treatment, spacing, copy) where they do
  not.
- Where shadcn-vue and VUEDA disagree, **VUEDA wins**. Examples in code
  today: 2px control radius (shadcn larger), 32px default control height
  (shadcn 36/40), 1px hairline borders with no ambient shadow on cards or
  controls, ease-out 120ms motion, brand-derived surfaces, single blue accent.
- Do adopt shadcn-vue's API shape and file organisation. The payoff is
  that future shadcn-vue updates remain mergeable.

If a shadcn default would read as "generic SaaS dashboard" in a side-by-
side with the VUEDA screens, override it.

### 1.4 Brand lineage

See [brand/README.md](../../../../brand/README.md) at the repo root. The
default theme should represent the VUEDA brand; the rules that follow
specify how.

## 2. Colors

The identity palette is fixed in both modes: `--vueda-brand-blue`,
`--vueda-brand-navy`, and `--vueda-brand-grey`. Supporting surfaces and
text are explicit sRGB mixes of those colours with white or black.
All literal palette colours use OKLCH. The identity values come from the
[brand colour audit](../../../../brand/color-audit.md) and round-trip to
the canonical sRGB hex values. Status colours use their own OKLCH scale.
See `base.css § Color palette: light` and `base.css § Color palette: dark`.

### 2.1 Identity, surfaces, and readable text

- **Surfaces and body text.** Light mode uses white surfaces and navy
  text; dark mode uses navy surfaces and grey text. Cards and popovers
  step lighter in dark mode, while the sidebar steps darker. Supporting
  roles remain separate tokens (`--muted`, `--secondary`, `--accent`,
  `--field`, `--border`, and the parallel `--sidebar-*` set), so applications
  can tune their UI without replacing component recipes.
- **Brand fills.** `--primary` retains the identity blue in both modes.
  Primary buttons, checked controls, and selected-row rails use this
  colour. `--primary-foreground` supplies dark labels on solid fills;
  `--primary-hover` and `--primary-active` are opaque white mixes.
- **Readable blue text.** `--primary-text` is a shade in light mode and
  a tint in dark mode. Links, primary outline/ghost labels, and text on
  lightly tinted surfaces use it. `--primary-text-active` serves pressed
  links. `--ring` follows the readable blue; it is independent of the fill.
  Sidebar badges use `--sidebar-primary-text`, derived from the sidebar's
  own primary colour. Informational status uses `--info` (see § 2.4).

These roles separate identity from contrast adjustments. Do not lighten
the brand fill to fix a small text label. Check the text/background pair
in its actual component and state, including tints behind the label.

### 2.2 Selection vs CTA: `--accent` vs `--primary`

A pressed Toggle, an active segmented control, and a selected menu item
use `--accent`, a supporting surface. A primary Button and a selected
table row's chromatic edge use `--primary`. Checkbox, radio, switch, and
calendar selection also use primary to identify the selected value.

Half-strength accent (`bg-accent/50`) is the row-hover treatment; full
`bg-accent` is menu/list hover and toggle-on. Sidebar controls have their
own `--sidebar-accent` and `--sidebar-accent-active` steps. Keep these
surfaces distinct from rest without giving them the weight of a filled
primary action.

### 2.3 Mix recipes

Palette tokens retain explicit `color-mix(in srgb, ...)` formulas to
preserve the existing palette and how brand overrides affect it. OKLCH
notation for the inputs does not change the interpolation space; changing
that space would require a separate visual and contrast review. Component
tints use Tailwind's slash-modifier alpha or `color-mix(in oklab, ...)`.
The recurring recipes are:

- **Hover row.** `bg-accent/50`.
- **Selected row.** Primary at 6% plus an inset 2px primary rail,
  escalating to 9% on hover and 12% on press.
- **Tinted blue label.** A low-alpha primary background with
  `text-primary-text`; a solid primary fill uses `text-primary-foreground`.
- **Skeleton placeholder.** `bg-primary/10`, a faint blue tint.
- **Focus ring.** `--ring` at full opacity, with DPR-scaled width and
  offset (see § 7.2).

### 2.4 Status colors

Red, amber, green, and blue exist as `--destructive`, `--warning`,
`--success`, and `--info`. Use them to communicate state. All four are
short-form names; `--vueda-warning` and `--vueda-success` do not resolve.
`--info` aliases `--primary-text` so informational labels have the same
contrast treatment as other blue text.

Each status has a `-foreground` token for text on a solid fill. Success,
warning, and info use white labels in light mode and dark labels in dark
mode. Destructive fills keep white labels, including hover and press.
Use the status token itself for text on a lightly tinted surface.

Status surfaces (`Alert` family) follow the recipe `text-{stat}` +
`border-{stat}/50` + `bg-{stat}/10`. Check text contrast against the
composited tint, not just the untinted page.

Unavailable Calendar days use strikethrough in the destructive colour.

### 2.5 Interactive state steps

Filled controls use opaque hover and active colours rather than alpha
fades over whatever surface sits behind them. Each filled variant has
`--<token>-hover` and `--<token>-active` tokens. Primary fills become
lighter in both modes while retaining dark labels. Supporting fills
darken in light mode and lighten in dark mode. Destructive controls keep
their status-specific steps.

Primary link text has its own `--primary-text-active`; do not reuse the
fill's active colour for text. Primary outline and ghost controls keep
their text colour and add a primary tint on hover/press.

Supporting surfaces follow a depth ladder: `bg-accent/50` for row hover,
`bg-accent` for menu/list/ghost hover and row press, then
`bg-accent-active` for menu/ghost/control press. Sidebar controls mirror
this with `--sidebar-accent` and `--sidebar-accent-active`.

Every clickable control gets a press state past its hover. Text, date,
and time field segments use focus instead; Slider uses drag. Check
state differences in both modes at the component's actual size.

## 3. Typography

Font families (Plex Sans, JetBrains Mono, Galano Grotesque) are brand
choices; see [brand/README.md](../../../../brand/README.md). The rules
below govern how those families are used in the running UI. Tokens live
in `base.css § Typography`.

- **Sans (UI):** weights 400 / 500 / 600 only. Never 700. Never italic in
  the UI.
- **Mono (data):** for IDs, money, timestamps, code. Tabular numerals,
  slashed zero where the rendering chain supports it.
- **Brand (marketing only):** Galano Grotesque is unavailable as a
  webfont; `--vueda-font-brand` is a Plex 600 fallback stack only. Live
  brand type ships as pre-rendered SVG paths in `brand/`.

VUEDA does not bundle fonts, for the same reason it does not bundle icons
(§ 11). The consuming app usually loads fonts for its own chrome, so a
bundled copy would download them twice. The stacks name the families; the
app loads them or overrides `--vueda-font-sans` / `--vueda-font-mono`.
Integrator guidance lives in `docs/guides/customize-vueda-appearance.md`
(Load or replace the fonts).

### 3.1 Scale

A 7-step scale tighter than shadcn defaults. Body is 13px. The tokens
live in `base.css § Typography` as `--vueda-text-micro` (11px),
`--vueda-text-supporting` (12px), `--vueda-text-body` (13px),
`--vueda-text-reading` (14px), `--vueda-text-heading` (15px),
`--vueda-text-title` (18px), `--vueda-text-display` (22px).

| Role         | Size | Line | Weight | Slot                                                 |
| ------------ | ---- | ---- | ------ | ---------------------------------------------------- |
| Display      | 22   | 1.2  | 600    | page titles (PageTitle), empty-state hero, marketing |
| Title        | 18   | 1.2  | 600    | section heads above cards                            |
| Heading      | 15   | 1.2  | 600    | section heads inside cards                           |
| Reading      | 14   | 1.4  | 400    | longer prose (docs, dialog body)                     |
| **Body**     | 13   | 1.4  | 400    | dominant UI text                                     |
| Label        | 12   | 1.25 | 600    | form labels, table headers                           |
| Micro / caps | 11   | 1.25 | 600    | eyebrows, keycaps                                    |

`--vueda-font-weight-ui` (500) and `--vueda-font-weight-label` (600) are
semantic weight aliases. The body role is published as a Tailwind
`text-body` utility paired with a 1.4 line-height, so consumers write
`text-body` instead of `text-[length:var(--vueda-text-body)] leading-[1.4]`.

### 3.2 Mono usage

Mono is reserved for content that is machine-generated, positional, or
needs digit-stable alignment. The cross-cutting mono rule covers
quantitative / positional read-only text: count meta, page-of-N,
"showing 1 to 8 of 48", PKs in table cells, mono PK suffix on titles.

`Table` carries `tabular-nums` plus `slashed-zero` at the root via
`font-variant-numeric`, so every numeric cell aligns regardless of
typeface or family override.

### 3.3 Eyebrow micro-text

Two recipes:

- **Page-level eyebrow.** 11px sans, 600, uppercase, `0.06em` to
  `0.08em` letter-spacing, `--muted-foreground`. Used for table-toolbar
  section heads, FieldSet titleBar, SidebarGroupLabel, PageTitle eyebrow,
  filter-strip label, form-section title, step-track labels.
- **In-popover micro-eyebrow.** `--vueda-text-micro` (11px) sans, 600,
  uppercase, `0.04em` letter-spacing, `--muted-foreground`. Used inside
  selection surfaces for group / section labels. The tighter tracking
  distinguishes the in-chrome variant from the page-level eyebrow above.

Menu surfaces (DropdownMenu, ContextMenu, Menubar, Combobox) use a mono
variant of the same recipe for group labels; the sans/mono split is
intentional and tracks the surface (selection vs menu). Keyboard shortcut
components inside menus (`*MenuShortcut`) and command rows render structured
`keys` as `KbdGroup` chords. The shortcut component owns row-end alignment; `Kbd`
owns the visual shortcut cue so users learn one keyboard-hint shape across
buttons, menus, command palettes, tooltips, and action strips.

## 4. Layout

### 4.1 Spacing: 4px grid

Spacing follows a 4px grid. Tighter than shadcn's defaults. Card interior
padding is 12px (`--vueda-section-padding`). Section-to-section gap is
16px to 24px, never larger. Semantic gap tokens: `--vueda-gap-sm` (4px),
`--vueda-gap-md` (8px), `--vueda-gap-lg` (12px). See `base.css § Semantic
spacing tokens`.

### 4.2 Control sizing

Single system-wide height scale shared by buttons, inputs, selects,
toggles, number-fields, tag-input containers, and OTP slots. Mapped
through `@theme` so `h-vueda-control-*` and `px-vueda-control-px-*`
utilities resolve. See `base.css § Control sizing`.

| Tier      | Height | Use                                                 |
| --------- | ------ | --------------------------------------------------- |
| `default` | 32px   | dense-SaaS sweet spot (Carbon condensed, Uber Base) |
| `sm`      | 28px   | table-row edit, action strips                       |
| `lg`      | 40px   | primary page CTAs, auth screens                     |

shadcn's 36px (`h-9`) default is not respected. A specialized step at
20px (`--vueda-chip-height`) handles chip / inline-element height for
TagsInput chips and inline Badges. Calendar geometry uses its own pair
(`--vueda-cal-cell`, `--vueda-cal-day`) so range fills can override the
corner radius independently of the control radius.

### 4.3 Density

Tables and `ObjectsGrid` carry a `data-density` attribute of `default`
(32px row), `compact` (28px), or `condensed` (24px). At `condensed`, the
font drops to 12px / 11px. The density attribute is a cross-cutting
contract; see § 8.

### 4.4 Sidebar

Fixed-width chrome, never floating, never auto-hiding on desktop. Width
tokens: `--vueda-sidebar-width` (224px, tighter than shadcn's 256px) and
`--vueda-sidebar-width-icon` (48px icon-only rail). Mobile sheet uses
`--vueda-sidebar-width-mobile` (288px).

**Active item rail.** The "you are here" indicator is a 2px rail on the
leading edge of the menu button, not a font-weight bump. (A weight shift
moves text by ~1px and reads as jitter on hover.) Rail width is
`--vueda-sidebar-active-rail` (2px) painted in `--sidebar-primary`. The
leading icon flips to `--sidebar-primary` when active. Hover and selected
backgrounds remain `--sidebar-accent`; the rail and icon flip carry the
active signal.

### 4.5 Breakpoints

Defined in `base.css § Breakpoints` and mirrored in
`client/lib/utils/breakpoints.js`:

`2xs:480 · sm:640 · md:768 · lg:1024 · xl:1280 · 2xl:1536 · 3xl:1920 ·
4xl:2240 · 5xl:2560 · inf:999999`.

Admin UI is desktop-first; mobile is a degraded but usable view, not a
redesign. Tables scroll horizontally inside their own container, never
the page. Sticky headers apply to tables with > 1 screen of rows.

### 4.6 Motion

Short, ease-out only. See `base.css § Motion`.

- Duration: `--vueda-duration-interaction` = 120ms.
- Easing: `--vueda-ease-interaction` = `cubic-bezier(0.2, 0, 0, 1)`
  (ease-out). No ease-in-out, no bounce, no springs.
- What animates: opacity on enter / leave; underline position on tab
  change; chevron on disclosure; loading spinner. **Not:** position of
  content on navigation, skeleton shimmers, decorative micro-interactions.
  Page transitions: none. Navigation is instant.

The caret-blink keyframe (`--animate-caret-blink: caret-blink 1.25s
ease-out infinite`) is the one motion exception above 120ms; it lives in
text inputs only.

## 5. Elevation

VUEDA does not use elevation as a hierarchy device. Borders carry the
work. Four shadow tokens, all defined in `base.css § Semantic shadow
tokens`:

| Token                    | Value                         | Use                                            |
| ------------------------ | ----------------------------- | ---------------------------------------------- |
| `--vueda-shadow-control` | `0 0 oklch(0 0 0 / 0)` (none) | controls; borders carry definition             |
| `--vueda-shadow-card`    | `0 0 oklch(0 0 0 / 0)` (none) | cards; borders carry definition                |
| `--vueda-shadow-popover` | 1px ring + 12px ambient drop  | popover, dropdown, context menu, combobox list |
| `--vueda-shadow-overlay` | heavier drop                  | dialogs, sheets, drawers                       |

Cards never raise on hover. Raised surfaces are Popover, HoverCard, and
Dialog only. Protection / fade gradients beneath floating UI are not used,
with no exceptions: not under the pinned PageTitle header, not under
StickyBar. If text would collide with content, redesign the layout.

### 5.1 Stacking order (z-index)

Elevation is borders, not shadow; depth is `z-index`, not shadow either.
VUEDA has no z-index _tokens_ (the values are Tailwind `z-*` utilities in
the theme files), so the scale below is the contract: a band per concern,
ordered so the right thing wins when two surfaces overlap. New chrome
joins an existing band rather than inventing a value between bands.

| Band         | Concern                             | Members today                                                                                                    |
| ------------ | ----------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| **< 10**     | Component-local micro-stacking      | NavigationMenuIndicator (`z-[1]`), sticky `TableHead` cell (`z-2`)                                               |
| **10**       | Intra-component focus promotion     | OTP active slot, ToggleGroup / ButtonGroup focus, Resizable grip                                                 |
| **20**       | Intra-component focus-within / rail | Calendar + RangeCalendar focused day, SidebarRail                                                                |
| **30 to 39** | Sticky page chrome (the stack)      | PageTitle (sticky), standalone StickyBar; StickyStackProvider bars                                               |
| **40**       | Fixed shell chrome                  | Sidebar desktop panel                                                                                            |
| **50**       | Floating overlays                   | every Reka portal surface: dialog, sheet, drawer, popover, dropdown, tooltip, menu, select, combobox, hover-card |
| **> 50**     | Toasts                              | Sonner (set by `vue-sonner` internally, **not** by VUEDA)                                                        |

Rules that keep the scale legible:

- **Below 10 is local, not global.** `z-[1]` and `z-2` order siblings
  inside a single component's own stacking context (the nav pointer behind
  its panel, the sticky header cell above scrolling body cells). They do
  not participate in page-level layering; ignore them when reasoning about
  what floats over what.
- **The sticky stack reserves 30 to 39, and it is dynamic.**
  `StickyStackProvider` does not pin every bar at a flat `z-30`; it applies
  `Z_BASE` (30) plus the per-bar order from `resolveStickyStack`, so a
  stack of _N_ bars occupies `31` through `30 + N` (bars nearer the pinned
  edge sit higher, so a hiding bar slides _behind_ the ones that stay). A
  typical page (title + toolbar + action bar) uses `31` to `33`. The band
  has headroom to the shell at 40 only while fewer than ~9 bars stack; treat
  30 to 39 as owned by sticky chrome and do not place other chrome there.
- **Shell chrome sits below overlays, above the stack.** The Sidebar
  (`40`) outranks the sticky stack so a pinned toolbar cannot cover the
  nav, but yields to every floating overlay (`50`) so a dialog covers the
  nav. On mobile the Sidebar becomes a Sheet and joins the `50` band.
- **Toasts always win.** Sonner's toaster carries `vue-sonner`'s own very
  high z-index, which VUEDA neither sets nor overrides. An integrator who
  raises the overlay band must remember confirmations still stack on top.

The integrator-facing restatement of the reserved bands lives in
`docs/core-concepts/theming-and-customization.md`.

## 6. Shapes: radius scale

The semantic radius tokens below generate matching `rounded-vueda-*`
utilities. See `base.css § Semantic radius tokens`.

| Token                     | Value  | Use                                                                                   |
| ------------------------- | ------ | ------------------------------------------------------------------------------------- |
| `--vueda-control-radius`  | 2px    | buttons, toggles, badges (slab)                                                       |
| `--vueda-field-radius`    | 0      | text inputs, textareas, selects, date and time fields, tags inputs, combobox triggers |
| `--vueda-checkbox-radius` | 4px    | checkbox body, softer than control radius                                             |
| `--vueda-card-radius`     | 4px    | cards, panels                                                                         |
| `--vueda-modal-radius`    | 2px    | dialogs, sheets                                                                       |
| `--vueda-pill-radius`     | 9999px | avatars; user-manipulated tags / chips                                                |
| `--vueda-cal-day-radius`  | 2px    | calendar day-button corner (cell range fill)                                          |

Editable fields are square (`--vueda-field-radius`) while buttons keep the 2px
slab. The corner is part of the "this is a different kind of control" signal, and
it carries through to focus: a focus ring cannot take its own radius (`outline`
and spread `box-shadow` both follow `border-radius`), so a focused field's ring is
square while a button's `outline-offset` rounds its ring further.

### 6.1 Slab vs pill

System-assigned state is a slab: `Badge` uses `rounded-vueda-control`
(2px), not pill. Pills are reserved for user-manipulated tag / chip
objects (TagsInput chips, attachment chips), avatars, and **inline
running-text state markers** (small state tokens that sit inline with
prose or inside a flex row beside other text). Fixed-position state
markers (Badge SFC in table cells, sidebar counts, card headers) stay
slab. The distinguishing question is whether the marker reads as a small
token embedded in line height (pill) or as a discrete chrome element on
a fixed surface (slab).

The checkbox body (4px) is intentionally softer than the slab control
radius (2px). At 16×16 the corner reads as "chit / chiclet" rather than
"miniature slab input", differentiating it from inputs and buttons it
sits beside.

Table rules and sidebar separators carry no radius; they are structural
hairlines, not pills.

## 7. Hairlines and DPR

VUEDA paints structural edges as inset box-shadows via the `hairline`
utility, not as `border`s, and paints focus rings as `outline`s via the
`focus-ring` utility. Both are DPR-keyed: a single source of truth steps
the painted width down from 2px to 1px across the DPR 1.0 to 2.0 range,
keyed by `@media (min-resolution: …)` overrides. The rationale and the
full step table live in `base.css § DPR-aware hairline + focus-ring
widths`.

### 7.1 Why not `border`

Two LCD artifacts drive the choice:

- **Fractional DPR** (Windows 4K @ 150% / 175% scaling). The browser's
  `border` code path snaps each side to the nearest device pixel
  inconsistently per scroll position, producing shimmer. Painting via
  inset `box-shadow` takes Skia's path-rendering path, which
  anti-aliases uniformly.
- **Integer DPR** (4K @ 100% scaling). A single device-pixel hairline
  gets coloured by whichever subpixel column it lands on, producing
  red / blue chromatic fringing. A wider hairline forces Skia to
  distribute colour across adjacent subpixels.

Saturated edges (validation red, VUEDA blue) fringe far more than neutral
ones. A saturated colour drives one subpixel channel hard; a grey drives all
three evenly. Saturated edges also smear when a GPU sends YCbCr 4:2:2 or 4:2:0
instead of full RGB. That output is common on 4K office monitors over HDMI.
VUEDA targets business desktops where that setup is ordinary, so the hairline
scale stays a deliberate workaround.

The scale is smooth (steps of 0.25px) and the three tokens
(`--vueda-hairline-width`, `--vueda-focus-ring-width`,
`--vueda-focus-ring-offset`) move in lockstep, so the visual proportions
of "hairline thickness : focus-ring gap : focus-ring thickness" stay
constant when a window is dragged between monitors at different scaling,
or when browser zoom is adjusted.

### 7.2 Focus ring contract

`focus-ring` is the canon. Solid 2px outline (after DPR scaling), 2px
offset, in `--ring` (which follows `--primary-text`). Destructive controls swap to
`--destructive` via `focus-ring-destructive`. WCAG 2.2 SC 2.4.13 (AAA)
sets a minimum ring area; the width is never below 2px CSS because
`--vueda-focus-ring-width` is always 2× `--vueda-hairline-width`. Colour
contrast must also be checked against the adjacent surface.

`focus-ring-shadow` is the inset-box-shadow variant for cases where an
outline would clip (overflow contexts, `Reka` portal mounts). Its gap
colour must be opaque (a transparent gap layer does not mask the ring
shadow behind it). Default gap colour is `--background`; override per
surface via `[--vueda-focus-ring-gap-color:var(--card)]` etc.

`hairline-primary` covers accented button outlines. Neutral outlines rest on
`hairline-border-strong` and darken to `hairline-foreground` on hover, so an
outline chip reads as a control without outweighing the filled action beside
it. `hairline-destructive` swaps the painted
edge to destructive on `aria-invalid` controls. `aria-invalid` is the
cross-cutting trigger (see § 8).

### 7.3 Directional `border-*-hairline` utilities

`border-t-hairline`, `border-b-hairline`, etc. are realized for surfaces
that need only one painted edge (toolbar bottom hairline, sidebar
separator, table head bottom). They consume `--vueda-hairline-width` so
their thickness DPR-tracks with the canon edge. The 4-sided
`border-hairline` is the same tool for elements that must keep a real
`border` (see § 7.6) but should still DPR-track rather than sit at a raw
1px.

For a filled element that _is_ the rule rather than an edge of another box
(a `Separator`, an inline vertical divider between chips), `h-hairline` and
`w-hairline` set that rule's thickness from the same `--vueda-hairline-width`
token: `h-hairline` for a horizontal rule (with `w-full`), `w-hairline` for a
vertical one. So `bg-border` separators DPR-track in lockstep with the
box-shadow and border hairlines instead of sitting at a raw `h-px` / `w-px`.

### 7.4 Floating-surface edges: `overlay-hairline`

A floating surface needs an edge _and_ an elevation, but `hairline` and a
`shadow-*` utility both write `box-shadow` and cannot coexist on one
element. `overlay-hairline` folds both into a single declaration: an inset
hairline (coloured via `--vueda-hairline-color`, default `--border`) plus
the popover shadow. Pair it with `overlay-hairline-elevated` to swap the
popover shadow for the heavier overlay drop on viewport-covering surfaces.
Popover, HoverCard, the dropdown / context / menubar menus, the
combobox / select lists, and the toast surface use `overlay-hairline`;
Dialog, Sheet, and AlertDialog add `overlay-hairline-elevated`.

### 7.5 Editable fields: `field-line`

Editable fields (Input, Textarea, NativeSelect, SelectTrigger, InputGroup,
DateField, DateRangeField, TimeField, TagsInput, NumberFieldInput, and the
WidgetCombobox trigger) follow Carbon rather than the button shell. At rest a
field is a `bg-field` fill on a bottom-only `field-line`, the "write on this
line" cue from paper forms, so it cannot be mistaken for an outline button.

- **Rest:** `field-line bg-field`, square `rounded-vueda-field` corners.
- **Hover:** `hover:bg-field-hover`, a fill step; the line does not change.
- **Focus:** the line stays bottom-only and recolours to `--ring`
  (`focus-visible:hairline-ring focus-visible:focus-ring-shadow`). The ring is
  the only mark that goes all the way round a field.
- **Invalid:** the same line recolours to `--destructive`
  (`aria-invalid:hairline-destructive`), and the ring turns destructive too once
  the field takes focus.
- **Warning:** the line recolours to `--warning`
  (`data-[warning=true]:not-aria-invalid:hairline-warning`). A widget writes
  `data-warning` beside `aria-invalid` from `useWidget`'s `validationState`,
  which never sets both. Warnings do not block a submit, so they leave the ring
  alone. The `not-aria-invalid` half is what makes an error outrank a warning on
  a control that is marked both ways, such as a hand-authored form. Cascade order
  does not settle it: Tailwind emits the arbitrary `data-[...]` variant after the
  built-in `aria-invalid` one, so an unscoped warning would win.
- **Read-only:** no fill and a `--border` line (`hairline-border`), so a
  read-only field reads like the read view's display rows rather than an
  editable field. Read view rows must keep that subtle line, never
  `--field-line`.

`field-line` writes the same `--vueda-hairline-shadow` and box-shadow pair as
`hairline`, so `focus-ring-shadow` and the `hairline-*` colour utilities compose
with it. Do not apply `read-only:` to a `<select>` or `<button>` trigger: the
`:read-only` pseudo-class matches every non-editable element.

### 7.6 Disabled controls: `--disabled`

A disabled control changes kind, it does not fade. `disabled:opacity-50` can only
be as legible as the resting contrast is high, and a cell with no fill has almost
none to halve: on the pagination steppers the disabled edge measured 1.26 contrast
against the page and the enabled edge 1.67, a difference few people can see.

Two tokens carry the state. `--disabled` is the fill that replaces a filled
control's tone, so a disabled primary and a disabled destructive read alike.
`--disabled-foreground` is the ink, on that fill and on no fill at all; one token
serves both because `--disabled` stays light enough for the same ink to read on it
and on `--background`.

The Button primitives apply it by emphasis, following Carbon:

- **Fill** (`_ButtonDefault`, `_ButtonSecondary`, `_ButtonDestructive`):
  `disabled:bg-disabled disabled:text-disabled-foreground disabled:shadow-none`.
  The tone is replaced, not faded.
- **Outline** (`_ButtonOutline` and its primary and destructive siblings):
  `disabled:!shadow-none disabled:bg-transparent disabled:text-disabled-foreground`.
  The box goes entirely, which is the signal: a cluster shows which cells still act
  without anyone reading the glyphs. The `!` is required because `hairline` and
  `shadow-vueda-control` are single-class box-shadow utilities that `shadow-none`
  would otherwise race in stylesheet order.
- **Ghost and link**: `disabled:text-disabled-foreground`, since there is no fill
  or box to remove. Links also drop the underline affordance.

`_ButtonBase` keeps only `disabled:pointer-events-none`. Carbon uses no opacity for
disabled anywhere in its button or text-input styles.

Editable fields take the same posture, with the fill doing the work. A disabled
field paints the `--disabled` fill, softens its rule to `--border`, and inks its
value with `--disabled-foreground`, so the three field states read as three kinds:

| state     | fill         | rule           | ink                     |
| --------- | ------------ | -------------- | ----------------------- |
| editable  | `--field`    | `--field-line` | `--foreground`          |
| read-only | none         | `--border`     | `--foreground`          |
| disabled  | `--disabled` | `--border`     | `--disabled-foreground` |

Two mechanics matter. The `:read-only` pseudo-class also matches a **disabled**
element, so the disabled declarations on `Input` and `Textarea` carry `!` to beat
the read-only ones whatever the stylesheet order. And `DateField`, `TimeField`,
`DateRangeField`, and `TagsInput` mark state with a `data-disabled` attribute on a
wrapper element, which `disabled:` (`:disabled`) never matches, so those recipes
use `data-[disabled]:`. A field with no fill to replace, such as the search input
inside a combobox or command panel, recolors its ink only.

Selection controls (checkboxes, radios, switches, toggles, sliders) and menu rows
still use `disabled:opacity-50`. A menu row has no surface of its own, so alpha
may remain right there; the selection controls have not been decided.

### 7.7 When a real `border` is still correct

The edge-as-box-shadow rule has principled exceptions, where a real
`border` (or the DPR-tracked `border-hairline` / `border-*-hairline`) is
kept deliberately:

- **Curved edges** (Slider knob, Switch pill, UserAvatar, circular step
  badges). A `rounded-full` edge is browser-anti-aliased, so it shows no
  axis-aligned subpixel fringing; these also compose ring halos through
  `box-shadow`, which `hairline` would collide with.
- **Dashed edges** (FileUpload dropzone, empty-state panels). `box-shadow`
  cannot render dashes.
- **Joined-segment seams** (ButtonGroup, ToggleGroup outline, the
  layout-toggle pair). Adjacent items share a real directional border at
  the seam; a 4-sided inset shadow would double the line. base.css sizes
  `border-*-hairline` for exactly this.
- **Overlapping seams** (InputOTPSlot). Cells pull together by one device
  pixel to read as a single painted line, which needs a real border.
- **2px accent rails** (`border-l-2` dirty / selected / timeline rails).
  2px already distributes colour across subpixels, so it does not fringe.
- **Transparent rest edges** used only to reserve layout space
  (Item, ScrollBar gutter, dense action buttons). A transparent border is
  invisible and cannot fringe.

Surfaces that pair a coloured edge with a `box-shadow` ring (the
`ModelActionForm` / `ViewDestroy` tone cards, the workflow-transition
option) keep a `border-hairline` real edge so the ring keeps its own
`box-shadow`.

`tests/unit/lib/theme/hairlineBorderGuard.spec.js` enforces these
exceptions. It fails on a raw `border` / `border-t` / `border-b` / etc. width
utility in a theme slot or a component template. A slot with `rounded-full`,
`border-dashed`, or a `border-*-transparent` spacer is exempt automatically.
Any other exception needs an allowlist entry with its reason.

## 8. Cross-cutting attributes

Contract attributes that span multiple component families. Each is a
small, well-defined HTML/ARIA contract that primitives honour
consistently so consumers can reason about them uniformly.

- **`data-state`** (Reka-driven). The state machine of every interactive
  primitive surfaces here: `data-state="open"`, `"checked"`,
  `"selected"`, `"active"`, `"indeterminate"`, etc. Theme keys hook
  state-specific classes via `data-[state=…]:` Tailwind variants.
- **`aria-invalid`**. Trigger for the destructive-ring swap on every
  input primitive. Pairs `hairline-destructive` with
  `focus-ring-shadow-destructive`. Display primitives that label invalid
  form state (e.g. `Badge`) mirror the contract.
- **`data-numeric`** on `<th>` / `<td>` (and on `ObjectsGrid` header /
  body cell wrappers). Right text-alignment plus mono font on the cell,
  with sortable headers flipping the sort glyph to the left so the
  column's right edge stays stable across sort-state changes. The
  paired `data-mono` attribute opts an ID / code column into mono
  without right-alignment.
- **`data-density`** on `Table` and `ObjectsGrid`. See § 4.3.
- **`data-tone`** on action-confirmation surfaces. The five-tone
  vocabulary (`info` / `success` / `warning` / `danger` / `neutral`)
  routes border, ring, banner, and icon-tile colours through the
  matching semantic tokens. Used by `ModelActionForm` and
  `SystemMessageCard`.
- **`data-flush`** on bordered containers that embed a child grid /
  table. An ancestor stamps `data-flush="true"`; the embedded surface
  strips its own border and radius so only the outer container's edge
  is visible.

## 9. Components

VUEDA's component layer is shadcn-vue plus VUEDA-original primitives.
The rules above govern _why_ primitives are shaped the way they are; the
auto-generated theme-key reference (rendered from JSDoc in the per-component
`*.theme.js` files) documents _what_ each slot does today.

When extending the primitive layer:

- New primitives override shadcn-vue / Reka defaults where they conflict
  with §§ 2 to 8. Adopt shadcn's API shape so future upstream updates
  remain mergeable.
- New shared idioms (cross-cutting attributes, recipes) graduate into
  § 8 or the relevant rule section here once they ship in more than one
  family.

### 9.1 Theme-key class authoring: each token appears once

A theme key's `class` array is flattened by `combineClasses` before the
registered Tailwind class merger resolves conflicting utilities. When the array mixes plain strings with conditional
objects, it builds a flat `{ token: boolean }` map with **last-write-wins
per token**, splitting compound keys. Two consequences shape how class
arrays must be authored:

- **Same token, two branches: the loser wins.** If a single utility token
  appears in more than one branch of a `variant` / `size` / `align` object
  (or in an unconditional string _and_ a conditional key), an inactive
  branch's `false` silently clears the token an active branch set. This
  diverges from Vue's own array-class binding, which is a union (a `false`
  key never removes a class another entry added). The rule: **a utility
  token appears exactly once across a slot's `class` array.** A token
  common to several branches must be hoisted to its own conditional entry,
  or to an unconditional string, never repeated in mutually-exclusive keys.
- **Conflicting distinct utilities: the later class wins.** The theme's
  `classMerger.js` extends `tailwind-merge` with the utilities in `base.css`.
  It runs after `combineClasses` applies false-key removals, so later classes
  in an override replace conflicting defaults. Utilities for different
  properties survive together, including `text-heading text-foreground`
  and the intentionally composed `hairline focus-ring-shadow` pair. Keep
  built-in recipes explicit about their conditions; the merger cannot
  restore a token that an inactive branch already removed.

Every component theme imports `patchTheme` from this theme's `registry.js`,
which installs the merger before registering defaults. This keeps aggregate,
family, and per-component imports consistent. A merger that the application
registers with `setClassMerger` replaces this one in any load order. Core and
other themes do not import the Tailwind merger. The component's plain `class`
prop stays outside this path; use `theme-override` to replace a default utility.

The first rule is enforced by `tests/unit/lib/theme/classClobberGuard.spec.js`,
which resolves every registered slot across a grid of prop values and fails
if `combineClasses` drops a token the union would keep.

VUEDA-original primitives (net-new, no shadcn lineage) include the
`Field` shell, `ObjectsGrid`, `PageTitle`, `StickyBar`, the `AuthForm` /
`AuthorizingForm` / `ActionForm` / `ModelActionForm` family, the full
`View*` family, `LoadingSpinnerBlock` / `LoadingSpinnerInline`,
`ClickToCopyText`, the `Sidebar*` family, `UserAvatar`,
`TypedConfirmField`, `ConsequencesBullets`, the `FieldSet*` family,
`FormSection` / `FormSectionTitle` / `FormGrid`, `PaginationBar` /
`PaginationMeta`, `SystemMessageCard`, `LoadingHeartbeatStrip`,
`LoadingSkeletonGhost`, `DiagnosticStrip`, `SuggestionList`, and
`TriedUrlCallout`. Per-primitive behaviour and slot contracts are in
the auto-generated reference.

### 9.2 Button tone and emphasis: placement vs meaning

Button resolves on two axes (`tone`: `neutral` / `primary` / `destructive`;
`emphasis`: `fill` / `outline` / `ghost` / `link`). They answer two
independent questions, and the canon keeps them independent:

- **emphasis is placement.** How loud the control is and what chrome it sits
  in. A `primary` fill is the one earned action in a context (form submit,
  dialog confirm, page-title hero). An action that shares a group with a
  primary action is a `neutral` fill; an action in a group with no primary
  action is an `outline` (as are toolbar triggers, pagination, and an
  error-recovery retry). `ghost` is for dismiss actions and icon-only buttons;
  `link` is inline within running prose only. `ActionSet` applies the fill or
  outline default to the buttons in a group.
- **tone is meaning, set once.** A delete reads `destructive` whether it is a
  page hero or a quiet row glyph; the tone does not change as the action moves
  between contexts, only the emphasis does. `neutral` is the resting default,
  so a bare `<Button>` is a neutral fill, not a CTA.
- **`primary` is the one earned action.** Exactly one control per context
  carries the accent. Promotion sets `emphasis` to `fill` and lifts a neutral
  action's tone to `primary`; a promoted destructive action stays a
  `destructive` fill. This is the §2.2 rule (`--primary` is the CTA, not a
  passive surface) expressed on the control: do not spread `primary` across a
  cluster.

Mark a destructive action with `tone="destructive"`, never a one-off
`text-destructive` class: the tone composes the matching `_ButtonDestructive*`
primitive for whichever emphasis the placement chose (a destructive ghost for a
row glyph, a destructive fill for a confirm hero), so the hover / active steps
and focus ring come through with it.

For model-action buttons this resolves at one chokepoint: `LinkModelView`
reads the action's intrinsic tone (delete / destroy → `destructive`, else
`neutral`, overridable via `actionDetail.tone`), applies the placement
`emphasis` the view passes, and promotes the view's hero action to a fill (see
`utils/actionVariant.js`). Hand-authored buttons should follow the same
placement-to-axis mapping so resolved and hand-placed buttons read
identically; the full placement table lives in the buttons reference
(`docs/reference/components/buttons.md`).

## 10. Copy voice

The voice is **terse, factual, operator-first.** Cockpit placards, not
customer-success copy.

- **Voice:** imperative and present-tense. `Save invoice`, not `Save
your invoice` or `Save changes`.
- **Casing:** sentence case everywhere. Lowercase for the product
  wordmark ("vueda") in the logo; "VUEDA" in running prose and headings.
- **Person:** neutral / implied subject. Do not say "you"; do not say
  "we". `Invoice saved.` not `We saved your invoice.`
- **Error copy:** state the problem, then the fix, on one line.
  `Amount must be greater than 0. Enter a positive number.` Not `Oops!
Something went wrong.`
- **Empty states:** one short sentence + one primary action. `No
invoices yet. [New invoice]`
- **Labels:** noun. `Customer`, `Due date`. Not `Who is this for?`
- **Buttons:** verb + noun where meaningful. `Send invoice`, not `Send`.
  Exception: confirm dialogs where the noun is redundant (`Delete` /
  `Cancel`).
- **Confirmation toasts:** past tense, impersonal. `Invoice sent.`
  `3 rows updated.`
- **Dates and money:** always mono, always canonical. `2026-04-17`,
  `$14,028.50`. Never `April 17, 2026` in a data cell. Never colloquial
  ("yesterday") unless the exact timestamp is also visible on hover.
- **Emoji:** never in product UI. Never in docs headers.
- **No exclamation marks.** No ellipses except on actions that open
  more UI (`Void invoice...`).
- **Sentence length target:** 12 words or fewer in UI copy.

| Don't                                          | Do                                                      |
| ---------------------------------------------- | ------------------------------------------------------- |
| `Oops! That didn't work.`                      | `Could not save invoice. Check required fields.`        |
| `Successfully saved your changes!`             | `Invoice saved.`                                        |
| `Welcome back, David! Here are your invoices.` | `Invoices · 48 · 3 overdue`                             |
| `Are you sure you want to delete this?`        | `Delete invoice INV-2026-00482? This cannot be undone.` |
| `Click here to learn more`                     | `Read the auth guide →`                                 |

## 11. Iconography

- **System of choice:** **Font Awesome Free 6.x.** Solid + Regular +
  Brands families. Pro's Light / Thin / Duotone are not available on
  Free; do not rely on them.
- **Preferred style:** Regular where it exists, Solid otherwise. Regular
  reads closer to a stroked icon system at the small sizes VUEDA uses;
  Solid is reserved for filled-state indicators (active nav item,
  toggled button) and for glyphs Free does not ship as Regular.
- **Sizing:** 14px inside 32px controls; 12px inside 28px compact
  controls; 16px in standalone contexts; 20px in page titles only. Set
  via `font-size` on the `<i>`. Never scale with `transform`.
- **Colour:** `currentColor`. Icons inherit from their text context.
  Never a second accent colour. In selected-state nav: icon colour =
  `--primary`.
- **Emoji:** never in UI.
- **Unicode symbols:** permitted for keycap glyphs (`⌘ ⇧ ⌥ ⏎ ⎋`) and
  typographic arrows (`→ ↓`). Nowhere else; reach for an FA glyph
  first.
- **Brand glyphs:** FA Brands is the only acceptable source for
  third-party logos (GitHub, Google, Slack, etc.) inside VUEDA chrome.
  Do not hand-vectorise brand marks.
- **Custom SVG:** allowed when FA Free has no match, but must match
  the visual weight of the regular / solid set it sits beside, not
  the lighter Lucide / Carbon weight.
- **Do not mix icon systems.** A surface uses FA or it does not.

VUEDA does not bundle icons; consuming apps load Font Awesome via their
preferred path (kit, CDN, or self-hosted webfont). The framework's
`useIcons` registry is the integration seam: components that need a
glyph (Sonner toast types, Stepper indicator, pagination chevron,
sidebar trigger) read from the registry and the consumer registers
entries against framework-defined keys. Spinning is one of those
concerns: there is no Spinner SFC; `loading` icon entries handle their
own rotation.

## 12. Dos and Don'ts

### Do

- Use the published radius, height, shadow, and colour tokens. Never
  hardcode hex values, Tailwind colour utilities (`text-amber-600`), or
  Tailwind size utilities for control-height (`h-9`).
- Reach for `hairline` and `focus-ring` utilities, not `border` and
  `outline` directly, when the edge needs to DPR-track.
- Use `--accent` for selection / toggle-on, `--primary` for CTA.
  Half-strength accent (`/50`) for current-section markers that must
  coexist with hover.
- Favour borders over shadows. Pop a surface only when it overlays
  another surface (Popover, Dialog).
- Use mono for IDs, money, timestamps, positional read-outs ("page 3
  of 12"). Use sans for everything else.
- Place card padding on Card children (`CardHeader`, `CardContent`,
  `CardFooter`), so `border-b` rows span full width.
- Compose, do not variantize: a card-with-tinted-bg is composition at
  the feature layer, not a `Card variant="muted"` prop.
- Register icons through the `useIcons` registry; let the consumer
  bring their icon system.

### Don't

- No 700 weight. No italic in the UI.
- No emoji as UI affordance. No exclamation marks.
- No backdrop-filter blur. No glassmorphism.
- No gradients. No textures. No decorative illustrations inside the UI.
- No 36px control heights. No 56px row heights. No pillow radii.
- No raised cards on hover. No elevation as a hierarchy device.
- No alpha-fade hover / active on filled controls (`bg-primary/90`); use
  the `--<token>-hover` / `--<token>-active` lightness steps (see § 2.5).
- No retuning `--accent` / `--sidebar-accent` toward the surface; they're
  tuned to clear the interactive step (§ 2.5). No press fill on focus / drag
  controls (field segments, Slider).
- No protection / fade gradients beneath floating UI; redesign the
  layout instead.
- No text on a destructive surface using `text-destructive` (use
  `text-destructive-foreground`); no destructive item using
  `text-destructive-foreground` for its at-rest text colour (use
  `text-destructive`). Conflating the two is a recurring source of bugs.
- No row striping in tables. Hover and selection already provide enough
  row distinction.
- No labelled or inset Separator variant. A labelled "OR" is two
  Separators plus a span.
- No Spinner SFC. Loading-glyph rotation belongs to the icon registry.
- No ad-hoc Tailwind colour or size literals (`text-amber-*` /
  `text-red-*` / `text-emerald-*` / `bg-zinc-*` / `bg-white` /
  `bg-black`) that bypass the semantic-token system. Use the matching
  semantic token (`text-warning`, `text-destructive`, `text-success`,
  `bg-card`, `bg-background`).
