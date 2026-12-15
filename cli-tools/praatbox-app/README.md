# Praatbox

A local voice-conversation page for an OpenCode agent. You speak in a
Chromium-family browser; Chrome's built-in Web Speech recognition turns it
into text, the server posts that text as a prompt to `opencode run` in one
fixed session, and the page reads the answer back aloud with
`speechSynthesis`. Python 3 standard library only, binds to `127.0.0.1:8918`,
no speech-to-text or text-to-speech API — so no key, no generation cost for
the speech part, and no usage ceiling to manage. Model use is whatever a
normal `opencode run` turn costs.

## Usage

1. Start the server: `cli-tools/praatbox` (or `python3 cli-tools/praatbox-app/server.py`).
   The `opencode` CLI must be on your `PATH`.
2. Open http://127.0.0.1:8918/ in Chrome, click **Speak**, allow the
   microphone once, and talk. Recording runs continuously (auto-restart)
   into one input box — dictation and correction share the same box.
3. Pick a stop button: **Stop and send** posts the text, **Stop and edit**
   keeps it in the box for fixing, **Stop and discard** throws it away.
   Pauses mid-sentence are fine; recording caps at 180 seconds.
4. Answers are read aloud in chunks of at most 180 characters. Click any
   paragraph in the history to hear only that paragraph again.

The conversation lives in its own OpenCode session, separate from any TUI
session. One run at a time (a session lock on the server), so turns never
interleave.

## Commands (typed, server-side)

Slash commands are handled by the server and never sent to the model — in
`opencode run` mode they would otherwise be read as plain text. Speaking
them does not work (recognition produces no slash), so type them in the box
and send:

- `/help` — read the command explanation aloud.
- `/context` — current context use: tokens of the last model call against
  the session limit, plus the model name.
- `/new` — start an empty conversation with a clean context. The old
  session stays reachable in the TUI.
- `/compact` — summarise the conversation so far (at most 150 words, in
  speakable short sentences) and continue in a fresh session with only the
  summary. Use this when the context meter runs high.

## Configuration

All through environment variables, no file edits needed:

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `PORT` | `8918` | Port to bind on `127.0.0.1`. |
| `PRAATBOX_SESSION` | `ses_praatbox0001` | Fixed OpenCode session to converse in. |
| `PRAATBOX_STATE_FILE` | `./session.txt` | Where `/new` and `/compact` remember the active session id. |
| `PRAATBOX_CONTEXT_LIMIT` | `1048576` | Context-window size of your model, for the meter and the `/context` command. |
| `PRAATBOX_RULES_FILE` | see below | Speakable-output style file (see “Output style”). |

To talk another language: set `RECOGNITION_LANG` at the top of the script
in `index.html` (for example `nl-NL` or `de-DE`). The voice picker already
prefers voices in the recognition language.

## Output style

Speech reads punctuation literally, so a reply must be written for the ear,
not the eye. The server reads the style rules fresh on every turn — from
`$PRAATBOX_RULES_FILE` if set, else a plain `voice-style.txt` next to the
server, else the `praatbox-style` block in `skills/praatbox-output/SKILL.md`
in this repository — and prepends them to the prompt. That skill is the
single owner of the rules: edit the block there, not in the server.

As a safety net the page also strips Markdown before speaking
(`speechText` in `index.html`) and cleans it for display (`displayText`).
That is a net, not an invitation to send markup anyway.

## Design notes (learned the hard way)

- **Chunk long texts.** Long single utterances stall after roughly
  15 seconds in Chrome on some platforms; Praatbox speaks in chunks of at
  most 180 characters, surfaces voice errors in the status line, and resumes
  a paused synthesis every few seconds.
- **Voices load asynchronously.** `getVoices()` returns an empty list at
  first; fill the voice picker on `voiceschanged` and preselect a voice in
  your recognition language.
- **The start click is the gesture.** Speech and recording need a user
  gesture before audio may start; the **Speak** click unlocks both.
- **History from the single source.** `/api/history` reads the real session
  history through `opencode session export` — the page never keeps its own
  copy. The style prefix the server added is filtered back out for display.
- **Context meter from the export, too.** Use is the token count of the last
  model step (input + cache + output + reasoning) against
  `PRAATBOX_CONTEXT_LIMIT`.
- **Never record our own voice.** Starting a recording cancels any running
  synthesis first.

## Maintenance note

Praatbox is hand-maintained in this repository, like TalkMate and
`skills/`: the maintainer's local, Dutch-language instance must not ship,
so `publish.sh` does not copy this directory from a local setup — editing
Praatbox means editing it here, deliberately. The launcher
(`cli-tools/praatbox`) is likewise hand-maintained and deliberately absent
from `.publish-allowlist`: a local launcher points at the maintainer's own
instance, while the shipped launcher resolves `praatbox-app/` relative to
itself. The publish gates (PII and English-only) still cover everything
through `cli-tools/` in `SYNC_DIRS`.
