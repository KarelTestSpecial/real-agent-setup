# MACCHA. Multi Agent Continuous Context Harness

> **Create one cross-platform brain for Antigravity, OpenCode, Claude Code, OpenAI Codex and any other AI coding assistant — and turn them all together into one fully contextualized, highly secure, self-improving Real-World Digital Assistant.**

MACCHA acts as a universal, persistent "brain" that any AI tool can plug into. It creates a shared, evolving brain across all different platforms. You can switch seamlessly between Antigravity, OpenCode, Codex, Claude Code and others. They will all read from and write to the same MACCHA brain, sharing a single, unified digital identity.

MACCHA is built for people who:

- do not want to lose their context when switching between different AI platforms and/or AI agents, and refuse to be limited to a single coding agent
- cannot afford — or simply do not want — heavy, 24/7 "always on" background agents like OpenClaw or Hermes Agent

…but who still want the compounding benefits of a sophisticated, self-improving AI assistant.

---

## ⚡ What is MACCHA?

It solves the biggest limitation of modern AI coding agents: **transient memory and repetitive context-setting**.

When you open a new session or switch from one platform to another, context gets lost. Standard AI assistants always start from absolute zero. They forget who you are, your technical preferences, your system constraints, and the hard-earned lessons from yesterday. Context has to be loaded.

**MACCHA solves this permanently.** By establishing a structured memory hierarchy and automated maintenance loops, any AI agent reading your system instantly inherits a persistent, self-improving, and highly protected professional profile. 

Because this memory lives directly in your file system—not in a proprietary cloud silo—**MACCHA creates a shared, evolving intelligence across all different platforms.** You can switch seamlessly between Antigravity, OpenCode, and Claude Code. They will all read from and write to the same MACCHA brain, sharing a single, unified digital identity.

Imagine this:
- **Monday**: You tell Antigravity that you strictly use `pnpm` and prefer dark-mode CSS without Tailwind. The agent writes this rule to your MACCHA memory.
- **Wednesday**: You open Claude Code in a completely different project. It instantly reads MACCHA, knows your `pnpm` and CSS preferences, checks your `todo.md` to see what you're working on, and starts coding exactly the way you like.
- **Friday**: You shut everything down. No background servers are running. Your entire agentic identity rests safely in a few kilobytes of text files, ready to be instantly rehydrated next week.

---

## 🔄 The MACCHA Lifecycle (Startup & Closeout)

MACCHA is not just a static set of rules; it is a **living engine** driven by two critical rituals: Startup and Closeout. 

- **At the start of a session**, the agent will proactively read `~/AGENTS.md` and run the mandatory **Startup Protocol**. This primes your context, checks your `~/INBOX/`, verifies your TMS (`todo` / `in-progress`), and triggers throttled weekly backups. *(Note: Once you are familiar with the workflow, you could edit your personal `~/AGENTS.md` to disable the automatic trigger and only run the startup checklist when explicitly requested).*
- **At the end of a session, you MUST manually ask the agent to "run closeout"** (or run `session-closeout` yourself). Because AI agents cannot predict when you are about to close your terminal, they cannot run this automatically. **Do not skip this!** Closeout prunes and syncs your TMS, runs the integrity check and the throttled sweeps — then it *prompts* for the two steps only the agent can do: recording the session's lessons in `IMPROVEMENT.md` and writing the session event to Memanto. Finish those before you walk away.
- **During a long session, say `/checkpoint` before a context compaction.** The agent appends a short `### Checkpoint DD/MM/YYYY — <title>` block under the active heading in `in-progress.md`, with `Gedaan:` (what is done), `Nu:` (where it stands) and `Volgende stap:` (a concrete next action plus its owner link). It is a compaction safety-net, **not a task** — no checkbox, so the TMS hygiene tools ignore it. The field names are the tool's literal markers (kept in Dutch so every copy of `checkpoint-review.js` parses them identically). `/closeout` consumes the block: lessons are written, the next step moves into the TMS, one line goes to `done.md`, the block gets `- afgehandeld: DD/MM/YYYY`, and `--archive` moves only marked blocks. `checkpoint-review.js --stale` reports forgotten ones at every startup.

> [!IMPORTANT]
> **Making the closeout request a habit is what turns MACCHA from a static rule file into a genuinely *self-improving* brain — each closeout compounds into the next startup.**

---

## 🆚 The MACCHA Philosophy (vs. Always-On Agents)

While projects like **Hermes Agent** and **OpenClaw** provide incredibly powerful autonomous assistants, they are typically designed as "always-on" daemons. They require heavy local computing power, continuous background processing, and constant API polling. For many users, running a heavy 24/7 node simply isn't feasible.

MACCHA is built for people who **cannot or do not want to run heavy, 24/7 background agents**, but still want the compounding benefits of a sophisticated, self-improving autonomous system.

- **Lightweight Hardware:** Runs flawlessly on constrained hardware (like Chromebooks, older laptops, or free-tier cloud environments). The agent only consumes compute when you actively invoke it.
- **Cross-Agent Synergy:** You are never locked into one tool. Antigravity can start a complex coding task today, and OpenCode can continue it tomorrow. 
- **Human-in-the-Loop (HITL) by Default:** Perfect for sensitive operations, financial tasks, or personal data. You remain the conductor. The agent acts on-demand and proposes changes; you approve them. There are no runaway background processes.
- **True Continuity:** Despite not running 24/7, MACCHA's architecture gives you the same continuous context, tool integration, and long-term memory as an always-on agent. 

**If you want the persistent memory and deep context of a sophisticated digital assistant, but need it to be highly resource-efficient and fully under your control—MACCHA is your bridge.**

MACCHA is a lightweight file architecture, a set of intelligent markdown templates, and a suite of tools and maintenance scripts that live in your home directory.

---

## 🗂️ How It Works: The 7-Tier Architecture

To make this possible, MACCHA organizes your system context into seven distinct, isolated tiers. This prevents memory bloat, avoids context-drift, and enforces a strict priority structure so the AI always knows exactly what is most important.

```text
             ┌─────────────────────────────────────────────────────────┐
             │                      USER REQUEST                       │
             └────────────────────────────┬────────────────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │    TIER 0: ~/AGENTS.md (Bootstrap)    │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │  TIER 1: ~/BRAIN/AGENTS.md (Mandates) │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │  TIER 2: ~/.gemini/GEMINI.md (Global) │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
        ┌─────────────────────────────────┴─────────────────────────────────┐
        ▼                                 ▼                                 ▼
┌──────────────┐                  ┌──────────────┐                  ┌──────────────┐
│    TIER 3    │                  │    TIER 4    │                  │    TIER 5    │
│    SITUATION │                  │  LIVE STATE  │                  │ AUTO-IMPROVE │
│    ~/INFO    │                  │ ~/BRAIN/tms  │                  │~/IMPROVEMENT │
└──────────────┘                  └──────────────┘                  └──────────────┘
        │                                 │                                 │
        └─────────────────────────────────┼─────────────────────────────────┘
                                          │
                                          ▼
                      ┌───────────────────────────────────────┐
                      │  TIER 6: ~/BRAIN/learned-lessons/     │
                      └───────────────────┬───────────────────┘
                                          │
                                          ▼
             ┌─────────────────────────────────────────────────────────┐
             │              FULLY CONTEXTUALIZED AI AGENT              │
             └─────────────────────────────────────────────────────────┘
```

| Tier | File / Location | Purpose | Priority |
| :--- | :--- | :--- | :--- |
| **TIER 0** | `~/AGENTS.md` | **Master Bootstrap**: The absolute first file any agent must read. Activates the engine. | 🔴 **Highest** |
| **TIER 1** | `~/BRAIN/AGENTS.md` | **Project Mandates**: Session rules, meso memory rules, and local development standards. | 🟠 High |
| **TIER 2** | `~/.gemini/GEMINI.md` | **Machine Mandates**: Cross-project preferences, machine hardware profile, global security. | 🟡 Medium |
| **TIER 3** | `~/INFO/over-owner/SITUATIE_OVERZICHT.md` | **Owner Situation**: Central reference for personal context, legal/medical history, and targets. | 🟢 Reference |
| **TIER 4** | `~/BRAIN/tms/` + `~/BRAIN/policies/` | **Live State**: TMS task flow (todo / in-progress / backlog / done) and the machine-enforced guardrails. | 🟢 State |
| **TIER 5** | `~/IMPROVEMENT.md` | **Long-Term Auto-Improvement**: Feedback loop tracking what the agent learned during the session. | 🟢 Feedback |
| **TIER 6** | `~/BRAIN/learned-lessons/` | **Lessons**: A highly curated, routed set of reusable coding/configuration/security patterns (`ROUTER.md` → domain file → lesson). | 🟢 Lessons |

> [!IMPORTANT]
> **The Routing Rule:** A piece of information MUST live in exactly one tier. If a conflict or duplicate arises, priority is determined from top to bottom (Global/Machine Rules supersede project templates, which supersede situational references).

> [!NOTE]
> **The Zone Model:** `~/BRAIN/` is exclusively the *technical* capsule (mandates, memory, TMS, hooks, policies) — it stays PII-free and portable. Personal content lives in dedicated root zones: `~/INFO/` (dossiers & knowledge base), `~/PLAN/` (plans) and `~/INBOX/` (the owner → agent drop-off channel: drop any PDF, letter or note there; the session-startup script reports the item count, and the agent processes every item to its owner location and empties the folder). Convenience access to single files from the root happens only via symlinks.

---

## 🛠️ Deep Feature Breakdown

### 🧠 1. Memanto Working Memory Engine (`brain/lib/`)
A sophisticated, 13-category temporal memory bank (`Instruction`, `Fact`, `Decision`, `Goal`, `Preference`, etc.) that features:
- **Exponential Confidence Decay**: Automatically reduces the confidence scores of transient situational facts over time while preserving stable, core facts.
- **AI-Powered Semantic Conflict Detection**: Scans proposed memory inserts against existing ones to catch and supersede contradictions automatically (compatible with Gemini 3.0 Thought Signatures).
- **Hybrid Search Recaller**: Batched cosine-similarity vector embeddings combined with Jaccard keyword overlap fallbacks.
- **Runs on a free API key**: uses a Google AI Studio key (`GEMINI_API_KEY` or `GOOGLE_API_KEY`, read from the environment or `~/.gemini/.env`) — the free tier is sufficient; no paid subscription required. Falls back to keyless Vertex AI (ADC) when a Google Cloud project is configured.

### 📊 2. MACCHA Storage Manager (`infrastructure/storage-manager.js`)
An advanced diagnostics utility specifically engineered to maintain system health on resource-limited systems (such as Chromebooks running Crostini):
- **Terminology Alignment**: Categorizes project directory state as either **💧 HYDRATED** (dependencies present) or **🌵 DORMANT** (dependencies pruned to free space).
- **Interactive Cleanup**: Clears cache stores (`pnpm`, `npm`), optimizes bloated `.git` databases via `git gc --prune=now`, and identifies massive unused files to reclaim space instantly.

### 🛡️ 3. Supply Chain & Safety Guards
Mandates plus the scripts that enforce them, written for users who aren't cybersecurity experts:
- **Supply Chain Cooldown**: `minimum-release-age=10080` (7 days) in `~/.npmrc` holds back packages younger than a week; `cli-tools/update-pnpm` respects that cooldown when updating pnpm itself, and `cli-tools/maccha-doctor` warns when the setting is missing.
- **HITL (Human-in-the-Loop) Mandate**: Under no circumstances can an agent execute actions modifying real-world capital or sending emails without explicit manual confirmation. `cli-tools/compose-mail` enforces the mail half of it: it only ever saves a Gmail draft, never sends.
- **Install Guard**: the mandate requires a `pnpm audit` before every install and a `Safety: 🟢 GREEN / 🔴 RED` verdict in the reply. That is a rule the agent follows, not an automated gate. The automated check is `cli-tools/safety_gate.sh`: it validates the tier files, paths and script syntax of the installation and exits non-zero on a broken setup.
- **Secrets & PII Scan**: `cli-tools/pii-check.mjs --staged` blocks a commit on private keys, GitHub/AWS/Google/Slack tokens, JWTs, IBANs, national registry numbers, e-mail addresses and `/home/<user>/` paths. Your own sensitive terms (names, institutions) live in a separate, gitignored wordlist, so the scanner itself stays publishable.

### 📌 4. Task Management System (TMS) Hygiene
Automatic, script-driven maintenance keeps your daily workspace organized without mental overhead:
- **TMS Integrity Hook**: the gate that runs at every closeout (and on demand). It cross-checks git and workspace activity against `todo.md` / `in-progress.md` / `backlog.md` / `done.md`, then validates the lesson bank (domain, router coverage, dead links), the guardrails register, archive retention, the context budget, publish drift and version drift — exiting non-zero on any discrepancy.
- **Pruning Rotator**: Completed items flow through `done.md` and are archived quarterly into `~/BRAIN/archive/tms/<year>-Q<x>.md`, preventing context windows from bloating.
- **Rule Guard at Startup**: `session-startup` flags leftover `[x]` items, broken TMS symlinks and an overgrown `in-progress.md` (max ±10 active items), and triggers a throttled weekly sweep.
- **Checkpoint Lifecycle (`infrastructure/maintenance/checkpoint-review.js`)**: checkpoint blocks in `in-progress.md` are compaction safety-nets, not tasks — they carry no checkbox, so the other TMS tools never see them and they silently pile up. This tool makes them visible: `--stale` flags finished blocks, blocks older than 7 days, and active blocks older than 3 days that carry no done label (`VERIFY` — their work may already be in `done.md`). Cleanup is owned by `/closeout`: it writes the block's lessons (LTAIS), moves the next step into the TMS, adds a one-line summary to `done.md`, marks the block `- afgehandeld: DD/MM/YYYY`, then `--archive` moves only marked blocks to `BRAIN/archive/tms/` (with a `~/scratch/` backup + atomic rename). It never wipes an unmarked block.

### 🗄️ 5. Encrypted Weekly Backup (`cli-tools/maccha-backup`)
Set-and-forget disaster recovery for the entire knowledge base:
- **AES-256 encrypted tar** of your personal zones (`INFO/ PLAN/ BRAIN/ …`) written to a mounted cloud drive, with rotated retention and an automatic decrypt-and-list integrity check. How many backups are kept is set by the `KEEP` variable at the top of `cli-tools/maccha-backup` (default `2`) — adjust to taste (`KEEP=1` keeps only the most recent, `KEEP=4` a month of weekly history).
- **Key stays local**: generated once into `~/.config/maccha/backup.key` (keep an off-device copy); plain restore instructions are written next to the backups — without the key.
- **Zero overhead**: triggered automatically (throttled, once per 7 days) by `session-startup`.

### 🧰 6. Bundled AI & Productivity Tools
MACCHA comes with a suite of pre-configured tools designed to extend your agent's capabilities beyond simple code editing:
- **Himalaya Email CLI (`~/.local/bin/himalaya`)**: An optional, safe terminal-based email client. The `setup.sh` script offers to download and configure it for you (binary into `~/.local/bin`, PATH line into your shell rc), so agents can draft emails — subject to the strict HITL rules before sending.
- **Google Drive Integration (`INFRA/mydrive-access-tool.js` & `INFRA/gdrive-markdown-uploader.js`)**: Bridge tools that allow your CLI agents to securely read and parse your Google Docs/Drive files, as well as automatically convert and upload local markdown documents to Google Drive.
- **AI Waterfall / Deep Research (`INFRA/run_deep_research.js`)**: A powerful asynchronous research script that agents can trigger to perform deep web scraping and analysis, dropping the results back into the workspace.
- **TalkMate voice conversation (`cli-tools/talkmate` → `cli-tools/talkmate-app/`)**: a local page that turns spoken words into an agent conversation and reads the answers back aloud — Chrome's built-in speech recognition in, `speechSynthesis` out, no speech API and no key. Server-side `/help`, `/context`, `/new` and `/compact` commands keep long voice conversations inside the context limit, and the history and context meter read the live OpenCode session export. See `cli-tools/talkmate-app/README.md`.
- **Talking tour-guide (`cli-tools/talking-tour-guide` → `cli-tools/talking-tour-guide-app/`)**: a voice-narrated browser tour — the page reads each stop aloud through the browser's own `speechSynthesis` voices while the real browser tab navigates along through a `browse` CLI session, no text-to-speech API and no key. The bundled tour walks through Hugging Face; define your own by editing `BASE` and `STEPS` in `server.py` (only listed paths can be navigated to). See `cli-tools/talking-tour-guide-app/README.md`.
- **Plan Canvas (`cli-tools/plan-canvas.js` + `skills/plan-canvas/`)**: a single-file, zero-dependency loopback web editor for local Markdown plans and HTML artifacts. The user clicks a section to attach an annotation, chats with the agent, and closes the review with **Approve plan** or **Request changes**; feedback reaches the agent as JSON via `open` → `await` → `reply`. Loopback-only with Host/Origin checks, no external CDN, and state in `~/.config/maccha/plan-canvas/`.

### 🧭 7. Lesson Routing (`learned-lessons/`)

Lessons are worthless if nobody opens them, so MACCHA does not ship one big `INDEX.md` to scan. It ships a router:

- **`ROUTER.md` is the map**: one line per lesson with a short "use it when" hook, grouped by domain. It is loaded ambiently (`memanto prime`, and the OpenCode `instructions` entry) so the agent sees *when* to look — not just *that* lessons exist.
- **One file per domain** (`technical/<domain>.md`, `security/<domain>.md`, …): holds the lesson list, so a domain carries ~20 entries instead of 150 in a single file.
- **One file per lesson**: the content, with frontmatter (`category`, `domain`, `tier`, `last_updated`).
- **The write path is enforced**: a new lesson is the lesson file **plus** one line in its domain file — never a second copy, and never `INDEX.md`. `tms_integrity_hook.py` checks the `domain:` value against a closed set, the count against the domain file, router coverage and dead links.

The `learned-lessons/` in this repo is the sanitized starter bank; the full set lives in `~/BRAIN/learned-lessons/` and never enters the repository.

### 🎓 8. Bundled Agent Skills (`skills/`)
Not everything the harness knows is a mandate or a script — some of it is a *way of working*. `skills/` ships drop-in agent skills: plain `SKILL.md` files with YAML frontmatter that Claude Code, OpenCode, Antigravity and other harnesses pick up from a skills directory.

- **`step-by-step`**: patient, one-step-at-a-time guidance. Exactly one step per message, always restarting at step 1, waiting for the user's "done" before moving on, and pausing in front of anything that changes something (send, submit, delete, pay) until the user says go. Made for the moment a user says "slow down", "walk me through it", or is doing something for the first time.
- **`phone-conversation-mode`**: answer question mails as Gmail drafts while the user is in a face-to-face conversation. A shell heartbeat (0 tokens when idle) posts one prompt per real question, a model guard keeps the session on a free model, and nothing is ever sent. Generic scripts and a config template ship in `scripts/`; all personal values live in one config file.
- **`talkmate-output`**: the speakable output style for voice conversations — short sentences, no Markdown, lists made oral, URLs and file paths never spelled out, because every reply is read aloud verbatim. Companion to the TalkMate page, whose server reads the marked rules block from this skill into every prompt.
- **`plan-canvas`**: visual HITL review of a local Markdown plan or HTML artifact in the browser. The agent opens the plan with `plan-canvas`, the user clicks sections to annotate and chats in the sidebar, then closes with **Approve plan** or **Request changes**; feedback reaches the agent as JSON via the `open → await → reply` loop. Companion to `cli-tools/plan-canvas.js`.
- **`skills/README.md`**: the curation policy. The skills are **hand-maintained here, deliberately static** — like the `system-brain/` templates, they change when the maintainer decides to, and are never auto-synced from a personal setup (where personal, Dutch-language variants live).

Installing a skill is one copy into your harness's skills directory (`~/.agents/skills/`, `~/.claude/skills/`, …); `setup.sh` does it for you.

---

## 📂 Repository Directory Map

```text
real-agent-setup/
├── system-brain/                  # MACCHA templates (PII-free, ready to customize)
│   ├── AGENTS.md                  #   Mandate template — installed as ~/BRAIN/AGENTS.md
│   ├── MANDATE_GUIDE.md           #   Read-once rationale behind the layer & zone model
│   ├── IMPROVEMENT.md             #   LTAIS auto-improvement loop
│   ├── todo.md / in-progress.md / backlog.md / done.md   # TMS trackers
│   ├── archive/                   #   Retention policy for the quarterly archives
│   ├── hooks/                     #   Agent hooks (link-check, startup-lessons, tms-integrity, test-enforcer)
│   └── policies/guardrails.md     #   Machine-enforced guardrails
├── brain/                         # Memory engine + maintenance playbooks
│   ├── lib/memanto_engine.py      #   13-category working memory (Memanto)
│   ├── maintenance/               #   Budget & TMS maintenance playbooks
│   └── README.md
├── cli-tools/                     # Shared CLI utilities (AI models, storage, cleanup)
├── infrastructure/                # Shared bridges and session maintenance scripts
├── learned-lessons/               # Curated, sanitized lesson mirror (public subset);
│   ├── ROUTER.md                  #   the map: lesson → "use it when" (read this first)
│   ├── technical/ security/       #   one domain file per domain; your full local set
│   │                              #   stays in ~/BRAIN/learned-lessons/ and never ships
│   └── README.md
├── skills/                        # Drop-in agent skills (English, harness-agnostic)
│   ├── step-by-step/              #   One step per message; the user keeps the reins
│   ├── phone-conversation-mode/   #   Phone → mail → drafts; shell heartbeat, model guard
│   ├── talkmate-output/           #   Speakable output style for voice conversations
│   ├── plan-canvas/               #   Visual plan review in the browser (HITL)
│   └── README.md                  #   Curation policy (hand-maintained, deliberately static)
├── setup.sh                       # Install script for new machines
├── uninstall.sh                   # Reverse of setup.sh (dry-run by default)
├── .github/workflows/gates.yml    # Shell/JS/Python syntax + publish gates per push & PR
├── VERSION / CHANGELOG.md         # Single source of truth for the release number
├── .publish-allowlist             # Curated list of what may be published (fail-closed)
└── publish.sh                     # Publish local improvements back to repo
```
*(Note: Directories like `cli-tools` and `infrastructure` contain numerous specialized scripts for system maintenance, AI integrations, and daily workflows.)*

---

## 🚀 Quick Start Guide

### Prerequisites
- A Unix-like environment (Linux, MacOS, WSL, or ChromeOS Crostini).
- `git` and `bash` installed.
- `python3` plus the memory-engine dependency: `pip install -r requirements.txt` (only needed if you use Memanto — without it, `brain/lib/memanto_engine.py` fails at import).
- An AI coding assistant capable of reading local files (Antigravity, OpenCode, Claude Code, Cursor, etc.).

### 1. Installation

To set up a new machine with the complete MACCHA scaffolding harness:

```bash
git clone --depth 1 https://github.com/KarelTestSpecial/real-agent-setup.git
cd real-agent-setup
bash setup.sh
```

> [!NOTE]
> **Safe Installation:** `setup.sh` is completely non-destructive. It carefully copies templates to your home folder without overwriting *any* of your existing files or configurations.

**What the setup script accomplishes:**
1. Installs all standard **CLI utilities** in `~/bin/maccha/` — including the `session-startup` and `session-closeout` lifecycle scripts.
2. Configures **Infrastructure Bridges** (memory engine, storage manager, cloud-drive access, deep-research runner) in `~/INFRA/`.
3. Creates the **tier files**: `~/BRAIN/AGENTS.md` (+ `~/AGENTS.md` symlink), `IMPROVEMENT.md`, the TMS trackers in `~/BRAIN/tms/` (+ `~/todo.md` … symlinks), the hooks, the guardrails register and the archive policy.
4. Lays down the **knowledge mirrors**: the `learned-lessons/` starter bank in `~/BRAIN/learned-lessons/` and the `skills/` into `~/.agents/skills/` (plus `~/.claude/skills/` when present).
5. Creates the **personal zones** (`INFO/`, `PLAN/`, `INBOX/`, `workspace/`, `scratch/`) — empty scaffolding that matches the zone model.
6. Offers an optional interactive prompt to download and configure the local **Himalaya CLI** email client in `~/.local/bin/`.

Every step is skipped when the destination already exists, so your edits are never overwritten.

### 2. Post-Installation Configuration

1. **Populate Your Context**: Open the generated `~/AGENTS.md` and define your personal constraints, rules, and technical preferences. 
2. **Add CLI Tools to PATH**: In your `~/.bash_aliases` (or `~/.zshrc`), ensure `~/bin` is included in your PATH:
   ```bash
   export PATH="$HOME/bin:$PATH"
   ```
3. **Boot Your Agent**: Launch Antigravity, OpenCode, or your preferred agent.

---

## 🧹 Uninstalling

Changed your mind, or just testing on a throwaway machine? `uninstall.sh` reverses `setup.sh` — **safely**. It removes a file only if it is still byte-for-byte identical to the repo copy (i.e. you never touched it). Anything you edited, and every personal data directory, is left completely alone.

```bash
cd ~/real-agent-setup
bash uninstall.sh            # DRY-RUN — lists what would be removed, deletes nothing
bash uninstall.sh --force    # asks y/N before deleting each pristine file
bash uninstall.sh --force --yes   # delete pristine files without prompting
```

> [!IMPORTANT]
> **Always dry-run first.** The default `bash uninstall.sh` (no flags) only *reports* — it never deletes. Read the list, then re-run with `--force` to act on it. With `--force` you are still asked to confirm every single file unless you add `--yes`.

> [!NOTE]
> **What it never removes:** your edited templates (`~/AGENTS.md`, `todo.md`, …), your memory store (`~/INFRA/agents-brain/data`), the installer config (`~/.config/maccha/` — line limits, secrets, keys) and your personal zones (`~/BRAIN` (incl. `learned-lessons/`), `~/INFO`, `~/PLAN`). These are reported as **kept** and must be deleted by hand if you truly want them gone. The optional Himalaya client (`~/.local/bin` + its PATH line) is also left for manual cleanup. Every run ends with an itemized report of exactly what was installed, removed, kept, and skipped.

---

## 🛡️ Maintainer Publishing Guide

To push local improvements, bug fixes, or performance refinements to the shared utilities back to the public repository:

```bash
cd ~/real-agent-setup
bash publish.sh              # Interactively copies, commits, and pushes
bash publish.sh --dry-run    # Preview what would be copied (no changes)
bash publish.sh --check-only # Run sanitization + PII + language gates only (no copy/commit; exit 1 on a leak)
```

> [!WARNING]
> `publish.sh` will **NEVER** copy your personal files (`~/AGENTS.md`, `~/BRAIN/`) to the repository. Your private data and re-integration context remain completely localized to your physical machine.

### 🧭 Publish allowlist (tracked, fail-closed)

Copying is **curation, not a mirror**. `.publish-allowlist` in the repo root lists every destination path (`cli-tools/…`, `infrastructure/…`, `brain/…`) that is allowed to ship; a line naming a directory permits everything beneath it. Anything else found in `~/bin/maccha` or `~/INFRA` is **skipped and reported by name** during the sync, so a brand-new local script is never public by default:

```
  ⊘ cli-tools/one-off-personal-tool.py — not in .publish-allowlist, skipped (add that line to publish it)
```

Publishing a tool is therefore always a visible decision: add its line, and commit that line. If `.publish-allowlist` is missing, `publish.sh` **refuses to copy anything** (exit 1) instead of falling back to a blind copy. Preview the allow/deny decision for every file with `bash publish.sh --dry-run`.

### 🔒 Local-only sanitization config (gitignored)

On top of the allowlist (which decides *what* may ship), two optional, **gitignored** config files in the repo root decide *how* it ships. They live only on your machine; if a file is absent, that step is simply skipped. They exist so personal tokens never have to be written into the committed `publish.sh` itself.

| File | Purpose | Example line |
|---|---|---|
| `.publish-sanitize.sed` | `sed` rewrite rules applied to every copied file — turn personal tokens into the public `*-owner` standard. | `s#over-myname#over-owner#g` |
| `.publish-pii-words` | Wordlist for the **hard PII gate**: if any of these words (or a hardcoded `/home/<user>/` path) survives into the synced content, the publish **aborts before committing**. | `myname` |

In addition, you can wrap any personal, non-generic block inside an otherwise-shared script with markers — `publish.sh` strips everything between them on sync:

```bash
# >>> LOCAL-ONLY
...personal block kept locally, never published...
# <<< LOCAL-ONLY
```

> [!NOTE]
> These two files are listed in `.gitignore`, so they are never tracked or pushed. Create them from scratch on each machine you publish from. New contributors adopting the framework simply add their own.

### 🏷️ Versioning & releases

`VERSION` (repo root) and `CHANGELOG.md` are the single source of truth for the version; the matching annotated Git tag is `v<VERSION>`. Cutting a release is a deliberate, manual step:

1. Move the `[Unreleased]` entries of `CHANGELOG.md` into a new `## [x.y.z] - YYYY-MM-DD` section and bump `VERSION` — plus the footer of `README.md` and `system-brain/AGENTS.md`, which name the same version.
2. Commit and push that as `chore(release): vX.Y.Z`.
3. `git tag -a vX.Y.Z -m "MACCHA vX.Y.Z — <one-line summary>"` and `git push origin vX.Y.Z`.
4. `gh release create vX.Y.Z --title "MACCHA vX.Y.Z" --notes-file <file>`: the release body is the new changelog section, so a visitor to the Releases page sees what changed without reading the git log.

There is **no automated release workflow** — `.github/workflows/gates.yml` only runs the syntax and publish gates on every push and pull request — so tagging stays a human decision. From `v1.2.0` on, the tag, `VERSION`, the changelog and the footers move together; the older tags (`v0.1` … `v1.1.6`) predate this convention.

---

*MACCHA v1.17.0 | Multi-Agent Continuous Context Harness*  
*"Continuity is the key to agentic performance."*
