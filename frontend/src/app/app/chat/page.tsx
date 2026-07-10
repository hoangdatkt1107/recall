"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { API_URL, apiJson, getAccessToken } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { ChatMessage, ChatSession, Citation } from "@/lib/types";

interface LiveMessage {
  role: "user" | "assistant";
  content: string;
  citations: Citation[] | null;
}

interface CitationGroup {
  document_id: string;
  document_title: string;
  folder_id: string | null;
  folder_path: string;
  indices: number[];
  snippet: string;
}

/** Collapse per-chunk citations into one row per document, keeping [n] refs. */
function groupCitations(citations: Citation[]): CitationGroup[] {
  const groups = new Map<string, CitationGroup>();
  for (const c of citations) {
    const existing = groups.get(c.document_id);
    if (existing) {
      existing.indices.push(c.index);
    } else {
      groups.set(c.document_id, {
        document_id: c.document_id,
        document_title: c.document_title,
        folder_id: c.folder_id ?? null,
        folder_path: c.folder_path ?? "",
        indices: [c.index],
        snippet: c.snippet,
      });
    }
  }
  return [...groups.values()];
}

export default function ChatPage() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [messages, setMessages] = useState<LiveMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadSessions = useCallback(async () => {
    const rows = await apiJson<ChatSession[]>("/chat/sessions");
    setSessions(rows);
    return rows;
  }, []);

  useEffect(() => {
    loadSessions().catch(() => {});
  }, [loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function openSession(id: string) {
    setActive(id);
    const rows = await apiJson<ChatMessage[]>(`/chat/sessions/${id}/messages`);
    setMessages(rows.map((m) => ({ role: m.role, content: m.content, citations: m.citations })));
  }

  async function newSession() {
    const session = await apiJson<ChatSession>("/chat/sessions", { method: "POST" });
    await loadSessions();
    setActive(session.id);
    setMessages([]);
  }

  async function send() {
    const question = input.trim();
    if (!question || streaming) return;

    let sessionId = active;
    if (!sessionId) {
      const session = await apiJson<ChatSession>("/chat/sessions", { method: "POST" });
      sessionId = session.id;
      setActive(sessionId);
    }

    setInput("");
    setStreaming(true);
    setMessages((m) => [
      ...m,
      { role: "user", content: question, citations: null },
      { role: "assistant", content: "", citations: null },
    ]);

    try {
      const res = await fetch(`${API_URL}/chat/sessions/${sessionId}/messages`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getAccessToken()}`,
        },
        body: JSON.stringify({ message: question }),
      });
      if (!res.ok || !res.body) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail ?? t("common.error"));
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const patchAssistant = (patch: Partial<LiveMessage>) =>
        setMessages((m) => {
          const copy = [...m];
          const last = copy[copy.length - 1];
          copy[copy.length - 1] = { ...last, ...patch, content: patch.content ?? last.content };
          return copy;
        });

      let answer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const rawEvent of events) {
          const lines = rawEvent.split("\n");
          const eventType = lines.find((l) => l.startsWith("event:"))?.slice(6).trim();
          const dataLine = lines.find((l) => l.startsWith("data:"))?.slice(5).trim();
          if (!eventType || dataLine === undefined) continue;
          if (eventType === "citations") {
            patchAssistant({ citations: JSON.parse(dataLine) as Citation[] });
          } else if (eventType === "token") {
            answer += JSON.parse(dataLine) as string;
            patchAssistant({ content: answer });
          } else if (eventType === "error") {
            answer += `\n⚠ ${JSON.parse(dataLine)}`;
            patchAssistant({ content: answer });
          }
        }
      }
    } catch (err) {
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = {
          role: "assistant",
          content: `⚠ ${err instanceof Error ? err.message : t("common.error")}`,
          citations: null,
        };
        return copy;
      });
    } finally {
      setStreaming(false);
      loadSessions().catch(() => {});
    }
  }

  return (
    <div className="h-screen flex">
      <aside className="w-60 shrink-0 border-r border-line bg-white flex flex-col">
        <div className="p-3">
          <button
            onClick={newSession}
            className="w-full rounded-xl bg-accent text-white py-2 text-sm font-medium"
          >
            {t("chat.newChat")}
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {sessions.length === 0 && (
            <p className="text-xs text-faint px-2">{t("chat.noSessions")}</p>
          )}
          {sessions.map((s) => (
            <button
              key={s.id}
              onClick={() => openSession(s.id)}
              className={`w-full text-left rounded-xl px-3 py-2 text-sm truncate ${
                active === s.id ? "bg-mist font-medium" : "text-muted hover:bg-mist"
              }`}
            >
              {s.title}
            </button>
          ))}
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {messages.length === 0 && (
            <p className="text-sm text-faint mt-12 text-center">{t("chat.empty")}</p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
              <div
                className={`max-w-[75%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                  m.role === "user" ? "bg-accent text-white" : "bg-white border border-line"
                }`}
              >
                {m.content || (streaming && i === messages.length - 1 ? t("chat.thinking") : "")}
                {m.role === "assistant" && m.citations && m.citations.length > 0 && (
                  <div className="mt-3 border-t border-line pt-2 space-y-1.5">
                    <p className="text-xs font-semibold text-muted">{t("chat.sources")}</p>
                    {groupCitations(m.citations).map((g) => (
                      <div key={g.document_id} className="flex items-center gap-2 text-xs">
                        <span className="text-faint shrink-0">
                          {g.indices.map((n) => `[${n}]`).join("")}
                        </span>
                        <Link
                          href={`/app/doc/${g.document_id}`}
                          className="font-medium text-ink hover:underline truncate"
                          title={g.snippet}
                        >
                          {g.document_title}
                        </Link>
                        <Link
                          href={
                            g.folder_id
                              ? `/app?folder=${g.folder_id}&highlight=${g.document_id}`
                              : `/app?highlight=${g.document_id}`
                          }
                          className="text-faint hover:underline truncate shrink-0"
                        >
                          📁 {g.folder_path || t("docs.rootFolder")}
                        </Link>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
        <div className="border-t border-line bg-white p-4 flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send()}
            placeholder={t("chat.placeholder")}
            className="flex-1 rounded-xl border border-line px-3 py-2 text-sm"
            disabled={streaming}
          />
          <button
            onClick={send}
            disabled={streaming || !input.trim()}
            className="rounded-xl bg-accent text-white px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            {t("chat.send")}
          </button>
        </div>
      </div>
    </div>
  );
}
