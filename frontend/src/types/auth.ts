export type UserRole = "admin" | "customer" | "negocio";

export interface User {
  id: string;
  email: string;
  role: UserRole;
  googleId?: string;
}

export interface UserProfile {
  first_name: string | null;
  last_name: string | null;
  birthdate: string | null;
  phone: string | null;
  onboarding_complete: boolean;
  /** Emails on order status changes; on by default (absent before US-MAIL-01). */
  order_status_emails?: boolean;
}

export interface UpdateProfileInput {
  first_name?: string;
  last_name?: string;
  birthdate?: string;
  phone?: string;
  order_status_emails?: boolean;
}

export interface AuthResponse {
  user_id: string;
  email: string;
  role: UserRole;
  google_id?: string;
}

export interface UserInfo {
  user_id: string;
  email: string;
  role: UserRole;
  google_id?: string;
  business_application_status?: "pending" | "approved" | "rejected" | null;
}

export interface LoginRequest {
  email?: string;
  googleId?: string;
}


export interface GoogleSignInResponse {
  user_id: string;
  email: string;
  role: UserRole;
  state: "signed_in";
}

export interface GoogleLinkResponse {
  user_id: string;
  email: string;
  role: UserRole;
  google_id: string;
  state: "linked";
}


export type GoogleSignInConflictState = "no_account" | "link_pending";

export interface GoogleSignInConflictDetail {
  message: string;
  state: GoogleSignInConflictState;
}
