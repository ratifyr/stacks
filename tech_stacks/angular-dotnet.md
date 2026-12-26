# Angular + .NET Web API Monorepo

## Overview

A single-page Angular frontend backed by an ASP.NET Core Web API, both living in one repository
under `apps/`. Angular owns the UI and calls the API over HTTP/JSON; the API owns data access and
business logic. Good default when the team wants a mature, batteries-included frontend framework
(routing, forms, DI all built in) paired with a strongly-typed .NET backend.

## Repository layout

```
repo-root/
├── .gitignore
├── apps/
│   ├── web/                   # Angular app (Angular CLI workspace)
│   │   ├── src/
│   │   ├── proxy.conf.js      # dev-server proxy: /api -> $API_BASE_URL (default :5080)
│   │   ├── angular.json
│   │   └── package.json
│   ├── api/                   # ASP.NET Core Web API
│   │   ├── Program.cs
│   │   ├── Controllers/
│   │   └── Api.csproj
│   ├── api.Tests/             # xUnit test project for the API
│   └── Directory.Build.props  # written automatically once this stack is detected -- lives at
│                               # apps/, the common ancestor of Api.csproj AND Api.Tests.csproj,
│                               # so MSBuild's upward walk finds it from both
├── AngularDotnetApp.sln
└── .ai-dev-workflow/coverage-commands.json   # registers both ecosystems' coverage commands (see Testing)
```

## Scaffolding commands

1. `npx -p @angular/cli@latest ng new web --directory apps/web --routing --style=scss --skip-git`
2. `dotnet new webapi -o apps/api -n Api --use-controllers` (`--use-controllers` opts into the
   `Controllers/` layout this file documents -- the template defaults to Minimal APIs otherwise)
3. `dotnet new sln -n AngularDotnetApp`
4. `dotnet sln AngularDotnetApp.sln add apps/api/Api.csproj`
5. Create a root `.gitignore` (neither `dotnet new` nor Angular CLI's own `.gitignore` covers the
   *other* stack's artifacts, and nothing generates one for the repo root):
   ```gitignore
   node_modules/
   dist/
   coverage/
   .angular/
   bin/
   obj/
   TestResults/
   *.user
   ```
6. The app calls the API at `/api` on its own origin in every environment: in development the dev
   server proxies `/api` to the API, and in production the API serves the app itself (see Production).
   Add `apps/web/proxy.conf.js` — a `.js` file, NOT `.json`:
   ```js
   // .js because a .json proxy file cannot read the environment, and the API's port is not
   // guaranteed to be 5080: the e2e harness starts it on a port it verifies is free and exports
   // API_BASE_URL with the real value. A .json pinned to 5080 silently proxies to nothing the
   // moment that port is taken, and the failure surfaces as the UI being unable to reach the API
   // on an app that is entirely correct. The path is forwarded as it is: the API's routes start
   // with /api too (step 8).
   module.exports = {
     "/api": {
       target: process.env.API_BASE_URL || "http://localhost:5080",
     },
   };
   ```
7. In `apps/web/angular.json`, set the `serve` target's `options.proxyConfig` to
   `"apps/web/proxy.conf.js"`.
8. Every API route starts with `/api`: change the template controller's `[Route("[controller]")]` to
   `[Route("api/[controller]")]` (and do the same on every controller), and map minimal-API endpoints
   inside `app.MapGroup("/api")`. In production the API serves the app, so every other path is one of
   the app's pages: a controller at `/orders` would answer a reload of the app's `/orders` page with
   JSON.

## Package managers

- `apps/web`: npm (Angular CLI's default; the generated `package-lock.json` is committed).
- `apps/api`: NuGet, via the `.csproj`'s `<PackageReference>` items.

## Build & run commands

**Development**
- API: `dotnet run --project apps/api` — Kestrel on `http://localhost:5080` (set in
  `apps/api/Properties/launchSettings.json`).
- Web: `cd apps/web && npm start` — Angular dev server on `http://localhost:4200`, proxying `/api`
  calls to the API above.

**Production** -- one deploy: the API serves the built app from its `wwwroot`, same origin, so
production needs no proxy and no CORS.
- Build: `cd apps/web && npm run build` (static output in `apps/web/dist/web/browser`), then
  `dotnet publish apps/api -c Release -o out/api` and copy `apps/web/dist/web/browser/.` into
  `out/api/wwwroot/`. Start: `cd out/api && dotnet Api.dll`.
- In `apps/api/Program.cs`, `app.UseStaticFiles();` before `UseAuthentication()`/`UseAuthorization()`,
  and after `MapControllers()`:
  ```csharp
  app.MapFallback("/api/{**path}", () => Results.NotFound()); // an unknown API path is a 404, not the app
  app.MapFallbackToFile("index.html").AllowAnonymous();  // every other path is one of the app's pages
  ```
  The page is the app's shell and holds no data, so it is anonymous even when the API requires sign-in
  (its fallback policy would otherwise answer 401 to the page itself); the API's token checks protect the
  data. Serve it through the nonce endpoint in Security headers, which keeps the `.AllowAnonymous()`.

**Start file and CI**
- `appscan.json` at the repository root says how to build and start each process, dev and prod. Copy it from
  the catalog sample `samples/angular-dotnet/appscan.json` and change only what this app differs in (a project
  or assembly name, an extra process). The web process has no production server of its own: `prod_via` names
  the API, whose production build builds the app into its `wwwroot`. The end-to-end stage boots the app from
  it, and the appscan Action starts it the same way in CI. List under `config` the names the app needs at
  startup, never their values.
- `.github/workflows/ratifyr.yml` (from `samples/angular-dotnet/ci.yml`) is written by the platform, not by a
  feature turn: it scans the code and the running app on every push and keeps the README badges current.

## Testing

- **API (xUnit + coverlet)**: `dotnet new xunit -o apps/api.Tests -n Api.Tests`, then
  `dotnet add apps/api.Tests reference apps/api/Api.csproj`, `dotnet add apps/api.Tests package
  coverlet.msbuild`, and `dotnet sln add apps/api.Tests/Api.Tests.csproj`. Run with `dotnet test`.
- **Web (Vitest, built into the Angular CLI)**: `ng new` already sets it up. `ng test` runs Vitest
  in Node with jsdom through the `@angular/build:unit-test` builder, which also initializes Angular's
  TestBed, so add no `vite.config.ts`, no `src/test-setup.ts` and no second Vitest install. Add the
  coverage provider as a saved dev dependency, `cd apps/web && npm install -D @vitest/coverage-v8`,
  so a fresh clone can replay the coverage contract. Run with `npx ng test --watch=false`. `ng test`
  stops with an error when no `*.spec.ts` file is left, and no option turns that into a pass, so keep
  the root component's `src/app/app.spec.ts` from `ng new`: retiring a page's criteria never deletes it.

**Coverage contract** (this pipeline's coverage gate replays `.ai-dev-workflow/coverage-commands.json`
when present, INSTEAD of its own dotnet/js legacy fallback -- a partial contract silently exempts
whichever ecosystem it omits from the 95% threshold, so register BOTH entries together, never just
one):
```json
{
  "entries": [
    {
      "command": "dotnet test /p:CollectCoverage=true /p:CoverletOutputFormat=cobertura /p:CoverletOutput=./TestResults/coverage.cobertura.xml",
      "artifact": "apps/api.Tests/TestResults/coverage.cobertura.xml",
      "format": "cobertura",
      "root": ""
    },
    {
      "command": "npx ng test --watch=false --coverage --coverage-reporters=json-summary",
      "artifact": "apps/web/coverage/web/coverage-summary.json",
      "format": "istanbul-json-summary",
      "root": "apps/web"
    }
  ]
}
```
Coverlet resolves a relative `CoverletOutput` against each test project's own directory, not the
directory `dotnet test` runs in, so the report lands under `apps/api.Tests/` -- `artifact` must name
where the file really is. The gate counts the contract only if EVERY entry exits 0 and leaves a
fresh report at its declared `artifact`; one entry that doesn't fails coverage outright.

## Conventions

- Angular: standalone components, one component per file (`*.component.ts` + `.html` + `.scss`),
  feature folders under `src/app/features/<feature>/`, shared UI in `src/app/shared/`.
- API: one controller per resource under `Controllers/`, DTOs in `Contracts/`, EF Core (if a
  database is added) in `Data/`.
- Lint: Angular's built-in ESLint config (`ng lint`, or `eslint --max-warnings=0` if this pipeline's
  own config applies); the API's analyzer warnings are build errors via `Directory.Build.props`.

## Observability

Both apps ship OpenTelemetry from the first commit, Console exporter by default (the pipeline's
coverage gate verifies the packages are present; respect `OTEL_EXPORTER_OTLP_ENDPOINT` /
`OTEL_TRACES_EXPORTER=none` when set, the same convention as everywhere else in this pipeline).

- **API**: `dotnet add apps/api package OpenTelemetry.Extensions.Hosting`, `dotnet add apps/api
  package OpenTelemetry.Instrumentation.AspNetCore`, `dotnet add apps/api package
  OpenTelemetry.Exporter.Console`, then in `Program.cs`:
  ```csharp
  builder.Services.AddOpenTelemetry()
      .ConfigureResource(r => r.AddService("api"))
      .WithTracing(t => t.AddAspNetCoreInstrumentation().AddConsoleExporter());
  ```
- **Web**: `cd apps/web && npm install @opentelemetry/sdk-trace-web @opentelemetry/context-zone`,
  then initialize in `src/main.ts`, before `bootstrapApplication`:
  ```ts
  import { WebTracerProvider, SimpleSpanProcessor, ConsoleSpanExporter } from "@opentelemetry/sdk-trace-web";
  const provider = new WebTracerProvider({
    spanProcessors: [new SimpleSpanProcessor(new ConsoleSpanExporter())],
  });
  provider.register();
  ```

## Security headers

The platform boots the production build and runs a ZAP security scan against it; a Medium alert --
a missing security header, an XSS vector or an insecure cookie -- blocks merge. Set these from the
first commit, whether or not this run carries authentication: a Content-Security-Policy with no
`unsafe-inline` in `script-src` **or** `style-src` and a `form-action` directive (it has no
`default-src` fallback, so ZAP Medium 10055 fires when it is missing), frame protection
(`frame-ancestors 'none'` or `X-Frame-Options: DENY`), `X-Content-Type-Options: nosniff`, a
`Referrer-Policy`, and secure cookie flags.

**Web (Angular, static `dist/<app>/browser`)** -- Angular builds to static files with no server of
its own. The production scan runs against the ASP.NET API serving the app same-origin from its
`wwwroot` (see Production), so the headers on the `index.html` fallback are the ones that count.

Angular ships no inline `<script>`, so `script-src 'self'` is enough. But Angular injects its
component styles as inline `<style>` at runtime (emulated view encapsulation), so `style-src 'self'`
alone BLOCKS them (the app renders unstyled) and `style-src 'self' 'unsafe-inline'` is ZAP Medium
10055. The fix is a **per-request nonce**: Angular stamps the nonce onto the styles it injects when
it reads it from `ngCspNonce` on the root element. When the ASP.NET host serves the SPA, mint a
nonce per request, put it on `<app-root ngCspNonce="...">` in the served `index.html` and in
`style-src`. Do this for the `index.html` fallback only -- JSON API responses keep the tight policy
below:
```csharp
// Serve the SPA's index.html through this instead of a bare MapFallbackToFile:
app.MapFallbackToFile("index.html").AllowAnonymous();  // -> replace with an anonymous fallback that, per request:
//   var nonce = Convert.ToBase64String(RandomNumberGenerator.GetBytes(16));
//   var html = (await File.ReadAllTextAsync(indexPath))
//       .Replace("<app-root></app-root>", $"<app-root ngCspNonce=\"{nonce}\"></app-root>");
//   ctx.Response.Headers["Content-Security-Policy"] =
//       $"default-src 'self'; script-src 'self'; style-src 'self' 'nonce-{nonce}'; "
//       + "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
//       + "base-uri 'self'; form-action 'self'; frame-ancestors 'none'";
//   return Results.Content(html, "text/html");
```
(Validated: this exact policy renders Angular with zero CSP violations and ZAP finds no Medium;
`style-src 'self'` without the nonce leaves a blocked-inline-style violation.)

**API (ASP.NET, `apps/api/Program.cs`)** -- a response-header middleware early in the pipeline,
before `UseAuthentication()`/`MapControllers()`:
```csharp
app.Use(async (ctx, next) =>
{
    var h = ctx.Response.Headers;
    h["X-Content-Type-Options"] = "nosniff";
    h["Referrer-Policy"] = "no-referrer";
    h["X-Frame-Options"] = "DENY";
    h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'";
    await next();
});
```
This policy (`default-src 'none'`) is the tightest and is correct for JSON responses. The API also
serves the SPA same-origin: leave this middleware as-is for the API routes and set the
looser SPA policy with its per-request nonce on the `index.html` fallback only (the snippet above) --
never widen this blanket middleware with `'nonce'`/`style-src`, or the JSON API inherits a needlessly
loose policy. Any cookie it sets uses
`new CookieOptions { HttpOnly = true, Secure = true, SameSite = SameSiteMode.Lax }`.

## Authentication

Only when this run carries the enterprise authentication requirement (the pipeline injects it,
with the anonymous-route allowlist, when the repo's settings demand it). One auth path everywhere:
no test sign-in seam, no environment-conditional auth, no validation switched off -- the e2e suite
is signed in by the platform through the real identity provider. Settings arrive at runtime as
`AzureAd__Instance` (ends in `/`), `AzureAd__TenantId`, `AzureAd__ClientId`, `AzureAd__Audience`
(plus `AzureAd__ClientSecret`, `AUTH_SECRET`, `AUTH_URL` for Auth.js); never hardcode or commit
values, and never put them only in `appsettings.Development.json`.

- **API**: `dotnet add apps/api package Microsoft.Identity.Web --version 4.*`. In `Program.cs` bind the standard
  section and pin the tenant on BOTH the default and the fallback policy:
  ```csharp
  using Microsoft.AspNetCore.Authentication.JwtBearer;
  using Microsoft.AspNetCore.Authorization;
  using Microsoft.Identity.Web;

  builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
      .AddMicrosoftIdentityWebApi(builder.Configuration.GetSection("AzureAd"));
  // AddMicrosoftIdentityWebApi accepts tokens from ANY tenant: this policy is the tenant pin.
  // GetTenantId() reads `tid` whether or not inbound claim mapping renamed it; a missing
  // AzureAd:TenantId fails closed. RequireScope rejects app-only tokens and ID tokens.
  var pinned = new AuthorizationPolicyBuilder()
      .RequireAuthenticatedUser()
      .RequireAssertion(ctx => ctx.User.GetTenantId() is { } tid
          && tid == builder.Configuration["AzureAd:TenantId"])
      .RequireScope("access_as_user")
      .Build();
  builder.Services.AddAuthorizationBuilder()
      .SetDefaultPolicy(pinned)
      .SetFallbackPolicy(pinned);
  // ...
  app.UseAuthentication();
  app.UseAuthorization();
  app.MapControllers().RequireAuthorization();
  ```
  Why both policies plus `RequireAuthorization()`: the fallback policy only covers endpoints with
  NO authorization metadata, and `[Authorize(Roles = "Admin")]` replaces the default policy -- a
  role-guarded action would skip the pin. `RequireAuthorization()` folds the pinned default policy
  into every controller action, so `[Authorize(Roles = …)]` means pin + role. Map minimal-API
  endpoints inside one `MapGroup(...)` that calls `.RequireAuthorization()` for the same reason.
  Only allowlisted routes may carry `[AllowAnonymous]`. Never set `MapInboundClaims`,
  `RequireHttpsMetadata` or any `Validate*` flag. A call without a valid token answers 401; wrong
  tenant or role answers 403 -- never a 200 login page.
- **Auth config for the SPA** (anonymous by design, and not an allowlist entry):
  ```csharp
  app.MapGet("/api/auth-config", (IConfiguration c) => new
  {
      instance = c["AzureAd:Instance"],
      tenantId = c["AzureAd:TenantId"],
      clientId = c["AzureAd:ClientId"],
  }).AllowAnonymous();
  ```
  Exactly these three keys, never a secret.
- **Web** (`@azure/msal-angular`): the SPA shell is served to everyone (by the dev server, and by the
  API's anonymous fallback in production), so REAL
  enforcement is the API's token validation. `npm install @azure/msal-browser@5 @azure/msal-angular@6`
  (the majors the platform verified -- see the pins below), then fetch the config BEFORE
  bootstrapping. In `src/main.ts`, keep the scaffold's own root component and `appConfig` and ADD the
  MSAL providers to them:
  ```ts
  import { bootstrapApplication } from "@angular/platform-browser";
  import { HTTP_INTERCEPTORS, provideHttpClient, withInterceptorsFromDi } from "@angular/common/http";
  import { InteractionType, PublicClientApplication } from "@azure/msal-browser";
  import {
    MSAL_GUARD_CONFIG, MSAL_INSTANCE, MSAL_INTERCEPTOR_CONFIG,
    MsalBroadcastService, MsalGuard, MsalInterceptor, MsalService,
  } from "@azure/msal-angular";
  import { appConfig } from "./app/app.config";
  import { App } from "./app/app"; // the scaffold's root component -- keep whatever name it generated

  fetch("/api/auth-config").then((r) => r.json()).then((cfg: { instance: string; tenantId: string; clientId: string }) => {
    const authority = cfg.instance + cfg.tenantId;
    const scopes = [`api://${cfg.clientId}/access_as_user`];
    return bootstrapApplication(App, { ...appConfig, providers: [
      ...appConfig.providers,
      provideHttpClient(withInterceptorsFromDi()),
      { provide: HTTP_INTERCEPTORS, useClass: MsalInterceptor, multi: true },
      { provide: MSAL_INSTANCE, useValue: new PublicClientApplication({
          auth: { clientId: cfg.clientId, authority, knownAuthorities: [new URL(authority).host], redirectUri: location.origin },
          cache: { cacheLocation: "localStorage" } }) },
      { provide: MSAL_GUARD_CONFIG, useValue: { interactionType: InteractionType.Redirect, authRequest: { scopes } } },
      { provide: MSAL_INTERCEPTOR_CONFIG, useValue: { interactionType: InteractionType.Redirect,
          protectedResourceMap: new Map([[`${location.origin}/api/*`, scopes]]) } },
      MsalService, MsalGuard, MsalBroadcastService,
    ] });
  });
  ```
  If `appConfig` already provides `provideHttpClient(...)`, add `withInterceptorsFromDi()` to that
  call instead of providing it twice. Put every non-allowlisted route under one parent route with
  `canActivateChild: [MsalGuard]` (it redirects to sign-in when no account is signed in), and call
  `inject(MsalService).handleRedirectObservable().subscribe()` in the root component's constructor.
  The browser fetches `/api/auth-config` from its own origin: through the dev proxy in development,
  from the API serving the app in production.

## Stack facts

dotnet_detected: true
dotnet_solution_root: "apps"
convention_roots: node=apps/web
