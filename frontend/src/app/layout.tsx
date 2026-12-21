import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Vaidh — Legal Workspace",
  description: "A secure, collaborative workspace for legal teams.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
