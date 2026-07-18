import type { Config } from 'tailwindcss'

export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: 'rgb(var(--rgb-surface) / <alpha-value>)',
        bg: 'rgb(var(--rgb-bg) / <alpha-value>)',
        'border-neutral': 'rgb(var(--rgb-border) / <alpha-value>)',
        fg: 'rgb(var(--rgb-fg) / <alpha-value>)',
        muted: 'rgb(var(--rgb-muted) / <alpha-value>)',
        accent: 'rgb(var(--rgb-accent) / <alpha-value>)',
        positive: 'rgb(var(--rgb-positive) / <alpha-value>)',
        negative: 'rgb(var(--rgb-negative) / <alpha-value>)',
        warning: 'rgb(var(--rgb-warning) / <alpha-value>)',
        info: 'rgb(var(--rgb-info) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['var(--font-mono)', 'ui-monospace', 'SFMono-Regular', 'Consolas', 'Monaco', 'Courier New', 'monospace'],
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'slide-up-fade': {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'slide-right-fade': {
          from: { opacity: '0', transform: 'translateX(-6px)' },
          to: { opacity: '1', transform: 'translateX(0)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 200ms ease-out both',
        'slide-up-fade': 'slide-up-fade 250ms cubic-bezier(0.16, 1, 0.3, 1) both',
        'slide-right-fade': 'slide-right-fade 250ms cubic-bezier(0.16, 1, 0.3, 1) both',
      },
    },
  },
  plugins: [
    require('@tailwindcss/typography'),
  ],
} satisfies Config
