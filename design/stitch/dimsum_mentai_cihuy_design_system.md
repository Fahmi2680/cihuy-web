---
name: "Dimsum Mentai Cihuy POS"
description: "Clean, high-efficiency light-mode design system for Dimsum Mentai Cihuy's internal Point of Sale and Inventory Management System (Cabang Plaju)."
---

## Overview

Dimsum Mentai Cihuy POS is an internal Point of Sale and Inventory Management System for a single-branch Indonesian culinary business in Plaju. The interface is built for operational speed, financial clarity, and zero-ambiguity shift accountability across two roles: **Kasir** (Shift Pagi & Shift Sore) and **Owner**.

The visual language follows a **Clean Commercial Modern** aesthetic: predominantly neutral light surfaces (`#F8F9FA` canvas, `#FFFFFF` elevated cards, `#E4E4E7` subtle 1px borders) with strategic, disciplined use of the brand's signature **Mentai Crimson** (`#C0000A`) reserved strictly for primary actions, active navigation states, and brand identity. Oversaturation, heavy gradients, glassmorphism, and decorative illustrations are explicitly avoided.

## Colors

The palette pairs neutral slate-zinc surfaces with high-contrast Mentai Crimson (`#C0000A`) for primary CTAs and active navigation, alongside semantic status tokens for shift states, stock alerts, payment methods (Tunai, QRIS, Kombinasi), and system errors.

- **Primary (`#C0000A`):** Derived from the Dimsum Mentai Cihuy logo's steamer mark. Reserved for primary action buttons (`Masuk`, `Buka Shift`, `Catat Penjualan`), active sidebar items, and focus rings.
- **Neutral Surfaces:** Crisp white cards (`#FFFFFF`) over a cool neutral canvas (`#F8F9FA`) with `1px` hairline borders (`#E4E4E7`) for scannable financial data.
- **Semantic States:** Distinct, accessible green (`success`), amber (`warning`), red (`error`), and blue (`info`) containers for shift status, QRIS reconciliation, and stock discrepancy indicators.

```yaml
colors:
  primary: "#C0000A"
  on-primary: "#FFFFFF"
  primary-hover: "#A90007"
  primary-container: "#FFEDEA"
  on-primary-container: "#930005"
  secondary: "#3F3F46"
  on-secondary: "#FFFFFF"
  secondary-container: "#F4F4F5"
  on-secondary-container: "#18181B"
  surface: "#F8F9FA"
  surface-container-lowest: "#FFFFFF"
  surface-container-low: "#F1F3F5"
  surface-container: "#E9ECEF"
  surface-container-high: "#DEE2E6"
  on-surface: "#18181B"
  on-surface-variant: "#52525B"
  outline: "#71717A"
  outline-variant: "#E4E4E7"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  error: "#B91C1C"
  on-error: "#FFFFFF"
  error-container: "#FEE2E2"
  on-error-container: "#7F1D1D"
  info: "#0369A1"
  on-info: "#FFFFFF"
  info-container: "#E0F2FE"
  on-info-container: "#0C4A6E"
```

## Typography

**Plus Jakarta Sans** serves as both the headline and body font family, delivering sharp geometric legibility for Indonesian copy and crisp tabular numerals (`tabular-nums`) for Rupiah currency figures (`Rp150.000`). **Source Code Pro** is used for transaction codes, shift IDs, and receipt references.

```yaml
typography:
  display-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 40px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.15px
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
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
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
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 11px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

The application uses a **Responsive Shell Grid** built on a strict `4px` / `8px` spacing scale:
- **Desktop (1440px reference):** Persistent `260px` left sidebar navigation, sticky `64px` top contextual header, and a fluid main content area with `24px`–`32px` padding and 12-column responsive metric/data grids.
- **Tablet (768px reference):** Collapsible drawer sidebar triggered from the top header, 2-column metric grids, and touch-friendly `44px` minimum tap targets.
- **Mobile (390px reference, usable down to 320px):** Compact `56px` top header, vertically stacked single-column cards, bottom navigation bar or sticky primary action bar, and zero horizontal page overflow.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 32px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy is established primarily through **tonal surface contrast** and **crisp 1px outlines** (`#E4E4E7`), supported by restrained, low-opacity shadows only on interactive cards, dropdowns, and sticky action bars. Glassmorphism (`backdrop-blur`), heavy drop shadows, and glowing accents are prohibited.

## Shapes

Clean, commercial-grade corner radii that balance friendliness with operational precision: `8px` for buttons and form inputs, `12px` for cards and alert panels, `16px` for modals and login containers, and `9999px` for status pills.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp and functional. Button presses, tab switches, and hover states resolve in `120ms`. Drawers and state banners transition in `200ms` with `ease-out`. Nothing loops or animates decoratively.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Language:** 100% Indonesian for all user-facing labels, navigation, status badges, and messages.
- **Tone:** Direct, operational, and clear—built for fast reading during busy shift hours.
- **Currency & Units:** Strict Indonesian Rupiah formatting (`Rp0`, `Rp1.000`, `Rp20.000`, `Rp150.000`, `Rp1.500.000`, `-Rp85.000`) with `tabular-nums`. Stock quantities always use integers with explicit units (`85 buah`, `69 buah`, `12 paket`).
- **Action Labels:** Clear verb-first Indonesian labels (`Masuk`, `Buka Shift`, `Catat Penjualan`, `Terima Kiriman Stok`, `Tutup Shift`, `Lihat Riwayat`).
- **States:** Every data view and form explicitly handles normal, loading, empty, and error states with actionable Indonesian copy.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Alert** → `@components/alert.html` — `alert-info`
- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Loading** → `@components/loading.html` — `loading-linear`, `loading-linear-2`, `loading-circular`, `loading-circular-2`, `loading-meter`
- **Skeleton** → `@components/skeleton.html` — `skeleton-text`, `skeleton-card`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`

## Do's and Don'ts

- **Do** preserve the original Dimsum Mentai Cihuy logo proportions on a clean white/light surface.
- **Do** use `tabular-nums` on all Rupiah amounts, stock counts, and timestamps.
- **Do** keep navigation scoped strictly to Cabang Plaju with no multi-branch selector, customer accounts, or unsupported accounting metrics (no net profit, COGS/HPP, or payroll).
- **Don't** use gradients, glassmorphism (`backdrop-blur`), or oversized decorative illustrations.
- **Don't** oversaturate backgrounds with primary red; reserve `#C0000A` for primary CTAs, active nav states, and key focal indicators.
