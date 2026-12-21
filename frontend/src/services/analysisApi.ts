import { apiRequest } from "./apiClient.ts";
import type {
  AnalysisRequest,
  ComplexityOptions,
  ComplexityReport,
  DebtOptions,
  DebtReport,
  DependencyOptions,
  DependencyReport,
  EvolutionOptions,
  FullAnalysisResponse,
  GitEvolutionReport,
  HealthResponse,
  JobStatusResponse,
  ScanReport,
} from "../types/api.ts";

/**
 * Check FastAPI backend liveness via `GET /health`.
 */
export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { signal });
}

/**
 * Run unified analysis synchronously via `POST /api/v1/analyze`.
 */
export function runSyncAnalysis(
  request: AnalysisRequest,
  signal?: AbortSignal,
): Promise<FullAnalysisResponse> {
  return apiRequest<FullAnalysisResponse>("/api/v1/analyze", {
    method: "POST",
    body: {
      include_file_details: true,
      ...request,
    },
    signal,
  });
}

/**
 * Queue a background analysis job via `POST /api/v1/jobs`.
 */
export function submitAnalysisJob(
  request: AnalysisRequest,
  signal?: AbortSignal,
): Promise<JobStatusResponse> {
  return apiRequest<JobStatusResponse>("/api/v1/jobs", {
    method: "POST",
    body: {
      include_file_details: true,
      ...request,
    },
    signal,
  });
}

/**
 * Fetch recent background jobs (newest first) via `GET /api/v1/jobs`.
 */
export function listAnalysisJobs(
  limit = 10,
  signal?: AbortSignal,
): Promise<JobStatusResponse[]> {
  return apiRequest<JobStatusResponse[]>(`/api/v1/jobs?limit=${limit}`, {
    signal,
  });
}

/**
 * Poll status and current stage of a background job via `GET /api/v1/jobs/{jobId}`.
 */
export function fetchJobStatus(
  jobId: string,
  signal?: AbortSignal,
): Promise<JobStatusResponse> {
  return apiRequest<JobStatusResponse>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}`,
    { signal },
  );
}

/**
 * Retrieve completed output for a job via `GET /api/v1/jobs/{jobId}/result`.
 */
export function fetchJobResult(
  jobId: string,
  signal?: AbortSignal,
): Promise<FullAnalysisResponse> {
  return apiRequest<FullAnalysisResponse>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/result`,
    { signal },
  );
}

/* Optional individual module endpoints exposed by the backend */

export function runScanOnly(
  repositoryPath: string,
  ignoredDirs?: string[] | null,
  signal?: AbortSignal,
): Promise<ScanReport> {
  return apiRequest<ScanReport>("/api/v1/scan", {
    method: "POST",
    body: { repository_path: repositoryPath, ignored_dirs: ignoredDirs ?? null },
    signal,
  });
}

export function runComplexityOnly(
  repositoryPath: string,
  options?: ComplexityOptions,
  includeFileDetails = true,
  signal?: AbortSignal,
): Promise<ComplexityReport> {
  return apiRequest<ComplexityReport>("/api/v1/complexity", {
    method: "POST",
    body: {
      repository_path: repositoryPath,
      options: options ?? {},
      include_file_details: includeFileDetails,
    },
    signal,
  });
}

export function runDependenciesOnly(
  repositoryPath: string,
  options?: DependencyOptions,
  includeFileDetails = true,
  signal?: AbortSignal,
): Promise<DependencyReport> {
  return apiRequest<DependencyReport>("/api/v1/dependencies", {
    method: "POST",
    body: {
      repository_path: repositoryPath,
      options: options ?? {},
      include_file_details: includeFileDetails,
    },
    signal,
  });
}

export function runEvolutionOnly(
  repositoryPath: string,
  options?: EvolutionOptions,
  signal?: AbortSignal,
): Promise<GitEvolutionReport> {
  return apiRequest<GitEvolutionReport>("/api/v1/evolution", {
    method: "POST",
    body: { repository_path: repositoryPath, options: options ?? {} },
    signal,
  });
}

export function runDebtOnly(
  repositoryPath: string,
  options?: DebtOptions,
  includeFileDetails = true,
  signal?: AbortSignal,
): Promise<DebtReport> {
  return apiRequest<DebtReport>("/api/v1/debt", {
    method: "POST",
    body: {
      repository_path: repositoryPath,
      options: options ?? {},
      include_file_details: includeFileDetails,
    },
    signal,
  });
}
