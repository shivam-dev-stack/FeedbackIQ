# FeedbackIQ

> AI-powered customer feedback intelligence SaaS platform.

FeedbackIQ helps multi-tenant teams collect unstructured customer feedback, analyze sentiment/topics/trends with a privacy-first AI pipeline, and act on **evidence-backed recommendations** traced directly to immutable customer feedback records.

**Status:** Phases 0–6 implemented & verified against development Supabase.

---

## Progress

- [x] **Phase 0 — Foundation Stabilization:** HttpOnly cookie auth + double-submit CSRF + Origin validation, email verification enforcement, registration enumeration protection, single-flight refresh mutex, Next.js same-origin `/api/*` proxy, Alembic baseline & security hardening migrations (`alembic_version` RLS, `anon` default-privilege revocation, `updated_at` triggers).
- [x] **Phase 1 — Multi-Tenant Core:** Organizations, memberships, RBAC (`owner`, `admin`, `analyst`, `viewer`), PostgreSQL RLS policies, repository/service layers, `/me` multi-membership context, org/project switchers, Team & Settings UI.
- [x] **Phase 2 — Feedback Ingestion:** Standalone manual & batch API ingestion, CSV/XLSX upload to private Supabase Storage (`feedback-imports`), checksum & `content_hash` deduplication, raw feedback immutability trigger, background `document_import_jobs` processor, Feedback & Imports UI.
- [x] **Phase 3 — AI Intelligence Engine:** Independent `app/ai/` package with replaceable provider interfaces, per-org AI data-processing policy (`allow_external_ai=false` by default), local deterministic NLP + optional `google-genai` (Gemini) adapter, normalization, language detection, PII redaction, prompt-injection defense, sentiment/emotions/aspects, topics, `pgvector` embeddings, cosine clustering, trend detection, caching/reprocessing, and zero-evidence-guarded recommendations.
- [x] **Phase 4 — Analytics & Recommendations:** Organization & project analytics APIs, real DB-backed Overview & Insights dashboards, recommendation status workflow, Evidence Explorer joining exact supporting/contradicting feedback records, and AI Data-Processing Policy settings UI.
- [x] **Phase 5 — Production Hardening:** Structured JSON logging & `X-Request-ID` tracing, centralized exception handlers, optional Sentry DSN hook, configurable sliding-window rate limiting, audit logs, data retention policy & purge, formula-neutralized CSV/JSON exports, slug-confirmed organization deletion, Web Locks cross-tab refresh coordination, Dockerfiles, `.dockerignore` files, `docker-compose.yml`, and GitHub Actions CI.
- [x] **Phase 6 — Plans, Billing & AI Credit Allocation:** DB-backed plans catalog (`Free`, `Starter`, `Growth`, `Scale` with INR/USD pricing), lazy Free-tier provisioning, monthly quota enforcement (`max_projects`, `max_members`, `max_feedback_per_month`), append-only `credit_ledger` (local NLP costs **0 credits**; external AI deducts per uncached record), Razorpay checkout/webhook integration (HMAC-SHA256 verified + idempotent), live `/pricing` & `/dashboard/billing` UI, plus backend short-TTL auth/JWKS caching and frontend TanStack Query caching.

---

## Tech Stack

- **Frontend:** Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS 4, TanStack Query, `lucide-react`
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (async via `asyncpg`), Pydantic 2, Alembic (`psycopg`), PyJWT + `cryptography` (local JWKS & auth cache), `openpyxl`, `supabase-py`, `httpx` (Razorpay provider), `google-genai` (optional external provider)
- **Database & Infra:** Supabase PostgreSQL (`pgvector 0.8.2`), PostgreSQL Row Level Security (RLS), Supabase Auth, private Supabase Storage

---

## Architecture Overview

FeedbackIQ follows a **modular monolithic** architecture with strict tenant isolation at both the FastAPI authorization layer and the PostgreSQL RLS layer.

```text
Browser (http://localhost:3000)
   │  First-party HttpOnly cookies + X-CSRF-Token + X-Organization-Id
   ▼
Next.js App Router (/api/:path* rewrite proxy)
   │
   ▼
FastAPI Backend (backend/app/)
   ├── core/          config, database, security (cookies/CSRF/Origin), auth_cache (JWKS + TTL), permissions, storage, supabase
   ├── dependencies/  auth & tenant context resolution, require_org_roles(...)
   ├── repositories/  user, organization, project, document, feedback, ai, analytics, governance, billing
   ├── services/      organization, project, document, feedback, file_parser, import_worker, analysis, analytics, audit, billing, razorpay_provider
   ├── ai/            standalone 12-stage pipeline (providers: local + optional Gemini)
   └── api/routes/    auth, users (/me), organizations, projects, documents, feedback, ai, analytics, governance, billing
   │
   ▼
Supabase PostgreSQL (+ pgvector + RLS) & Private Storage (feedback-imports)
```

### AI Analysis Pipeline (12 Modular, Idempotent Stages)

1. Text normalization
2. Language detection
3. PII detection & redaction (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, `[REDACTED_SECRET]`, etc.)
4. Prompt-injection detection & XML delimiting
5. Sentiment & emotion analysis
6. Aspect-based sentiment analysis
7. Topic extraction
8. Semantic embedding generation (cached by record + provider + model; synced to `pgvector`)
9. Cosine-similarity semantic clustering
10. Time-window statistical trend detection (`rising`, `falling`, `stable`, `new`)
11. Executive insight generation (clearly distinguished as *model-generated*)
12. Evidence-backed recommendations (grounded confidence & factual observed counts — **never** emits a recommendation without supporting evidence)

External AI providers (e.g., Gemini) are **never** called unless an organization's `organization_ai_policies` row explicitly sets `allow_external_ai = true`, includes the provider in `allowed_providers`, and `GEMINI_API_KEY` is configured.

---

## Local Development Setup

### Prerequisites

- Miniconda / Conda (Python 3.12)
- Node.js 20+ & npm
- A Supabase project (PostgreSQL with `pgvector`, Auth, Storage)

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/FeedbackIQ.git
cd FeedbackIQ
```

### 2. Backend Environment (Miniconda)

```bash
conda create -n feedbackiq python=3.12 -y
conda activate feedbackiq
python -m pip install -r backend/requirements.txt
```

For running tests:

```bash
python -m pip install pytest pytest-asyncio
```

### 3. Configure Environment Variables

Copy the backend example file and fill in your development credentials:

```bash
cp backend/.env.example backend/.env
```

Required backend variables:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql+asyncpg://...`) |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anon/publishable key |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role/secret key (server-side only) |

Common optional backend variables:

| Variable | Default | Description |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `staging`, `production`, or `test` |
| `SQL_ECHO` | `false` | SQLAlchemy query logging (blocked in `production`) |
| `FRONTEND_URL` | `http://localhost:3000` | Allowed origin & email verification redirect base |
| `CORS_ALLOWED_ORIGINS` | `["http://localhost:3000"]` | CSV or JSON list of allowed browser origins |
| `REFRESH_TOKEN_COOKIE_PATH` | `/api/auth` | Cookie scope matching the Next.js `/api` proxy |
| `GEMINI_API_KEY` | unset | Optional external AI key (also requires per-org opt-in) |
| `RAZORPAY_KEY_ID` | unset | Optional Razorpay API key ID for live checkout |
| `RAZORPAY_KEY_SECRET` | unset | Optional Razorpay API secret (server-side only) |
| `RAZORPAY_WEBHOOK_SECRET` | unset | Optional Razorpay webhook HMAC secret (`/webhooks/razorpay`) |
| `AUTH_USER_CACHE_TTL_SECONDS` | `60` | Short-TTL auth verification cache (clamped by JWT `exp`) |

Frontend variables (`frontend/feedbackiq/.env.local`):

| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_PATH` | `/api` | Same-origin browser proxy prefix |
| `BACKEND_API_URL` | `http://127.0.0.1:8000` | Server-side FastAPI destination for Next.js rewrites |

**Never commit `.env` files or API keys.**

### 4. Supabase Dashboard Configuration

1. **Authentication → Providers → Email:** Enable **Confirm email**.
2. **Authentication → URL Configuration:** Set **Site URL** to `http://localhost:3000` and add `http://localhost:3000/verify-email` to **Redirect URLs**.

### 5. Run Database Migrations

```bash
cd backend
alembic current
alembic upgrade head
```

Current head revision: **`20261225_0007`** (`124a86f0e9e8` → `20261224_0001` → `20261224_0002` → `20261224_0003` → `20261224_0004` → `20261224_0005` → `20261224_0006` → `20261225_0007`).

### 6. Start Backend & Frontend

Backend:

```bash
cd backend
uvicorn app.main:app --reload
```

API docs: `http://127.0.0.1:8000/docs`

Frontend (separate terminal):

```bash
cd frontend/feedbackiq
npm install
npm run dev
```

App: `http://localhost:3000`

### 7. Verification Commands

Backend tests:

```bash
cd backend
pytest -v
```

Frontend typecheck & lint:

```bash
cd frontend/feedbackiq
npx next typegen && npx tsc --noEmit && npm run lint
```

---

## Contributing

1. Create a feature branch (`git checkout -b feature/your-feature`).
2. Add or update Alembic migrations for any schema change.
3. Run `pytest`, `npx tsc --noEmit`, and `npm run lint` before opening a pull request.
4. Never commit secrets, `.env` files, or mock metrics into production views.

#BuildInPublic #AI #SaaS #Fullstack
