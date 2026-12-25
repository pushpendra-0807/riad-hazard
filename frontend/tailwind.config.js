/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: '#0A0E14',
        surface: '#111822',
        surface2: '#17202E',
        edge: '#243044',
        amber: {
          brand: '#F59E0B',
        },
      },
    },
  },
  plugins: [],
};
