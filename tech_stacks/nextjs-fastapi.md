# Next.js + FastAPI Monorepo

## Overview

A Next.js (App Router) frontend paired with a Python FastAPI backend, both under `apps/` in one
repository. Good default when the team wants React with built-in routing/SSR on the frontend and
a modern, typed, async-first Python API (automatic OpenAPI docs, `pydantic` validation) for data
access.

## Repository layout

```
repo-root/
├── .gitignore
├── apps/
│   ├── web/                  # Next.js app (App Router)
│   │   ├── src/app/
│   │   ├── next.config.ts    # rewrite: /api/* -> $API_BASE_URL/* (default http://localhost:8000)
│   │   └── package.json
│   └── api/                  # FastAPI app
│       ├── main.py
│       ├── requirements.txt
│       └── tests/
├── ruff.toml, mypy.ini        # written automatically once Python is detected
└── .ai-dev-workflow/coverage-commands.json   # registers both ecosystems' coverage commands (see Testing)
```

(no root package.json — each app manages its own dependencies independently)

## Scaffolding commands

1. `npx create-next-app@latest apps/web --ts --app` (answer the remaining prompts, or pass
   `--eslint --src-dir --import-alias "@/*"` up front for a fully non-interactive scaffold).
2. `mkdir -p apps/api && cd apps/api`
3. `python -m venv .venv && source .venv/bin/activate` (`.venv\Scripts\activate` on Windows)
4. `pip install fastapi "uvicorn[standard]" pytest pytest-cov httpx`
5. `pip freeze > requirements.txt`
6. Create `apps/api/main.py`:
   ```python
   from fastapi import FastAPI
   from fastapi.middleware.cors import CORSMiddleware

   app = FastAPI()
   app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

   @app.get("/health")
   def health():
       return {"status": "ok"}
   ```
7. Create a root `.gitignore` (FastAPI's manual setup and `create-next-app` each cover only their
   own app, and nothing generates one for the repo root):
   ```gitignore
   node_modules/
   .next/
   coverage/
   .venv/
   __pycache__/
   *.pyc
   ```
8. In `apps/web/next.config.ts`, proxy API calls in development:
   ```ts
   const nextConfig = {
     async rewrites() {
       // `{ fallback: [...] }`, not a bare array: a bare array runs BEFORE dynamic routes and
       // would swallow Auth.js's own /api/auth/[...nextauth] route.
       // process.env, not a literal -- the e2e harness picks a free port for the API and
       // exports API_BASE_URL. A hardcoded 8000 rewrites to nothing once that port is taken.
       const api = process.env.API_BASE_URL || "http://localhost:8000";
       return { fallback: [{ source: "/api/:path*", destination: `${api}/:path*` }] };
     },
   };
   ```

## Package managers

- `apps/web`: npm (`create-next-app`'s default; `package-lock.json` committed).
- `apps/api`: pip, with `requirements.txt` pinned via `pip freeze` and a per-app `.venv`.

## Build & run commands

**Development**
- API: `cd apps/api && uvicorn main:app --reload --port 8000` — interactive docs at
  `http://localhost:8000/docs`.
- Web: `cd apps/web && npm run dev` — Next.js dev server on `http://localhost:3000`, rewriting
  `/api/*` to the API above.

**Production**
- API: `cd apps/api && uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4`
- Web: `cd apps/web && npm run build && npm start` — Next.js production server on
  `http://localhost:3000` (or `$PORT`).

**Start file and CI**
- `appscan.json` at the repository root says how to build and start each process, dev and prod. Copy it from
  the catalog sample `samples/nextjs-fastapi/appscan.json` and change only what this app differs in (a project
  or assembly name, an extra process). The end-to-end stage boots the app from it, and the appscan Action
  starts it the same way in CI. List under `config` the names the app needs at startup, never their values.
- `.github/workflows/ratifyr.yml` (from `samples/nextjs-fastapi/ci.yml`) is written by the platform, not by a
  feature turn: it scans the code and the running app on every push and keeps the README badges current.

## Testing

- **API (pytest)**: put tests under `apps/api/tests/`, use `fastapi.testclient.TestClient` (or
  `httpx.AsyncClient`) against the `app` object — no running server needed. Run with
  `cd apps/api && pytest`.
- **Web (Vitest)**: `cd apps/web && npm install -D vitest @testing-library/react
  @testing-library/jest-dom jsdom @vitejs/plugin-react @vitest/coverage-v8`; add a
  `vitest.config.ts` with the React plugin and
  `test: { environment: "jsdom", globals: true, passWithNoTests: true }` -- the last option matters:
  retiring a package's last criteria can delete its last test file, and without it a package with no
  test file left is a hard runner error, not a pass.
  Run with `npx vitest run`.

**Coverage contract** (this pipeline's coverage gate replays `.ai-dev-workflow/coverage-commands.json`
when present, INSTEAD of its own dotnet/js/python legacy fallback -- registering only the Python
entry would silently exempt the frontend from the 95% threshold forever, so register BOTH entries
together, never just one):
```json
{
  "entries": [
    {
      "command": "npx vitest run --coverage --coverage.reporter=json-summary",
      "artifact": "apps/web/coverage/coverage-summary.json",
      "format": "istanbul-json-summary",
      "root": "apps/web"
    },
    {
      "command": "pytest --cov=. --cov-report=xml:coverage.cobertura.xml",
      "artifact": "apps/api/coverage.cobertura.xml",
      "format": "cobertura",
      "root": "apps/api"
    }
  ]
}
```

## Conventions

- Next.js: Server Components by default, `"use client"` only where interactivity is genuinely
  needed; routes under `src/app/`, shared UI in `src/components/`, API client in `src/lib/api.ts`.
- API: one `APIRouter` per resource under `apps/api/routers/`, request/response models as
  `pydantic.BaseModel` subclasses in `apps/api/schemas.py`; keep `main.py` to app setup and router
  registration only.
- Lint: `eslint --max-warnings=0` + `tsc --noEmit` on the web app; `ruff check .` + `mypy .` on the
  API (both build-blocking, per this pipeline's Python conventions). The type-check runs after
  `next build` or `next typegen`: `next-env.d.ts` and `.next/types` are generated and untracked, so a
  fresh clone has neither.

## Observability

Both apps ship OpenTelemetry from the first commit, Console exporter by default (the pipeline's
coverage gate verifies the packages are present; respect `OTEL_EXPORTER_OTLP_ENDPOINT` /
`OTEL_TRACES_EXPORTER=none` when set, the same convention as everywhere else in this pipeline).

- **API**: `cd apps/api && pip install opentelemetry-sdk opentelemetry-instrumentation-fastapi`
  (re-freeze `requirements.txt`), then at startup in `main.py`:
  ```python
  from opentelemetry import trace
  from opentelemetry.sdk.trace import TracerProvider
  from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
  from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
  provider = TracerProvider()
  provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
  trace.set_tracer_provider(provider)
  FastAPIInstrumentor.instrument_app(app)
  ```
- **Web (Next.js 15/16)**: `cd apps/web && npm install @opentelemetry/sdk-node
  @opentelemetry/exporter-trace-otlp-http`. `instrumentation.ts` at the app root with the runtime
  guard — `NodeSDK` crashes on the edge runtime, so the import must be dynamic and node-only:
  ```ts
  // instrumentation.ts
  export async function register() {
    if (process.env.NEXT_RUNTIME === "nodejs") {
      await import("./instrumentation.node");
    }
  }
  ```
  ```ts
  // instrumentation.node.ts
  import { NodeSDK, tracing } from "@opentelemetry/sdk-node";
  const sdk = new NodeSDK({
    serviceName: "web",
    spanProcessors: [new tracing.SimpleSpanProcessor(new tracing.ConsoleSpanExporter())],
  });
  sdk.start();
  ```

## Security headers

The platform boots the production build and runs a ZAP security scan against it; a Medium alert --
a missing security header, an XSS vector or an insecure cookie -- blocks merge. Set these from the
first commit, whether or not this run carries authentication: a Content-Security-Policy with no
`unsafe-inline` in `script-src` **or** `style-src` (a `style-src 'unsafe-inline'` is its own Medium
alert, ZAP 10055), frame protection (`frame-ancestors 'none'` or `X-Frame-Options:
DENY`), `X-Content-Type-Options: nosniff`, a `Referrer-Policy`, and secure cookie flags.

**Web (Next.js)** -- the three static headers (`nosniff`, `Referrer-Policy`, `X-Frame-Options`)
come from `apps/web/next.config.ts` `headers()`, which covers every route including `/signin`,
`/api/*` and middleware redirects. Only the nonce Content-Security-Policy lives in `src/proxy.ts`,
because its `script-src` nonce is minted per request.

- Static headers in `apps/web/next.config.ts` `headers()`, applied to every route:
  ```ts
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "X-Frame-Options", value: "DENY" },
    ] }];
  }
  ```
- The nonce Content-Security-Policy in `src/proxy.ts` (Next 16's renamed `middleware.ts`). Follow
  Next's own guide (`node_modules/next/dist/docs/01-app/02-guides/content-security-policy.md`): mint
  a nonce and set the CSP on BOTH the request headers -- so Next can read the nonce and tag its own
  framework and hydration scripts with it -- AND the response. Omit the request-header copy and
  `'strict-dynamic'` blocks Next's own scripts, so the page never hydrates and e2e fails:
  ```ts
  import { NextResponse } from "next/server";
  function withCsp(req: Request): NextResponse {
    const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
    const isDev = process.env.NODE_ENV === "development";
    const csp = [
      `default-src 'self'`,
      `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
      `style-src 'self' ${isDev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
      `img-src 'self' blob: data:`, `font-src 'self'`, `object-src 'none'`,
      `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`,
    ].join("; ");
    const reqHeaders = new Headers(req.headers);
    reqHeaders.set("x-nonce", nonce);
    reqHeaders.set("Content-Security-Policy", csp);          // Next reads the nonce from the REQUEST header
    const res = NextResponse.next({ request: { headers: reqHeaders } });
    res.headers.set("Content-Security-Policy", csp);         // the browser reads it from the RESPONSE header
    return res;
  }
  export default function proxy(req: Request) { return withCsp(req); }
  // Skip prefetches and static assets (they need no nonce); next.config.ts headers() still covers them.
  export const config = { matcher: [{ source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
    missing: [{ type: "header", key: "next-router-prefetch" }, { type: "header", key: "purpose", value: "prefetch" }] }] };
  ```
  Read the nonce in a Server Component with `(await headers()).get("x-nonce")` (from `next/headers`)
  and pass it to any `<Script nonce=…>`; Next applies it to its own scripts automatically, so
  `script-src` never needs `unsafe-inline`. A nonce CSP forces DYNAMIC rendering for every route that
  reads the nonce -- accept that (this authenticated app shell renders per request anyway); never
  disable the CSP to win back static optimization.
  **When this run carries auth, `src/proxy.ts` is already `export default auth(...)`** -- keep the
  `withCsp(req)` helper and merge the CSP into that handler. The nonce CSP must be on EVERY
  server-rendered page the scanner can load, signed in or not: an anonymous scan hits `/signin` and
  the allowlisted pages first, so leaving them out means a "CSP not set" alert the fixer cannot
  legitimately clear. So apply `withCsp(req)` on BOTH the authenticated pass AND the
  anonymous/allowlisted pass; only a protected route with no session still returns a plain
  `NextResponse.redirect(...)` (a redirect renders no document, so it needs no nonce CSP; its static
  headers come from `next.config.ts`). The anonymous allowlist therefore moves out of the matcher's
  lookahead (where the Authentication section put it) into an in-handler check, so the matcher runs
  on every document route and excludes only non-document requests. This single `src/proxy.ts`
  replaces the redirect-only one under Authentication:
  ```ts
  // Public pages the scanner loads without signing in: the sign-in plumbing plus the anonymous allowlist.
  const ANONYMOUS = ["/signin" /* , each allowlisted path */];
  const isAnonymous = (p: string) => ANONYMOUS.some((a) => p === a || p.startsWith(a + "/"));

  export default auth((req) => {
    if (!req.auth && !isAnonymous(req.nextUrl.pathname)) {
      const to = new URL("/signin", req.nextUrl.origin);
      to.searchParams.set("callbackUrl", req.nextUrl.href);
      return NextResponse.redirect(to);   // protected + signed out: redirect (static headers from next.config.ts)
    }
    return withCsp(req);                   // every rendered page -- authenticated OR anonymous/allowlisted -- gets the nonce CSP
  });
  // Run on every DOCUMENT request; exclude only non-document requests (API, static assets, image
  // optimizer, favicon) and prefetches -- never exclude /signin or the allowlist here.
  // Brand files stay reachable signed out: one the bundler serves is under _next/static already, but
  // one under public/ (public/design/...) or an app/icon.* route is not, so add its path to this lookahead.
  export const config = { matcher: [{ source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
    missing: [{ type: "header", key: "next-router-prefetch" }, { type: "header", key: "purpose", value: "prefetch" }] }] };
  ```
- Auth.js's built-in pages (`/api/auth/signin`, `/api/auth/error`) render HTML with inline styles
  and live under `/api/*`, which the matcher above excludes -- so the scanner loads them with no
  nonce CSP. Do NOT paper over the resulting "CSP not set" alert by giving `/api/auth/*` a static
  `style-src 'unsafe-inline'` CSP in `next.config.ts`: that only swaps it for a 10055
  ("style-src unsafe-inline") Medium the fixer cannot clear. Instead point Auth.js at your OWN
  pages, which ride the nonce CSP like any other document route --
  `pages: { signIn: "/signin", error: "/signin/error" }` in the Auth.js config. Both are anonymous
  document routes already: `isAnonymous` above and the Authentication section's matcher take `/signin`
  and every path under it.
  Never point `error` at `/signin`: that route signs in again, so a sign-in that fails (an identity
  provider that cannot be reached, a misconfigured tenant) becomes an endless redirect loop.
  `src/app/signin/error/page.tsx` shows the failure and a way back, and never calls `signIn`:
  ```tsx
  export default function SignInError() {
    return (
      <main>
        <h1>Sign-in did not complete</h1>
        <p>Please try again. If it keeps failing, the sign-in service may be unavailable.</p>
        <a href="/signin">Try again</a>
      </main>
    );
  }
  ```
- Cookies: every cookie your code sets carries `HttpOnly; Secure; SameSite=Lax` (Auth.js already
  sets these on its session cookie over https).

**API (FastAPI, `apps/api/main.py`)** -- an HTTP middleware on every response:
```python
@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response
```
The API serves JSON, so `default-src 'none'` is the tightest policy. Set any cookie with
`secure=True, httponly=True, samesite="lax"`.

## Authentication

Only when this run carries the enterprise authentication requirement (the pipeline injects it,
with the anonymous-route allowlist, when the repo's settings demand it). One auth path everywhere:
no test sign-in seam, no environment-conditional auth, no validation switched off -- the e2e suite
is signed in by the platform through the real identity provider. Settings arrive at runtime as
`AzureAd__Instance` (ends in `/`), `AzureAd__TenantId`, `AzureAd__ClientId`, `AzureAd__Audience`
(plus `AzureAd__ClientSecret`, `AUTH_SECRET`, `AUTH_URL` for Auth.js); never hardcode or commit
values, and never put them only in `appsettings.Development.json`.

- **API** (`pip install "pyjwt[crypto]>=2,<3"`, re-freeze `requirements.txt`). `apps/api/auth.py`:
  ```python
  """Entra bearer-token validation, applied to every route."""
  import functools
  import os
  from typing import Any

  import jwt

  INSTANCE = os.environ.get("AzureAd__Instance", "")  # ends with "/"
  TENANT_ID = os.environ.get("AzureAd__TenantId", "")
  AUDIENCE = os.environ.get("AzureAd__Audience", "")
  # The allowlisted anonymous routes as THIS API sees them, exactly; a `/x/*` pattern becomes a
  # path.startswith("/x/") check where this set is consulted.
  ANONYMOUS: set[str] = set()


  @functools.cache
  def _jwks() -> jwt.PyJWKClient:
      return jwt.PyJWKClient(f"{INSTANCE}{TENANT_ID}/discovery/v2.0/keys")


  def verify_bearer(header: str | None) -> dict[str, Any] | None:
      """The token's claims, or None -> answer 401. Fails closed when configuration is missing."""
      if not (INSTANCE and TENANT_ID and AUDIENCE and header and header.startswith("Bearer ")):
          return None
      token = header.removeprefix("Bearer ")
      try:
          key = _jwks().get_signing_key_from_jwt(token).key
          claims: dict[str, Any] = jwt.decode(
              token, key, algorithms=["RS256"], audience=AUDIENCE, issuer=f"{INSTANCE}{TENANT_ID}/v2.0",
              options={"require": ["exp", "iss", "aud", "tid", "scp"]},
          )
      except jwt.PyJWTError:
          return None
      if claims["tid"] != TENANT_ID or "access_as_user" not in str(claims["scp"]).split():
          return None
      return claims
  ```
  In `main.py` (a middleware, so `/docs` and `/openapi.json` are covered too -- allowlist them or
  they answer 401):
  ```python
  from fastapi import Request
  from fastapi.responses import JSONResponse, Response
  from starlette.concurrency import run_in_threadpool
  from starlette.middleware.base import RequestResponseEndpoint

  from auth import ANONYMOUS, verify_bearer

  @app.middleware("http")
  async def require_auth(request: Request, call_next: RequestResponseEndpoint) -> Response:
      if request.url.path not in ANONYMOUS:
          claims = await run_in_threadpool(verify_bearer, request.headers.get("authorization"))
          if claims is None:
              return JSONResponse({"detail": "Unauthorized"}, status_code=401)
          request.state.user = claims  # roles: claims.get("roles", []); a missing role -> HTTPException(403)
      return await call_next(request)
  ```
- **Web** (Auth.js v5 + Microsoft Entra ID; `cd apps/web && npm install next-auth@beta`).
  `src/auth.ts`:
  ```ts
  import NextAuth from "next-auth";
  import MicrosoftEntraID from "next-auth/providers/microsoft-entra-id";

  declare module "next-auth" {
    interface Session { roles: string[] }
  }

  const clientId = process.env.AzureAd__ClientId;
  export const { handlers, auth, signIn } = NextAuth({
    providers: [
      MicrosoftEntraID({
        clientId,
        clientSecret: process.env.AzureAd__ClientSecret,
        issuer: `${process.env.AzureAd__Instance}${process.env.AzureAd__TenantId}/v2.0`,
        authorization: { params: { scope: `openid profile email offline_access api://${clientId}/access_as_user` } },
        // Own profile(): the provider's default also fetches a photo from graph.microsoft.com with
        // the access token -- a token minted for THIS app's API, so Graph refuses it anyway.
        profile: (p) => ({ id: p.oid ?? p.sub, name: p.name, email: p.email ?? p.preferred_username }),
      }),
    ],
    callbacks: {
      jwt({ token, account, profile }) {
        if (account) {
          // The API token lives ONLY here, in the encrypted httpOnly cookie; server code reads it with apiToken().
          token.accessToken = account.access_token;
          token.roles = (profile as { roles?: string[] } | undefined)?.roles ?? [];
        }
        return token;
      },
      // Browser JavaScript reads this object (`/api/auth/session`, `useSession`): roles only, never a token.
      session({ session, token }) {
        session.roles = (token.roles as string[] | undefined) ?? [];
        return session;
      },
    },
  });
  ```
  `src/app/api/auth/[...nextauth]/route.ts`: `import { handlers } from "@/auth"; export const { GET, POST } = handlers;`.
  `AUTH_SECRET` / `AUTH_URL` come from the environment (`AUTH_URL` already implies a trusted
  host) -- never set `trustHost`, never add a Credentials provider.
  `src/app/signin/route.ts` -- the automatic hop to the identity provider (auth plumbing, anonymous):
  ```ts
  import { signIn } from "@/auth";
  export async function GET(req: Request) {
    return signIn("microsoft-entra-id", { redirectTo: new URL(req.url).searchParams.get("callbackUrl") ?? "/" });
  }
  ```
  `src/proxy.ts` (beside `src/app`; Next 16 renamed `middleware.ts`) -- the redirect ONLY, not authorization:
  ```ts
  import { NextResponse } from "next/server";
  import { auth } from "@/auth";

  export default auth((req) => {
    if (!req.auth) {
      const to = new URL("/signin", req.nextUrl.origin);
      to.searchParams.set("callbackUrl", req.nextUrl.href);
      return NextResponse.redirect(to);
    }
  });
  // Every page except Next internals, auth plumbing and the anonymous allowlist (add each
  // allowlisted path to the lookahead). API routes answer 401 themselves -- never redirect them.
  // Brand files stay reachable signed out: one the bundler serves is under _next/static already, but
  // one under public/ (public/design/...) or an app/icon.* route is not, so add its path to this lookahead.
  export const config = { matcher: ["/((?!api/|signin|_next/static|_next/image|favicon.ico).*)"] };
  ```
  Authorize again wherever data is touched -- every Route Handler, Server Action and data read
  (`src/lib/dal.ts`, server code only -- `next/headers` fails the build in a Client Component):
  ```ts
  import { headers } from "next/headers";
  import { getToken } from "next-auth/jwt";
  import { auth } from "@/auth";
  /** `session` is null with 401 (signed out) or 403 (holds none of the listed roles). */
  export async function authorize(...roles: string[]) {
    const session = await auth();
    if (!session) return { session: null, status: 401 } as const;
    if (roles.length && !roles.some((r) => session.roles.includes(r))) return { session: null, status: 403 } as const;
    return { session, status: 200 } as const;
  }
  /** The API's bearer token, decrypted on the server from the httpOnly session cookie. */
  export async function apiToken() {
    const jwt = await getToken({
      req: { headers: await headers() },
      secret: process.env.AUTH_SECRET,
      // Auth.js names (and salts) the cookie `__Secure-authjs.session-token` on https, `authjs.session-token` otherwise.
      secureCookie: process.env.AUTH_URL?.startsWith("https://"),
    });
    return jwt?.accessToken as string | undefined;
  }
  ```
  A Route Handler returns `new Response(null, { status })` when `session` is null; a Server Action
  throws. Call the API only from server code, with `Authorization: Bearer ${await apiToken()}` --
  browser requests carry the session cookie, not a bearer, and the API answers them 401. Never put a
  token (access, ID or refresh) on the session or return one to the client: the session is served to
  browser JavaScript, where any injected script can read it. Return the
  scaffold's `/api/:path*` rewrite as `{ fallback: [ ... ] }`, not a bare array: a bare array runs
  BEFORE dynamic routes and would swallow Auth.js's `/api/auth/[...nextauth]`.

  Role-checked pages: a signed-in user who fails a page's access rule is refused with
  `redirect("/access-denied")` (from `next/navigation`), decided before the response starts -- in that
  segment's `layout.tsx` or at the top of the `page.tsx` (`const { session } = await authorize("Admin");
  if (!session) redirect("/access-denied");` for a page; the signed-out case never gets here, `src/proxy.ts`
  already sent it to sign-in). Put NO `loading.tsx` and no `<Suspense>` above that check: streaming has
  already answered 200 by the time a later `redirect()` runs, so the refusal would reach the client as a
  200 page. `src/app/access-denied/page.tsx` sits OUTSIDE every role-checked layout (a role-checked
  layout would redirect to itself forever), is ruled `signed_in`, and shows the access-denied message;
  tests assert the browser lands on `/access-denied`. An `api` rule's path is the one the API service
  itself routes (`/orders`, not the web app's `/api/orders` rewrite).

  Paths assume `--src-dir`; without it, `auth.ts`, `proxy.ts` and `lib/` sit at the project root
  beside `app/`, and `@/auth` still resolves through the import alias.

## Stack facts

dotnet_detected: false
dotnet_solution_root: ""
convention_roots: node=apps/web python=apps/api
