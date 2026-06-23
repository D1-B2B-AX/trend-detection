import type { Config } from "tailwindcss";

// 색/모서리/그림자/헤드라인 폰트를 CSS 변수로 토큰화 → globals.css 의 [data-theme]로 스왑.
// 색은 "R G B" 채널로 두고 rgb(var(--x) / <alpha-value>) 패턴 → /opacity 유틸리티 유지.
const rgb = (v: string) => `rgb(var(${v}) / <alpha-value>)`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: rgb("--ink"),
        mute: rgb("--mute"),
        soft: rgb("--soft"),
        line: rgb("--line"),
        accent: rgb("--accent"),
        ok: rgb("--ok"),
        warn: rgb("--warn"),
        bad: rgb("--bad"),
        bg: rgb("--bg"),
        surface: rgb("--surface"),
      },
      borderRadius: {
        md: "var(--r-md)",
        lg: "var(--r-lg)",
        xl: "var(--r-xl)",
        "2xl": "var(--r-2xl)",
      },
      boxShadow: {
        sm: "var(--shadow-sm)",
        DEFAULT: "var(--shadow-sm)",
        md: "var(--shadow-lg)",
        lg: "var(--shadow-lg)",
        xl: "var(--shadow-lg)",
        "2xl": "var(--shadow-lg)",
      },
      fontFamily: {
        sans: ["-apple-system", "BlinkMacSystemFont", "Pretendard", "system-ui", "Segoe UI", "Roboto", "sans-serif"],
        head: ["var(--font-head)", "-apple-system", "BlinkMacSystemFont", "Pretendard", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SF Mono", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
