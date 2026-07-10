"use client";

import { useState } from "react";
import type { Folder } from "@/lib/types";
import { t } from "@/lib/i18n";

/**
 * Folder picker for "Move to", the click-only alternative to drag-and-drop.
 * Invalid targets (the moved folder itself or its descendants) are disabled.
 */
export default function MoveToModal({
  folders,
  disabledIds,
  onMove,
  onClose,
  count,
}: {
  folders: Folder[];
  disabledIds: Set<string>;
  onMove: (target: string | null) => void;
  onClose: () => void;
  count: number;
}) {
  const [target, setTarget] = useState<string | null>(null);

  const childrenOf = (pid: string | null) =>
    folders.filter((f) => f.parent_id === pid).sort((a, b) => a.name.localeCompare(b.name));

  const Row = ({ folder, depth }: { folder: Folder; depth: number }) => {
    const disabled = disabledIds.has(folder.id);
    return (
      <div>
        <button
          disabled={disabled}
          onClick={() => setTarget(folder.id)}
          style={{ paddingLeft: depth * 16 + 12 }}
          className={`flex w-full items-center gap-2 py-1.5 pr-3 text-left text-sm ${
            disabled
              ? "cursor-not-allowed text-faint"
              : target === folder.id
                ? "bg-accent-weak text-accent-deep"
                : "text-ink hover:bg-accent-weak"
          }`}
        >
          <span>📁</span>
          <span className="truncate">{folder.name}</span>
        </button>
        {childrenOf(folder.id).map((k) => (
          <Row key={k.id} folder={k} depth={depth + 1} />
        ))}
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-8" onClick={onClose}>
      <div
        className="flex max-h-[70vh] w-full max-w-md flex-col rounded-xl bg-white shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="border-b border-line px-5 py-3">
          <h2 className="font-semibold">{t("browser.moveModalTitle")}</h2>
          <p className="text-xs text-muted">
            {count} {t("browser.selected")}
          </p>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto py-2">
          <button
            onClick={() => setTarget(null)}
            className={`flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm ${
              target === null ? "bg-accent-weak text-accent-deep" : "text-ink hover:bg-accent-weak"
            }`}
          >
            <span>🗂️</span>
            <span>{t("browser.allFiles")}</span>
          </button>
          {childrenOf(null).map((f) => (
            <Row key={f.id} folder={f} depth={1} />
          ))}
        </div>
        <div className="flex justify-end gap-2 border-t border-line px-5 py-3">
          <button onClick={onClose} className="rounded-xl px-4 py-2 text-sm text-muted hover:bg-accent-weak">
            {t("common.cancel")}
          </button>
          <button
            onClick={() => onMove(target)}
            className="rounded-xl bg-accent px-4 py-2 text-sm font-medium text-white"
          >
            {t("browser.moveHere")}
          </button>
        </div>
      </div>
    </div>
  );
}
