# TalkMate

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

1. Start the server: `cli-tools/talkmate` (or `python3 cli-tools/talkmate-app/server.py`).
   The `opencode` CLI must be on your `PATH`.
2. Open http://127.0.0.1:8918/ in Chrome, click **Speak**, allow the
   microphone once, and talk. Recording runs continuously (auto-restart)
   into one input box — dictation and correction share the same box.
3. Pick a stop button: **Stop and send** posts the text, **Stop and edit**
   keeps it in the box for fixing, **Stop and discard** throws it away.
   Pauses mid-sentence are fine; recording caps at 180 seconds.
4. Answers are read aloud in chunks of at most 180 characters. Click any
   paragraph in the history to hear only that paragraph again.

The conversation lives in its own OpenCode session by default, separate
from any TUI session. One run at a time (a session lock on the server), so
turns never interleave.

### Continue a TUI session here

Use the **Continue with** dropdown at the top to adopt an existing session
— for example the conversation you have open in the TUI — and carry on in
TalkMate:

1. Let the current turn in the TUI finish first. Hand over sequentially:
   never type in the TUI and TalkMate in the same session at the same time.
2. Pick the session in the dropdown (newest first). Its full history loads
   into the page and you simply keep talking.
3. The model stays the adopted session's own model; pick another one in
   the model picker only if you want to switch. Adopting clears any saved
   TalkMate model choice for the same reason.
4. The session stays available in the TUI afterwards — going back is just
   reopening it there. Note that TalkMate turns carry the speakable-output
   style prefix in their stored text, also when you read them back in the TUI.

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
| `TALKMATE_SESSION` | `ses_talkmate0001` | Fixed OpenCode session to converse in. |
| `TALKMATE_STATE_FILE` | `./session.txt` | Where `/new` and `/compact` remember the active session id. |
| `TALKMATE_CONTEXT_LIMIT` | `1048576` | Context-window size of your model, for the meter and the `/context` command. |
| `TALKMATE_MODEL_FILE` | `./model.txt` | Where the model-picker choice is remembered across restarts. |
| `TALKMATE_MODEL` | *(session default)* | Initial model (`provider/model`, optionally `#variant`) — only used when no `model.txt` choice exists yet. |
| `TALKMATE_RULES_FILE` | see below | Speakable-output style file (see “Output style”). |

To talk another language: set `RECOGNITION_LANG` at the top of the script
in `index.html` (for example `nl-NL` or `de-DE`). The voice picker already
prefers voices in the recognition language.

## Output style

Speech reads punctuation literally, so a reply must be written for the ear,
not the eye. The server reads the style rules fresh on every turn — from
`$TALKMATE_RULES_FILE` if set, else a plain `voice-style.txt` next to the
server, else the `talkmate-style` block in `skills/talkmate-output/SKILL.md`
in this repository — and prepends them to the prompt. That skill is the
single owner of the rules: edit the block there, not in the server.

As a safety net the page also strips Markdown before speaking
(`speechText` in `index.html`) and cleans it for display (`displayText`).
That is a net, not an invitation to send markup anyway.

## Design notes (learned the hard way)

- **Chunk long texts.** Long single utterances stall after roughly
  15 seconds in Chrome on some platforms; TalkMate speaks in chunks of at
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
  `TALKMATE_CONTEXT_LIMIT`.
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
  `TALKMATE_MODEL` is only an initial fallback when no saved choice exists,
  so restarting never silently overrides what you picked in the page.

## Maintenance note

TalkMate is hand-maintained in this repository, like TalkMate and
`skills/`: the maintainer's local, Dutch-language instance must not ship,
so `publish.sh` does not copy this directory from a local setup — editing
TalkMate means editing it here, deliberately. The launcher
(`cli-tools/talkmate`) is likewise hand-maintained and deliberately absent
from `.publish-allowlist`: a local launcher points at the maintainer's own
instance, while the shipped launcher resolves `talkmate-app/` relative to
itself. The publish gates (PII and English-only) still cover everything
through `cli-tools/` in `SYNC_DIRS`.

## Platform and best usage

The TalkMate works best on a Chromebook or on a computer with the ChromeOS operating system. The system's local speech service is built in there. The browser can use this service for fast speech recognition.

On other systems, such as Linux or Crostini, speech recognition works less well or not at all. Those systems lack the local ChromeOS service. The cloud version depends on Google API keys that are not standard in every browser.

You do have alternatives. Open source tools such as Vosk, Whisper and Nerd Dictation can run locally on your own computer. They work offline and without an internet connection.

## Chromebook guide

On a Chromebook, do this:

One. Open the terminal. Type `cli-tools/talkmate` and press enter. Or type `python3 cli-tools/talkmate-app/server.py`. The opencode CLI must be on your path.

Two. Open Chrome on Chrome OS. Go to the address `127.0.0.1:8918`. Do not use the Chrome browser inside Crostini. Click the `Speak` button. Grant access to the microphone. You can now speak.
