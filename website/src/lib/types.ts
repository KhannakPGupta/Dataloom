/** TypeScript types mirroring Dataloom's FastAPI backend responses. */

export type ExportFormat = "xlsx" | "csv" | "json";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  ai_provider: "mock" | "gemini";
  mock_mode: boolean;
  auth_mode: string;
  storage_mode: string;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  retention_days: number;
  created_at: string;
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface ColumnSchema {
  key: string;
  label: string;
  type: string;
  description?: string;
  required?: boolean;
  sheet_name?: string;
}

export interface SavedWorkbookMeta {
  id: string;
  user_id: string;
  name: string;
  filename: string;
  objective: string;
  domains: string[];
  primary_sheet: string;
  schema_def: Record<string, unknown>;
  record_count: number;
  file_size_bytes: number;
  created_at: string;
  updated_at: string;
}

export interface ExtractedRecordPreview {
  id: string;
  sheet_name: string;
  entity_key: string;
  data: Record<string, unknown>;
  source_urls: string[];
  missing_fields: string[];
  extracted_at: string;
}

export interface WorkbookPreviewResponse {
  workbook: SavedWorkbookMeta;
  columns: ColumnSchema[];
  records: ExtractedRecordPreview[];
}

export interface ResearchHistoryEntry {
  id: string;
  user_id: string;
  domain: string;
  start_url: string;
  objective: string;
  status: string;
  pages_visited: number;
  records_extracted: number;
  export_filename: string | null;
  error_summary: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface TemplateRecord {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  objective_template: string;
  schema_def: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}
