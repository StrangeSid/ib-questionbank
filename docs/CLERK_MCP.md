# Clerk MCP — agent access via OpenCode (2026-12-10)

Clerk's official remote MCP server is wired into this machine's OpenCode
config so future agents can manage/inspect the `ibank` Clerk app directly,
read-only by default. Docs: https://clerk.com/docs/guides/ai/mcp/clerk-mcp-server

## What was added

- `~/.config/opencode/opencode.json` → `mcp.servers.clerk`:
  ```json
  "clerk": {
    "type": "remote",
    "url": "https://mcp.clerk.com/mcp",
    "oauth": {},
    "disabled": false
  }
  ```
  (This config's schema uses `disabled:false` for enabled servers — same
  pattern as `cloudflare` — rather than `enabled:true`.)
- Backup taken first: `~/.config/opencode/opencode.json.bak-clerk-mcp-20261210`.
  All pre-existing keys preserved; JSON validated after the edit.
- No other config changes. No app code changes.

## Auth status: CONNECTED (completed by the user, 2026-12-10)

- OAuth flow: `opencode mcp auth clerk` → browser sign-in at
  `clerk.clerk.com/oauth/authorize` (Auth URL is single-use/state-bound;
  re-run the command to mint a fresh one). The **user** selected the
  workspace and clicked **Allow** — agents must never click Allow or enter
  Clerk credentials on the user's behalf.
- Verified after sign-in:
  - `opencode mcp list` → `✓ clerk connected`; `opencode debug config`
    shows the entry above.
  - `whoami` → scopes: `organizations:read`, `user:org:read`,
    `users:read`, `users:manage`, `applications:read`,
    `applications:manage`, `application_domains:read`,
    `application_domains:manage`, `application_logs:read`,
    `support_tickets:manage`, `offline_access`.
  - `list_applications` → one app: **`ibank`**
    (`app_3NGTjXCLSmOlPNyzdkaf2FE5ZuW`), Development
    (`ins_3NGTjYIgdDNn71MO1bWiZ8B5Gm8`) + Production
    (`ins_3NGWIDv3LxDsFMAVdndOqBFmloV`) instances, publishable keys present
    (server never returns secret keys).
  - `list_domains` / `get_domain_status` → see DNS section below.

## Production domain status (`sidevv.xyz`, frontend `https://clerk.sidevv.xyz`)

Overall: **incomplete**. SSL: **complete** for both `clerk.sidevv.xyz` and
`accounts.sidevv.xyz`. DNS verified so far:

- ✅ `clerk.sidevv.xyz` CNAME → `frontend-api.clerk.services`
- ✅ `accounts.sidevv.xyz` CNAME → `accounts.clerk.services`

Still missing (required, `verified:false`, mail status `not_started`) —
add at the DNS provider (Cloudflare zone `sidevv.xyz`), then re-check with
`check_domain_dns` / `get_domain_status`:

| Host | Type | Value |
|---|---|---|
| `clkmail.sidevv.xyz` | CNAME | `mail.utexmfmj8x2z.clerk.services` |
| `clk._domainkey.sidevv.xyz` | CNAME | `dkim1.utexmfmj8x2z.clerk.services` |
| `clk2._domainkey.sidevv.xyz` | CNAME | `dkim2.utexmfmj8x2z.clerk.services` |
| `_dmarc.sidevv.xyz` | TXT | `v=DMARC1; p=none;` |

(Check for an existing `_dmarc` TXT record before adding — DMARC allows
one policy record per subdomain.) Until these exist, Clerk mail uses its
shared sender as fallback; sign-in itself is unaffected.

## Tools available to future agents (47 in catalog)

Read-only/inspect: `whoami`, `list_applications`, `get_application`,
`get_instance_config` (+ `get_instance_config_schema`), `list_domains`,
`get_domain_status`, `check_domain_dns`, `list_users`, `get_user`,
`list_organizations`, `get_organization`, `list_redirect_urls`,
`list_native_applications`, `list_logs`, `list_support_tickets`,
`list_clerk_sdk_snippets` / `clerk_sdk_snippet`.

Write (use with care — see safety): `patch_instance_config` /
`put_instance_config` (read first, preview with dry-run),
user/organization management, domain/native-app management,
`create_browser_session` (opens dashboard.clerk.com signed-in — never type
credentials), `create_test_session`, `submit_feedback` (call it when a
tool is missing/broken/confusing).

**Do NOT call `create_production_instance` for `ibank`** — production
already exists (`ins_3NGWIDv3LxDsFMAVdndOqBFmloV`); the call is
irreversible and cloning again would fork config.

## Safety notes

- Sign-in scopes include **manage** scopes (applications/users/domains):
  an agent session on this machine effectively has admin access to the
  selected workspace. At OAuth consent, select **only your own workspace**
  (Clerk allows ≤5) — never grant workspaces you don't own.
- Tokens are stored by OpenCode (not in this repo). Never print/commit
  OAuth tokens or Clerk secret keys; the MCP server redacts secrets by
  design, but do not ask it for them anyway.
- Prefer read-only tools; before any config write: `get_instance_config`
  → dry-run → apply → re-read to confirm.
- The `*.sidevv.xyz` LAN TLS resets on this network do not affect
  `mcp.clerk.com` — MCP traffic goes direct.

## Re-auth / sign-out

```bash
opencode mcp list            # check status
opencode mcp auth clerk      # re-authenticate (user clicks Allow in browser)
opencode mcp logout clerk    # remove stored OAuth credentials for clerk
```

If the standalone `mcp-remote` CLI was ever used for Clerk instead, its
tokens live under `~/.mcp-auth/mcp-remote-v1/` — delete the Clerk entry
there to revoke that route (leave other servers' entries, e.g. Cloudflare,
untouched). To fully revoke, also remove the grant in the Clerk Dashboard.

