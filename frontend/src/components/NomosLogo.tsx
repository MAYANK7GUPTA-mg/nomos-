import React, { useId } from "react";

interface NomosLogoProps {
  className?: string;
  showSubtitle?: boolean;
  subtitle?: string;
}

/**
 * Unified NOMOS Cloud Governance Engine brand logo.
 * Compact metallic cloud silhouette with unobstructed diagonal lightning-arrow,
 * exact wide geometric lowercase `nomos` glyphs in Sign-In Forest Green (#1B4332),
 * and uppercase CLOUD GOVERNANCE ENGINE tagline so it merges seamlessly on any light surface.
 */
export const NomosLogo: React.FC<NomosLogoProps> = ({
  className = "w-[148px]",
  showSubtitle = false,
  subtitle = "CLOUD GOVERNANCE ENGINE",
}) => {
  const uid = useId().replace(/:/g, "");
  const chromeOuterId = `nomos-chrome-outer-${uid}`;
  const chromeMidId = `nomos-chrome-mid-${uid}`;
  const boltGradId = `nomos-bolt-grad-${uid}`;
  const boltSheenId = `nomos-bolt-sheen-${uid}`;

  return (
    <div className={`inline-flex flex-col items-center select-none ${className}`}>
      <svg
        viewBox="4 0 214 86"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="w-full h-auto overflow-visible"
        role="img"
        aria-label="nomos"
      >
        <defs>
          <linearGradient id={chromeOuterId} x1="16" y1="12" x2="205" y2="70" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#475569" />
            <stop offset="35%" stopColor="#94A3B8" />
            <stop offset="70%" stopColor="#334155" />
            <stop offset="100%" stopColor="#1E293B" />
          </linearGradient>
          <linearGradient id={chromeMidId} x1="20" y1="14" x2="195" y2="68" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#E2E8F0" />
            <stop offset="50%" stopColor="#CBD5E1" />
            <stop offset="100%" stopColor="#94A3B8" />
          </linearGradient>
          <linearGradient id={boltGradId} x1="64" y1="84" x2="222" y2="4" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#143326" />
            <stop offset="50%" stopColor="#1B4332" />
            <stop offset="100%" stopColor="#10B981" />
          </linearGradient>
          <linearGradient id={boltSheenId} x1="148" y1="10" x2="218" y2="28" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#A7F3D0" stopOpacity="0.65" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Compact Metallic Cloud Bevel Frame (double contour like reference emblem) */}
        <g>
          {/* Left -> Top Dome (stops before upper-right lightning arrow) */}
          <path
            d="M 69 65 H 36 C 21.5 65 10 53.8 10 39.8 C 10 27.6 19 17.4 30.8 15.2 C 35.8 7.8 44.5 3.2 54.4 3.2 C 60 3.2 65.2 4.8 69.6 7.5 C 76.2 3.4 84 1.2 92.6 1.2 C 110.2 1.2 125.1 12.2 130 27"
            stroke={`url(#${chromeOuterId})`}
            strokeWidth="4.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M 69 65 H 36 C 21.5 65 10 53.8 10 39.8 C 10 27.6 19 17.4 30.8 15.2 C 35.8 7.8 44.5 3.2 54.4 3.2 C 60 3.2 65.2 4.8 69.6 7.5 C 76.2 3.4 84 1.2 92.6 1.2 C 110.2 1.2 125.1 12.2 130 27"
            stroke={`url(#${chromeMidId})`}
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Right Lobe -> Bottom Base (resumes cleanly after lower-left bolt) */}
          <path
            d="M 192 26.5 C 204 30.2 212 40.5 212 52.8 C 212 59.6 206.4 65 199.5 65 H 95"
            stroke={`url(#${chromeOuterId})`}
            strokeWidth="4.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M 192 26.5 C 204 30.2 212 40.5 212 52.8 C 212 59.6 206.4 65 199.5 65 H 95"
            stroke={`url(#${chromeMidId})`}
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>

        {/* Exact wide geometric lowercase `nomos` glyphs in Sign-In Forest Green (#1B4332), completely unobstructed */}
        <g fill="#1B4332">
          {/* n */}
          <path d="M 32 56 V 39.5 C 32 34.5 36.2 31.5 42.5 31.5 C 48.8 31.5 53 34.5 53 39.5 V 56 H 47.4 V 40.2 C 47.4 37.6 45.4 36.2 42.5 36.2 C 39.6 36.2 37.6 37.6 37.6 40.2 V 56 H 32 Z" />

          {/* o */}
          <path
            fillRule="evenodd"
            d="M 70.5 31.5 C 78.2 31.5 83.8 36.4 83.8 43.8 C 83.8 51.2 78.2 56.2 70.5 56.2 C 62.8 56.2 57.2 51.2 57.2 43.8 C 57.2 36.4 62.8 31.5 70.5 31.5 Z M 70.5 36.2 C 65.8 36.2 62.6 39.3 62.6 43.8 C 62.6 48.3 65.8 51.5 70.5 51.5 C 75.2 51.5 78.4 48.3 78.4 43.8 C 78.4 39.3 75.2 36.2 70.5 36.2 Z"
          />

          {/* m */}
          <path d="M 88.5 56 V 39.5 C 88.5 34.5 92.2 31.5 97.6 31.5 C 101 31.5 103.8 32.8 105.4 35 C 107 32.8 109.8 31.5 113.2 31.5 C 118.6 31.5 122.3 34.5 122.3 39.5 V 56 H 116.8 V 40.2 C 116.8 37.6 115 36.2 112.4 36.2 C 109.8 36.2 108 37.7 108 40.5 V 56 H 102.8 V 40.5 C 102.8 37.7 101 36.2 98.4 36.2 C 95.8 36.2 94 37.6 94 40.2 V 56 H 88.5 Z" />

          {/* o */}
          <path
            fillRule="evenodd"
            d="M 140 31.5 C 147.7 31.5 153.3 36.4 153.3 43.8 C 153.3 51.2 147.7 56.2 140 56.2 C 132.3 56.2 126.7 51.2 126.7 43.8 C 126.7 36.4 132.3 31.5 140 31.5 Z M 140 36.2 C 135.3 36.2 132.1 39.3 132.1 43.8 C 132.1 48.3 135.3 51.5 140 51.5 C 144.7 51.5 147.9 48.3 147.9 43.8 C 147.9 39.3 144.7 36.2 140 36.2 Z"
          />

          {/* s */}
          <path d="M 157.5 49.8 H 163.2 C 163.6 51.4 165.4 52.3 168.4 52.3 C 171.6 52.3 173.4 51.1 173.4 49.4 C 173.4 47.6 171.8 46.8 167.8 46.1 C 161.4 45 158 42.9 158 38.6 C 158 34.2 162 31.5 168 31.5 C 174 31.5 178 34.1 178.5 38.1 H 173 C 172.6 36.4 170.8 35.6 168 35.6 C 165.1 35.6 163.4 36.7 163.4 38.2 C 163.4 39.9 165 40.6 169.1 41.3 C 175.6 42.4 179 44.6 179 49.1 C 179 53.7 174.9 56.3 168.4 56.3 C 161.8 56.3 157.9 53.7 157.5 49.8 Z" />
        </g>

        {/* Bottom-left diagonal lightning tail (aligned cleanly below cloud baseline) */}
        <g>
          <path
            d="M 79 58 H 97 L 86 67 H 95 L 65 85 L 77 67.5 H 70 L 79 58 Z"
            fill={`url(#${boltGradId})`}
          />
          <path
            d="M 80 59.5 H 92.5 L 82.5 67.5 H 89 L 69 81 L 78 67 H 73 Z"
            stroke={`url(#${boltSheenId})`}
            strokeWidth="0.9"
            fill="none"
          />
        </g>

        {/* Top-right ascending zigzag lightning arrow (sits cleanly ABOVE `nomos`, never touching `s`) */}
        <g>
          <path
            d="M 134 29 L 154 11 L 160 19 L 182 5.5 L 176 1.5 L 201 1 L 195 23 L 188.5 16.5 L 159.5 32.5 L 153.5 23.5 L 143 29 Z"
            fill={`url(#${boltGradId})`}
          />
          <path
            d="M 137.5 28 L 154 12.8 L 160 20.5 L 184 6.5 L 179 2.8 L 198.5 2.4 L 194 20"
            stroke={`url(#${boltSheenId})`}
            strokeWidth="1"
            strokeLinecap="round"
            fill="none"
          />
        </g>
      </svg>

      {showSubtitle && (
        <div className="mt-0.5 flex items-center justify-center gap-1.5 w-full">
          <span className="h-px flex-1 max-w-[16px] bg-gradient-to-r from-transparent to-[#1B4332]/45" />
          <span className="w-1 h-1 rounded-full bg-[#1B4332]/75 shrink-0" />
          <span className="text-[7.5px] sm:text-[8px] font-semibold uppercase tracking-[0.11em] text-slate-600 whitespace-nowrap">
            {subtitle}
          </span>
          <span className="w-1 h-1 rounded-full bg-[#1B4332]/75 shrink-0" />
          <span className="h-px flex-1 max-w-[16px] bg-gradient-to-l from-transparent to-[#1B4332]/45" />
        </div>
      )}
    </div>
  );
};

interface NomosLogoMarkProps {
  className?: string;
  variant?: "default" | "green";
}

/** Compact icon emblem kept for backwards compatibility. */
export const NomosLogoMark: React.FC<NomosLogoMarkProps> = ({
  className = "w-8 h-8",
  variant = "green",
}) => {
  const uid = useId().replace(/:/g, "");
  const cloudStrokeId = `nomos-mark-cloud-${uid}`;
  const boltGradId = `nomos-mark-bolt-${uid}`;

  const boltStops =
    variant === "default"
      ? { start: "#0284C7", mid: "#0EA5E9", end: "#38BDF8" }
      : { start: "#143326", mid: "#1B4332", end: "#10B981" };

  return (
    <svg viewBox="0 0 68 54" fill="none" xmlns="http://www.w3.org/2000/svg" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={cloudStrokeId} x1="6" y1="10" x2="58" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#64748B" />
          <stop offset="50%" stopColor="#94A3B8" />
          <stop offset="100%" stopColor="#334155" />
        </linearGradient>
        <linearGradient id={boltGradId} x1="18" y1="48" x2="62" y2="6" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor={boltStops.start} />
          <stop offset="55%" stopColor={boltStops.mid} />
          <stop offset="100%" stopColor={boltStops.end} />
        </linearGradient>
      </defs>
      <path
        d="M21 43H13.5C8.25 43 4 38.75 4 33.5C4 28.88 7.29 25.03 11.67 24.18C12.74 18.21 17.96 13.7 24.2 13.7C26.2 13.7 28.1 14.17 29.78 15C32.24 10.65 36.9 7.7 42.25 7.7C50.12 7.7 56.5 14.08 56.5 21.95C56.5 22.63 56.45 23.3 56.36 23.96C60.74 24.89 64 28.77 64 33.42C64 38.71 59.71 43 54.42 43H29"
        stroke={`url(#${cloudStrokeId})`}
        strokeWidth="3.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M21 37.5H28.5L24 44H29.5L17.5 52L21.5 43H16.8L21 37.5Z" fill={`url(#${boltGradId})`} />
      <path
        d="M32 30.5L43.5 17.5L47.5 22.5L56.5 13L52 9.5L63.5 6.5L60.8 18L57.8 15.4L47.2 27.2L43.2 22.2L35.2 31.4L32 30.5Z"
        fill={`url(#${boltGradId})`}
      />
    </svg>
  );
};

interface NomosWordmarkProps {
  className?: string;
  showSubtitle?: boolean;
  subtitle?: string;
}

export const NomosWordmark: React.FC<NomosWordmarkProps> = ({
  className = "",
  showSubtitle = false,
  subtitle = "CLOUD GOVERNANCE ENGINE",
}) => (
  <span className={`inline-flex flex-col leading-none ${className}`}>
    <span
      className="nomos-wordmark lowercase font-bold tracking-[-0.035em] text-[#1B4332]"
      style={{ fontFamily: "'Outfit', 'Plus Jakarta Sans', system-ui, sans-serif" }}
    >
      nomos
    </span>
    {showSubtitle && (
      <span className="mt-0.5 text-[9px] font-semibold uppercase tracking-[0.08em] text-slate-500">
        {subtitle}
      </span>
    )}
  </span>
);
