"use client";

interface DevTwitterLogoProps {
  className?: string;
}

export function DevTwitterLogo({ className = "w-7 h-7" }: DevTwitterLogoProps) {
  return (
    <img
      src="/images/devtwitter-logo.jpg"
      alt="DevTwitter AI Logo"
      className={`${className} rounded-xl object-cover ring-1 ring-[var(--border-strong)] select-none`}
    />
  );
}
