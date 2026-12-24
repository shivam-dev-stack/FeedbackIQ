import { apiFetch } from "./api/client";

export interface AuthUser {
  id: string;
  email: string;
  email_verified: boolean;
}

export interface RegisterResponse {
  success: boolean;
  message: string;
  requires_email_verification: boolean;
  user_id?: string;
}

export interface LoginResponse {
  success: boolean;
  message: string;
  user: AuthUser;
}

export interface BasicAuthResponse {
  success: boolean;
  message: string;
}

export async function register(data: {
  email: string;
  password: string;
  organization_name: string;
  owner_name: string;
}): Promise<RegisterResponse> {
  return apiFetch<RegisterResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function login(data: {
  email: string;
  password: string;
}): Promise<LoginResponse> {
  return apiFetch<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function resendVerification(email: string): Promise<BasicAuthResponse> {
  return apiFetch<BasicAuthResponse>("/auth/resend-verification", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function refreshSession(): Promise<BasicAuthResponse> {
  return apiFetch<BasicAuthResponse>("/auth/refresh", {
    method: "POST",
  });
}

export async function logout(): Promise<BasicAuthResponse> {
  return apiFetch<BasicAuthResponse>("/auth/logout", {
    method: "POST",
  });
}

export async function getMe(): Promise<AuthUser> {
  return apiFetch<AuthUser>("/me", {
    method: "GET",
  });
}