import type { ApiError } from "./types";

export class ApiFailure extends Error {
  constructor(
    public status: number,
    public code: string,
    public requestId: string,
    message: string,
  ) {
    super(message);
  }
}

/** Call the REST API. A bearer token, when given, is sent only in the Authorization header. */
export async function apiFetch<T>(path: string, token?: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { ...init, headers: { ...headers, ...((init.headers as Record<string, string>) ?? {}) } });
  const text = await response.text();
  const body = text ? (JSON.parse(text) as unknown) : null;
  if (!response.ok) {
    const envelope = (body ?? {}) as Partial<ApiError>;
    throw new ApiFailure(
      response.status,
      envelope.error?.code ?? "HTTP_ERROR",
      envelope.request_id ?? "",
      envelope.error?.message ?? `Request failed with ${response.status}`,
    );
  }
  return body as T;
}
