"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { API_URL, clearTokens, isLoggedIn } from "@/lib/api";
import { t } from "@/lib/i18n";

const NAV = [
  { href: "/app", key: "nav.documents", icon: "🗂" },
  { href: "/app/chat", key: "nav.chat", icon: "💬" },
  { href: "/app/graph", key: "nav.graph", icon: "🕸" },
  { href: "/app/settings", key: "nav.settings", icon: "⚙" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/login");
    } else {
      setReady(true);
    }
  }, [router]);

  async function logout() {
    const refresh = localStorage.getItem("skw_refresh");
    if (refresh) {
      fetch(`${API_URL}/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      }).catch(() => {});
    }
    clearTokens();
    router.replace("/login");
  }

  if (!ready) return null;

  return (
    <div className="min-h-screen flex">
      <aside className="w-60 shrink-0 border-r border-line bg-white flex flex-col">
        <div className="flex items-center gap-2.5 px-4 py-5">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent font-display text-base font-bold text-white shadow-soft">
            R
          </span>
          <span className="font-display text-[15px] font-semibold tracking-tight text-ink">
            {t("app.name")}
          </span>
        </div>
        <nav className="flex-1 px-2.5 space-y-0.5">
          {NAV.map((item) => {
            const active =
              item.href === "/app" ? pathname === "/app" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-accent-weak text-accent-deep font-medium"
                    : "text-muted hover:bg-mist hover:text-ink"
                }`}
              >
                <span className="text-[15px] leading-none">{item.icon}</span>
                {t(item.key)}
              </Link>
            );
          })}
        </nav>
        <button
          onClick={logout}
          className="m-2.5 rounded-xl px-3 py-2 text-sm text-left text-muted hover:bg-mist hover:text-ink"
        >
          {t("auth.logout")}
        </button>
      </aside>
      <main className="flex-1 min-w-0">{children}</main>
    </div>
  );
}
