/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Deep navy/slate base
        'cognitive': {
          50: '#f0f4f8',
          100: '#d9e2ec',
          200: '#bcccdc',
          300: '#9fb3c8',
          400: '#829ab1',
          500: '#627d98',
          600: '#486581',
          700: '#334e68',
          800: '#243b53',
          900: '#102a43',
          950: '#0a1929',
        },
        // Accent - electric cyan/teal
        'accent': {
          50: '#e6fffa',
          100: '#b2f5ea',
          200: '#81e6d9',
          300: '#4fd1c5',
          400: '#38b2ac',
          500: '#319795',
          600: '#2c7a7b',
          700: '#285e61',
          800: '#234e52',
          900: '#1d4044',
        },
        // Mode colors
        'mode': {
          'met': '#6366f1',      // Indigo - Critical MET
          'strategic': '#8b5cf6', // Purple - Strategic Operator
          'research': '#06b6d4',  // Cyan - Frontier Research
          'truth': '#ef4444',     // Red - Hard Truth
          'performance': '#f97316', // Orange - Performance
          'sabotage': '#ec4899',  // Pink - Anti-Sabotage
          'architect': '#14b8a6', // Teal - Systems Architect
          'writing': '#3b82f6',   // Blue - Writing
          'technical': '#22c55e', // Green - Technical
          'decision': '#eab308',  // Yellow - Decision
          'behavior': '#a855f7',  // Violet - Behavioral
          'product': '#f43f5e',   // Rose - Product
        },
      },
      fontFamily: {
        'display': ['Outfit', 'system-ui', 'sans-serif'],
        'body': ['Inter', 'system-ui', 'sans-serif'],
        'mono': ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'glow': 'glow 2s ease-in-out infinite alternate',
      },
      keyframes: {
        glow: {
          '0%': { boxShadow: '0 0 5px rgb(49, 151, 149, 0.5)' },
          '100%': { boxShadow: '0 0 20px rgb(49, 151, 149, 0.8), 0 0 30px rgb(49, 151, 149, 0.4)' },
        },
      },
    },
  },
  plugins: [],
}



