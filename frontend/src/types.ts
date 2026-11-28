export interface Page<T> { total: number; items: T[] }

export interface CrawlConfig { max_depth: number; max_pages: number; path_prefix: string | null; allowed_domains: string[]; scan_scripts: boolean }
export interface Source {
  id: number; name: string; url: string; domain: string; source_type: string; sphere: string; publisher: string | null;
  validation_status: string; validation_note: string | null; active: boolean; collect_interval_minutes: number;
  last_collected_at: string | null; consecutive_failures: number; created_at: string;
  meta: { crawl?: CrawlConfig } | null; documents_count: number;
}
export interface Run {
  id: number; kind: string; status: string; params: Record<string, unknown> | null; created_at: string;
  started_at: string | null; finished_at: string | null; attempts: number;
  items_found: number; items_new: number; items_updated: number; items_unchanged: number; items_failed: number;
  errors: { where?: string; error?: string; detail?: string }[] | null; result: Record<string, unknown> | null;
  progress: number | null; progress_label: string | null; cancel_requested: boolean;
}
export interface SearchItem { id: number; name: string; terms: string[]; description: string | null; monitoring: boolean; interval_minutes: number; last_run_at: string | null; created_at: string }
export interface Doc {
  id: number; source_id: number | null; title: string | null; url: string; canonical_url: string; author: string | null;
  published_at: string | null; collected_at: string; content_hash: string | null; duplicate_of_id: number | null;
  processing_status: string; extraction_state: string;
}
export interface Version { id: number; content_hash: string; captured_at: string; title: string | null; text?: string | null }
export interface DocDetail extends Doc { text: string | null; meta: Record<string, unknown> | null; versions: Version[] }
export interface Claim {
  id: number; document_id: number; text: string; context: string | null; topic: string | null; attributed_to: string | null;
  extraction_method: string; high_impact: boolean; status: string; status_explanation: string | null;
  evidence_strength: number | null; analyzed_at: string | null; created_at: string;
}
export interface Evidence {
  id: number; claim_id: number; document_id: number | null; url: string; domain: string; excerpt: string;
  relation: string; is_primary: boolean; origin: string | null; registered_at: string;
}
export interface Review { id: number; claim_id: number; reason: string; priority: number; status: string; reviewer: string | null; decision: string | null; justification: string | null; decided_at: string | null }
export interface Theme { code: number; parent_code: number | null; name: string; parent_known: boolean; series_count: number }
export interface Series {
  code: string; provider: string; name: string | null; comment: string | null; base_name: string | null; source_acronym: string | null;
  source_name: string | null; source_url: string | null; periodicity: string | null; unit: string | null; multiplier: string | null;
  status: string | null; theme_code: number | null; country_code: string | null; is_numeric: boolean | null;
  provider_updated_at: string | null; synced_at: string; values_synced_at: string | null; values_count: number; api_url: string | null;
}
export interface SeriesValue { ref_date: string; value: number | null; territory_level: string; territory_code: string }
export interface Stats {
  totals: Record<string, number>; documents_by_day: { date: string; count: number }[];
  claims_by_status: Record<string, number>; sources_by_validation: Record<string, number>; recent_runs: Run[];
}
export interface Config {
  version: string; public_read: boolean; scheduler_enabled: boolean; write_enabled: boolean;
  llm: { configured: boolean; provider: string; model: string | null };
}
export interface Citation {
  id: string; kind: string; title: string | null; url: string | null; domain: string | null; excerpt: string;
  document_id: number | null; series_code: string | null; published_at: string | null; source_name: string | null; score: number;
}
export interface Suggestion { name: string; url: string; reason: string; origin: string; reachable: boolean | null; source_type_guess: string }
export interface ChatSession { id: number; title: string; created_at: string; updated_at: string; message_count: number }
export interface ChatMessage {
  id: number; role: "user" | "assistant"; content: string; citations: Citation[]; suggestions: Suggestion[];
  meta: { mode?: string; model?: string | null; sufficient?: boolean; warning?: string; missing?: string; prompt_version?: string; usage?: { input_tokens?: number; output_tokens?: number } };
  created_at: string;
}
export interface SeriesCandidate { code: string; provider: string; provider_label: string; name: string | null; unit: string | null; multiplier: string | null; periodicity: string | null; source_acronym: string | null; has_values: boolean; score: number; matched_terms: string[]; citation_url: string | null }
export interface EvidenceCandidate {
  score: number; excerpt: string; matched_terms: string[]; matched_numbers: number[]; matched_periods: string[]; document_id: number;
  url: string; title: string | null; domain: string; published_at: string | null; source_name: string | null; source_sphere: string | null;
  possible_republication: boolean; warning: string | null; suggested_evidence: { url: string; excerpt: string; document_id: number; relation: string | null };
}
