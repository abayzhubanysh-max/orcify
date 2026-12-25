/** Сайттағы жалғыз логотип: Orbit. */
export const LOGO = "/brand/orbit.svg";

export function HomeIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
      <path d="M3 8 10 2.4 17 8v8a1.5 1.5 0 0 1-1.5 1.5H12V12H8v5.5H4.5A1.5 1.5 0 0 1 3 16z" strokeLinejoin="round" />
    </svg>
  );
}

export function Arrow({ diagonal = false }: { diagonal?: boolean }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={diagonal ? "M6 18 18 6M6 6h12v12" : "M4 12h16m-7-7 7 7-7 7"} />
    </svg>
  );
}

