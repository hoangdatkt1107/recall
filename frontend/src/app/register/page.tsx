"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { API_URL, setTokens } from "@/lib/api";
import { t } from "@/lib/i18n";

export default function RegisterPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${API_URL}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, display_name: displayName }),
      });
      const data = await res.json();
      if (!res.ok) {
        const detail = typeof data.detail === "string" ? data.detail : t("common.error");
        throw new Error(detail);
      }
      setTokens(data.access_token, data.refresh_token);
      router.replace("/app");
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 bg-white rounded-xl border border-line p-8 shadow-soft">
        <div>
          <h1 className="text-xl font-semibold">{t("auth.register")}</h1>
          <p className="text-sm text-muted">{t("app.name")}</p>
        </div>
        <input
          type="email" required placeholder={t("auth.email")} value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-xl border border-line px-3 py-2 text-sm"
        />
        <input
          type="text" placeholder={t("auth.displayName")} value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          className="w-full rounded-xl border border-line px-3 py-2 text-sm"
        />
        <input
          type="password" required minLength={8} placeholder={t("auth.password")} value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full rounded-xl border border-line px-3 py-2 text-sm"
        />
        <p className="text-xs text-faint">{t("auth.passwordHint")}</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button disabled={busy} className="w-full rounded-xl bg-accent text-white py-2 text-sm font-medium disabled:opacity-50">
          {t("auth.register")}
        </button>
        <p className="text-sm text-muted">
          {t("auth.haveAccount")}{" "}
          <Link href="/login" className="text-ink underline">{t("auth.login")}</Link>
        </p>
      </form>
    </main>
  );
}
