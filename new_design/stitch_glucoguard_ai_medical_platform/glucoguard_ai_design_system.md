---
name: "GlucoGuard AI Design System"
description: "Calm clinical design system for GlucoGuard AI, combining soft ice-blue gradients, floating 24px-rounded white containers, and crisp Plus Jakarta Sans typography."
---

## Overview

GlucoGuard AI is a diabetes intelligence platform built around three pillars: **Detect → Protect → Predict**. The interface projects a calm, trustworthy, clinical personality—never alarmist, never cluttered. Generous whitespace, soft blue-to-ice gradients on structural headers and footers, and floating white content cards with subtle borders create an airy, focused environment for clinicians and analysts exploring risk screening, complication estimation, and 30-day hospital readmission prediction.

The design supports both a bright, clinical light mode (default) and a deep-navy/slate dark mode toggled from the header or footer.

## Colors

The palette is anchored by a calm clinical blue spectrum: Deep Clinical Blue (`#1D4ED8`), Bright Blue (`#3B82F6`), Soft Sky (`#DBEAFE`), and Very Light Ice (`#EFF6FF`), paired with dark-grey ink (`#1F2937`) for crisp readability on white content surfaces.

- **Brand & Gradient Tokens:** `deep-teal`, `teal-brand`, `mint`, and `mint-light` drive the signature clinical-blue header/footer gradients and subtle page background washes.
- **Semantic Light & Dark Roles:** `light` and `dark` groups ensure every surface and foreground pair clears WCAG AA contrast.
- **Colour-Blind Safe Status & Chart Tokens:** Warm orange (`warm-orange`), slate (`slate-muted`), amber (`warning-icon`), and purple (`purple-invalid`) pair with blue so charts, diverging feature bars, and status chips never rely on red/green.

```yaml
colors:
  deep-teal: "#1D4ED8"
  teal-brand: "#3B82F6"
  mint: "#DBEAFE"
  mint-light: "#EFF6FF"
  status-online: "#10B981"
  warm-orange: "#EA580C"
  warm-orange-bg: "#FFF7ED"
  slate-muted: "#475569"
  slate-bg: "#F1F5F9"
  purple-invalid: "#6D28D9"
  purple-bg: "#F5F3FF"
  warning-bg: "#FFFBEB"
  warning-border: "#FDE68A"
  warning-text: "#92400E"
  warning-icon: "#D97706"
  light:
    primary: "#1D4ED8"
    on-primary: "#FFFFFF"
    primary-container: "#DBEAFE"
    on-primary-container: "#1E40AF"
    secondary: "#3B82F6"
    on-secondary: "#1E1E1E"
    secondary-container: "#EFF6FF"
    on-secondary-container: "#1E40AF"
    background: "#EFF6FF"
    on-background: "#1F2937"
    surface: "#FFFFFF"
    surface-container-low: "#EFF6FF"
    surface-container: "#E0F2FE"
    surface-container-high: "#DBEAFE"
    on-surface: "#1F2937"
    on-surface-variant: "#4B5563"
    outline: "#64748B"
    outline-variant: "#BFDBFE"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
  dark:
    primary: "#93C5FD"
    on-primary: "#0F172A"
    primary-container: "#1E3A8A"
    on-primary-container: "#DBEAFE"
    secondary: "#60A5FA"
    on-secondary: "#0F172A"
    secondary-container: "#1E293B"
    on-secondary-container: "#BFDBFE"
    background: "#0B1120"
    on-background: "#EFF6FF"
    surface: "#111827"
    surface-container-low: "#162032"
    surface-container: "#1E293B"
    surface-container-high: "#273549"
    on-surface: "#EFF6FF"
    on-surface-variant: "#9CA3AF"
    outline: "#64748B"
    outline-variant: "#1E3A8A"
    error: "#FFB4AB"
    on-error: "#690005"
```

## Typography

**Plus Jakarta Sans** (a geometric humanist sans-serif closely matching Google Sans) is used across display, headline, title, body, and label roles for its clean clinical legibility. **JetBrains Mono** is used for model version chips and technical identifiers. Hero headlines are bold and dark grey (`#1F2937` in light mode), while body copy is small, regular weight, and set with generous line height.

```yaml
typography:
  display-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 48px
    fontWeight: 700
    lineHeight: 56px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 38px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 34px
    fontWeight: 600
    lineHeight: 42px
    letterSpacing: -0.5px
  headline-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 22px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.25px
  title-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: 0px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 26px
    letterSpacing: 0px
  body-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.4px
  label-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 11px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.5px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.25px
```

## Layout & Spacing

Desktop layouts (`1440px` viewport) center content within a `max-w-6xl` (`1152px`) container with generous vertical breathing room and `24px`–`32px` section padding. Mobile layouts (`390px` viewport) use `16px` horizontal padding and stack multi-column grids into single-column flows.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Surfaces float gently above the soft teal-to-mint page background using crisp `1px` white or subtle teal-tinted borders paired with diffused, low-opacity ambient shadows (`0 10px 30px -10px rgba(15, 118, 110, 0.08)`). Header and footer containers use smooth teal-to-mint gradients with a subtle inner highlight to anchor the top and bottom of the page.

## Shapes

Large floating containers—including the header shell, hero/feature cards, and footer shell—use a generous `24px` (`rounded-2xl`) corner radius. Buttons and interactive controls use `12px` (`rounded-md`), while status badges and version chips use pill (`rounded-full`) or `8px` (`rounded-DEFAULT`) radii.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 20px
  2xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are calm, smooth, and understated. Interactive buttons and links respond within `150ms` using `ease-out`, while theme transitions and mobile drawer reveals settle in `220ms` without bounce. All motion respects `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Calm, transparent, and scientific. Explain AI capabilities plainly without hype or clinical overclaiming.
- **Capitalisation:** Sentence case for headlines, descriptions, and buttons (`Start an assessment`, `Upload a batch`), with uppercase reserved strictly for module eyebrow labels (`MODULE A · DETECT`).
- **Disclaimer clarity:** Always keep the research-only notice visible and unambiguous near the top of the workspace.
- **Formatting:** Use tabular numerals (`tabular-nums`) for step numbers, model counts, and version chips.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
