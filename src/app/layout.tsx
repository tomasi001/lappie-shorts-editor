import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Lappie Shorts Editor",
  description: "Turn long-form footage into polished vertical shorts with animated subtitles",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased">
        {children}
      </body>
    </html>
  );
}
