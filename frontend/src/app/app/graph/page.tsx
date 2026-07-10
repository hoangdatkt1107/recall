"use client";

import dynamic from "next/dynamic";

const GraphView = dynamic(() => import("@/components/GraphView"), { ssr: false });

export default function GraphPage() {
  return <GraphView />;
}
