export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export interface RankedFileInfo {
  path: string;
  import_score: number;
  is_entry_point: boolean;
  content_length: number;
}

export interface DebateRoundData {
  id: number;
  job_id: string;
  round_num: number;
  agent: "skeptic" | "optimist";
  content: string;
  created_at: string;
}

export interface VerdictData {
  job_id: string;
  verdict: "Ship It" | "Fix First" | "Rewrite" | "Unknown";
  confidence: "High" | "Medium" | "Low" | "Unknown";
  top_issues: string[];
  reasoning: string;
  raw_judge_output: string;
  created_at: string;
}

export interface AnalyzeResponseBody {
  job_id: string;
}