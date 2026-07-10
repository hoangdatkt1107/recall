"use client";

import { useEffect, useState } from "react";
import type { Folder } from "@/lib/types";
import { t } from "@/lib/i18n";
import { ancestorIds } from "./util";

/**
 * Persistent folder tree (Finder/Notion-style). Click a row to navigate; nodes
 * are drop targets so you can drag documents/folders (or OS files) onto them.
 */
export default function FolderTree({
  folders,
  currentFolder,
  onNavigate,
  onDropTarget,
  dragActive,
}: {
  folders: Folder[];
  currentFolder: string | null;
  onNavigate: (id: string | null) => void;
  onDropTarget: (folderId: string | null, e: React.DragEvent) => void;
  dragActive: boolean;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [dropId, setDropId] = useState<string | "root" | null>(null);

  // Keep the path to the open folder expanded.
  useEffect(() => {
    if (!currentFolder) return;
    setExpanded((prev) => {
      const next = new Set(prev);
      for (const id of ancestorIds(folders, currentFolder)) next.add(id);
      return next;
    });
  }, [currentFolder, folders]);

  const childrenOf = (pid: string | null) =>
    folders.filter((f) => f.parent_id === pid).sort((a, b) => a.name.localeCompare(b.name));

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });

  const Node = ({ folder, depth }: { folder: Folder; depth: number }) => {
    const kids = childrenOf(folder.id);
    const isOpen = expanded.has(folder.id);
    const active = currentFolder === folder.id;
    return (
      <div>
        <div
          onClick={() => onNavigate(folder.id)}
          onDragOver={(e) => {
            e.preventDefault();
            setDropId(folder.id);
          }}
          onDragLeave={() => setDropId((d) => (d === folder.id ? null : d))}
          onDrop={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDropId(null);
            onDropTarget(folder.id, e);
          }}
          style={{ paddingLeft: depth * 12 + 4 }}
          className={`flex cursor-pointer items-center gap-1 rounded py-1 pr-1 text-sm ${
            active ? "bg-line font-medium text-ink" : "text-muted hover:bg-accent-weak"
          } ${dropId === folder.id ? "ring-2 ring-accent" : ""}`}
        >
          {kids.length > 0 ? (
            <button
              onClick={(e) => {
                e.stopPropagation();
                toggle(folder.id);
              }}
              className="w-4 shrink-0 text-faint"
            >
              {isOpen ? "▾" : "▸"}
            </button>
          ) : (
            <span className="w-4 shrink-0" />
          )}
          <span className="shrink-0">📁</span>
          <span className="truncate">{folder.name}</span>
        </div>
        {isOpen && kids.map((k) => <Node key={k.id} folder={k} depth={depth + 1} />)}
      </div>
    );
  };

  return (
    <div className="text-sm">
      <div
        onClick={() => onNavigate(null)}
        onDragOver={(e) => {
          e.preventDefault();
          setDropId("root");
        }}
        onDragLeave={() => setDropId((d) => (d === "root" ? null : d))}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setDropId(null);
          onDropTarget(null, e);
        }}
        className={`flex cursor-pointer items-center gap-1 rounded px-1.5 py-1 font-medium ${
          currentFolder === null ? "bg-line text-ink" : "text-muted hover:bg-accent-weak"
        } ${dropId === "root" ? "ring-2 ring-accent" : ""}`}
      >
        <span>🗂️</span>
        <span className="truncate">{t("browser.allFiles")}</span>
      </div>
      {childrenOf(null).map((f) => (
        <Node key={f.id} folder={f} depth={1} />
      ))}
      {dragActive && (
        <p className="mt-3 px-1.5 text-xs text-faint">↳ {t("browser.moveHere")}</p>
      )}
    </div>
  );
}
