# A switch per helper: the API contract (C1 -> C2; sidebar v2 "My AI team", 5 Nov 2026)

Base `/v1/tenants/{tenant_id}`. The helper keys are the same as `GET /agents/status`.

| Method and path | Who | Answer |
|---|---|---|
| `GET /agents/switches` | Owner, Admin | `[AgentSwitchOut]`, one per helper, in this order: main, researcher, requirement_analyst, then lead_finder, quote_writer, followup_desk, order_desk |
| `PUT /agents/{agent}/switch` | Owner | body `{enabled: true \| false}` (strict) -> `AgentSwitchOut`. `404` unknown helper, `409 not_switchable` for a helper without a switch of its own, `422` a body that is not exactly that |

`AgentSwitchOut`: `{ agent, enabled, can_switch, reason_locked: null | "platform" | "workspace_off" | "not_built", done_today: int | null }`
- **Real switches: `main` (the assistant), `researcher`, `requirement_analyst`.** A helper switched off **cannot start a run**: the database checks it where every run starts (with the platform's switch, the workspace's AI-helpers switch and the agent type's own flag). No decorative switch.
- `can_switch: false` with `reason_locked`:
  - `platform`: the platform has it off;
  - `workspace_off`: the workspace's AI helpers are switched off (Settings);
  - `not_built`: lead_finder, quote_writer, followup_desk, order_desk are features, not agent runs, and have no switch of their own yet: draw the status, no toggle.
- `done_today`: runs that finished well today (India day), for the three real helpers; `null` for the others (use `GET /agents/status`'s `last_event` for their line).
- No second factor: switching a helper only turns work off or on.

**`why_off` on the helpers' status (14 Dec 2026, migration 20261231998050).** Each item of `GET /agents/status` (and the agents list of Today) gains `why_off`, a closed word saying WHY a helper that exists is off, and `null` when it is on or has no switch of its own:
- `platform_off`: the system's own switch (or that helper's flag) is off. The app may say "switched off for the whole system".
- `not_open_for_workspace`: the helper is allow-listed per workspace (`agent_definitions.allowed_tenants`) and this workspace is not on the list yet. Say "your assistant is not open for this workspace yet" and do NOT offer "Turn on" (turning the workspace switch on does not open it).
- `workspace_off`: the workspace's own switch is off (the first-run state); the Owner or an Admin can turn it on.
- `helper_off`: the Owner switched this one helper off (Settings, AI helpers).
Order of the check: platform, not on the list, workspace, helper. A person who is not a member of the workspace gets `null` (nothing is said about another workspace). Until the migration is on an environment the key is absent in the database answer and the API says `null`.

**Company importer row reasons (same migration).** The company-list importer's `reason` gains `module_off` (this business type keeps no list of companies, SM701: add the people with the lead import instead) and `real_data_gate` (the workspace is not open for real people yet, SM401: only a +00 phone and a reserved-domain e-mail are taken). `data_rejected` stays for everything else.
