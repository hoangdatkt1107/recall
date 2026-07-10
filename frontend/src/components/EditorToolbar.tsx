"use client";

/**
 * A fixed formatting toolbar above the editor (Word-style), instead of
 * BlockNote's default selection-only floating popup. Drives the same editor
 * through its public API so state stays in sync.
 */

import { useCallback, useEffect, useState } from "react";
import type { BlockNoteEditor } from "@blocknote/core";

type Props = { editor: BlockNoteEditor };

// BlockNote's built-in named text colors (textColor style).
const COLORS = [
  ["default", "Default"],
  ["gray", "Gray"],
  ["red", "Red"],
  ["orange", "Orange"],
  ["yellow", "Yellow"],
  ["green", "Green"],
  ["blue", "Blue"],
  ["purple", "Purple"],
  ["pink", "Pink"],
] as const;

export default function EditorToolbar({ editor }: Props) {
  const [styles, setStyles] = useState<Record<string, unknown>>({});
  const [blockType, setBlockType] = useState("paragraph");
  const [level, setLevel] = useState<number | undefined>(undefined);
  const [align, setAlign] = useState("left");

  // Mirror the editor's formatting state into React so buttons show active styling
  const sync = useCallback(() => {
    try {
      setStyles(editor.getActiveStyles() as Record<string, unknown>);
      const block = editor.getTextCursorPosition().block as {
        type: string;
        props?: { level?: number; textAlignment?: string };
      };
      setBlockType(block?.type ?? "paragraph");
      setLevel(block?.props?.level);
      setAlign(block?.props?.textAlignment ?? "left");
    } catch {
      /* no valid cursor yet */
    }
  }, [editor]);

  useEffect(() => {
    sync();
    const off1 = editor.onSelectionChange(sync);
    const off2 = editor.onChange(sync);
    return () => {
      off1?.();
      off2?.();
    };
  }, [editor, sync]);

  // actions
  const toggle = (key: string) => {
    editor.toggleStyles({ [key]: true } as never);
    editor.focus();
    sync();
  };

  const setColor = (value: string) => {
    if (value === "default") {
      if (styles.textColor) editor.removeStyles({ textColor: styles.textColor } as never);
    } else {
      editor.addStyles({ textColor: value } as never);
    }
    editor.focus();
    sync();
  };

  const applyBlockType = (value: string) => {
    const block = editor.getTextCursorPosition().block;
    const update =
      value === "paragraph"
        ? { type: "paragraph" }
        : { type: "heading", props: { level: Number(value.replace("heading", "")) } };
    editor.updateBlock(block, update as never);
    editor.focus();
    sync();
  };

  const toggleList = (type: string) => {
    const block = editor.getTextCursorPosition().block;
    const next = block.type === type ? "paragraph" : type;
    editor.updateBlock(block, { type: next } as never);
    editor.focus();
    sync();
  };

  const setAlignment = (value: string) => {
    const block = editor.getTextCursorPosition().block;
    editor.updateBlock(block, { props: { textAlignment: value } } as never);
    editor.focus();
    sync();
  };

  const on = (key: string) => Boolean(styles[key]);
  const blockSelectValue = blockType === "heading" ? `heading${level ?? 1}` : "paragraph";

  return (
    <div className="flex flex-wrap items-center gap-1 border-b border-line bg-mist px-3 py-1.5">
      {/* undo / redo */}
      <Btn title="Undo" onClick={() => { editor.undo(); sync(); }}>
        <span className="text-base leading-none">↺</span>
      </Btn>
      <Btn title="Redo" onClick={() => { editor.redo(); sync(); }}>
        <span className="text-base leading-none">↻</span>
      </Btn>

      <Divider />

      {/* paragraph / heading */}
      <select
        aria-label="Text style"
        value={blockSelectValue}
        onChange={(e) => applyBlockType(e.target.value)}
        className="h-7 rounded border border-line bg-white px-2 text-sm text-ink outline-none hover:bg-accent-weak"
      >
        <option value="paragraph">Normal text</option>
        <option value="heading1">Heading 1</option>
        <option value="heading2">Heading 2</option>
        <option value="heading3">Heading 3</option>
      </select>

      <Divider />

      {/* inline styles */}
      <Btn title="Bold" active={on("bold")} onClick={() => toggle("bold")}>
        <span className="font-bold">B</span>
      </Btn>
      <Btn title="Italic" active={on("italic")} onClick={() => toggle("italic")}>
        <span className="italic font-serif">I</span>
      </Btn>
      <Btn title="Underline" active={on("underline")} onClick={() => toggle("underline")}>
        <span className="underline">U</span>
      </Btn>
      <Btn title="Strikethrough" active={on("strike")} onClick={() => toggle("strike")}>
        <span className="line-through">S</span>
      </Btn>
      <Btn title="Code" active={on("code")} onClick={() => toggle("code")}>
        <span className="font-mono text-xs">{"<>"}</span>
      </Btn>

      {/* text color */}
      <select
        aria-label="Text color"
        value={typeof styles.textColor === "string" ? styles.textColor : "default"}
        onChange={(e) => setColor(e.target.value)}
        title="Text color"
        className="h-7 rounded border border-line bg-white px-1.5 text-sm text-ink outline-none hover:bg-accent-weak"
      >
        {COLORS.map(([value, label]) => (
          <option key={value} value={value}>{label === "Default" ? "A" : label}</option>
        ))}
      </select>

      <Divider />

      {/* lists */}
      <Btn title="Bulleted list" active={blockType === "bulletListItem"} onClick={() => toggleList("bulletListItem")}>
        <span className="text-base leading-none">•</span>
      </Btn>
      <Btn title="Numbered list" active={blockType === "numberedListItem"} onClick={() => toggleList("numberedListItem")}>
        <span className="text-xs font-semibold">1.</span>
      </Btn>
      <Btn title="Check list" active={blockType === "checkListItem"} onClick={() => toggleList("checkListItem")}>
        <span className="text-sm leading-none">☑</span>
      </Btn>

      <Divider />

      {/* alignment */}
      <Btn title="Align left" active={align === "left"} onClick={() => setAlignment("left")}>
        <AlignIcon variant="left" />
      </Btn>
      <Btn title="Align center" active={align === "center"} onClick={() => setAlignment("center")}>
        <AlignIcon variant="center" />
      </Btn>
      <Btn title="Align right" active={align === "right"} onClick={() => setAlignment("right")}>
        <AlignIcon variant="right" />
      </Btn>

      <Divider />

      {/* indent */}
      <Btn title="Decrease indent" onClick={() => { editor.unnestBlock(); editor.focus(); sync(); }}>
        <span className="text-sm leading-none">⇤</span>
      </Btn>
      <Btn title="Increase indent" onClick={() => { editor.nestBlock(); editor.focus(); sync(); }}>
        <span className="text-sm leading-none">⇥</span>
      </Btn>
    </div>
  );
}

function Btn({
  title,
  active,
  onClick,
  children,
}: {
  title: string;
  active?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      aria-pressed={active}
      onMouseDown={(e) => e.preventDefault()} // keep the editor selection while clicking
      onClick={onClick}
      className={`flex h-7 min-w-7 items-center justify-center rounded px-1.5 text-ink transition-colors ${
        active ? "bg-line/80" : "hover:bg-mist"
      }`}
    >
      {children}
    </button>
  );
}

function Divider() {
  return <span className="mx-1 h-5 w-px bg-line" aria-hidden />;
}

function AlignIcon({ variant }: { variant: "left" | "center" | "right" }) {
  // Short line offset by alignment to read as left/center/right.
  const shortX = variant === "left" ? "3" : variant === "right" ? "9" : "6";
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round">
      <line x1="3" y1="4" x2="13" y2="4" />
      <line x1={shortX} y1="8" x2={String(Number(shortX) + 4)} y2="8" />
      <line x1="3" y1="12" x2="13" y2="12" />
    </svg>
  );
}
