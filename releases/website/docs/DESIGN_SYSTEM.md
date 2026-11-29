# DISHA 8.2 — Permanent Enterprise Design System

**Document:** `docs/DESIGN_SYSTEM.md`  
**Brand Identity:** DISHA 8.2 &bull; Agentic Pay  
**Design Principles:** Institutional Financial Clarity, Dense Utility, Zero Dark Patterns, Authentic Luxury.  

---

## 1. Visual Hierarchy & Surface Philosophy

DISHA 8.2 rejects generic SaaS dashboard aesthetics, dull beige dominance, and cluttered neon cyberpunk looks. It combines institutional financial precision with modern, high-contrast surfaces.

### Surface Color Palette
- **Canvas Base:** Soft Warm Ivory / Pearl (`#FAF8F4`)
- **Card & Surface White:** Pure Snow White (`#FFFFFF`) with ultra-fine `#E5E0D5` borders.
- **Deep Obsidian (Dark Accents):** `#1C2120` (Header text, prominent badges, phone chassis).
- **Secondary Charcoal:** `#525B58` (Labels, captions, supporting descriptions).
- **Muted Border:** `#E5E0D5` (Cards, table separators, input boundaries).

### Financial Semantic Accents
- **Primary Emerald (Verified & Settled):** `#065F46` (Main action buttons, verified badges).
- **Vibrant Mint / Active Green:** `#10B981` (Live pulses, online indicators, heartbeat dots).
- **Light Mint Surface:** `#ECFDF5` with `#A7F3D0` borders (Verified status tags).
- **Warning Amber (Pending Verification / Stale):** `#B45309` text, `#FEF3C7` background.
- **Critical Rose (Exceptions & Failures):** `#BE123C` text, `#FFE4E6` background.

---

## 2. Typography Specification

The typography leverages modern geometric grotesques engineered for numerical clarity:

- **Primary Headings & Display:** `Instrument Serif` (editorial branding) & `Satoshi / Geist` (weights: 500, 600, 700, 800).
- **Body Text:** `Geist` (13px body, 11px captions, line-height: 1.5).
- **Financial Figures & Codes:** `Geist Mono` with `font-variant-numeric: tabular-nums` for all amounts, UTRs, VPAs, timestamps, and order references to guarantee alignment in financial tables.

---

## 3. Component Standards & Layout Density

### Cards & Panels
- Border Radius: `rounded-2xl` (16px) for major modules, `rounded-xl` (12px) for nested stat boxes.
- Elevation: Crisp single-layer shadow `shadow-xs` (`0 1px 2px 0 rgba(0, 0, 0, 0.05)`), avoiding muddy drop-shadows.
- Border Width: 1px solid `#E5E0D5`.

### Buttons & Controls
- Primary Action: Deep Emerald `#065F46`, hover `#047857`, text white, font-weight 700, radius `rounded-xl`, padding `px-4 py-2.5`.
- Secondary Action: Crisp White, border `#E5E0D5`, text `#1C2120`, hover `#FAF8F4`.
- Destructive: Rose `#FFE4E6`, text `#BE123C`, hover `#FECDD3`.

---

## 4. Multi-Device Viewport Validation

| Viewport | Target Device | Layout Strategy |
| :--- | :--- | :--- |
| **1920 × 1080** | Enterprise Desktop | High-density 12-column grid, dual sidebars, live chart split view. |
| **1440 × 900** | Standard Laptop | 2-column analytics cards, compact table rows, sticky operational header. |
| **1024 × 768** | iPad / Small Tablet | Single sidebar with auto-collapse, horizontally scrollable tabular feeds. |
| **390 × 844** | Mobile Smartphone | Single-column stack, zero horizontal scroll, fixed bottom CTA on checkout. |
