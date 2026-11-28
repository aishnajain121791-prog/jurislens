import type { Config } from "tailwindcss";

const withOpacity = (variableName: string) =>
  `rgb(var(${variableName}) / <alpha-value>)`;

export default {
  darkMode: ["class", '[data-theme="dark"]'],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: withOpacity("--color-bg-canvas"),
        surface: withOpacity("--color-bg-surface"),
        elevated: withOpacity("--color-bg-elevated"),
        subtle: withOpacity("--color-bg-subtle"),
        border: {
          DEFAULT: withOpacity("--color-border-default"),
          strong: withOpacity("--color-border-strong"),
        },
        ink: {
          primary: withOpacity("--color-text-primary"),
          secondary: withOpacity("--color-text-secondary"),
          muted: withOpacity("--color-text-muted"),
        },
        accent: {
          DEFAULT: withOpacity("--color-accent"),
          hover: withOpacity("--color-accent-hover"),
          subtle: withOpacity("--color-accent-subtle"),
          foreground: withOpacity("--color-accent-foreground"),
        },
        risk: {
          low: withOpacity("--color-risk-low"),
          "low-bg": withOpacity("--color-risk-low-bg"),
          "low-border": withOpacity("--color-risk-low-border"),
          medium: withOpacity("--color-risk-medium"),
          "medium-bg": withOpacity("--color-risk-medium-bg"),
          "medium-border": withOpacity("--color-risk-medium-border"),
          high: withOpacity("--color-risk-high"),
          "high-bg": withOpacity("--color-risk-high-bg"),
          "high-border": withOpacity("--color-risk-high-border"),
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        serif: ["var(--font-serif)"],
        mono: ["var(--font-mono)"],
      },
      borderRadius: {
        xs: "var(--radius-xs)",
        sm: "var(--radius-sm)",
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
        xl: "var(--radius-xl)",
        full: "var(--radius-full)",
      },
      boxShadow: {
        sm: "var(--shadow-sm)",
        md: "var(--shadow-md)",
        lg: "var(--shadow-lg)",
      },
      spacing: {
        sidebar: "var(--space-sidebar)",
        "sidebar-collapsed": "var(--space-sidebar-collapsed)",
        navbar: "var(--space-navbar)",
        "page-x": "var(--space-page-x)",
        "page-y": "var(--space-page-y)",
        card: "var(--space-card)",
        section: "var(--space-section)",
      },
    },
  },
  plugins: [],
} satisfies Config;
