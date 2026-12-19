# Talking tour-guide

A voice-narrated browser tour, local and dependency-free. Talking tour-guide reads a tour
aloud through the browser's built-in `speechSynthesis` voices while the real
browser tab navigates along to every stop — you watch one tab, it talks from
the other. The bundled tour walks through Hugging Face; the same mechanism
fits any site-by-site walkthrough or guided interaction.

## Usage

1. Start the server: `cli-tools/talking-tour-guide` (or `python3 cli-tools/talking-tour-guide-app/server.py`).
   Python 3 standard library only — nothing to install. Port 8917 by default
   (`PORT=...` to override).
2. Open http://127.0.0.1:8917/ and create/open the tour tab: the server drives
   a tab through a `browse` CLI session named `talking-tour-guide-hf` (the browse CLI
   controls your existing Chromium-family browser through its extension).
3. Click **Start the tour** in the Talking tour-guide tab. That click matters twice: it
   starts stop one, and it is the user gesture browsers require before speech
   synthesis may talk — a page cannot start speaking on load.
4. Watch the `talking-tour-guide-hf` tab. With “automatically continue” ticked, Talking tour-guide
   advances by itself when it finishes speaking a stop.

## Make your own tour

Edit `BASE` and `STEPS` in `server.py`. Each step is a path on `BASE`, a title,
the text to speak (`say`), and a hint what to look at on screen (`look`).
Only paths listed in `STEPS` can be navigated to — the allowlist is the tour.

## Design notes (learned the hard way)

- **Voices load asynchronously.** `getVoices()` returns an empty list at first;
  fill the voice picker on `voiceschanged`, and prefer a sensible default
  (English variants first in this edition).
- **No autostart.** Speech needs a user gesture; one start click unlocks the
  whole tour, after which stops follow each other on their own.
- **No visibility gate.** The listener watches the tour tab, so the control
  tab is normally hidden. Never gate auto-advance on `visibilityState` —
  that exact check made an early version fall silent after the first stop.
- **Chunk long texts.** Long single utterances are known to stall after
  ~15 seconds in Chrome on some platforms; Talking tour-guide speaks in chunks of at
  most 180 characters, surfaces voice errors in the status line, and resumes
  a paused synthesis every few seconds.
- **No text-to-speech API.** Voices are the browser's own, so there is no
  generation cost, no key, and no usage ceiling to manage.

## Maintenance note

Talking tour-guide is hand-maintained in this repository, like `skills/`: the local
Dutch-language instance it was prototyped with must not ship, and `publish.sh`
does not copy this directory (`cli-tools/talking-tour-guide` is the launcher,
`cli-tools/talking-tour-guide-app/` holds the app). Editing Talking tour-guide means editing it here,
deliberately. The publish gates (PII and English-only) still cover it through
`cli-tools/` in `SYNC_DIRS`.
