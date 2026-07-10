"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { API_URL, api, apiJson, getAccessToken } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { Doc, FileRecord, Folder, SearchResult, Workspace } from "@/lib/types";
import FolderTree from "./FolderTree";
import ContextMenu, { type MenuItem } from "./ContextMenu";
import MoveToModal from "./MoveToModal";
import { ancestorIds, descendantFolderIds, type DragItem } from "./util";

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-amber-100 text-amber-700",
  processing: "bg-accent-weak text-accent-deep",
  indexed: "bg-green-100 text-green-700",
  failed: "bg-red-100 text-red-700",
  empty: "bg-mist text-muted",
};

type SortKey = "name" | "modified" | "type";

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function FileBrowser() {
  return (
    <Suspense>
      <Browser />
    </Suspense>
  );
}

function Browser() {
  const router = useRouter();
  const params = useSearchParams();
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [filesByDoc, setFilesByDoc] = useState<Record<string, FileRecord>>({});
  const [currentFolder, setCurrentFolder] = useState<string | null>(params.get("folder"));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);

  const [sortKey, setSortKey] = useState<SortKey>("name");
  const [view, setView] = useState<"list" | "grid">("list");
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const [creatingFolder, setCreatingFolder] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const [menu, setMenu] = useState<{ x: number; y: number; items: MenuItem[] } | null>(null);
  const [moveTargets, setMoveTargets] = useState<DragItem[] | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [dropFolder, setDropFolder] = useState<string | null>(null);
  const [externalOver, setExternalOver] = useState(false);

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dragItemsRef = useRef<DragItem[]>([]);
  const uploadInput = useRef<HTMLInputElement>(null);

  const load = useCallback(async (folder: string | null) => {
    const [workspaces, folderRows, docRows, fileRows] = await Promise.all([
      apiJson<Workspace[]>("/workspaces"),
      apiJson<Folder[]>("/folders"),
      apiJson<Doc[]>(`/documents?folder_id=${folder ?? "root"}`),
      apiJson<FileRecord[]>("/files"),
    ]);
    setWorkspace(workspaces[0]);
    setFolders(folderRows);
    setDocs(docRows);
    setFilesByDoc(Object.fromEntries(fileRows.map((f) => [f.document_id, f])));
    setLoading(false);
  }, []);

  useEffect(() => {
    load(currentFolder).catch(() => setLoading(false));
  }, [load, currentFolder]);

  // Refetch on tab focus, and poll only while something is indexing, so an idle
  // app makes no requests (lets the container scale to zero).
  const anyIndexing = docs.some(
    (d) => d.index_status === "pending" || d.index_status === "processing"
  );
  useEffect(() => {
    const onFocus = () => load(currentFolder).catch(() => {});
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [load, currentFolder]);
  useEffect(() => {
    if (!anyIndexing) return;
    const timer = setInterval(() => load(currentFolder).catch(() => {}), 4000);
    return () => clearInterval(timer);
  }, [anyIndexing, load, currentFolder]);

  // Debounced quick search across title + extracted content.
  useEffect(() => {
    if (searchTimer.current) clearTimeout(searchTimer.current);
    if (query.trim().length < 2) {
      setResults(null);
      return;
    }
    searchTimer.current = setTimeout(async () => {
      const rows = await apiJson<SearchResult[]>(
        `/documents/search?q=${encodeURIComponent(query.trim())}`
      );
      setResults(rows);
    }, 250);
  }, [query]);

  const folderById = useMemo(() => Object.fromEntries(folders.map((f) => [f.id, f])), [folders]);
  const childFolders = folders.filter((f) => f.parent_id === (currentFolder ?? null));

  const breadcrumbs = useMemo(() => {
    const chain = ancestorIds(folders, currentFolder).map((id) => folderById[id]).reverse();
    return chain.filter(Boolean) as Folder[];
  }, [currentFolder, folders, folderById]);

  const sortedFolders = useMemo(() => {
    const arr = [...childFolders];
    if (sortKey === "modified") arr.sort((a, b) => b.created_at.localeCompare(a.created_at));
    else arr.sort((a, b) => a.name.localeCompare(b.name));
    return arr;
  }, [childFolders, sortKey]);

  const sortedDocs = useMemo(() => {
    const arr = [...docs];
    if (sortKey === "name") arr.sort((a, b) => a.title.localeCompare(b.title));
    else if (sortKey === "type") arr.sort((a, b) => a.type.localeCompare(b.type) || a.title.localeCompare(b.title));
    else arr.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
    return arr;
  }, [docs, sortKey]);

  // navigation
  function goToFolder(id: string | null) {
    setQuery("");
    setSelected(new Set());
    setCurrentFolder(id);
    setLoading(true);
    router.replace(id ? `/app?folder=${id}` : "/app");
  }

  // selection
  const kindOf = useCallback(
    (id: string): "folder" | "doc" => (folderById[id] ? "folder" : "doc"),
    [folderById]
  );
  function toggleSelect(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  // mutations
  async function createFolder(name: string) {
    if (!workspace || !name.trim()) return;
    await apiJson("/folders", {
      method: "POST",
      body: JSON.stringify({ workspace_id: workspace.id, name: name.trim(), parent_id: currentFolder }),
    });
    load(currentFolder);
  }
  async function createNote() {
    if (!workspace) return;
    const doc = await apiJson<Doc>("/documents", {
      method: "POST",
      body: JSON.stringify({ workspace_id: workspace.id, title: t("docs.untitled"), folder_id: currentFolder }),
    });
    router.push(`/app/doc/${doc.id}`);
  }
  async function rename(id: string, value: string) {
    const name = value.trim();
    setRenamingId(null);
    if (!name) return;
    const isFolder = kindOf(id) === "folder";
    await apiJson(isFolder ? `/folders/${id}` : `/documents/${id}`, {
      method: "PATCH",
      body: JSON.stringify(isFolder ? { name } : { title: name }),
    });
    load(currentFolder);
  }
  async function moveOne(item: DragItem, target: string | null) {
    if (item.kind === "folder") {
      if (target !== null && descendantFolderIds(folders, item.id).has(target)) return; // into itself
      await apiJson(`/folders/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify(target === null ? { move_to_root: true } : { parent_id: target }),
      });
    } else {
      await apiJson(`/documents/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify(target === null ? { move_to_root: true } : { folder_id: target }),
      });
    }
  }
  async function moveMany(items: DragItem[], target: string | null) {
    await Promise.allSettled(items.map((it) => moveOne(it, target)));
    setSelected(new Set());
    setMoveTargets(null);
    load(currentFolder);
  }
  async function removeItems(items: DragItem[]) {
    if (!confirm(t("docs.deleteConfirm"))) return;
    await Promise.allSettled(
      items.map((it) =>
        apiJson(it.kind === "folder" ? `/folders/${it.id}` : `/documents/${it.id}`, { method: "DELETE" })
      )
    );
    setSelected(new Set());
    load(currentFolder);
  }
  async function uploadFiles(fileList: FileList, folderId: string | null) {
    if (!workspace || !fileList.length) return;
    setUploading(true);
    setError("");
    try {
      for (const file of Array.from(fileList)) {
        const form = new FormData();
        form.append("file", file);
        const q = `/files?workspace_id=${workspace.id}${folderId ? `&folder_id=${folderId}` : ""}`;
        await api(q, { method: "POST", body: form });
      }
      load(currentFolder);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.error"));
    } finally {
      setUploading(false);
      if (uploadInput.current) uploadInput.current.value = "";
    }
  }
  function download(file: FileRecord) {
    fetch(`${API_URL}/files/${file.id}/download`, { headers: { Authorization: `Bearer ${getAccessToken()}` } })
      .then((r) => r.blob())
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = file.original_name;
        a.click();
        URL.revokeObjectURL(url);
      });
  }

  // drag & drop
  function beginDrag(item: DragItem) {
    const ids = selected.has(item.id) && selected.size > 1 ? [...selected] : [item.id];
    dragItemsRef.current = ids.map((id) => ({ id, kind: kindOf(id) }));
    setDragActive(true);
  }
  function handleDropTarget(target: string | null, e: React.DragEvent) {
    if (e.dataTransfer.files && e.dataTransfer.files.length) {
      uploadFiles(e.dataTransfer.files, target);
    } else {
      const items = dragItemsRef.current;
      dragItemsRef.current = [];
      if (items.length) void moveMany(items, target);
    }
    setDragActive(false);
    setExternalOver(false);
  }
  const dragProps = (item: DragItem) => ({
    draggable: true,
    onDragStart: (e: React.DragEvent) => {
      beginDrag(item);
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", item.id);
    },
    onDragEnd: () => {
      dragItemsRef.current = [];
      setDragActive(false);
    },
  });
  const folderDropProps = (folderId: string) => ({
    onDragOver: (e: React.DragEvent) => {
      e.preventDefault();
      setDropFolder(folderId);
    },
    onDragLeave: () => setDropFolder((d) => (d === folderId ? null : d)),
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setDropFolder(null);
      handleDropTarget(folderId, e);
    },
  });

  // context menus
  function openMenu(e: React.MouseEvent, items: MenuItem[]) {
    e.preventDefault();
    e.stopPropagation();
    setMenu({ x: e.clientX, y: e.clientY, items });
  }
  function moveTargetsFor(item: DragItem): DragItem[] {
    return selected.has(item.id) && selected.size > 1
      ? [...selected].map((id) => ({ id, kind: kindOf(id) }))
      : [item];
  }
  function docMenu(doc: Doc): MenuItem[] {
    const item: DragItem = { kind: "doc", id: doc.id };
    const file = filesByDoc[doc.id];
    const menu: MenuItem[] = [
      { label: t("browser.open"), onClick: () => router.push(`/app/doc/${doc.id}`) },
      { label: t("docs.rename"), onClick: () => startRename(doc.id, doc.title) },
      { label: t("docs.moveTo"), onClick: () => setMoveTargets(moveTargetsFor(item)) },
    ];
    if (file) menu.push({ label: t("browser.download"), onClick: () => download(file) });
    menu.push({ label: t("docs.delete"), danger: true, divider: true, onClick: () => removeItems(moveTargetsFor(item)) });
    return menu;
  }
  function folderMenu(folder: Folder): MenuItem[] {
    const item: DragItem = { kind: "folder", id: folder.id };
    return [
      { label: t("browser.open"), onClick: () => goToFolder(folder.id) },
      { label: t("docs.rename"), onClick: () => startRename(folder.id, folder.name) },
      { label: t("browser.newSubfolder"), onClick: () => goToFolder(folder.id) },
      { label: t("docs.moveTo"), onClick: () => setMoveTargets(moveTargetsFor(item)) },
      { label: t("docs.delete"), danger: true, divider: true, onClick: () => removeItems([item]) },
    ];
  }
  const backgroundMenu: MenuItem[] = [
    { label: t("docs.newFolder"), onClick: () => setCreatingFolder(true) },
    { label: t("docs.newNote"), onClick: () => createNote() },
    { label: t("browser.upload"), onClick: () => uploadInput.current?.click() },
  ];

  function startRename(id: string, current: string) {
    setRenamingId(id);
    setRenameValue(current);
  }

  const disabledMoveIds = useMemo(() => {
    const s = new Set<string>();
    for (const it of moveTargets ?? []) {
      if (it.kind === "folder") for (const d of descendantFolderIds(folders, it.id)) s.add(d);
    }
    return s;
  }, [moveTargets, folders]);

  const selectedItems: DragItem[] = [...selected].map((id) => ({ id, kind: kindOf(id) }));

  // render
  return (
    <div className="flex h-screen">
      {/* folder tree sidebar */}
      <aside className="hidden w-56 shrink-0 overflow-y-auto border-r border-line bg-mist p-2 md:block">
        <FolderTree
          folders={folders}
          currentFolder={currentFolder}
          onNavigate={goToFolder}
          onDropTarget={handleDropTarget}
          dragActive={dragActive}
        />
      </aside>

      {/* content */}
      <div
        className="flex min-w-0 flex-1 flex-col"
        onContextMenu={(e) => openMenu(e, backgroundMenu)}
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes("Files")) {
            e.preventDefault();
            setExternalOver(true);
          }
        }}
        onDragLeave={(e) => {
          if (e.currentTarget === e.target) setExternalOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          handleDropTarget(currentFolder, e);
        }}
      >
        {/* toolbar */}
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-3">
          <h1 className="mr-auto text-xl font-semibold">{t("docs.title")}</h1>
          <select
            value={sortKey}
            onChange={(e) => setSortKey(e.target.value as SortKey)}
            title={t("browser.sort")}
            className="h-9 rounded-xl border border-line bg-white px-2 text-sm text-muted"
          >
            <option value="name">{t("browser.sort.name")}</option>
            <option value="modified">{t("browser.sort.modified")}</option>
            <option value="type">{t("browser.sort.type")}</option>
          </select>
          <div className="flex overflow-hidden rounded-xl border border-line">
            <button
              onClick={() => setView("list")}
              title={t("browser.view.list")}
              className={`px-2.5 py-1.5 text-sm ${view === "list" ? "bg-accent text-white" : "text-muted"}`}
            >
              ☰
            </button>
            <button
              onClick={() => setView("grid")}
              title={t("browser.view.grid")}
              className={`px-2.5 py-1.5 text-sm ${view === "grid" ? "bg-accent text-white" : "text-muted"}`}
            >
              ▦
            </button>
          </div>
          <button
            onClick={() => setCreatingFolder(true)}
            className="rounded-xl border border-line px-3 py-2 text-sm font-medium"
          >
            📁 {t("docs.newFolder")}
          </button>
          <label className="cursor-pointer rounded-xl border border-line px-3 py-2 text-sm font-medium">
            {uploading ? t("browser.uploading") : `⬆ ${t("browser.upload")}`}
            <input
              ref={uploadInput}
              type="file"
              multiple
              className="hidden"
              accept=".pdf,.docx,.txt,.csv,.md,.png,.jpg,.jpeg,.webp,.tiff,.bmp"
              onChange={(e) => e.target.files && uploadFiles(e.target.files, currentFolder)}
            />
          </label>
          <button
            onClick={createNote}
            className="rounded-xl bg-accent px-3 py-2 text-sm font-medium text-white"
          >
            {t("docs.newNote")}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("docs.searchPlaceholder")}
            className="mb-4 w-full rounded-xl border border-line px-3 py-2 text-sm"
          />
          {error && <p className="mb-3 text-sm text-red-600">{error}</p>}

          {results !== null ? (
            <SearchResults results={results} onOpenFolder={goToFolder} />
          ) : (
            <>
              {/* breadcrumbs */}
              <nav className="mb-3 flex flex-wrap items-center gap-1 text-sm text-muted">
                <button
                  onClick={() => goToFolder(null)}
                  {...folderDropProps("__root__" as string)}
                  onDrop={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    setDropFolder(null);
                    handleDropTarget(null, e);
                  }}
                  className={`rounded px-1 hover:underline ${dropFolder === "__root__" ? "ring-2 ring-accent" : ""}`}
                >
                  {t("browser.allFiles")}
                </button>
                {breadcrumbs.map((f) => (
                  <span key={f.id} className="flex items-center gap-1">
                    <span className="text-faint">/</span>
                    <button
                      onClick={() => goToFolder(f.id)}
                      {...folderDropProps(f.id)}
                      className={`rounded px-1 hover:underline ${dropFolder === f.id ? "ring-2 ring-accent" : ""}`}
                    >
                      {f.name}
                    </button>
                  </span>
                ))}
              </nav>

              {/* selection action bar */}
              {selected.size > 0 && (
                <div className="mb-3 flex items-center gap-3 rounded-xl bg-accent px-4 py-2 text-sm text-white">
                  <span>
                    {selected.size} {t("browser.selected")}
                  </span>
                  <button onClick={() => setMoveTargets(selectedItems)} className="rounded px-2 py-1 hover:bg-white/10">
                    {t("docs.moveTo")}
                  </button>
                  <button onClick={() => removeItems(selectedItems)} className="rounded px-2 py-1 hover:bg-white/10">
                    {t("docs.delete")}
                  </button>
                  <button onClick={() => setSelected(new Set())} className="ml-auto rounded px-2 py-1 hover:bg-white/10">
                    {t("browser.clear")}
                  </button>
                </div>
              )}

              {/* inline new-folder row */}
              {creatingFolder && (
                <div className="mb-2 flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2">
                  <span>📁</span>
                  <input
                    autoFocus
                    value={newFolderName}
                    onChange={(e) => setNewFolderName(e.target.value)}
                    placeholder={t("browser.newFolderPlaceholder")}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        createFolder(newFolderName);
                        setNewFolderName("");
                        setCreatingFolder(false);
                      } else if (e.key === "Escape") {
                        setNewFolderName("");
                        setCreatingFolder(false);
                      }
                    }}
                    onBlur={() => {
                      if (newFolderName.trim()) createFolder(newFolderName);
                      setNewFolderName("");
                      setCreatingFolder(false);
                    }}
                    className="flex-1 text-sm outline-none"
                  />
                </div>
              )}

              {loading ? (
                <p className="text-sm text-muted">{t("common.loading")}</p>
              ) : sortedFolders.length === 0 && sortedDocs.length === 0 && !creatingFolder ? (
                <div
                  className={`rounded-xl border-2 border-dashed py-16 text-center text-sm ${
                    externalOver ? "border-accent bg-accent-weak text-accent-deep" : "border-line text-faint"
                  }`}
                >
                  {externalOver ? t("browser.dropToUpload") : currentFolder ? t("docs.emptyFolder") : t("docs.empty")}
                </div>
              ) : view === "list" ? (
                <ul className="divide-y divide-line rounded-xl border border-line bg-white">
                  {sortedFolders.map((folder) => (
                    <li
                      key={folder.id}
                      {...dragProps({ kind: "folder", id: folder.id })}
                      {...folderDropProps(folder.id)}
                      onContextMenu={(e) => openMenu(e, folderMenu(folder))}
                      className={`group flex items-center gap-3 px-4 py-2.5 ${
                        dropFolder === folder.id ? "bg-accent-weak ring-1 ring-inset ring-accent" : ""
                      } ${selected.has(folder.id) ? "bg-mist" : ""}`}
                    >
                      <input
                        type="checkbox"
                        checked={selected.has(folder.id)}
                        onChange={() => toggleSelect(folder.id)}
                        className={`${selected.size ? "" : "opacity-0 group-hover:opacity-100"}`}
                      />
                      <span className="w-5">📁</span>
                      {renamingId === folder.id ? (
                        <RenameInput
                          value={renameValue}
                          setValue={setRenameValue}
                          onCommit={() => rename(folder.id, renameValue)}
                        />
                      ) : (
                        <button
                          onDoubleClick={() => startRename(folder.id, folder.name)}
                          onClick={() => goToFolder(folder.id)}
                          className="min-w-0 flex-1 truncate text-left text-sm font-medium hover:underline"
                        >
                          {folder.name}
                        </button>
                      )}
                    </li>
                  ))}
                  {sortedDocs.map((doc) => {
                    const file = filesByDoc[doc.id];
                    return (
                      <li
                        key={doc.id}
                        {...dragProps({ kind: "doc", id: doc.id })}
                        onContextMenu={(e) => openMenu(e, docMenu(doc))}
                        className={`group flex items-center gap-3 px-4 py-2.5 ${
                          selected.has(doc.id) ? "bg-mist" : ""
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={selected.has(doc.id)}
                          onChange={() => toggleSelect(doc.id)}
                          className={`${selected.size ? "" : "opacity-0 group-hover:opacity-100"}`}
                        />
                        <span className="w-5 text-xs text-faint">{doc.type === "note" ? "📝" : "📄"}</span>
                        {renamingId === doc.id ? (
                          <RenameInput
                            value={renameValue}
                            setValue={setRenameValue}
                            onCommit={() => rename(doc.id, renameValue)}
                          />
                        ) : (
                          <Link
                            href={`/app/doc/${doc.id}`}
                            onDoubleClick={(e) => {
                              e.preventDefault();
                              startRename(doc.id, doc.title);
                            }}
                            className="min-w-0 flex-1 truncate text-sm font-medium hover:underline"
                          >
                            {doc.title}
                          </Link>
                        )}
                        {file && <span className="text-xs text-faint">{formatSize(file.size_bytes)}</span>}
                        <span
                          title={doc.index_error ?? undefined}
                          className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[doc.index_status]}`}
                        >
                          {t(`docs.status.${doc.index_status}`)}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                  {sortedFolders.map((folder) => (
                    <div
                      key={folder.id}
                      {...dragProps({ kind: "folder", id: folder.id })}
                      {...folderDropProps(folder.id)}
                      onClick={() => goToFolder(folder.id)}
                      onContextMenu={(e) => openMenu(e, folderMenu(folder))}
                      className={`cursor-pointer rounded-xl border p-4 text-center ${
                        dropFolder === folder.id ? "border-accent bg-accent-weak" : "border-line bg-white hover:bg-mist"
                      }`}
                    >
                      <div className="text-3xl">📁</div>
                      <p className="mt-2 truncate text-sm font-medium">{folder.name}</p>
                    </div>
                  ))}
                  {sortedDocs.map((doc) => (
                    <Link
                      key={doc.id}
                      href={`/app/doc/${doc.id}`}
                      {...dragProps({ kind: "doc", id: doc.id })}
                      onContextMenu={(e) => openMenu(e, docMenu(doc))}
                      className="rounded-xl border border-line bg-white p-4 text-center hover:bg-mist"
                    >
                      <div className="text-3xl">{doc.type === "note" ? "📝" : "📄"}</div>
                      <p className="mt-2 truncate text-sm font-medium">{doc.title}</p>
                    </Link>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {menu && <ContextMenu x={menu.x} y={menu.y} items={menu.items} onClose={() => setMenu(null)} />}
      {moveTargets && (
        <MoveToModal
          folders={folders}
          disabledIds={disabledMoveIds}
          count={moveTargets.length}
          onClose={() => setMoveTargets(null)}
          onMove={(target) => moveMany(moveTargets, target)}
        />
      )}
    </div>
  );
}

function RenameInput({
  value,
  setValue,
  onCommit,
}: {
  value: string;
  setValue: (v: string) => void;
  onCommit: () => void;
}) {
  return (
    <input
      autoFocus
      value={value}
      onChange={(e) => setValue(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter") onCommit();
        if (e.key === "Escape") setValue("");
      }}
      onBlur={onCommit}
      onClick={(e) => e.stopPropagation()}
      className="min-w-0 flex-1 rounded border border-line px-1 text-sm outline-none"
    />
  );
}

function SearchResults({
  results,
  onOpenFolder,
}: {
  results: SearchResult[];
  onOpenFolder: (id: string | null) => void;
}) {
  return (
    <ul className="divide-y divide-line rounded-xl border border-line bg-white">
      {results.length === 0 && <li className="px-4 py-3 text-sm text-muted">{t("docs.searchNoResults")}</li>}
      {results.map((r) => (
        <li key={r.id} className="px-4 py-3">
          <div className="flex items-center gap-3">
            <span className="text-xs">{r.type === "note" ? "📝" : "📄"}</span>
            <Link href={`/app/doc/${r.id}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:underline">
              {r.title}
            </Link>
            {r.folder_path && (
              <button onClick={() => onOpenFolder(r.folder_id)} className="shrink-0 text-xs text-muted hover:underline">
                📁 {r.folder_path}
              </button>
            )}
          </div>
          {r.snippet && <p className="ml-8 mt-1 truncate text-xs text-faint">{r.snippet}</p>}
        </li>
      ))}
    </ul>
  );
}
