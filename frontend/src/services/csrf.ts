export function getCsrfTokenFromCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)jurislens_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function withCsrfHeaders(
  method: string | undefined,
  baseHeaders: HeadersInit,
): Headers {
  const headers = new Headers(baseHeaders);
  const upper = (method ?? "GET").toUpperCase();
  if (upper === "POST" || upper === "PUT" || upper === "PATCH" || upper === "DELETE") {
    const token = getCsrfTokenFromCookie();
    if (token && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", token);
    }
  }
  return headers;
}
