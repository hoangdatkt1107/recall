export interface Workspace {
  id: string;
  name: string;
  created_at: string;
}

export interface Folder {
  id: string;
  name: string;
  parent_id: string | null;
  workspace_id: string;
  path: string;
  created_at: string;
}

export interface SearchResult {
  id: string;
  title: string;
  type: "note" | "file";
  folder_id: string | null;
  folder_path: string;
  snippet: string | null;
}

export interface Doc {
  id: string;
  workspace_id: string;
  folder_id: string | null;
  title: string;
  type: "note" | "file";
  index_status: "pending" | "processing" | "indexed" | "failed" | "empty";
  index_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocDetail extends Doc {
  content: unknown;
}

export interface FileRecord {
  id: string;
  document_id: string;
  original_name: string;
  mime: string;
  size_bytes: number;
  created_at: string;
}

export interface ChatSession {
  id: string;
  title: string;
  created_at: string;
}

export interface Citation {
  index: number;
  document_id: string;
  document_title: string;
  loc: Record<string, unknown> | null;
  snippet: string;
  folder_id: string | null;
  folder_path: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[] | null;
  created_at: string;
}

export interface UserSettings {
  llm_provider: "ollama" | "gemini";
  ollama_model: string;
  gemini_model: string;
  has_gemini_key: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  created_at: string;
}
