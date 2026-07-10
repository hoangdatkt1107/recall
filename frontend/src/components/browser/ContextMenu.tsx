"use client";

import { useEffect } from "react";

export type MenuItem = {
  label: string;
  onClick: () => void;
  danger?: boolean;
  divider?: boolean; // render a separator above this item
};

/** A right-click menu positioned at (x, y). Closes on any outside click / scroll. */
export default function ContextMenu({
  x,
  y,
  items,
  onClose,
}: {
  x: number;
  y: number;
  items: MenuItem[];
  onClose: () => void;
}) {
  useEffect(() => {
    const close = () => onClose();
    window.addEventListener("click", close);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    return () => {
      window.removeEventListener("click", close);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
    };
  }, [onClose]);

  return (
    <div
      role="menu"
      className="fixed z-50 min-w-44 rounded-xl border border-line bg-white py-1 text-sm shadow-lg"
      style={{ top: y, left: x }}
      onClick={(e) => e.stopPropagation()}
    >
      {items.map((it, i) => (
        <div key={i}>
          {it.divider && <div className="my-1 h-px bg-mist" />}
          <button
            role="menuitem"
            onClick={() => {
              it.onClick();
              onClose();
            }}
            className={`block w-full px-3 py-1.5 text-left hover:bg-accent-weak ${
              it.danger ? "text-red-600" : "text-ink"
            }`}
          >
            {it.label}
          </button>
        </div>
      ))}
    </div>
  );
}
