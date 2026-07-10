"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiJson, clearTokens } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { UserProfile, UserSettings } from "@/lib/types";

// Cloud hides the Ollama option; set NEXT_PUBLIC_ALLOW_OLLAMA=true for local dev
const ALLOW_OLLAMA = process.env.NEXT_PUBLIC_ALLOW_OLLAMA === "true";

export default function SettingsPage() {
  const router = useRouter();
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [geminiKey, setGeminiKey] = useState("");
  const [msg, setMsg] = useState("");
  const [pwCurrent, setPwCurrent] = useState("");
  const [pwNew, setPwNew] = useState("");
  const [pwMsg, setPwMsg] = useState("");
  const [deletePw, setDeletePw] = useState("");

  useEffect(() => {
    apiJson<UserSettings>("/settings").then(setSettings).catch(() => {});
    apiJson<UserProfile>("/auth/me").then(setProfile).catch(() => {});
  }, []);

  if (!settings || !profile)
    return <p className="p-8 text-sm text-muted">{t("common.loading")}</p>;

  async function saveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    const updated = await apiJson<UserSettings>("/settings", {
      method: "PUT",
      body: JSON.stringify({
        llm_provider: settings.llm_provider,
        ollama_model: settings.ollama_model,
        gemini_model: settings.gemini_model,
        ...(geminiKey ? { gemini_key: geminiKey } : {}),
      }),
    });
    setSettings(updated);
    setGeminiKey("");
    setMsg(t("settings.savedOk"));
    setTimeout(() => setMsg(""), 2500);
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwMsg("");
    try {
      await apiJson("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: pwCurrent, new_password: pwNew }),
      });
      // Password change invalidates all sessions server-side
      clearTokens();
      router.replace("/login");
    } catch (err) {
      setPwMsg(err instanceof Error ? err.message : t("common.error"));
    }
  }

  async function deleteAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!confirm(t("settings.deleteWarning"))) return;
    await apiJson("/auth/delete-account", {
      method: "POST",
      body: JSON.stringify({ password: deletePw }),
    });
    clearTokens();
    router.replace("/register");
  }

  const inputCls = "w-full rounded-xl border border-line px-3 py-2 text-sm";
  const cardCls = "bg-white rounded-xl border border-line p-6 space-y-4";

  return (
    <div className="p-8 max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">{t("settings.title")}</h1>

      <form onSubmit={saveSettings} className={cardCls}>
        <h2 className="font-semibold">{t("settings.aiProvider")}</h2>
        {ALLOW_OLLAMA && (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              checked={settings.llm_provider === "ollama"}
              onChange={() => setSettings({ ...settings, llm_provider: "ollama" })}
            />
            {t("settings.providerOllama")}
          </label>
        )}
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            checked={settings.llm_provider === "gemini"}
            onChange={() => setSettings({ ...settings, llm_provider: "gemini" })}
          />
          {t("settings.providerGemini")}
        </label>

        {ALLOW_OLLAMA && settings.llm_provider === "ollama" && (
          <div>
            <label className="text-sm font-medium">{t("settings.ollamaModel")}</label>
            <input
              className={inputCls}
              value={settings.ollama_model}
              onChange={(e) => setSettings({ ...settings, ollama_model: e.target.value })}
            />
          </div>
        )}

        {settings.llm_provider === "gemini" && (
          <>
            <div>
              <label className="text-sm font-medium">{t("settings.geminiModel")}</label>
              <input
                className={inputCls}
                value={settings.gemini_model}
                onChange={(e) => setSettings({ ...settings, gemini_model: e.target.value })}
              />
            </div>
            <div>
              <label className="text-sm font-medium">{t("settings.geminiKey")}</label>
              <input
                type="password"
                className={inputCls}
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                placeholder={settings.has_gemini_key ? "••••••••" : "AIza…"}
              />
              <p className="text-xs text-faint mt-1">
                {settings.has_gemini_key ? t("settings.geminiKeySet") : t("settings.geminiKeyHint")}
              </p>
            </div>
          </>
        )}

        <div className="flex items-center gap-3">
          <button className="rounded-xl bg-accent text-white px-4 py-2 text-sm font-medium">
            {t("settings.save")}
          </button>
          {msg && <span className="text-sm text-green-600">{msg}</span>}
        </div>
      </form>

      <div className={cardCls}>
        <h2 className="font-semibold">{t("settings.profile")}</h2>
        <p className="text-sm text-muted">{profile.email}</p>
        <form onSubmit={changePassword} className="space-y-3">
          <h3 className="text-sm font-medium">{t("settings.changePassword")}</h3>
          <input
            type="password" required className={inputCls} value={pwCurrent}
            placeholder={t("settings.currentPassword")}
            onChange={(e) => setPwCurrent(e.target.value)}
          />
          <input
            type="password" required minLength={8} className={inputCls} value={pwNew}
            placeholder={t("settings.newPassword")}
            onChange={(e) => setPwNew(e.target.value)}
          />
          {pwMsg && <p className="text-sm text-red-600">{pwMsg}</p>}
          <button className="rounded-xl border border-line px-4 py-2 text-sm font-medium">
            {t("settings.changePassword")}
          </button>
        </form>
      </div>

      <form onSubmit={deleteAccount} className={`${cardCls} border-red-200`}>
        <h2 className="font-semibold text-red-700">{t("settings.dangerZone")}</h2>
        <p className="text-sm text-muted">{t("settings.deleteWarning")}</p>
        <input
          type="password" required className={inputCls} value={deletePw}
          placeholder={t("auth.password")}
          onChange={(e) => setDeletePw(e.target.value)}
        />
        <button className="rounded-xl bg-red-600 text-white px-4 py-2 text-sm font-medium">
          {t("settings.deleteAccount")}
        </button>
      </form>
    </div>
  );
}
