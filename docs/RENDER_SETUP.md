# Render onboarding status

Current status: Render MCP access and Git deployment credentials now work. The approved
repository Blueprint deployed one free Singapore backend successfully. See
[live deployment and verification](RENDER_LIVE_VERIFICATION.md) for resource IDs and checks.

## Historical onboarding record

Reviewed 2026-12-31 using the official [agent procedure](https://render.com/agents.md)
and [Codex Desktop setup contract](https://render.com/agents/codex-desktop.md).
The Desktop plugin is the applicable preferred integration for this session.

Actual read-only checks through the plugin manager confirm:

- Render is installed, enabled and user-enabled; its Render dependency is resolved.
- The app has a Primary connection and follows the configured low-risk-action permission.
- `list_workspaces`, workspace selection and service-listing tools are **not exposed in
  this session's tool inventory**. No successful Render API response has been obtained.
- Render skills are not in this session's available-skill inventory. Plugin-managed
  files are not guessed or duplicated in a standalone skill directory.
- Existing Codex configuration and all existing MCP/skills entries were preserved.

The owner reports OAuth authorization is complete. A recorded connection alone does not
prove that Render authentication is currently usable. Empty recorded scopes are not an
authentication failure diagnosis. The official onboarding procedure defines a successful
`list_workspaces` response as its verification gate; that gate remains open.

No plugin reinstall, new Render API key, credential extraction, manual duplicate MCP
entry, CLI installation, new OAuth flow or remote resource creation was performed.
The local `~/.codex/config.toml` was not edited. No Render service was deployed.

Next step: reload the enabled plugin or open a fresh Codex thread that exposes its
Render MCP tools. The guide's quick start uses a new thread; this is a tool-loading
issue, not evidence that the owner must authorize OAuth again. Once exposed, call
`list_workspaces`, inspect the returned workspace and existing services, and ask the
owner to select a workspace only if multiple choices require a decision. Do not
apply the prepared Blueprint until the deployment plan is approved.

The local preparation files are [render.yaml](../render.yaml),
[render_start.py](../backend/scripts/render_start.py), the hash-pinned Linux
[runtime lock](../backend/requirements-runtime.lock), and
[deployment/rollback instructions](DEPLOYMENT.md). They are preparation, not proof
of authentication or a hosted deployment.
