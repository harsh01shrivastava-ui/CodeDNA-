/**
 * TypeScript definitions mirroring the CodeDNA FastAPI Pydantic schemas
 * and module `.to_dict()` payloads.
 */

export type ModuleName =
  | "scan"
  | "complexity"
  | "dependencies"
  | "evolution"
  | "debt";

export type JobState = "queued" | "running" | "completed" | "failed";

export type AnalysisMode = "job" | "sync";

export interface ErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

export type GitCloneMode = "full_git" | "github_api";

export interface RuntimeFeatures {
  background_jobs: boolean;
  local_paths: boolean;
  git_clone_mode: GitCloneMode;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  features?: RuntimeFeatures | null;
}

/* -------------------------------------------------------------------------- */
/*                                Request Types                               */
/* -------------------------------------------------------------------------- */

export interface ComplexityOptions {
  complexity_threshold?: number;
  long_function_threshold?: number;
}

export interface DependencyOptions {
  high_connectivity_threshold?: number;
}

export interface EvolutionOptions {
  rev?: string;
  top_n_files?: number;
  hotspot_min_commits?: number;
  hotspot_frequency_threshold?: number;
  hotspot_std_multiplier?: number;
  max_commits?: number | null;
}

export interface DebtOptions {
  complexity_threshold?: number;
  high_complexity_threshold?: number;
  critical_complexity_threshold?: number;
  long_function_threshold?: number;
  very_long_function_threshold?: number;
  large_class_line_threshold?: number;
  very_large_class_line_threshold?: number;
  large_class_method_threshold?: number;
  very_large_class_method_threshold?: number;
  large_file_line_threshold?: number;
  very_large_file_line_threshold?: number;
  duplicate_block_min_lines?: number;
  near_duplicate_similarity_threshold?: number;
}

export interface AnalysisRequest {
  repository_path: string;
  ignored_dirs?: string[] | null;
  include_modules?: ModuleName[];
  include_file_details?: boolean;
  complexity?: ComplexityOptions;
  dependencies?: DependencyOptions;
  evolution?: EvolutionOptions;
  debt?: DebtOptions;
}

/* -------------------------------------------------------------------------- */
/*                            Module 1: Scanner                               */
/* -------------------------------------------------------------------------- */

export interface ScanFileInfo {
  relative_path: string;
  name: string;
  extension: string;
  language: string;
}

export interface ScanErrorInfo {
  path: string;
  error: string;
}

export interface ScanReport {
  repository_path: string;
  total_files: number;
  total_folders: number;
  language_counts: Record<string, number>;
  extension_counts: Record<string, number>;
  files?: ScanFileInfo[];
  folders?: string[];
  errors: ScanErrorInfo[];
}

/* -------------------------------------------------------------------------- */
/*                           Module 2: Complexity                             */
/* -------------------------------------------------------------------------- */

export interface LineMetrics {
  total_lines: number;
  blank_lines: number;
  comment_lines: number;
  code_lines: number;
}

export interface AnalysisModuleError {
  type: string;
  message: string;
  line: number | null;
  offset: number | null;
}

export interface FunctionMetrics {
  name: string;
  qualified_name: string;
  kind: "function" | "method";
  class_name: string | null;
  is_async: boolean;
  start_line: number;
  end_line: number;
  line_count: number;
  cyclomatic_complexity: number;
  is_complex: boolean;
  is_long: boolean;
}

export interface ClassMetrics {
  name: string;
  qualified_name: string;
  start_line: number;
  end_line: number;
  line_count: number;
  methods: string[];
}

export interface FlaggedComplexFunction {
  file_path: string;
  qualified_name: string;
  kind: "function" | "method";
  cyclomatic_complexity: number;
  start_line: number;
  end_line: number;
}

export interface FlaggedLongFunction {
  file_path: string;
  qualified_name: string;
  kind: "function" | "method";
  line_count: number;
  start_line: number;
  end_line: number;
}

export interface FileComplexitySummary {
  function_count: number;
  method_count: number;
  class_count: number;
  complex_function_count: number;
  long_function_count: number;
}

export interface FileComplexityResult {
  file_path: string;
  status: "ok" | "syntax_error" | "error";
  line_metrics: LineMetrics;
  summary: FileComplexitySummary;
  functions: FunctionMetrics[];
  classes: ClassMetrics[];
  complex_functions: string[];
  long_functions: string[];
  error: AnalysisModuleError | null;
}

export interface ComplexityReport {
  complexity_threshold: number;
  long_function_threshold: number;
  total_files: number;
  analyzed_files: number;
  error_files: number;
  line_metrics: LineMetrics;
  total_functions: number;
  total_methods: number;
  total_classes: number;
  complex_functions: FlaggedComplexFunction[];
  long_functions: FlaggedLongFunction[];
  files?: FileComplexityResult[];
}

/* -------------------------------------------------------------------------- */
/*                          Module 3: Dependencies                            */
/* -------------------------------------------------------------------------- */

export interface DependencyNode {
  id: string;
  module: string;
  in_degree: number;
  out_degree: number;
  total_degree: number;
}

export interface DependencyEdge {
  source: string;
  target: string;
  imported_names: string[];
  lines: number[];
}

export interface DependencyGraphData {
  node_count: number;
  edge_count: number;
  nodes: DependencyNode[];
  edges: DependencyEdge[];
}

export interface ImportRecord {
  statement_type: "import" | "from_import";
  module: string;
  imported_name: string | null;
  alias: string | null;
  level: number;
  is_relative: boolean;
  line: number;
  category: "internal" | "external" | "unresolved";
  resolved_module: string | null;
  resolved_file: string | null;
  is_stdlib: boolean;
}

export interface UnresolvedImportRecord extends ImportRecord {
  file_path: string;
}

export interface ModuleConnectivity {
  file_path: string;
  module: string;
  in_degree: number;
  out_degree: number;
  total_degree: number;
  is_highly_connected: boolean;
}

export interface FileDependencyResult {
  file_path: string;
  module: string;
  status: "ok" | "syntax_error" | "error";
  imports: ImportRecord[];
  internal_dependencies: string[];
  external_libraries: string[];
  unresolved_imports: ImportRecord[];
  error: AnalysisModuleError | null;
}

export interface DependencyReport {
  repository_root: string;
  high_connectivity_threshold: number;
  total_files: number;
  analyzed_files: number;
  error_files: number;
  graph: DependencyGraphData;
  file_dependencies: Record<string, string[]>;
  external_libraries: string[];
  standard_libraries: string[];
  third_party_libraries: string[];
  unresolved_imports: UnresolvedImportRecord[];
  circular_dependencies: string[][];
  module_connectivity: ModuleConnectivity[];
  highly_connected_modules: ModuleConnectivity[];
  files?: FileDependencyResult[];
}

/* -------------------------------------------------------------------------- */
/*                          Module 4: Git Evolution                           */
/* -------------------------------------------------------------------------- */

export interface GitAnalysisError {
  type: string;
  message: string;
}

export interface CommitInfo {
  commit_hash: string;
  short_hash: string;
  summary: string;
  message: string;
  author_name: string;
  author_email: string;
  timestamp: string;
  additions: number;
  deletions: number;
  total_changes: number;
  files_changed: number;
  is_merge: boolean;
}

export interface FileEvolutionMetrics {
  file_path: string;
  commit_count: number;
  change_frequency: number;
  additions: number;
  deletions: number;
  total_churn: number;
  net_lines: number;
  author_count: number;
  first_modified: string;
  last_modified: string;
  is_hotspot: boolean;
}

export interface ContributorMetrics {
  name: string;
  email: string;
  commit_count: number;
  commit_share: number;
  additions: number;
  deletions: number;
  total_churn: number;
  files_touched: number;
  first_commit: string;
  last_commit: string;
}

export interface TimelineEntry {
  date: string;
  commit_count: number;
  additions: number;
  deletions: number;
  total_churn: number;
  active_contributors: number;
  files_changed: number;
}

export interface HotspotSettings {
  min_commits: number;
  frequency_threshold: number;
  std_multiplier: number;
  statistical_threshold: number | null;
}

export interface GitEvolutionReport {
  repository_path: string;
  status: "ok" | "no_history" | "invalid_repository" | "error";
  rev: string;
  total_commits: number;
  total_files_seen: number;
  total_additions: number;
  total_deletions: number;
  total_churn: number;
  hotspot_settings: HotspotSettings;
  commits: CommitInfo[];
  most_modified_files: FileEvolutionMetrics[];
  file_metrics: FileEvolutionMetrics[];
  contributors: ContributorMetrics[];
  timeline: TimelineEntry[];
  hotspots: FileEvolutionMetrics[];
  limitations: string[];
  error: GitAnalysisError | null;
}

/* -------------------------------------------------------------------------- */
/*                         Module 5: Technical Debt                           */
/* -------------------------------------------------------------------------- */

export type DebtSeverity = "low" | "medium" | "high" | "critical";
export type DebtConfidence = "high" | "medium" | "heuristic";

export interface DebtRelatedLocation {
  file_path: string;
  symbol?: string;
  start_line: number;
  end_line: number;
}

export interface DebtFinding {
  finding_id: string;
  category: string;
  severity: DebtSeverity;
  confidence: DebtConfidence;
  file_path: string;
  symbol: string | null;
  start_line: number | null;
  end_line: number | null;
  metric_value: number;
  threshold: number;
  points: number;
  message: string;
  recommendation: string;
  related_locations: DebtRelatedLocation[];
}

export interface DebtScore {
  score: number;
  grade: string;
  rating: string;
  raw_debt_points: number;
  debt_density: number;
  code_lines: number;
  points_by_severity: Record<string, number>;
  points_by_category: Record<string, number>;
  formula: string;
}

export interface FileDebtResult {
  file_path: string;
  status: "ok" | "syntax_error" | "unsupported" | "error";
  line_metrics: LineMetrics;
  debt_score: DebtScore;
  finding_count: number;
  findings: DebtFinding[];
  error: AnalysisModuleError | null;
}

export interface DebtReport {
  thresholds: Required<DebtOptions>;
  total_files: number;
  analyzed_files: number;
  unsupported_files: number;
  error_files: number;
  line_metrics: LineMetrics;
  debt_score: DebtScore;
  total_findings: number;
  findings_by_severity: Record<string, number>;
  findings_by_category: Record<string, number>;
  findings: DebtFinding[];
  files?: FileDebtResult[];
  limitations: string[];
}

/* -------------------------------------------------------------------------- */
/*                     Module 6: Unified API & Jobs                           */
/* -------------------------------------------------------------------------- */

export interface AnalysisSummary {
  total_files: number | null;
  total_folders: number | null;
  python_files: number | null;
  code_lines: number | null;
  total_functions: number | null;
  total_methods: number | null;
  total_classes: number | null;
  dependency_edges: number | null;
  circular_dependencies: number | null;
  total_commits: number | null;
  git_status: GitEvolutionReport["status"] | null;
  hotspots: number | null;
  debt_score: number | null;
  debt_grade: string | null;
  total_debt_findings: number | null;
}

export interface FullAnalysisResponse {
  schema_version: string;
  repository_path: string;
  generated_at: string;
  duration_ms: number;
  modules_executed: ModuleName[];
  summary: AnalysisSummary;
  scan: ScanReport | null;
  complexity: ComplexityReport | null;
  dependencies: DependencyReport | null;
  evolution: GitEvolutionReport | null;
  debt: DebtReport | null;
}

export interface JobStatusResponse {
  job_id: string;
  status: JobState;
  stage: string | null;
  repository_path: string;
  modules_requested: ModuleName[];
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error: ErrorDetail | null;
}
