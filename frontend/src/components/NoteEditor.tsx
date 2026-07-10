"use client";

import { useEffect, useRef, useState } from "react";
import { useCreateBlockNote } from "@blocknote/react";
import type { PartialBlock } from "@blocknote/core";
import "@blocknote/core/fonts/inter.css";
import "@blocknote/mantine/style.css";
import { apiJson } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { DocDetail } from "@/lib/types";
import EditorSurface from "./EditorSurface";

const SAVE_DEBOUNCE_MS = 1500;

export default function NoteEditor({ documentId }: { documentId: string }) {
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [title, setTitle] = useState("");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved">("idle");
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    apiJson<DocDetail>(`/documents/${documentId}`).then((d) => {
      setDoc(d);
      setTitle(d.title);
    });
  }, [documentId]);

  if (!doc) return <p className="p-8 text-sm text-muted">{t("common.loading")}</p>;

  const scheduleSave = (payload: { title?: string; content?: unknown }) => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    setSaveState("saving");
    saveTimer.current = setTimeout(async () => {
      await apiJson(`/documents/${documentId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setSaveState("saved");
    }, SAVE_DEBOUNCE_MS);
  };

  return (
    <EditorInner
      doc={doc}
      title={title}
      setTitle={setTitle}
      saveState={saveState}
      scheduleSave={scheduleSave}
    />
  );
}

function EditorInner({
  doc,
  title,
  setTitle,
  saveState,
  scheduleSave,
}: {
  doc: DocDetail;
  title: string;
  setTitle: (v: string) => void;
  saveState: "idle" | "saving" | "saved";
  scheduleSave: (payload: { title?: string; content?: unknown }) => void;
}) {
  const initial =
    Array.isArray(doc.content) && doc.content.length > 0
      ? (doc.content as PartialBlock[])
      : undefined;
  const editor = useCreateBlockNote({ initialContent: initial });

  return (
    <div className="h-screen flex flex-col">
      <div className="flex items-center gap-3 border-b border-line bg-white px-6 py-3">
        <input
          value={title}
          onChange={(e) => {
            setTitle(e.target.value);
            scheduleSave({ title: e.target.value, content: editor.document });
          }}
          className="flex-1 text-lg font-semibold outline-none bg-transparent"
          placeholder={t("docs.untitled")}
        />
        <span className="text-xs text-faint">
          {saveState === "saving" ? t("docs.saving") : saveState === "saved" ? t("docs.saved") : ""}
        </span>
      </div>
      {doc.type === "file" && (
        <div className="bg-amber-50 border-b border-amber-200 px-6 py-2">
          <p className="text-xs text-amber-800">{t("editor.fileNotice")}</p>
        </div>
      )}
      <EditorSurface
        editor={editor}
        onChange={() => scheduleSave({ content: editor.document })}
      />
    </div>
  );
}
