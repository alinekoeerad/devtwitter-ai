import type { Metadata } from "next";
import { JetBrains_Mono, Vazirmatn } from "next/font/google";
import "./globals.css";

const vazirmatn = Vazirmatn({
  subsets: ["arabic", "latin"],
  variable: "--font-vazirmatn",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

const basePath = (process.env.NEXT_PUBLIC_BASE_PATH || "").replace(/\/+$/, "");

export const metadata: Metadata = {
  title: "DevTwitter AI | دستیار هوشمند آرشیو دو توییتر",
  description:
    "جستجوی هوشمند و پرسش‌وپاسخ مبتنی بر RAG روی آرشیو کانال تلگرامی DevTwitter | توییت برنامه نویسی",
  icons: {
    icon: `${basePath}/images/devtwitter-logo.jpg`,
    apple: `${basePath}/images/devtwitter-logo.jpg`,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="fa"
      dir="rtl"
      data-theme="dark"
      className={`${vazirmatn.variable} ${jetbrainsMono.variable}`}
    >
      <body className="antialiased bg-app text-main selection:bg-cyan-500/30">
        {children}
      </body>
    </html>
  );
}
