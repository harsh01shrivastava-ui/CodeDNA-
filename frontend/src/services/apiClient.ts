import type { ErrorResponse } from "../types/api.ts";

/**
 * Custom error thrown by the typed API client when the backend responds
 * with a non-2xx status or cannot be reached.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(
    message: string,
    options: { status: number; code: string; details?: unknown },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code;
    this.details = options.details ?? null;
  }
}

/**
 * Return the API base URL.
 * Empty string during local dev so requests go through Vite's proxy in `vite.config.ts`.
 */
export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL ?? "";
  return configured.replace(/\/+$/, "");
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (typeof value !== "object" || value === null || !("error" in value)) {
    return false;
  }
  const inner = (value as { error: unknown }).error;
  return (
    typeof inner === "object" &&
    inner !== null &&
    "code" in inner &&
    "message" in inner
  );
}

export interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  signal?: AbortSignal;
}

/**
 * Perform a typed JSON HTTP request against the CodeDNA FastAPI backend.
 */
export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { method = "GET", body, signal } = options;
  const url = `${getApiBaseUrl()}${path}`;

  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(
      "Unable to reach the CodeDNA backend API. Make sure the FastAPI server is running on http://127.0.0.1:8000.",
      {
        status: 0,
        code: "NETWORK_ERROR",
        details: err instanceof Error ? err.message : String(err),
      },
    );
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const payload: unknown = isJson ? await response.json().catch(() => null) : null;

  if (!response.ok) {
    if (isErrorResponse(payload)) {
      throw new ApiError(payload.error.message, {
        status: response.status,
        code: payload.error.code,
        details: payload.error.details,
      });
    }
    throw new ApiError(
      `Request failed with status ${response.status} ${response.statusText}.`,
      {
        status: response.status,
        code: "HTTP_ERROR",
        details: payload,
      },
    );
  }

  return payload as T;
}
