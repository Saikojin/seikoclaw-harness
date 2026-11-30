# Universal Application Public Contract (`app_contract.v1`)

SeikoClaw enforces a strict **contract-before-code** discipline for all software—web apps, APIs, desktop apps, CLI tools, and games:

```text
UI / Client / CLI / Presentation  ──►  Public Contract Boundary  ──►  Core Domain / Engine / Storage
```

Parallel agents merge cleanly only against shared, written decisions. Freeze `app_contract.json` (or `mechanic_contract.json` for games) on the integration branch **before** parallel implementers fan out, and **change the contract in the same commit as the code** whenever public behavior, schemas, commands, or routes change.

---

## 1. Layer Ownership Matrix

| Layer | Owns | Must NOT Own |
| :--- | :--- | :--- |
| **Core Domain / Service / Mechanic** | Business rules, state machines, persistence/file roundtrips, confirmed events, executable commands, public API/IPC adapters, headless tests | DOM/CSS styling, widget layout, animation easing, toast copy, ad-hoc UI workarounds |
| **UI / Client / Presentation** | Views, layout, motion, accessibility, loading/empty/error/worst-case states, bindings to published contract surfaces | Duplicate business math, shadow state stores, casting into private internals, stubbed placeholder actions |
| **Assembly / Verification** | Contract sync checks (`scripts/check_contract_sync.py`), spec coverage guards (`scripts/check_spec_coverage.py`), interactive probes (`scripts/app_probe.mjs`), CI gates | Silenced assertions, skipped failing states, mock-only sign-off |

---

## 2. Canonical Contract Schema (`app_contract.json`)

Publish `app_contract.json` at the workspace or feature root before multi-agent or UI/backend parallel implementation begins:

```json
{
  "schema": "seikoclaw.app_contract.v1",
  "contract_version": 1,
  "app_module": "OrderCheckoutCore",
  "surface_type": "web",
  "state": [
    { "name": "cart_items", "type": "array", "description": "Line items currently in the active cart" },
    { "name": "order_status", "type": "enum", "values": ["draft", "pending_payment", "confirmed", "shipped", "cancelled"] }
  ],
  "endpoints": [
    { "name": "create_order", "method": "POST", "path": "/api/orders", "status_codes": [201, 400, 401, 409] },
    { "name": "cancel_order", "method": "POST", "path": "/api/orders/:id/cancel", "status_codes": [200, 404, 409] }
  ],
  "events": [
    { "name": "order_confirmed", "payload": { "order_id": "string", "total_cents": "integer" } },
    { "name": "order_cancelled", "payload": { "order_id": "string", "reason": "string" } }
  ],
  "commands": [
    { "name": "submit_order", "params": { "payment_method_id": "string" }, "error_states": ["empty_cart", "payment_declined"] },
    { "name": "cancel_order", "params": { "order_id": "string" }, "error_states": ["already_shipped", "not_found"] }
  ],
  "ui_states": ["loading", "empty", "active", "error", "worst_case"],
  "public_api_paths": [
    "src/orders/OrderService.ts",
    "src/api/ordersRouter.ts"
  ]
}
```

### Mandatory Fields

| Field | Requirement |
| :--- | :--- |
| `schema` | `"seikoclaw.app_contract.v1"` (or `"seikoclaw.mechanic_contract.v1"` for games) |
| `contract_version` | Positive integer; increment on any breaking state/command/event/endpoint change |
| `app_module` / `gameplay_module` | Exact owned module, service, or namespace name |
| `state` | Non-empty list of observable read-only state snapshots |
| `events` | Non-empty list of **confirmed** transitions/notifications |
| `commands` | Non-empty list of actions callers/UI may invoke (plus optional `error_states`) |
| `public_api_paths` | Non-empty workspace-relative paths (files or directory prefixes) implementing the public boundary |

Optional fields: `surface_type` (`web` | `api` | `desktop` | `cli` | `game`), `endpoints`, `ui_states`, `requirements` (explicit requirement IDs tracked by `scripts/check_spec_coverage.py`).

---

## 3. Non-Negotiable Rules

1. **Freeze Before Fan-Out**: Commit `app_contract.json` on the integration branch before parallel implementer worktrees start coding.
2. **Same-Commit Contract Sync**: Whenever any file in `public_api_paths` changes its public behavior, fields, or routes, update `app_contract.json` in the **exact same commit**. Verify with:
   ```bash
   python scripts/check_contract_sync.py --contract app_contract.json --git-diff origin/main...HEAD
   ```
3. **Confirmed Events Only**: UI feedback (toasts, badges, audio, VFX, status transitions) subscribes to confirmed domain events—never optimistic button clicks alone.
4. **No Shadow State or Stubbed Actions**: Presentation binds strictly to names in `app_contract.json`. Placeholder stamps or mock fallbacks are forbidden in production surfaces.
5. **Executable Spec Coverage**: Every command, endpoint, event, error state, and UI state declared in `app_contract.json` must be covered by an automated test via `scripts/check_spec_coverage.py`.

---

## Game Specialization

For 2D/3D games and Game Forge slices, see [references/mechanic-contract.md](mechanic-contract.md) (`seikoclaw.mechanic_contract.v1`), which shares the same validator (`scripts/check_contract_sync.py`) and coverage guard (`scripts/check_spec_coverage.py`).
