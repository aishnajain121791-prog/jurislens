export type UserRole = "user" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  is_verified: boolean;
  is_2fa_enabled: boolean;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  message: string;
}

export interface MessageResponse {
  message: string;
}

export interface TwoFactorSetupResponse {
  secret: string;
  provisioning_uri: string;
}

export interface LoginPayload {
  email: string;
  password: string;
  totp_code?: string;
}

export interface RegisterPayload {
  email: string;
  full_name: string;
  password: string;
}
