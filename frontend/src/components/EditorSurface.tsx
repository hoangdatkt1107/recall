"use client";

/**
 * Document surface: a fixed Word-style toolbar plus the editor rendered as a
 * white "page" on a light desk. Shared by NoteEditor so the look lives in one place.
 */

import { BlockNoteView } from "@blocknote/mantine";
import type { BlockNoteEditor } from "@blocknote/core";
import EditorToolbar from "./EditorToolbar";

export default function EditorSurface({
  editor,
  onChange,
}: {
  editor: BlockNoteEditor;
  onChange?: () => void;
}) {
  return (
    <div className="wordy-editor flex min-h-0 flex-1 flex-col">
      <EditorToolbar editor={editor} />
      <div className="flex-1 overflow-y-auto bg-mist px-4 py-8">
        <div className="mx-auto w-full max-w-[820px] rounded-sm bg-white py-12 shadow-soft ring-1 ring-line min-h-[70vh]">
          <BlockNoteView editor={editor} theme="light" onChange={onChange} />
        </div>
      </div>
    </div>
  );
}
