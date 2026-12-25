import { apiFetch } from "./api/client";

export type BillingCurrency = "INR" | "USD";
export type PaidPlanCode = "starter" | "growth" | "scale";

export interface PlanItem {
  code: string;
  name: string;
  description: string;
  price_usd_cents: number;
  price_inr_paise: number;
  billing_interval: string;
  max_projects: number | null;
  max_members: number | null;
  max_feedback_per_month: number | null;
  monthly_ai_credits: number;
  allow_external_ai: boolean;
  features: string[];
  sort_order: number;
}

export interface BillingUsageSummary {
  projects_used: number;
  projects_limit: number | null;
  members_used: number;
  members_limit: number | null;
  feedback_this_month: number;
  feedback_monthly_limit: number | null;
  credits_balance: number;
  credits_allocated: number;
  local_nlp_cost_credits: number;
  external_ai_cost_per_record: number;
}

export interface OrganizationBilling {
  organization_id: string;
  plan: PlanItem;
  status: string;
  currency: BillingCurrency;
  billing_provider: string;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  razorpay_configured: boolean;
  usage: BillingUsageSummary;
}

export interface CreditLedgerItem {
  id: string;
  organization_id: string;
  entry_type: "grant" | "reset" | "deduct" | "refund" | "adjustment";
  credits_delta: number;
  balance_after: number;
  analysis_run_id: string | null;
  provider: string | null;
  model_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  description: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface CheckoutOrderResponse {
  provider: "razorpay";
  key_id: string;
  order_id: string;
  amount: number;
  currency: BillingCurrency;
  plan_code: string;
  plan_name: string;
  organization_id: string;
}

export function formatPlanPrice(plan: PlanItem, currency: BillingCurrency): string {
  if (currency === "INR") {
    const rupees = plan.price_inr_paise / 100;
    return rupees === 0 ? "₹0" : `₹${rupees.toLocaleString("en-IN")}`;
  }
  const usd = plan.price_usd_cents / 100;
  return usd === 0 ? "$0" : `$${usd.toLocaleString("en-US")}`;
}

export async function listPlans(): Promise<PlanItem[]> {
  return apiFetch<PlanItem[]>("/plans", { method: "GET" });
}

export async function getOrganizationBilling(orgId: string): Promise<OrganizationBilling> {
  return apiFetch<OrganizationBilling>(
    `/organizations/${encodeURIComponent(orgId)}/billing`,
    { method: "GET" }
  );
}

export async function listCreditLedger(
  orgId: string,
  limit = 50
): Promise<CreditLedgerItem[]> {
  return apiFetch<CreditLedgerItem[]>(
    `/organizations/${encodeURIComponent(orgId)}/billing/ledger?limit=${limit}`,
    { method: "GET" }
  );
}

export async function createCheckoutOrder(
  orgId: string,
  planCode: PaidPlanCode,
  currency: BillingCurrency
): Promise<CheckoutOrderResponse> {
  return apiFetch<CheckoutOrderResponse>(
    `/organizations/${encodeURIComponent(orgId)}/billing/checkout`,
    {
      method: "POST",
      body: JSON.stringify({ plan_code: planCode, currency }),
    }
  );
}

export async function verifyCheckoutPayment(
  orgId: string,
  payload: {
    plan_code: PaidPlanCode;
    currency: BillingCurrency;
    razorpay_order_id: string;
    razorpay_payment_id: string;
    razorpay_signature: string;
  }
): Promise<OrganizationBilling> {
  return apiFetch<OrganizationBilling>(
    `/organizations/${encodeURIComponent(orgId)}/billing/verify-payment`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function cancelOrganizationSubscription(
  orgId: string
): Promise<OrganizationBilling> {
  return apiFetch<OrganizationBilling>(
    `/organizations/${encodeURIComponent(orgId)}/billing/cancel`,
    { method: "POST" }
  );
}
