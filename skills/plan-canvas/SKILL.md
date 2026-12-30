---
name: plan-canvas
description: >-
  Review a local Markdown plan or HTML artifact with the user in a browser via the
  plan-canvas loopback tool. Use when a plan is ready for visual review and
  approval before implementation, when the user wants to click a section to
  annotate it, or when they ask to approve or request changes on a plan. Not for
  code diffs, running web apps, or external URLs.
---

# Plan Canvas — visual plan review (HITL)

`plan-canvas` is a single-file, zero-dependency Node CLI that serves a local plan
artifact on `127.0.0.1` (default port 4517). The user reviews it in a browser,
clicks any section to attach a numbered annotation, chats with the agent, and
finishes with **Approve plan** or **Request changes**. Feedback reaches the agent
as JSON through a long-poll loop.

## When to use

- A plan file (`.plan.md`, `.md`) or local `.html` artifact is ready for review
  before you start building.
- The user wants to point at a specific section, table row, task or code block.
- The user wants an explicit approval gate instead of typing "yes" or "proceed".

Do **not** use it for code/diff reviews, live web applications, or remote URLs.
Only local files are served, and only after an explicit `open` call registers
them with the session server.

## The loop: open -> await -> reply

The CLI is installed by `setup.sh` as `~/bin/maccha/plan-canvas.js`. From the
repository checkout, use `node cli-tools/plan-canvas.js ...`.

1. **Open the artifact** (starts or reuses the detached loopback server, opens
   the browser):

   ```bash
   ~/bin/maccha/plan-canvas.js open ~/PLAN/feature.plan.md
   ```

   Output is JSON: `{"status":"opened","key":"...","file":"...","url":"..."}`.
   Use `--no-browser` when you only need the URL.

2. **Block on feedback**:

   ```bash
   ~/bin/maccha/plan-canvas.js await ~/PLAN/feature.plan.md
   ```

   Prints one JSON object: `{"status":"feedback","items":[...],"sessionEnded":false}`.
   Each item has `type` (`chat`, `annotation`, `verdict`), `id`, `ts`, and
   type-specific fields (`anchor`, `selector`, `quote`, `comment`, `text`,
   `verdict`). `status` can also be `waiting` (timeout), `ended`, or `missing`.
   Default long-poll is 60s; set `--timeout=120000`. Use `pending <file>` for a
   non-blocking peek, or `await <file> --peek`.

   **Important:** feedback is deliver-and-drain. While no `await` listener is
   active, items stay queued on disk; call `await` (or `pending`) to pick them
   up. Nothing is lost if a turn ends.

3. **Reply into the canvas** so the user sees your response on the same page:

   ```bash
   ~/bin/maccha/plan-canvas.js reply ~/PLAN/feature.plan.md "Added a timeline to section 2"
   ```

   Edit the artifact file on disk: the browser reloads it automatically. Then
   call `await` again for the next round.

4. **Close** when the user clicks **Approve plan** (`verdict: "approved"`, which
   also ends the session) or when you finish the work (`~/bin/maccha/plan-canvas.js end <file>`).

## Verdicts and HITL

- **Approve plan** = the user's explicit go-ahead for the reviewed plan. Never
  treat an annotation or a chat message as approval, and never self-approve.
- **Request changes** keeps the session open: revise the artifact, `reply`, and
  `await` again.
- Do not silently write approved items into a task list or start implementing
  until the user confirms the next step.

## Security and configuration

- Loopback bind only (`127.0.0.1`); Host and Origin are validated on every
  request. Only registered session files and sibling assets in the artifact's
  own directory are served. Artifact content is never executed by the server.
- State lives in `~/.config/maccha/plan-canvas/` (override with
  `PLAN_CANVAS_STATE_DIR`). The server self-shuts down after 30 minutes idle.
- Overrides: `PLAN_CANVAS_PORT`, `PLAN_CANVAS_IDLE_MS`,
  `PLAN_CANVAS_AWAIT_TIMEOUT_MS`, `PLAN_CANVAS_NO_BROWSER=1`.
- `~/bin/maccha/plan-canvas.js sessions` lists open sessions; `~/bin/maccha/plan-canvas.js help` prints usage.
