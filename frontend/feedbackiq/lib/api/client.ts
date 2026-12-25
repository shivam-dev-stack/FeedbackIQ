const API_PROXY_PREFIX = (process.env.NEXT_PUBLIC_API_BASE_PATH || "/api").replace(/\/+$/, "");
const SERVER_BACKEND_ORIGIN = (
  process.env.BACKEND_API_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const CSRF_COOKIE_NAME = "fiq_csrf_token";
const CSRF_HEADER_NAME = "X-CSRF-Token";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const AUTH_REFRESH_EXCLUDED_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/logout",
  "/auth/resend-verification",
  "/auth/csrf",
]);

export const AUTH_EXPIRED_EVENT = "feedbackiq:auth-expired";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface ApiFetchOptions extends RequestInit {
  organizationId?: string;
  _retryOn401?: boolean;
}

type AuthFailureHandler = () => void;

const authFailureHandlers = new Set<AuthFailureHandler>();

// Single-flight refresh promise shared across concurrent 401s within the same browser tab/JS context.
// Note: Does NOT serialize across separate browser tabs.
let inFlightRefresh: Promise<boolean> | null = null;

export function registerAuthFailureHandler(handler: AuthFailureHandler): () => void {
  authFailureHandlers.add(handler);
  return () => {
    authFailureHandlers.delete(handler);
  };
}

function notifyAuthExpired(): void {
  for (const handler of authFailureHandlers) {
    try {
      handler();
    } catch {
      // Do not break auth cleanup if a listener throws.
    }
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
  }
}

function extractPathname(endpoint: string): string {
  const withoutHash = endpoint.split("#", 1)[0];
  const withoutQuery = withoutHash.split("?", 1)[0];
  const normalized = withoutQuery.startsWith("/") ? withoutQuery : `/${withoutQuery}`;
  return normalized.length > 1 ? normalized.replace(/\/+$/, "") : normalized;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const encodedName = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(";");
  for (const rawPart of parts) {
    const part = rawPart.trim();
    if (part.startsWith(encodedName)) {
      return decodeURIComponent(part.slice(encodedName.length));
    }
  }
  return null;
}

function getApiBaseUrl(): string {
  // Always use the same-origin Next.js proxy prefix in browsers so cookies stay first-party.
  if (typeof window !== "undefined") {
    return API_PROXY_PREFIX;
  }
  return SERVER_BACKEND_ORIGIN;
}

async function parseResponseBody(response: Response): Promise<unknown> {
  if (response.status === 204 || response.status === 205) {
    return null;
  }
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function extractErrorMessage(data: unknown, fallbackStatus: number): string {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail?: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") {
        return first.msg;
      }
    }
  }
  return `Request failed with status ${fallbackStatus}`;
}

async function executeRefreshRequest(baseUrl: string): Promise<boolean> {
  const refreshHeaders = new Headers();
  const refreshCsrf = readCookie(CSRF_COOKIE_NAME);
  if (refreshCsrf) {
    refreshHeaders.set(CSRF_HEADER_NAME, refreshCsrf);
  }

  const refreshResponse = await fetch(`${baseUrl}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: refreshHeaders,
  });
  return refreshResponse.ok;
}

function performSingleFlightRefresh(baseUrl: string): Promise<boolean> {
  if (inFlightRefresh !== null) {
    return inFlightRefresh;
  }

  inFlightRefresh = (async () => {
    try {
      // Coordinate across browser tabs when the Web Locks API is available.
      const nav = typeof navigator !== "undefined" ? navigator : undefined;
      if (nav?.locks?.request) {
        return await nav.locks.request("fiq-auth-refresh", () => executeRefreshRequest(baseUrl));
      }
      return await executeRefreshRequest(baseUrl);
    } catch {
      return false;
    } finally {
      inFlightRefresh = null;
    }
  })();

  return inFlightRefresh;
}

export async function apiFetch<T = unknown>(
  endpoint: string,
  options: ApiFetchOptions = {}
): Promise<T> {
  const { organizationId, _retryOn401 = true, headers: customHeaders, ...fetchOptions } = options;
  const method = (fetchOptions.method || "GET").toUpperCase();
  const baseUrl = getApiBaseUrl();
  const pathname = extractPathname(endpoint);

  const headers = new Headers(customHeaders);
  const isFormData = typeof FormData !== "undefined" && fetchOptions.body instanceof FormData;
  if (!headers.has("Content-Type") && fetchOptions.body !== undefined && !isFormData) {
    headers.set("Content-Type", "application/json");
  }
  if (organizationId) {
    headers.set("X-Organization-Id", organizationId);
  }
  if (UNSAFE_METHODS.has(method)) {
    const csrfToken = readCookie(CSRF_COOKIE_NAME);
    if (csrfToken && !headers.has(CSRF_HEADER_NAME)) {
      headers.set(CSRF_HEADER_NAME, csrfToken);
    }
  }

  const response = await fetch(`${baseUrl}${endpoint}`, {
    ...fetchOptions,
    method,
    credentials: "include",
    headers,
  });

  if (
    response.status === 401 &&
    _retryOn401 &&
    !AUTH_REFRESH_EXCLUDED_PATHS.has(pathname) &&
    typeof window !== "undefined"
  ) {
    const refreshed = await performSingleFlightRefresh(baseUrl);
    if (refreshed) {
      return apiFetch<T>(endpoint, { ...options, _retryOn401: false });
    }
    notifyAuthExpired();
  }

  const data = await parseResponseBody(response);

  if (!response.ok) {
    const message = extractErrorMessage(data, response.status);
    throw new ApiError(response.status, message);
  }

  return data as T;
}
