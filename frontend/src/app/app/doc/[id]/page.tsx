"use client";

import dynamic from "next/dynamic";
import { use } from "react";

// BlockNote touches window at import time - must load client-side only
const Editor = dynamic(() => import("@/components/NoteEditor"), { ssr: false });

export default function DocPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <Editor documentId={id} />;
}
