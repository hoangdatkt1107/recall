import { redirect } from "next/navigation";

// Files and Documents were merged into /app; keep this as a redirect for old links
export default function FilesPage() {
  redirect("/app");
}
