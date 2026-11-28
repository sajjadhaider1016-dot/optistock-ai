import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "OptiStock AI — Intelligent Inventory. Mathematical Decisions.", template: "%s · OptiStock AI" },
  description: "Forecasting-driven inventory decision support: demand forecasting, EOQ / safety stock / reorder points, constrained optimization and historical policy simulation.",
};

export const viewport: Viewport = { themeColor: "#0b1220" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
