import type { Metadata, Viewport } from "next";
import { Geist } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Courtside",
  description: "NBA team stats, news, and predictions",
};

export const viewport: Viewport = {
  colorScheme: "dark",
  viewportFit: "cover",
  interactiveWidget: "resizes-content", // Android keyboards shrink the page
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}