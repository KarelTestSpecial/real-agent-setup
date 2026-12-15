#!/usr/bin/env python3
"""Praatbox — speak with your agent, local and stdlib only.

Serves a page (index.html) for a Chromium-family browser: the microphone is
captured with Chrome's Web Speech recognition (no API key, no speech-to-text
cost), the transcript goes as a prompt to `opencode run` in a fixed Praatbox
session, and the reply comes back as text; the page reads it aloud with
Chrome's speechSynthesis (chunked, see the page script).

Extras: a context meter from the session export, a history view, and
server-side slash commands (/help /context /new /compact) — in `opencode run`
mode slash commands would otherwise be seen as plain text.

Binds to 127.0.0.1 only. Start: python3 server.py (port from PORT, default 8918)
"""
import json, os, re, secrets, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
STATE_FILE = Path(os.environ.get("PRAATBOX_STATE_FILE", HERE / "session.txt"))
# Context-window limit of the model behind the session; override with
# PRAATBOX_CONTEXT_LIMIT when your model differs.
CONTEXT_LIMIT = int(os.environ.get("PRAATBOX_CONTEXT_LIMIT", "1048576"))
LOCK = threading.RLock()
STATE_LOCK = threading.Lock()  # guards the cancel target below, never held during a run
STATE = {"proc": None, "cancelled": False}
ANSI = re.compile(r"\x1b\[[0-9;]*m")

def _initial_session() -> str:
    if os.environ.get("PRAATBOX_SESSION"):
        return os.environ["PRAATBOX_SESSION"]
    try:
        s = STATE_FILE.read_text(encoding="utf-8").strip()
        if s.startswith("ses"):
            return s
    except Exception:
        pass
    return "ses_praatbox0001"

SESSION = _initial_session()

def set_session(new_id: str) -> str:
    global SESSION
    with LOCK:
        SESSION = new_id
        try:
            STATE_FILE.write_text(new_id + "\n", encoding="utf-8")
        except Exception as e:
            print(f"warning: session not saved ({e})")
    return SESSION

def new_session_id() -> str:
    return "ses_praatbox" + secrets.token_hex(3)

# Speakable-output style rules: single owner is the praatbox-output skill.
# We read the block between its markers fresh on every turn (no copy in this
# file, so no drift). Candidates, in order: $PRAATBOX_RULES_FILE, a plain
# voice-style.txt next to this server, then the repo-layout skill file.
def _rules_candidates():
    env = os.environ.get("PRAATBOX_RULES_FILE")
    if env:
        return [Path(env)]
    return [HERE / "voice-style.txt",
            HERE.parent.parent / "skills" / "praatbox-output" / "SKILL.md"]

def load_rules() -> str:
    for path in _rules_candidates():
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        m = re.search(r"<!-- praatbox-style:start -->(.*?)<!-- praatbox-style:end -->", text, re.S)
        return (m.group(1).strip() if m else text.strip())
    return ""

def clean_reply(raw: str) -> str:
    """`opencode run` first prints '> build · <model>' and a blank line."""
    lines = [ANSI.sub("", l) for l in raw.splitlines()]
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith(">")):
        lines.pop(0)
    return "\n".join(lines).strip()

def ask_opencode(text: str, session: str = None) -> str:
    rules = load_rules()
    prompt = (f"[VOICE-MODE]\n{rules}\n\nUser says: {text}"
              if rules else text)
    with LOCK:  # one session: never run turns in parallel
        with STATE_LOCK:
            STATE["cancelled"] = False
        proc = subprocess.Popen(
            ["opencode", "run", "--session", session or SESSION,
             "--title", "Praatbox", prompt],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, cwd=str(Path.home()),
        )
        with STATE_LOCK:
            STATE["proc"] = proc
        try:
            out, err = proc.communicate(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise RuntimeError("timed out after 600 seconds")
        finally:
            with STATE_LOCK:
                if STATE.get("proc") is proc:
                    STATE["proc"] = None
    with STATE_LOCK:
        cancelled = bool(STATE.get("cancelled"))
        STATE["cancelled"] = False
    if cancelled:
        raise RuntimeError("Interrupted by you.")
    reply = clean_reply(out or "")
    if proc.returncode != 0 or not reply:
        raise RuntimeError(((err or "") or (out or "") or "empty reply")[:600])
    return reply

def clean_user_text(t: str) -> str:
    """The style prefix we add ourselves does not belong in the history view."""
    t = (t or "").strip()
    if t.startswith("[VOICE-MODE]") and "User says:" in t:
        return t.split("User says:", 1)[1].strip()
    return t

def load_session_data(session: str = None):
    """(turns, context info) from the official session export (single source).

    Context use = tokens of the last LLM step (input + cache + output +
    reasoning): the prompt size at the moment of the last call.
    """
    out = subprocess.run(["opencode", "session", "export", session or SESSION],
                         capture_output=True, text=True, timeout=60,
                         cwd=str(Path.home()))
    if out.returncode != 0:
        if "Session not found" in (out.stderr or ""):
            # Freshly rotated session does not exist in OpenCode yet (the first
            # real turn creates it): empty conversation, zero use.
            return [], {"used": 0, "limit": CONTEXT_LIMIT, "pct": 0,
                        "model": None}
        raise RuntimeError((out.stderr or "export failed")[:400])
    data = json.loads(out.stdout)
    turns, last_tokens, model = [], None, None
    for m in data.get("messages", []):
        typ = m.get("type")
        if typ == "user":
            text = clean_user_text(m.get("text") or "")
        elif typ == "assistant":
            text = "".join(p.get("text") or "" for p in (m.get("content") or [])
                           if p.get("type") == "text").strip()
            if m.get("tokens"):
                last_tokens = m["tokens"]; model = m.get("model")
        else:
            continue
        if not text:
            continue
        turns.append({"role": typ, "text": text[:6000],
                      "time": (m.get("time") or {}).get("created")})
    used = 0
    if last_tokens:
        cache = last_tokens.get("cache") or {}
        used = (last_tokens.get("input", 0) + cache.get("read", 0)
                + cache.get("write", 0) + last_tokens.get("output", 0)
                + last_tokens.get("reasoning", 0))
    ctx = {"used": used, "limit": CONTEXT_LIMIT,
           "pct": round(100 * used / CONTEXT_LIMIT, 1) if CONTEXT_LIMIT else 0,
           "model": (model or {}).get("id")}
    return turns, ctx

def fmt_num(n: int) -> str:
    return f"{n:,}"

def handle_command(text: str):
    """Handle slash commands locally (never send them to the model)."""
    parts = text.strip().split()
    cmd = parts[0].lower() if parts else ""
    if cmd == "/help":
        return ("These are the Praatbox commands. Type them in the box and send them; speaking does not work, "
                "because recognition produces no slash. "
                "The context command shows your current context use. "
                "The new command starts an empty conversation with a clean context. "
                "The compact command summarises this conversation into a new one, so the context shrinks while the thread survives. "
                "And the help command reads this explanation aloud.")
    if cmd == "/context":
        try:
            _, ctx = load_session_data()
        except Exception as e:
            return f"Could not read the context: {e}"
        return (f"Context use is roughly {fmt_num(ctx['used'])} of "
                f"{fmt_num(ctx['limit'])} tokens. That is {ctx['pct']} percent. "
                f"Model: {ctx['model'] or 'unknown'}.")
    if cmd == "/new":
        old = SESSION
        new_id = set_session(new_session_id())
        return (f"New conversation started. The context is empty. "
                f"I keep your old conversation in the TUI, under session {old}. "
                f"The new conversation has number {new_id}.")
    if cmd == "/compact":
        try:
            turns, ctx = load_session_data()
        except Exception as e:
            return f"Compact failed while loading the history: {e}"
        if not turns:
            return "There is no conversation to summarise yet. The context is already empty."
        transcript = "\n".join(
            ("User: " if t["role"] == "user" else "Assistant: ") + t["text"]
            for t in turns[-40:])[-12000:]
        new_id = set_session(new_session_id())
        try:
            summary = ask_opencode(
                "We are continuing an earlier conversation, but the context has grown too large. "
                "Here is the transcript of that earlier conversation:\n\n" + transcript +
                "\n\nSummarise it in at most 150 words, in speakable short sentences, "
                "so we can naturally continue the conversation afterwards. Give only the summary.",
                session=new_id)
        except Exception as e:
            return (f"Context reset to a new empty conversation, but making the summary failed: {e}. "
                    f"Your old conversation is still in the TUI under session {SESSION}.")
        return ("Context shrunk with a summary. This is the summary we continue with. "
                + summary)
    return ("Unknown command. Type help to hear the available commands, "
            "or just ask your question in plain language.")

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        elif self.path == "/api/history":
            try:
                turns, ctx = load_session_data()
                self._json({"ok": True, "turns": turns, "context": ctx,
                            "session": SESSION})
            except Exception as e:
                self._json({"ok": False, "error": str(e)}, 502)
        elif self.path == "/api/status":
            try:
                out = subprocess.run(["opencode", "--version"],
                                     capture_output=True, text=True, timeout=15)
                self._json({"opencode": (out.stdout + out.stderr).strip()[:200],
                            "session": SESSION, "contextLimit": CONTEXT_LIMIT})
            except Exception as e:
                self._json({"opencode": None, "error": str(e), "session": SESSION}, 200)
        else:
            self._json({"error": "not found"}, 404)
    def do_POST(self):
        if self.path == "/api/chat/cancel":
            with STATE_LOCK:
                proc = STATE.get("proc")
                was_running = bool(proc is not None and proc.poll() is None)
                if was_running:
                    STATE["cancelled"] = True
            if was_running:
                proc.terminate()
            return self._json({"ok": True, "cancelled": was_running})
        if self.path != "/api/chat":
            return self._json({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"error": "no valid JSON"}, 400)
        text = (data.get("text") or "").strip()
        if not text:
            return self._json({"error": "empty text"}, 400)
        if len(text) > 4000:
            text = text[:4000]
        try:
            if text.startswith("/"):
                self._json({"ok": True, "reply": handle_command(text), "command": True})
            else:
                self._json({"ok": True, "reply": ask_opencode(text)})
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 502)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8918"))
    print(f"Praatbox: http://127.0.0.1:{port}/  (OpenCode session '{SESSION}')")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
