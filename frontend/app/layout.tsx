import type { Metadata, Viewport } from "next";
import Sidebar from "@/components/Sidebar";
import TopStatus from "@/components/TopStatus";
import "./globals.css";

export const metadata: Metadata = {
  title: "凌霄 · Tribulation",
  description: "LLM-driven autonomous pentest · DAG · Blackboard",
};

export const viewport: Viewport = {
  themeColor: "#03060d",
  colorScheme: "dark",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        {/* 字体走浏览器侧加载，构建期不依赖外网；CSS variable 中已做 fallback */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400;500;600;700&family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&family=Noto+Sans+SC:wght@300;400;500;700&family=Noto+Serif+SC:wght@400;500;700&display=swap"
        />
      </head>
      <body>
        <div className="relative min-h-screen flex">
          <Sidebar />
          <div className="flex-1 flex flex-col min-h-screen min-w-0">
            <TopStatus />
            <main className="flex-1 min-w-0 px-6 md:px-10 lg:px-14 py-6 md:py-8">
              {children}
            </main>
            <footer className="px-6 md:px-10 lg:px-14 py-5">
              <div className="gold-line" />
              <div className="mt-3 flex flex-col md:flex-row items-start md:items-center justify-between gap-2 text-[11px] tracking-[0.18em] uppercase opacity-60 font-mono">
                <span>Lingxiao · Tribulation Core · v0.1.0</span>
                <span>玄夜既深 · 罗盘自转 · 剑气未收</span>
              </div>
            </footer>
          </div>
        </div>
      </body>
    </html>
  );
}

