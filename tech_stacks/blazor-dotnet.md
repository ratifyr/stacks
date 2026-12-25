# Blazor WebAssembly + .NET Web API Monorepo

## Overview

A standalone Blazor WebAssembly frontend (C# in the browser, no JavaScript framework at all) that
calls a separate ASP.NET Core Web API for data, both under `apps/` in one repository and one
solution. Good default for a .NET-only team that wants to write UI in C#/Razor rather than
TypeScript.

## Repository layout

```
repo-root/
├── .gitignore
├── apps/
│   ├── web/                   # Blazor WebAssembly (standalone)
│   │   ├── Pages/
│   │   ├── wwwroot/
│   │   └── Web.csproj
│   ├── api/                   # ASP.NET Core Web API
│   │   ├── Program.cs
│   │   ├── Controllers/
│   │   └── Api.csproj
│   ├── web.Tests/              # bUnit + xUnit component tests
│   ├── api.Tests/               # xUnit test project for the API
│   └── Directory.Build.props   # written automatically once this stack is detected -- lives at
│                                # apps/, the common ancestor of every .csproj here
├── BlazorDotnetApp.sln
└── .ai-dev-workflow/coverage-commands.json   # registers the merged coverage command (see Testing)
```

## Scaffolding commands

1. `dotnet new blazorwasm -o apps/web -n Web`
2. `dotnet new webapi -o apps/api -n Api --use-controllers` (`--use-controllers` opts into the
   `Controllers/` layout this file documents -- the template defaults to Minimal APIs otherwise)
3. `dotnet new sln -n BlazorDotnetApp`
4. `dotnet sln BlazorDotnetApp.sln add apps/web/Web.csproj apps/api/Api.csproj`
5. Create a root `.gitignore` (nothing generates one for the repo root):
   ```gitignore
   bin/
   obj/
   TestResults/
   *.user
   apps/web/wwwroot/appsettings.Development.json
   ```
6. In `apps/api/Program.cs`, enable CORS for the web app's dev origin so the two Kestrel processes
   can talk to each other in development (production is one origin: the API serves the app). Read the
   origin from the environment, falling back to the
   documented dev port — do NOT hardcode it as the only value:
   ```csharp
   var webOrigin = Environment.GetEnvironmentVariable("WEB_ORIGIN") ?? "http://localhost:5150";
   builder.Services.AddCors(o => o.AddDefaultPolicy(p =>
       p.WithOrigins(webOrigin).AllowAnyHeader().AllowAnyMethod()));
   // ...
   app.UseCors();
   ```
   Why the env var matters: the e2e harness starts both processes on ports it verifies are free,
   and if 5150 is taken it puts the web app somewhere else and exports `WEB_ORIGIN` with the real
   value. A policy pinned to the literal 5150 then rejects every browser request, and the failure
   shows up far away as the UI reporting it cannot reach the API — on an app that is entirely
   correct. This was observed twice before the fallback was made an override.
7. In `apps/web/Program.cs`, register a named `HttpClient` whose `BaseAddress` is
   `builder.Configuration["ApiBaseUrl"] ?? builder.HostEnvironment.BaseAddress` (the auth block reads
   the same key and default). In production that is the app's own origin, the API serving it. In
   development `ApiBaseUrl` comes from `apps/web/wwwroot/appsettings.Development.json`, which is
   git-ignored because the API's port changes: the start file's dev command writes it with the API's
   real address, and for a `dotnet watch` by hand write `{"ApiBaseUrl": "http://localhost:5080"}`
   there. Never put `ApiBaseUrl` in `wwwroot/appsettings.json`: production would call that address
   instead of its own origin. A published app loads only `appsettings.json` and its environment's file,
   so the Development file never applies there.
8. Every API route starts with `/api`: change the template controller's `[Route("[controller]")]` to
   `[Route("api/[controller]")]` (and do the same on every controller), and map minimal-API endpoints
   inside `app.MapGroup("/api")`; the app calls `api/...` relative to its base address. In production the
   API serves the app, so every other path is one of the app's pages: a controller at `/orders` would
   answer a reload of the app's `/orders` page with JSON.

## Package managers

NuGet only, via each project's `.csproj` `<PackageReference>` items — no JavaScript tooling
anywhere in this stack.

## Build & run commands

**Development**
- API: `dotnet run --project apps/api` — Kestrel on `http://localhost:5080`.
- Web: `dotnet watch --project apps/web` — Blazor WASM dev server on `http://localhost:5150`,
  hot-reloading on save, calling the API above.

**Production** -- one deploy: the API serves the published app from its `wwwroot`, same origin, so
production needs no CORS and no `ApiBaseUrl`.
- Build: `dotnet publish apps/web -c Release -o out/web` (static output in `out/web/wwwroot`), then
  `dotnet publish apps/api -c Release -o out/api` and copy `out/web/wwwroot/.` into `out/api/wwwroot/`.
  Start: `cd out/api && dotnet Api.dll`.
- In `apps/api/Program.cs`, serve the files before `UseAuthentication()`/`UseAuthorization()`. Blazor's
  ICU data files end in `.dat`, a type `UseStaticFiles` does not serve by default; without the mapping
  the app's own fallback answers them with `index.html`, the integrity check fails and the app never
  starts:
  ```csharp
  var types = new Microsoft.AspNetCore.StaticFiles.FileExtensionContentTypeProvider();
  types.Mappings[".dat"] = "application/octet-stream";
  app.UseStaticFiles(new StaticFileOptions { ContentTypeProvider = types });
  ```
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
  the catalog sample `samples/blazor-dotnet/appscan.json` and change only what this app differs in (a project
  or assembly name, an extra process). The web process has no production server of its own: `prod_via` names
  the API, whose production build publishes the app into its `wwwroot`. Its dev command writes
  `wwwroot/appsettings.Development.json` with the API's address first (step 7). The end-to-end stage boots the
  app from it, and the appscan Action starts it the same way in CI. List under `config` the names the app
  needs at startup, never their values.
- `.github/workflows/ratifyr.yml` (from `samples/blazor-dotnet/ci.yml`) is written by the platform, not by a
  feature turn: it scans the code and the running app on every push and keeps the README badges current.

## Testing

- **Web (bUnit + xUnit)**: `dotnet new xunit -o apps/web.Tests -n Web.Tests`, then
  `dotnet add apps/web.Tests package bunit`, `dotnet add apps/web.Tests package coverlet.msbuild`,
  `dotnet add apps/web.Tests reference apps/web/Web.csproj`, and
  `dotnet sln add apps/web.Tests/Web.Tests.csproj`. bUnit renders each component in an isolated
  test context and asserts on the resulting markup — no browser needed. Run with `dotnet test`.
- **API (xUnit + coverlet)**: `dotnet new xunit -o apps/api.Tests -n Api.Tests`, then
  `dotnet add apps/api.Tests reference apps/api/Api.csproj`, `dotnet add apps/api.Tests package
  coverlet.msbuild`, and `dotnet sln add apps/api.Tests/Api.Tests.csproj`. Run with `dotnet test`.

**Coverage contract**: coverlet resolves a relative `CoverletOutput` against each test project's
own directory, so each test project writes its OWN Cobertura file under itself (nothing merges
them) -- register one entry per test project, run from that project, in
`.ai-dev-workflow/coverage-commands.json` (this pipeline's coverage gate replays this contract
INSTEAD of its own legacy dotnet fallback when present, so keep it in sync if the command changes).
The gate counts the contract only if EVERY entry exits 0 and leaves a fresh report at its declared
`artifact`; one entry that doesn't fails coverage outright:
```json
{
  "entries": [
    {
      "command": "dotnet test /p:CollectCoverage=true /p:CoverletOutputFormat=cobertura /p:CoverletOutput=./TestResults/coverage.cobertura.xml",
      "artifact": "apps/api.Tests/TestResults/coverage.cobertura.xml",
      "format": "cobertura",
      "root": "apps/api.Tests"
    },
    {
      "command": "dotnet test /p:CollectCoverage=true /p:CoverletOutputFormat=cobertura /p:CoverletOutput=./TestResults/coverage.cobertura.xml",
      "artifact": "apps/web.Tests/TestResults/coverage.cobertura.xml",
      "format": "cobertura",
      "root": "apps/web.Tests"
    }
  ]
}
```

## Conventions

- Blazor: one component per `.razor` file under `apps/web/Pages/` (routable) or
  `apps/web/Shared/` (reusable), code-behind in a matching `.razor.cs` partial class once a
  component's logic grows past a few lines, typed API client in `apps/web/Services/`.
- API: one controller per resource under `Controllers/`, DTOs in `Contracts/`, EF Core (if a
  database is added) in `Data/`.
- Lint: analyzer violations are build errors, not warnings, via `Directory.Build.props` — applies
  to both `apps/web` and `apps/api` since both are .NET projects under the same solution.

## Observability

The API ships OpenTelemetry from the first commit, Console exporter by default (the pipeline's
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
- **Web**: the WASM client is not separately instrumented — the API's ASP.NET Core instrumentation
  carries the tracing story for this stack.

## Security headers

The platform boots the production build and runs a ZAP security scan against it; a Medium alert --
a missing security header, an XSS vector or an insecure cookie -- blocks merge. Set these from the
first commit, whether or not this run carries authentication: a Content-Security-Policy with no
`unsafe-inline` in `script-src` **or** `style-src` and a `form-action` directive (it has no
`default-src` fallback, so ZAP Medium 10055 fires when it is missing), frame protection
(`frame-ancestors 'none'` or `X-Frame-Options: DENY`), `X-Content-Type-Options: nosniff`, a
`Referrer-Policy`, and secure cookie flags.

**Web (Blazor WASM, static `out/web/wwwroot`)** -- the WASM app builds to static files with no
server of its own. The production scan runs against the ASP.NET API serving the app same-origin from
its `wwwroot` (see Production), so the headers on the `index.html` fallback are the ones that count.

The runtime needs `script-src 'self' 'wasm-unsafe-eval'` (NEVER `unsafe-inline`/`unsafe-eval`).
Blazor's published `index.html` has **no inline styles** (all CSS is external `.css`), so
`style-src 'self'` is correct -- do NOT add `'unsafe-inline'` (that is ZAP Medium 10055). It does
ship exactly one inline `<script type="importmap">`; a strict `script-src` blocks it and the app
then fails to boot ("Failed to start platform"). There is no static hash for it (the importmap
lists per-build hashed filenames), so when the ASP.NET host serves the SPA, mint a **per-request
nonce**, put it on that one script tag and in `script-src`. Do this for the `index.html` fallback
only -- JSON API responses keep the tight policy below:
```csharp
// Serve the SPA's index.html through this instead of a bare MapFallbackToFile:
app.MapFallbackToFile("index.html").AllowAnonymous();  // -> replace with an anonymous fallback that, per request:
//   var nonce = Convert.ToBase64String(RandomNumberGenerator.GetBytes(16));
//   var html = (await File.ReadAllTextAsync(indexPath))
//       .Replace("<script type=\"importmap\">", $"<script type=\"importmap\" nonce=\"{nonce}\">");
//   ctx.Response.Headers["Content-Security-Policy"] =
//       $"default-src 'self'; script-src 'self' 'wasm-unsafe-eval' 'nonce-{nonce}'; style-src 'self'; "
//       + "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
//       + "base-uri 'self'; form-action 'self'; frame-ancestors 'none'";
//   return Results.Content(html, "text/html");
```
(Validated: this exact policy boots Blazor clean with zero CSP violations; dropping the importmap
nonce leaves it stuck on the loading screen.)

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
never widen this blanket middleware to `'wasm-unsafe-eval'`/`'nonce'`, or the JSON API inherits a
needlessly loose policy. Any cookie it sets uses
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
  `RequireHttpsMetadata`, `RoleClaimType` or any `Validate*` flag (inbound mapping renames Entra's
  `roles` to `ClaimTypes.Role`, which `[Authorize(Roles = …)]` reads by default; a `RoleClaimType`
  of `"roles"` answers 403 to every role). A call without a valid token answers 401; wrong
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
- **Web** (Blazor MSAL): the app's shell is served to everyone (by the dev server, and by the API's
  anonymous fallback in production), so REAL enforcement is the
  API's token validation. Keep the plain `dotnet new blazorwasm` scaffold (step 1) and add
  `dotnet add apps/web package Microsoft.Authentication.WebAssembly.Msal --version 10.*` plus the pieces the
  `-au SingleOrg` template would have generated: `Pages/Authentication.razor` (`@page
  "/authentication/{action}"` rendering `<RemoteAuthenticatorView Action="@Action" />`),
  `Shared/RedirectToLogin.razor`, and an `AuthorizeRouteView` in `App.razor` whose `NotAuthorized`
  renders `<RedirectToLogin />` ONLY when `context.User.Identity?.IsAuthenticated != true` -- a
  signed-in user who merely lacks the required role must NOT be sent through `RedirectToLogin`
  too (they are already signed in, so it would just bounce them straight back to this same page,
  a redirect loop); render an access-denied message instead, e.g. `<p>You do not have access to
  this page</p>`. Never put an `AzureAd` block in `wwwroot/appsettings.json`; the
  config is fetched at startup, from the same base URL step 7's named `api` client reads: the app's
  own origin in production, the API's origin in development (no dev proxy; the API's CORS policy
  already admits the web origin):
  ```csharp
  // The SAME key and default the step-7 named "api" HttpClient uses for its BaseAddress.
  var apiBase = builder.Configuration["ApiBaseUrl"] ?? builder.HostEnvironment.BaseAddress;
  using var boot = new HttpClient { BaseAddress = new Uri(apiBase) };
  var auth = await boot.GetFromJsonAsync<AuthConfig>("api/auth-config")
      ?? throw new InvalidOperationException("GET /api/auth-config returned nothing");
  var authority = auth.Instance + auth.TenantId;
  var scope = $"api://{auth.ClientId}/access_as_user";
  builder.Services.AddMsalAuthentication(o =>
  {
      o.ProviderOptions.Authentication.Authority = authority;
      o.ProviderOptions.Authentication.ClientId = auth.ClientId;
      o.ProviderOptions.Authentication.KnownAuthorities.Add(new Uri(authority).Authority); // host:port
      o.ProviderOptions.DefaultAccessTokenScopes.Add(scope);
      o.ProviderOptions.Cache.CacheLocation = "localStorage";
      o.ProviderOptions.LoginMode = "redirect";
      o.UserOptions.RoleClaim = "roles"; // IsInRole/[Authorize(Roles)] read Entra's app-role claim
  }).AddAccountClaimsPrincipalFactory<RolesClaimsPrincipalFactory>(); // `using Web.Services;`
  builder.Services.AddHttpClient("api", c => c.BaseAddress = new Uri(apiBase))
      .AddHttpMessageHandler(sp => sp.GetRequiredService<AuthorizationMessageHandler>()
          .ConfigureHandler(authorizedUrls: [apiBase], scopes: [scope]));
  // ... after the top-level statements:
  record AuthConfig(string Instance, string TenantId, string ClientId);
  ```
  App roles: role checks in the UI read the same `roles` claim the API enforces, straight from the
  signed-in account's ID token. Entra sends it as a JSON array, which the default factory turns
  into ONE claim holding the array's text, so `IsInRole("Admin")` is false without this
  `apps/web/Services/RolesClaimsPrincipalFactory.cs`:
  ```csharp
  using System.Security.Claims;
  using System.Text.Json;
  using Microsoft.AspNetCore.Components.WebAssembly.Authentication;
  using Microsoft.AspNetCore.Components.WebAssembly.Authentication.Internal;

  namespace Web.Services;

  // One "roles" claim per entry of the ID token's "roles" array (MSAL hands its claims over as
  // the account's AdditionalProperties).
  internal sealed class RolesClaimsPrincipalFactory(IAccessTokenProviderAccessor accessor)
      : AccountClaimsPrincipalFactory<RemoteUserAccount>(accessor)
  {
      public override async ValueTask<ClaimsPrincipal> CreateUserAsync(
          RemoteUserAccount account, RemoteAuthenticationUserOptions options)
      {
          var user = await base.CreateUserAsync(account, options).ConfigureAwait(false);
          if (user.Identity is ClaimsIdentity { IsAuthenticated: true } identity
              && account.AdditionalProperties.TryGetValue("roles", out var value)
              && value is JsonElement { ValueKind: JsonValueKind.Array } roles)
          {
              foreach (var claim in identity.FindAll("roles").ToList())
              {
                  identity.RemoveClaim(claim);
              }

              foreach (var role in roles.EnumerateArray())
              {
                  if (role.GetString() is { } name)
                  {
                      identity.AddClaim(new Claim("roles", name));
                  }
              }
          }

          return user;
      }
  }
  ```
  Never call the app's own API from the claims factory: that is a second copy of the API's claim
  logic, which drifts (an `api/me` reading the claim name the API's mapping had renamed left every
  Admin without the role), and sign-in then depends on the API answering.
  Add `@attribute [Authorize]` to `_Imports.razor` so every page requires sign-in, and
  `@attribute [AllowAnonymous]` to `Authentication.razor` and to allowlisted pages only.

## Stack facts

dotnet_detected: true
dotnet_solution_root: "apps"
