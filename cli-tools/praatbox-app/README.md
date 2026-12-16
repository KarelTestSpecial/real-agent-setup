# Praatbox

A local voice-conversation page for an OpenCode agent. You speak in a
Chromium-family browser; Chrome's built-in Web Speech recognition turns it
into text, the server posts that text as a prompt into one fixed session on
the running OpenCode serve service, and the page reads the answer back aloud
with `speechSynthesis`. Python 3 standard library only, binds to
`127.0.0.1:8918`, no speech-to-text or text-to-speech API — so no key, no
generation cost for the speech part, and no usage ceiling to manage. Model
use is whatever a normal turn through the serve service costs. (`opencode
run` remains as a fallback when the service is unreachable before sending;
note the run CLI and the serve service can fall on different free-quota
pools.)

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
  session stays reachable in the TUI. (Button below the input box, or type it.)
- `/compact` — summarise the conversation so far (at most 150 words, in
  speakable short sentences) and continue in a fresh session with only the
  summary. Use this when the context meter runs high. (Button, or type it.)

## Configuration

All through environment variables, no file edits needed:

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `PORT` | `8918` | Port to bind on `127.0.0.1`. |
| `PRAATBOX_SESSION` | `ses_praatbox0001` | Fixed OpenCode session to converse in. |
| `PRAATBOX_STATE_FILE` | `./session.txt` | Where `/new` and `/compact` remember the active session id. |
| `PRAATBOX_CONTEXT_LIMIT` | `1048576` | Context-window size of your model, for the meter and the `/context` command. |
| `PRAATBOX_MODEL_FILE` | `./model.txt` | Where the model-picker choice is remembered across restarts. |
| `PRAATBOX_MODEL` | *(session default)* | Initial model (`provider/model`, optionally `#variant`) — only used when no `model.txt` choice exists yet. |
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
- **Turns are polled, never held open.** `POST /api/chat` starts the turn and
  answers `202`; the page polls `/api/chat/status` for the result. A long
  run therefore survives connection drops and even a page reload. The
  status carries progress events (tool use, streaming text growth, provider
  retries, stalls), shown in the thinking panel while the agent works.
- **An intermediate step is not the answer.** A completed step that includes
  a tool call means the turn continues. The reply is a completed text step
  without tool parts, returned only once the session reports `idle`;
  provider errors are translated to one speakable sentence (including the
  wait in minutes for free-limit errors) instead of the raw generic message.
- **Timeouts interrupt server-side.** After 600 seconds the server interrupts
  the serve-side turn before reporting the timeout — otherwise a streaming
  loop keeps the session busy and the next prompt never lands in it.
- **Model choice is saved, not forced.** The picker writes `model.txt`;
  `PRAATBOX_MODEL` is only an initial fallback when no saved choice exists,
  so restarting never silently overrides what you picked in the page.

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

## Platform en beste werking

De praatbox werkt het beste op een Chromebook of op een computer met het ChromeOS-besturingssysteem. Daar zit de lokale spraakdienst van het systeem ingebouwd. De browser kan deze dienst gebruiken voor snelle spraakherkenning.

Op andere systemen, zoals Linux of Crostini, werkt spraakherkenning minder goed of helemaal niet. Die systemen ontbreken de lokale ChromeOS-dienst. De cloud-versie is afhankelijk van Google API-sleutels die niet standaard in elke browser zitten.

Je hebt wel alternatieven. Open source tools zoals Vosk, Whisper en Nerd Dictation kunnen lokaal draaien op je eigen computer. Deze werken offline en zonder internetverbinding.

## Chromebook handleiding

Op een Chromebook doe je dit:

Eén. Open de terminal. Typ `cli-tools/praatbox` en druk op enter. Of typ `python3 cli-tools/praatbox-app/server.py`. De opencode CLI moet op je pad staan.

Twee. Open Chrome op Chrome OS. Ga naar het adres `127.0.0.1:8918`. Gebruik niet de Chrome browser binnen Crostini. Klik op de knop `Speak`. Geef toegang tot de microfoon. Je kunt nu spreken.
