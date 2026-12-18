"use client";

import { BASE_PATH } from "@/lib/api";

interface DevTwitterLogoProps {
  className?: string;
}

export function DevTwitterLogo({ className = "w-7 h-7" }: DevTwitterLogoProps) {
  return (
    <>
      <img
        src={`${BASE_PATH}/images/devtwitter-logo.jpg`}
        alt="DevTwitter AI Logo"
        className={`logo-img-dark ${className} object-cover select-none`}
      />
      <img
        src={`${BASE_PATH}/images/devtwitter-logo-light.jpg`}
        alt="DevTwitter AI Logo"
        className={`logo-img-light ${className} object-cover select-none`}
      />
    </>
  );
}
