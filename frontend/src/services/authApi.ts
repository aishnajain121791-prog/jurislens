import type {
  AuthResponse,
  LoginPayload,
  MessageResponse,
  RegisterPayload,
  TwoFactorSetupResponse,
  User,
} from "../types/auth";
import { withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";

export class ApiError extends Error {
  status: number;
  requires2fa: boolean;

  constructor(message: string, status: number, requires2fa = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requires2fa = requires2fa;
  }
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = withCsrfHeaders(init.method, {
    Accept: "application/json",
    ...(init.body ? { "Content-Type": "application/json" } : {}),
    ...init.headers,
  });
  const response = await fetch(getApiUrl(path), {
    ...init,
    credentials: "include",
    headers,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Request failed with status ${response.status}`;
    const requires2fa = response.headers.get("X-Requires-2FA") === "true";
    throw new ApiError(detail, response.status, requires2fa);
  }

  return payload as T;
}

export function fetchCurrentUser(): Promise<User> {
  return requestJson<User>("/api/auth/me", { method: "GET" });
}

export function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function registerUser(payload: RegisterPayload): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutUser(): Promise<MessageResponse> {
  return requestJson<MessageResponse>("/api/auth/logout", {
    method: "POST",
  });
}

export function forgotPassword(email: string): Promise<MessageResponse> {
  return requestJson<MessageResponse>("/api/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function resetPassword(
  token: string,
  new_password: string,
): Promise<MessageResponse> {
  return requestJson<MessageResponse>("/api/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ token, new_password }),
  });
}

export function verifyEmail(token: string): Promise<User> {
  return requestJson<User>("/api/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function resendVerification(): Promise<MessageResponse> {
  return requestJson<MessageResponse>("/api/auth/resend-verification", {
    method: "POST",
  });
}

export function setupTwoFactor(): Promise<TwoFactorSetupResponse> {
  return requestJson<TwoFactorSetupResponse>("/api/auth/2fa/setup", {
    method: "POST",
  });
}

export function enableTwoFactor(code: string): Promise<User> {
  return requestJson<User>("/api/auth/2fa/enable", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export function disableTwoFactor(
  password: string,
  code: string,
): Promise<User> {
  return requestJson<User>("/api/auth/2fa/disable", {
    method: "POST",
    body: JSON.stringify({ password, code }),
  });
}
