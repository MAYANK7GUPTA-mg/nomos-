/**
 * Enterprise FinOps Design System Tokens.
 * Authoritative specification: docs/system-design.md v2.0.0 & Enterprise FinOps Design System.
 */

export const colors = {
  // Brand & Shell: Deep Navy & Blue Accents
  navy: {
    950: "#070E18", // Darkest base
    900: "#0B192C", // Primary sidebar background
    850: "#0F233D", // Sidebar item active / hover
    800: "#132D4E", // Sidebar border / accents
    700: "#1E3E62", // Muted navy text / borders
    600: "#2B527E",
  },
  blue: {
    50: "#EFF6FF",
    100: "#DBEAFE",
    200: "#BFDBFE",
    300: "#93C5FD",
    400: "#60A5FA",
    500: "#3B82F6",
    600: "#2563EB", // Primary interactive CTA
    700: "#1D4ED8", // Primary pressed / focus ring
    800: "#1E40AF",
    900: "#1E3A8A",
  },
  slate: {
    25: "#FCFDFE",
    50: "#F8FAFC", // Main workspace background
    100: "#F1F5F9", // Card headers / table headers
    200: "#E2E8F0", // Component borders
    300: "#CBD5E1", // Input borders
    400: "#94A3B8", // Placeholder text / icons
    500: "#64748B", // Secondary text / metadata
    600: "#475569", // Table body secondary
    700: "#334155", // Form labels / table headers
    800: "#1E293B", // Body text
    900: "#0F172A", // Primary headings
  },
  // Semantics
  emerald: {
    50: "#ECFDF5",
    100: "#D1FAE5",
    200: "#A7F3D0",
    600: "#059669",
    700: "#047857",
    800: "#065F46",
  },
  amber: {
    50: "#FFFBEB",
    100: "#FEF3C7",
    200: "#FDE68A",
    600: "#D97706",
    700: "#B45309",
    800: "#92400E",
  },
  rose: {
    50: "#FEF2F2",
    100: "#FEE2E2",
    200: "#FECACA",
    600: "#E11D48",
    700: "#BE123C",
    800: "#991B1B",
  },
  purple: {
    50: "#FAF5FF",
    100: "#F3E8FF",
    200: "#E9D5FF",
    600: "#9333EA",
    700: "#7E22CE",
    800: "#6B21A8",
  },
} as const;

export const typography = {
  fontFamily: {
    sans: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    mono: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace',
  },
  fontSize: {
    xs: ["0.75rem", { lineHeight: "1rem" }], // 12px
    sm: ["0.8125rem", { lineHeight: "1.25rem" }], // 13px
    base: ["0.875rem", { lineHeight: "1.375rem" }], // 14px (Enterprise standard)
    md: ["0.9375rem", { lineHeight: "1.5rem" }], // 15px
    lg: ["1.125rem", { lineHeight: "1.625rem" }], // 18px
    xl: ["1.25rem", { lineHeight: "1.75rem" }], // 20px
    "2xl": ["1.5rem", { lineHeight: "2rem" }], // 24px
    "3xl": ["1.875rem", { lineHeight: "2.25rem" }], // 30px
  },
  fontWeight: {
    normal: "400",
    medium: "500",
    semibold: "600",
    bold: "700",
    extrabold: "800",
  },
} as const;

export const spacing = {
  0: "0px",
  1: "0.25rem", // 4px
  1.5: "0.375rem", // 6px
  2: "0.5rem", // 8px
  2.5: "0.625rem", // 10px
  3: "0.75rem", // 12px
  3.5: "0.875rem", // 14px
  4: "1rem", // 16px
  5: "1.25rem", // 20px
  6: "1.5rem", // 24px
  8: "2rem", // 32px
  10: "2.5rem", // 40px
  12: "3rem", // 48px
  16: "4rem", // 64px
} as const;

export const radii = {
  none: "0px",
  sm: "4px",
  md: "6px",
  lg: "8px",
  xl: "12px",
  full: "9999px",
} as const;

export const shadows = {
  none: "none",
  xs: "0 1px 2px 0 rgba(15, 23, 42, 0.05)",
  sm: "0 1px 3px 0 rgba(15, 23, 42, 0.08), 0 1px 2px -1px rgba(15, 23, 42, 0.06)",
  md: "0 4px 6px -1px rgba(15, 23, 42, 0.08), 0 2px 4px -2px rgba(15, 23, 42, 0.06)",
  lg: "0 10px 15px -3px rgba(15, 23, 42, 0.08), 0 4px 6px -4px rgba(15, 23, 42, 0.04)",
  xl: "0 20px 25px -5px rgba(15, 23, 42, 0.1), 0 8px 10px -6px rgba(15, 23, 42, 0.04)",
} as const;

export const breakpoints = {
  xs: "375px", // Minimum supported phone
  sm: "640px", // Large phones / small tablets
  md: "768px", // Tablets
  lg: "1024px", // Laptops / desktop
  xl: "1280px", // Large desktop
  "2xl": "1536px", // Ultra-wide
} as const;
