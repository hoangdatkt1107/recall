import type { Folder } from "@/lib/types";

/** An item currently being dragged (document or folder), identified by kind + id. */
export type DragItem = { kind: "doc" | "folder"; id: string };

/** All folder ids at or below `rootId` - used to forbid dropping a folder into itself. */
export function descendantFolderIds(folders: Folder[], rootId: string): Set<string> {
  const childrenByParent = new Map<string | null, Folder[]>();
  for (const f of folders) {
    const arr = childrenByParent.get(f.parent_id) ?? [];
    arr.push(f);
    childrenByParent.set(f.parent_id, arr);
  }
  const out = new Set<string>([rootId]);
  const stack = [rootId];
  while (stack.length) {
    const cur = stack.pop() as string;
    for (const c of childrenByParent.get(cur) ?? []) {
      if (!out.has(c.id)) {
        out.add(c.id);
        stack.push(c.id);
      }
    }
  }
  return out;
}

/** Ancestor chain (ids) of a folder, nearest-first, for breadcrumbs / auto-expand. */
export function ancestorIds(folders: Folder[], folderId: string | null): string[] {
  const byId = new Map(folders.map((f) => [f.id, f]));
  const chain: string[] = [];
  let cur = folderId ? byId.get(folderId) : undefined;
  while (cur) {
    chain.push(cur.id);
    cur = cur.parent_id ? byId.get(cur.parent_id) : undefined;
  }
  return chain;
}
