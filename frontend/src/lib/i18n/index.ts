import en from "./en.json";

type Dict = Record<string, string>;
const dict: Dict = en;

/** All UI strings route through here (single en.json) so the app is translation-ready. */
export function t(key: string): string {
  return dict[key] ?? key;
}
