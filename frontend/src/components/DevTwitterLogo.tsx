"use client";

interface DevTwitterLogoProps {
  className?: string;
}

export function DevTwitterLogo({ className = "w-7 h-7" }: DevTwitterLogoProps) {
  return (
    <>
      <img
        src="/images/devtwitter-logo.jpg"
        alt="DevTwitter AI Logo"
        className={`logo-img-dark ${className} object-cover select-none`}
      />
      <img
        src="/images/devtwitter-logo-light.jpg"
        alt="DevTwitter AI Logo"
        className={`logo-img-light ${className} object-cover select-none`}
      />
    </>
  );
}
