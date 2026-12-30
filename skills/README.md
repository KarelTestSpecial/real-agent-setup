# Digital Skills

Drop-in agent skills: plain `SKILL.md` files with YAML frontmatter, understood by
Claude Code, OpenCode, Antigravity and any other harness that reads a skills directory.

Each subdirectory is one skill. Install one by copying the folder into your agent's
skills directory (`~/.agents/skills/`, `~/.claude/skills/`, …); `setup.sh` does that
for you when installing on a new machine, and never overwrites a skill you already
have.

## Curation policy — hand-maintained, deliberately static

This directory is maintained **directly in this repository**, in the same spirit as
the `system-brain/` templates. What you see here is the published, generic version of
each skill, and it changes only when its maintainer decides to update it. Nothing is
auto-synced from anyone's local setup.

Two things follow from that:

- **A local skill is a different artefact, not a hidden source.** The maintainer's
  personal variants are written in Dutch and address their owner by name. They must
  not ship, and the language and PII gates would abort the publish if they tried. A
  skill here is a translation/derivative that may lag its local counterpart on
  purpose — exactly like a translated manual.
- **Editing here is the workflow.** Want a change published? Change the file in this
  repository and commit. There is no `publish.sh` wiring for skills on purpose: that
  script syncs CLI tools and infrastructure scripts (identical artefacts), never
  curated text.

## Bundled skills

| Skill | What it does |
| :--- | :--- |
| `step-by-step` | Patient, one-step-at-a-time guidance: exactly one step per message, always restarting at step 1, and the user keeps the reins on anything that changes. |
| `tms-review` | HITL walkthrough of every problematic TMS line, one at a time: the `tms-review-queue` tool prints the queue, the user decides per line (extend / split / de-tier / park / close / drop the flame / delete), the agent applies. Never automatic. |
| `phone-conversation-mode` | Answer question mails as Gmail drafts while the user is in a face-to-face conversation: a shell heartbeat (0 tokens when idle) posts one prompt per real question, a model guard keeps the session on a free model, and nothing is ever sent. Ships with generic scripts in `scripts/`. |
| `talkmate-output` | Speakable output style for voice conversations: short sentences, no Markdown, lists made oral, URLs and paths never spelled out — because every reply is read aloud verbatim. Companion skill to the TalkMate page (`cli-tools/talkmate-app/`), which reads the marked rules block from this file into every prompt. |
| `plan-canvas` | Visual HITL review of a local Markdown plan or HTML artifact in the browser: click a section to annotate, chat, and finish with Approve plan / Request changes. Drives `cli-tools/plan-canvas.js` through the `open` → `await` → `reply` loop. |
