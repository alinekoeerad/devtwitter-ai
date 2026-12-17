"use client";

import { useId } from "react";

interface DevTwitterLogoProps {
  className?: string;
}

export function DevTwitterLogo({ className = "w-7 h-7" }: DevTwitterLogoProps) {
  const uid = useId().replace(/:/g, "");
  const gradId = `dt-grad-${uid}`;
  const maskId = `dt-mask-${uid}`;

  return (
    <svg
      viewBox="0 0 100 100"
      className={className}
      aria-label="DevTwitter AI Logo"
      role="img"
    >
      <defs>
        <linearGradient id={gradId} x1="15%" y1="5%" x2="85%" y2="95%">
          <stop offset="0%" stopColor="var(--logo-grad-start)" />
          <stop offset="100%" stopColor="var(--logo-grad-end)" />
        </linearGradient>
        <mask id={maskId}>
          <rect x="0" y="0" width="100" height="100" fill="white" />
          <g transform="translate(27, 30) scale(1.92)">
            <path
              fill="black"
              d="M23.643 4.937c-.835.37-1.732.62-2.675.733.962-.576 1.7-1.49 2.048-2.578-.9.534-1.897.922-2.958 1.13-.85-.904-2.06-1.47-3.4-1.47-2.572 0-4.658 2.086-4.658 4.66 0 .364.042.718.12 1.06-3.873-.195-7.304-2.05-9.602-4.868-.4.69-.63 1.49-.63 2.342 0 1.616.823 3.043 2.072 3.878-.764-.025-1.482-.234-2.11-.583v.06c0 2.257 1.605 4.14 3.737 4.568-.392.106-.803.162-1.227.162-.3 0-.593-.028-.877-.082.593 1.85 2.313 3.198 4.352 3.234-1.595 1.25-3.604 1.995-5.786 1.995-.376 0-.747-.022-1.112-.065 2.062 1.323 4.51 2.093 7.14 2.093 8.57 0 13.255-7.098 13.255-13.254 0-.2-.005-.402-.014-.602.91-.658 1.7-1.477 2.323-2.41z"
            />
          </g>
        </mask>
      </defs>
      <path
        d="M 86.86 53.25 L 95.48 56.91 L 93.18 65.85 L 83.86 64.91 L 77.91 74.29 L 82.73 82.32 L 75.62 88.21 L 68.63 81.97 L 58.30 86.06 L 57.48 95.39 L 48.27 95.97 L 46.29 86.81 L 35.52 84.05 L 29.37 91.12 L 21.58 86.17 L 25.36 77.60 L 18.27 69.03 L 9.15 71.14 L 5.75 62.56 L 13.84 57.84 L 13.14 46.75 L 4.52 43.09 L 6.82 34.15 L 16.14 35.09 L 22.09 25.71 L 17.27 17.68 L 24.38 11.79 L 31.37 18.03 L 41.70 13.94 L 42.52 4.61 L 51.73 4.03 L 53.71 13.19 L 64.48 15.95 L 70.63 8.88 L 78.42 13.83 L 74.64 22.40 L 81.73 30.97 L 90.85 28.86 L 94.25 37.44 L 86.16 42.16 Z"
        fill={`url(#${gradId})`}
        mask={`url(#${maskId})`}
      />
    </svg>
  );
}
