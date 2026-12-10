# CLI Proxy API Role

## Overview

Turns a ChatGPT/Codex subscription into a local OpenAI-compatible API, with a
management panel, a chat UI and an administration MCP server. Four containers
in one compose stack:

- **[CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI)** (`cli-proxy-api`)
  logs into ChatGPT (and optionally Gemini, Claude, xAI, Kimi) with OAuth and
  re-exposes those subscriptions as OpenAI-, Gemini- and Claude-compatible HTTP
  endpoints on `:8317`. No provider API key is involved; requests are billed
  against each subscription's quota.
- **[CPA-Manager-Plus](https://github.com/seakee/CPA-Manager-Plus)** (`cpa-manager-plus`)
  on `:18317` — usage statistics, cost estimates, per-request monitoring and
  account/quota health. It reads CLIProxyAPI's Management API and usage queue;
  it does not proxy model traffic itself.
- **[Open WebUI](https://github.com/open-webui/open-webui)** (`open-webui`) on
  `:8080` — a ChatGPT-like interface pointed at the proxy as if it were OpenAI.
- **[Open WebUI MCP Server](https://github.com/TETRA-2023/open-webui-mcp)**
  (`open-webui-mcp`) on `:8000/mcp` — exposes Open WebUI management tools using
  the caller's bearer token. Uses TETRA's published Docker image.

```
open-webui ──┐
coding CLIs ─┼──> cli-proxy-api :8317 ──> ChatGPT / Codex (OAuth)
             │           ^
      cpa-manager-plus :18317
```

`cpa-net` carries traffic between the four; Caddy reaches them over
`nginxnetwork` and serves them as `cliproxy.`, `cpamp.`, `chat.` and
`open-webui-mcp.` on the domains in `vars/apps.yml`.

## Role Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `cpa_cliproxy_version` | `v7.2.141` | CLIProxyAPI image tag. CPAMP needs `v7.1.39+` |
| `cpa_manager_version` | `v1.12.3` | CPA-Manager-Plus image tag |
| `cpa_open_webui_version` | `v0.11.0` | Open WebUI image tag |
| `cpa_open_webui_mcp_version` | `0.2.2-3` | Published TETRA MCP image tag |
| `cpa_open_webui_host` | placeholder | Public hostname, used for `WEBUI_URL` |
| `cpa_management_key` | placeholder | CLIProxyAPI Management API key; CPAMP authenticates with it |
| `cpa_api_keys` | `{open-webui: placeholder}` | Client keys for the proxy's API, keyed by tool |
| `cpa_open_webui_api_key_name` | `open-webui` | Which entry Open WebUI authenticates with |
| `cpa_manager_admin_key` | placeholder | Logs into the CPAMP panel |
| `cpa_open_webui_secret_key` | placeholder | Signs Open WebUI's JWTs |
| `cpa_open_webui_enable_signup` | `true` | Leave open until the admin account exists, then set to `false` |

The four secrets come from `v_cliproxy.*` in `vars/vault.sops.yml`:

```yaml
v_cliproxy:
  management_key: '...'
  api_keys:
    open-webui: 'owui-...'
    codex-cli: 'codex-...'
  manager_admin_key: '...'
  open_webui_secret_key: '...'
```

Generate them with `openssl rand -hex 32` (any opaque string works).

## Deploy

```bash
ansible-playbook main.yml --tags cliproxy
```

The MCP service pulls `ghcr.io/tetra-2023/open-webui-mcp:0.2.2-3`; no local build
is needed. After deploying the service, regenerate Caddy's configuration with
`ansible-playbook main.yml --tags update_caddyfile`.

## Open WebUI administration over MCP

The endpoint is `https://open-webui-mcp.<domain>/mcp` through Caddy, with streaming
buffering disabled. Caddy forwards requests to the MCP server, which passes the
caller's bearer token to Open WebUI. Open WebUI enforces permissions on each API
operation. Containers on this stack's `cpa-net` can also use
`http://open-webui-mcp:8000/mcp`. No host port is published.

To use it from Open WebUI, add a connection under **Admin Settings → Integrations
→ External Tool Servers**, choose **MCP (Streamable HTTP)**, enter that URL and
select **Session** authentication. Each tool call forwards the signed-in user's
token to Open WebUI; administrator credentials are required for admin operations.

Other MCP clients can use the HTTPS endpoint and send an Open WebUI administrator API
key as `Authorization: Bearer <key>` (API key access must be enabled in Open
WebUI). This is an Open WebUI account credential, separate from the proxy client
key named `OPEN_WEBUI_API_KEY` in this role's `.env`. No default admin key is
stored in the MCP service. Tools use the image's bundled OpenAPI schema because
Open WebUI disables `/openapi.json` in production. Tool names follow OpenAPI
operation IDs rather than the original server's short names. The bundled schema
can differ from the deployed Open WebUI version; check compatibility when
upgrading either image.

## Add provider accounts

Nothing works until at least one account is logged in — the proxy starts fine
with zero credentials and simply serves an empty model list. Accounts are
additive: CLIProxyAPI serves whatever the logged-in accounts expose, across
providers, and load-balances across accounts of the same provider.

### From the CPAMP panel

`https://cpamp.<domain>/management.html` → OAuth Login lists an entry per
provider (Codex, Claude, Antigravity, Kimi, xAI, iFlow, plus anything a plugin
adds). Click one, authorise in the provider's page, and the panel polls until
the credential is saved into `auths/`.

The provider redirects to `http://localhost:...`, which reaches nothing when the
proxy runs on the server. CPAMP handles that with its **remote browser
callback**: copy the *entire* URL out of the browser's address bar — the dead
one it just landed on — and paste it into the panel's callback URL field. Paste
it whole; extracting `code` or `state` by hand breaks state matching.

Treat that URL as a secret while you are moving it around: it carries the
authorisation code.

### Codex, from the container

The panel handles Codex too, through the same paste-back. To skip the copy-paste
entirely, the CLI has a device-code flow — no callback and no dead redirect, at
the cost of needing shell access to the container:

```bash
cd /mnt/pools/fast/docker/compose-files/cliproxy
docker compose exec cli-proxy-api /CLIProxyAPI/CLIProxyAPI -codex-device-login
```

It prints:

```
Starting Codex device authentication...
Codex device URL: https://auth.openai.com/codex/device
Codex device code: XXXX-XXXXX
```

Open that URL on any machine, enter the code, approve. The command returns once
authorised.

`-claude-login`, `-antigravity-login`, `-xai-login` and `-kimi-login` are the CLI
equivalents for the other providers, and `-oauth-callback-port` moves the
callback port for the flows that use one.

### By moving a credential file

CLIProxyAPI watches `auth-dir`, so a JSON file copied into `auths/` is registered
within seconds, and the Management API accepts one directly:

```bash
curl -X POST -F 'file=@codex.json' \
  -H "Authorization: Bearer $CPA_MANAGEMENT_KEY" \
  https://cliproxy.<domain>/v0/management/auth-files
```

Useful for moving an account between machines.

A successful login is not proof of a working account: send one cheap request
afterwards and confirm it lands in CPAMP's Monitoring view. Provider routing,
model rules and quota state can each still block a credential that authorised
cleanly.

However they arrive, credentials live in `auths/`, which is bind-mounted, so they
survive restarts and image upgrades. They are runtime state, not configuration:
CLIProxyAPI refreshes the OAuth tokens every 15 minutes and rewrites the files,
so what protects them is your backup of that dataset, not the vault.

Adding a second provider widens what every client sees — `/v1/models` returns the
union, and Open WebUI's model picker fills up accordingly. The client API keys
are not scoped per provider; anything holding a key can reach any logged-in
account.

## Verify

```bash
# From the server: no key -> 401, valid key -> the account's models
curl -s -o /dev/null -w '%{http_code}\n' http://cli-proxy-api:8317/v1/models
curl -s -H "Authorization: Bearer $CPA_API_KEY" http://cli-proxy-api:8317/v1/models

# CPAMP's collector should report the CPA upstream and a running collector
curl -s -H "Authorization: Bearer $CPA_MANAGER_ADMIN_KEY" \
  http://cpa-manager-plus:18317/status
```

An empty `{"data":[],"object":"list"}` from `/v1/models` means the proxy is
healthy but no account is logged in yet.

## One key per tool

`api-keys` is a list, and CPAMP attributes every request to the key it arrived
with, so issuing a separate key per tool makes its usage, cost and failure
breakdowns separable. Add an entry per tool to `v_cliproxy.api_keys` and re-run:

```yaml
v_cliproxy:
  api_keys:
    open-webui: 'owui-...'
    hermes: 'hermes-...'
    pi-coding-agent: 'pi-...'
    codex-cli: 'codex-...'
```

Point clients at the protocol the upstream actually speaks. In Hermes that means
the `openai-codex` provider, whose base URL comes from `HERMES_CODEX_BASE_URL`
and defaults to `https://chatgpt.com/backend-api/codex` — leave it unset and a
key from here is sent to ChatGPT itself, which answers 401. Set it to
`https://<cliproxy host>/v1`; Hermes appends `/responses`.

Do not set `OPENAI_API_KEY` for Hermes. That variable belongs to its separate
`openai-api` provider, and its presence alone registers a second credential that
competes with the Codex one.

A key is also the revocation unit: dropping an entry and re-running cuts off that
tool alone. Split by trust boundary rather than by tool name where they differ —
the same agent on two machines wants two keys.

Each renders into `config.yaml` with its name as a trailing comment, so the file
stays readable. Give the keys recognisable prefixes: CPAMP identifies a key by
its value, so `codex-<random>` is far easier to pick out of a dashboard than a
bare hex string.

Keys can also be changed at runtime through `PUT`/`PATCH /v0/management/api-keys`
or the panel, but `config.yaml` is templated from this role, so the next playbook
run restores the set defined here.

## Using it

- **Open WebUI**: `https://chat.<domain>`. The first account to sign up becomes
  the admin; set `cpa_open_webui_enable_signup: false` in `main.yml` afterwards
  and re-run.
- **CPAMP**: `https://cpamp.<domain>/management.html`, log in with
  `cpa_manager_admin_key`. The CPA connection is supplied through the
  environment, so there is no setup wizard to walk. Also where you add provider
  accounts and read per-key usage.
- **CLIProxyAPI's own panel**: `https://cliproxy.<domain>/management.html`, log
  in with `cpa_management_key`.
- **Coding CLIs**: point them at `https://cliproxy.<domain>/v1` with that
  tool's entry from `cpa_api_keys` as the API key.

## Notes

- **All four containers run as the `apps` user**, though the upstream images
  default to root. Two environment variables are load-bearing for that and must
  not be dropped: `MANAGEMENT_STATIC_PATH` (cli-proxy-api), without which the
  management panel asset cannot be written and `/management.html` returns 404;
  and `STATIC_DIR` (open-webui), without which it cannot seed its branding
  assets and logs a permission error per file on every start. `cpa-manager-plus`
  needs nothing beyond a writable `/data`.
- **Secrets reach each service through `environment`, not a shared `env_file`**,
  so Open WebUI never receives the CPA management key. Compose still reads
  `.env` for the `${...}` values.
- **Open WebUI's database owns its settings, not this role.** `.env` seeds the
  OpenAI connection on first boot; from then on the admin UI is authoritative
  and the environment is ignored for it. `ENABLE_PERSISTENT_CONFIG` governs all
  ~394 config keys at once — RAG, web search, audio, image generation, UI
  defaults — with no per-key opt-out, so turning it off to keep the four
  `openai.*` keys under Ansible would discard every other admin-UI change on
  restart. Leave it on.

  The consequence for key rotation: a new value in `v_cliproxy.api_keys` reaches
  CLIProxyAPI but not a running Open WebUI. Rotate in this order, so the UI is
  never pointing at a key the proxy has already dropped:

  1. Add the new key alongside the old one in `v_cliproxy.api_keys`, re-run.
  2. Paste the new key into Open WebUI: Admin → Settings → Connections.
  3. Confirm a chat still answers.
  4. Remove the old key from `v_cliproxy.api_keys`, re-run.
- **CLIProxyAPI's management panel can rewrite `config.yaml`** at runtime. That
  file is templated from this role, so any such change is reverted on the next
  playbook run.
- **`auth-dir` is `/CLIProxyAPI/auths`.** Every path the container writes to
  lives under its own directory, which is what lets it run as a non-root user;
  the upstream default, `~/.cli-proxy-api`, resolves to root's home.
- **`config.yaml` is mode `0600`** where the repo uses `0644`: it holds both the
  management key and every client API key.
- **No container publishes a host port**, and none needs to — the device-code
  login makes the OAuth callback listener irrelevant. Everything is reached
  through Caddy over `nginxnetwork`, including the Management API. Keep it that
  way: the management key is the only thing guarding config and credential
  access.
- **Back up `cpa-manager-plus/data.key` together with `usage.sqlite`.** The key
  decrypts the CPA management key stored in the database; without it the panel's
  saved connection cannot be recovered.
- **The Codex credential is runtime state, not configuration.** CLIProxyAPI
  refreshes the OAuth token every 15 minutes and rewrites the file in `auths/`,
  so what protects it is your backup of that dataset.
