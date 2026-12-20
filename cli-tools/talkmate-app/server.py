#!/usr/bin/env python3
"""TalkMate — speak with your agent, local and stdlib only.

Serves a page (index.html) for a Chromium-family browser: the microphone is
captured with Chrome's Web Speech recognition (no API key, no speech-to-text
cost), the transcript goes as a prompt into one fixed TalkMate session on the
running OpenCode serve service, and the reply comes back as text; the page
reads it aloud with Chrome's speechSynthesis (chunked, see the page script).

How a turn works: POST /api/chat only starts the turn (202) and returns at
once. The prompt is posted to the serve service, which answers
asynchronously, so the server polls the session messages until the turn is
really finished (an `idle` message, see ask_opencode) and exposes progress
(tool use, streaming text, provider retries, stalls) at /api/chat/status.
The page polls that endpoint — a long turn never hangs on one open HTTP
connection, and reloading the page mid-turn simply resumes polling.
`opencode run` remains only as a fallback when the service is unreachable
before anything was sent.

Extras: a context meter from the session export, a history view, and
server-side slash commands (/help /context /new /compact).

Binds to 127.0.0.1 only. Start: python3 server.py (port from PORT, default 8918).
The `opencode` CLI must be on your PATH.
"""
import json, os, queue, re, secrets, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
STATE_FILE = Path(os.environ.get("TALKMATE_STATE_FILE", HERE / "session.txt"))
# Context-window limit of the model behind the session; override with
# TALKMATE_CONTEXT_LIMIT when your model differs.
CONTEXT_LIMIT = int(os.environ.get("TALKMATE_CONTEXT_LIMIT", "1048576"))
LOCK = threading.RLock()
STATE_LOCK = threading.Lock()  # only for busy/result transitions, never held during a run
ANSI = re.compile(r"\x1b\[[0-9;]*m")

def _initial_session() -> str:
    if os.environ.get("TALKMATE_SESSION"):
        return os.environ["TALKMATE_SESSION"]
    try:
        s = STATE_FILE.read_text(encoding="utf-8").strip()
        if s.startswith("ses"):
            return s
    except Exception:
        pass
    return "ses_talkmate0001"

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
    return "ses_talkmate" + secrets.token_hex(3)

# Model choice (provider/model, optionally with #variant): empty means the
# session/config default. The saved choice in model.txt (next to this
# server, via TALKMATE_MODEL_FILE) is the owner; TALKMATE_MODEL is only an
# initial fallback when no file exists yet — an env value must never
# override a choice the user saved in the page.
MODEL_FILE = Path(os.environ.get("TALKMATE_MODEL_FILE", HERE / "model.txt"))
RECENT_FILE = Path.home() / ".local/state/opencode/model.json"

def _initial_model() -> str:
    try:
        m = MODEL_FILE.read_text(encoding="utf-8").strip()
        if "/" in m:
            return m
    except Exception:
        pass
    return (os.environ.get("TALKMATE_MODEL") or "").strip()

MODEL = _initial_model()
_MODELS_CACHE = {"ts": 0.0, "groups": {}}

def _is_free(m: str) -> bool:
    return m.endswith((":free", "-free", "/free"))

def list_models(force=False):
    """`opencode models`: only providers with stored auth, grouped.
    Free models first; then provider groups; plus a Recent group like the
    TUI (recently used from model.json, limited to ids in the actual
    CLI list — the TUI does not show orphaned recent ids either)."""
    nu = time.time()
    if not force and _MODELS_CACHE["groups"] and nu - _MODELS_CACHE["ts"] < 300:
        return _MODELS_CACHE["groups"]
    out = subprocess.run(["opencode", "models"], capture_output=True,
                         text=True, timeout=60, cwd=str(Path.home()))
    groups = {}
    free = []
    for line in out.stdout.splitlines():
        m = line.strip()
        if "/" not in m or m.startswith("-"):
            continue
        if _is_free(m):
            free.append(m)
        else:
            groups.setdefault(m.split("/", 1)[0], []).append(m)
    recent_ids = []
    try:
        state = json.loads(RECENT_FILE.read_text(encoding="utf-8"))
        recent_ids = [f"{r['providerID']}/{r['modelID']}"
                      for r in state.get("recent", [])]
    except Exception:
        recent_ids = []
    known = set(free) | {m for g in groups.values() for m in g}
    recent_group = [r for r in recent_ids if r in known]
    if free:
        free.sort(key=lambda m: (m.split("/", 1)[0], m))
        groups = {f"★ Free ({len(free)})": free, **groups}
    if recent_group:
        groups = {**groups, f"↺ Recent ({len(recent_group)})": recent_group}
        ordered = {}
        for k in list(groups):
            if k.startswith("↺"):
                ordered[k] = groups[k]
        for k in list(groups):
            if k.startswith("★"):
                ordered[k] = groups[k]
        for k in list(groups):
            if k not in ordered:
                ordered[k] = groups[k]
        groups = ordered
    if groups:
        _MODELS_CACHE.update(ts=nu, groups=groups)
    return groups

def set_model(new_id: str) -> str:
    global MODEL
    new_id = (new_id or "").strip()
    if new_id:
        flat = [m for g in list_models().values() for m in g]
        if new_id not in flat:
            raise ValueError(f"unknown model: {new_id}")
    MODEL = new_id
    try:
        if new_id:
            MODEL_FILE.write_text(new_id + "\n", encoding="utf-8")
        elif MODEL_FILE.exists():
            MODEL_FILE.unlink()
    except Exception as e:
        print(f"warning: model choice not saved ({e})", flush=True)
    return MODEL

def _switch_model(session_id: str):
    if not MODEL:
        return
    rest, variant = (MODEL.split("#", 1) + [None])[:2] if "#" in MODEL else (MODEL, None)
    if "/" not in rest:
        return
    provider, model_id = rest.split("/", 1)
    body = {"model": {"id": model_id, "providerID": provider}}
    if variant:
        body["model"]["variant"] = variant
    api_call("POST", f"/api/session/{session_id}/model", data=body, timeout=30)

# Speakable-output style rules: single owner is the talkmate-output skill.
# We read the block between its markers fresh on every turn (no copy in this
# file, so no drift). Candidates, in order: $TALKMATE_RULES_FILE, a plain
# voice-style.txt next to this server, then the repo-layout skill file.
def _rules_candidates():
    env = os.environ.get("TALKMATE_RULES_FILE")
    if env:
        return [Path(env)]
    return [HERE / "voice-style.txt",
            HERE.parent.parent / "skills" / "talkmate-output" / "SKILL.md"]

def load_rules() -> str:
    for path in _rules_candidates():
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        m = re.search(r"<!-- talkmate-style:start -->(.*?)<!-- talkmate-style:end -->", text, re.S)
        return (m.group(1).strip() if m else text.strip())
    return ""

def clean_reply(raw: str) -> str:
    """`opencode run` first prints '> build · <model>' and a blank line."""
    lines = [ANSI.sub("", l) for l in raw.splitlines()]
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith(">")):
        lines.pop(0)
    return "\n".join(lines).strip()

# --- Progress of the running turn, for the page's thinking panel ---
STATE = {"busy": False, "started": 0.0, "activity": "", "events": [],
         "result": None, "error": None, "proc": None, "cancelled": False}

def _state_push(label: str):
    STATE["activity"] = label
    STATE["events"] = (STATE["events"] + [label])[-30:]

def _tool_label(part: dict) -> str:
    tool = part.get("tool") or part.get("name") or "tool"
    inp = ((part.get("state") or {}).get("input") or part.get("input") or {})
    names = {"read": "reading a file", "shell": "running a command",
             "edit": "editing a file", "write": "writing a file",
             "grep": "searching files", "glob": "finding files",
             "webfetch": "fetching a web page", "websearch": "searching the web",
             "task": "starting a subtask"}
    label = names.get(tool, f"using {tool}")
    if tool == "read" and inp.get("filePath"):
        label += ": " + Path(str(inp["filePath"])).name
    if tool == "shell" and inp.get("command"):
        label += ": " + str(inp["command"])[:60]
    return label

def _assistant_text(m: dict) -> str:
    parts = m.get("content") or m.get("parts") or []
    return "".join((p.get("text") or "") for p in parts
                   if isinstance(p, dict) and p.get("type") == "text").strip()

def _find_key(obj, key, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        if isinstance(obj.get(key), (str, int, float)):
            return obj[key]
        for v in obj.values():
            found = _find_key(v, key, depth + 1)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_key(v, key, depth + 1)
            if found is not None:
                return found
    return None

def _message_error(m: dict):
    """Human-readable provider error from an assistant message.

    The generic message ("Provider returned error") hides the real reason,
    which providers nest as a JSON string in response.body (metadata.raw for
    upstream overload, balance for quota). Translate type/status into one
    speakable explanation instead of surfacing the raw generic text.
    """
    err = m.get("error")
    if not isinstance(err, dict):
        return None
    data = err.get("data") if isinstance(err.get("data"), dict) else {}
    etype = data.get("type") or err.get("type") or ""
    status = data.get("status") or err.get("status") or ""
    message = data.get("message") or err.get("message") or ""
    retry_ms = err.get("retryAfterMs") or data.get("retryAfterMs")
    body = None
    for src in (data, err):
        resp = src.get("response") if isinstance(src.get("response"), dict) else {}
        raw_body = resp.get("body") or src.get("body")
        if isinstance(raw_body, str):
            try:
                body = json.loads(raw_body)
                break
            except Exception:
                pass
        elif isinstance(raw_body, dict):
            body = raw_body
            break
    raw = (_find_key(body, "raw") or "") if body else ""
    wait = f" Wait about {round(retry_ms / 60000)} minutes." if retry_ms else ""
    if etype == "provider.free-limit" or "Free usage limit" in message:
        return (f"Free limit reached for this model.{wait} "
                f"Connect a provider, or choose another model.")
    if status == 402 or etype == "provider.quota":
        return ("Out of credits with this provider (error 402). "
                "Add credit, or choose a free model.")
    if status == 429 or "rate-limit" in etype:
        model = raw.split(" is ")[0].strip() if " is " in raw else ""
        name = f" ({model})" if model else ""
        return (f"The free model{name} is temporarily overloaded upstream "
                f"(error 429). Try again shortly, or choose another model.")
    detail = message if message and message != "Provider returned error" else raw[:200]
    code = f" (error {status})" if status else ""
    return f"{detail or etype or 'unknown OpenCode error'}{code}"

def api_call(method: str, path: str, data=None, timeout=120) -> dict:
    """Call the running OpenCode server through its own CLI (auth is handled
    there; curling the service directly would need its token)."""
    cmd = ["opencode", "api", method, path]
    if data is not None:
        cmd += ["--data", json.dumps(data)]
    out = subprocess.run(cmd, capture_output=True, text=True,
                         timeout=timeout, cwd=str(Path.home()))
    txt = (out.stdout or "").strip()
    if out.returncode != 0:
        raise RuntimeError((out.stderr or txt or "api error")[:400])
    return json.loads(txt) if txt else {}

def _session_messages(session_id: str):
    out = api_call("GET", f"/api/session/{session_id}/message?limit=100",
                   timeout=30)
    msgs = out.get("data") or []
    return msgs if isinstance(msgs, list) else []

def _ensure_session(session_id: str):
    try:
        api_call("GET", f"/api/session/{session_id}", timeout=30)
        return
    except Exception:
        pass
    api_call("POST", "/api/session",
             data={"id": session_id, "title": "TalkMate"}, timeout=30)

def ask_opencode(text: str, session: str = None) -> str:
    """Turn via the running serve service: ensure the session, post the
    prompt (asynchronous — the reply is only an inbox receipt), then poll
    the session messages until the turn is really finished.

    A completed step whose content includes a tool part is NOT the final
    answer: the turn continues after it. The final answer is a completed
    text step without tool parts, returned only once the session reports
    `idle` for this turn. While waiting, surface what the service sees —
    provider retries, streaming text growth, and stalls — so a long wait
    is visible instead of silent. The `opencode run` CLI path remains only
    as a fallback when the service is unreachable before sending."""
    style_rules = load_rules()
    prompt = (f"[VOICE-MODE]\n{style_rules}\n\nUser says: {text}"
              if style_rules else text)
    session_id = session or SESSION
    with LOCK:  # one session: never run turns in parallel
        STATE.update(activity="The agent is thinking…", events=[])
        try:
            _ensure_session(session_id)
            _switch_model(session_id)
            before_ids = {m.get("id") for m in _session_messages(session_id)}
        except Exception:
            return _ask_via_run_cli(text, session)
        t0_ms = time.time() * 1000 - 5000
        api_call("POST", f"/api/session/{session_id}/prompt",
                 data={"text": prompt}, timeout=60)
        deadline = time.time() + 600
        # Progress tracking so waiting/retrying is visible in the page.
        last_len, last_growth, last_attempt = -1, time.time(), None
        progress_seen, stall_reported, wait_reported = False, False, False
        reply = any_text = ""
        while time.time() < deadline:
            if STATE.get("cancelled"):
                raise RuntimeError("interrupted by user")
            try:
                msgs = _session_messages(session_id)
            except Exception:
                msgs = []
            reply = ""      # final candidate: completed text without tool parts
            any_text = ""   # newest completed text incl. intermediate steps
            reply_at = any_at = 0
            idle_seen = False
            for m in msgs:
                if m.get("id") in before_ids:
                    continue
                if (m.get("time") or {}).get("created", 0) < t0_ms:
                    continue
                if m.get("type") == "idle":
                    idle_seen = True
                    continue
                if m.get("type") != "assistant":
                    continue
                err = _message_error(m)
                if err:
                    raise RuntimeError(f"OpenCode error: {err}")
                created = (m.get("time") or {}).get("created", 0)
                # Provider retry on the assistant message itself (the same
                # field the TUI shows): one event per new attempt.
                retry = m.get("retry") if isinstance(m.get("retry"), dict) else {}
                if retry and retry.get("attempt") != last_attempt:
                    last_attempt = retry.get("attempt")
                    detail = _message_error({"error": retry.get("error")}) or ""
                    _state_push(f"Provider retrying (attempt {last_attempt})…"
                                + (f" {detail[:117].rsplit(' ', 1)[0]}…"
                                   if len(detail) > 120 else
                                   (f" {detail}" if detail else "")))
                parts = m.get("content") or m.get("parts") or []
                for p in reversed(parts):
                    if isinstance(p, dict) and p.get("type") == "tool":
                        _state_push(_tool_label(p))
                        break
                t = _assistant_text(m)
                if t and (m.get("time") or {}).get("completed"):
                    last_growth, stall_reported = time.time(), False
                    # The API list is newest-first: keep the newest by created.
                    if created >= any_at:
                        any_text, any_at = t, created
                    if (not any(isinstance(p, dict) and p.get("type") == "tool"
                                for p in parts) and created >= reply_at):
                        reply, reply_at = t, created
                elif t:
                    # Running step: growing text is progress — show it in the
                    # activity field without flooding the event list.
                    if len(t) != last_len:
                        if stall_reported:
                            STATE["events"] = [e for e in STATE["events"]
                                               if "not responding" not in e]
                        last_len, last_growth, stall_reported = len(t), time.time(), False
                    STATE["activity"] = f"Provider is responding… ({len(t)} characters)"
                    wait_reported = False
                    if not progress_seen:
                        progress_seen = True
                        STATE["events"] = [e for e in STATE["events"]
                                           if "No sign from the provider" not in e]
                        _state_push("Provider is responding (first text in)…")
            if (not progress_seen and not wait_reported
                    and time.time() - last_growth > 20):
                wait_reported = True
                _state_push("No sign from the provider yet (waiting 20 seconds)…")
            if not stall_reported and time.time() - last_growth > 90:
                stall_reported = True
                _state_push("Provider not responding "
                            "(no progress for 90 seconds)…")
            if idle_seen:
                final = reply or any_text
                if final:
                    return clean_reply(final)
                raise RuntimeError("OpenCode gave no reply (session idle)")
            time.sleep(2)
        final = reply or any_text
        if final:
            return clean_reply(final)
        # Interrupt the server-side turn too: merely stopping the polling
        # would leave a streaming loop running, and the next prompt sent to
        # the busy session would never land as a user message.
        try:
            api_call("POST", f"/api/session/{session_id}/interrupt",
                     data={}, timeout=30)
        except Exception:
            pass
        raise RuntimeError("timed out after 600 seconds")

def _ask_via_run_cli(text: str, session: str = None) -> str:
    """Fallback path: a fresh `opencode run` per turn (events feed STATE,
    the reply is the text of the last step). Note this route can fall on a
    different free-quota pool than the serve service."""
    style_rules = load_rules()
    prompt = (f"[VOICE-MODE]\n{style_rules}\n\nUser says: {text}"
              if style_rules else text)
    kandidaten = []
    with LOCK:  # one session: never run turns in parallel
        STATE.update(activity="The agent is thinking…", events=[])
        proc = None
        cmd = ["opencode", "run", "--format", "json"]
        if MODEL:
            cmd += ["--model", MODEL]
        cmd += ["--session", session or SESSION, "--title", "TalkMate", prompt]
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, bufsize=1, cwd=str(Path.home()))
            with STATE_LOCK:
                STATE["proc"] = proc
            q = queue.Queue()
            def reader():
                try:
                    for line in proc.stdout:
                        q.put(line)
                finally:
                    q.put(None)
            threading.Thread(target=reader, daemon=True).start()
            deadline = time.time() + 600
            while True:
                try:
                    line = q.get(timeout=5)
                except queue.Empty:
                    if time.time() > deadline:
                        proc.kill()
                        raise RuntimeError("timed out after 600 seconds")
                    continue
                if line is None:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                part = e.get("part") or {}
                if e.get("type") == "tool_use":
                    kandidaten = []
                    _state_push(_tool_label(part))
                elif e.get("type") == "text":
                    txt = part.get("text") or ""
                    if txt:
                        kandidaten.append(txt)
                        _state_push(txt.strip()[:90])
                elif e.get("type") == "error":
                    # Surface the provider error directly instead of a
                    # meaningless exit code afterwards.
                    msg = (_message_error({"error": e.get("error")})
                           or "unknown OpenCode error")
                    raise RuntimeError(f"OpenCode error: {msg}")
                elif e.get("type") == "step_start":
                    _state_push("The agent is thinking…")
            proc.wait(timeout=30)
        except Exception:
            raise
    reply = clean_reply("".join(kandidaten))
    if not reply:
        rc = proc.returncode if proc else -1
        raise RuntimeError(f"OpenCode gave no reply (exit {rc})")
    return reply

def run_chat_background(text: str):
    """Run in a thread; the HTTP request does not stay open (a long run on
    one open connection surfaced as 'Failed to fetch' while the work had
    actually finished server-side)."""
    def doel():
        try:
            res = handle_command(text) if text.startswith("/") else ask_opencode(text)
            with STATE_LOCK:
                STATE["result"] = res
        except Exception as e:
            with STATE_LOCK:
                STATE["error"] = "Interrupted by you." if STATE.get("cancelled") else str(e)
        finally:
            with STATE_LOCK:
                STATE["busy"] = False
                STATE["proc"] = None
    threading.Thread(target=doel, daemon=True).start()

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
        return ("These are the TalkMate commands. Type them in the box and send them; speaking does not work, "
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
        elif self.path == "/api/chat/status":
            elapsed = round(time.time() - STATE["started"]) if STATE["busy"] else 0
            self._json({"busy": STATE["busy"], "elapsed": elapsed,
                        "started": STATE["started"],
                        "activity": STATE["activity"],
                        "events": STATE["events"][-6:], "session": SESSION,
                        "result": STATE.get("result"),
                        "error": STATE.get("error")})
        elif self.path == "/api/sessions":
            try:
                out = api_call("GET", "/api/session", timeout=30)
                items = out.get("data") or []
                sessions = []
                for s in items:
                    if not isinstance(s, dict) or s.get("parentID"):
                        continue
                    mdl = s.get("model") or {}
                    model_id = mdl.get("id") or ""
                    if mdl.get("providerID") and model_id:
                        model_id = f"{mdl['providerID']}/{model_id}"
                    sessions.append({
                        "id": s.get("id") or "",
                        "title": (s.get("title") or "Untitled").strip(),
                        "updated": ((s.get("time") or {}).get("updated") or 0),
                        "model": model_id or None,
                        "current": (s.get("id") == SESSION),
                    })
                sessions.sort(key=lambda x: x["updated"], reverse=True)
                self._json({"ok": True, "sessions": sessions[:30],
                            "session": SESSION})
            except Exception as e:
                self._json({"ok": False, "error": str(e), "sessions": []}, 502)
        elif self.path == "/api/models":
            try:
                groups = list_models()
                self._json({"ok": True, "models": groups, "current": MODEL or None,
                            "session": SESSION})
            except Exception as e:
                self._json({"ok": False, "error": str(e)}, 502)
        elif self.path == "/api/status":
            try:
                out = subprocess.run(["opencode", "--version"],
                                     capture_output=True, text=True, timeout=15)
                self._json({"opencode": (out.stdout + out.stderr).strip()[:200],
                            "session": SESSION, "contextLimit": CONTEXT_LIMIT,
                            "model": MODEL or None})
            except Exception as e:
                self._json({"opencode": None, "error": str(e), "session": SESSION}, 200)
        else:
            self._json({"error": "not found"}, 404)
    def do_POST(self):
        if self.path == "/api/chat/cancel":
            with STATE_LOCK:
                was_busy = bool(STATE["busy"])
                if was_busy:
                    STATE["cancelled"] = True
                proc = STATE.get("proc")
            if was_busy:
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                else:
                    def _interrupt():
                        try:
                            api_call("POST", f"/api/session/{SESSION}/interrupt",
                                     data={}, timeout=30)
                        except Exception:
                            pass
                    threading.Thread(target=_interrupt, daemon=True).start()
            return self._json({"ok": True, "cancelled": was_busy})
        if self.path == "/api/model":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._json({"error": "no valid JSON"}, 400)
            try:
                chosen = set_model(data.get("model") or "")
            except ValueError as e:
                return self._json({"ok": False, "error": str(e)}, 400)
            except Exception as e:
                return self._json({"ok": False, "error": str(e)}, 502)
            return self._json({"ok": True, "model": chosen or None})
        if self.path == "/api/session":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._json({"error": "no valid JSON"}, 400)
            sid = (data.get("session") or data.get("id") or "").strip()
            if not sid or not re.fullmatch(r"ses[0-9A-Za-z_-]+", sid):
                return self._json(
                    {"ok": False, "error": "no valid session id"}, 400)
            with STATE_LOCK:
                if STATE["busy"]:
                    return self._json(
                        {"ok": False,
                         "error": "The agent is still busy with a previous turn"}, 409)
            try:
                out = api_call("GET", f"/api/session/{sid}", timeout=30)
            except Exception:
                return self._json(
                    {"ok": False, "error": "session not found"}, 404)
            sess = out.get("data") if isinstance(out.get("data"), dict) else out
            mdl = (sess.get("model") or {}) if isinstance(sess, dict) else {}
            model_id = mdl.get("id") or ""
            if mdl.get("providerID") and model_id:
                model_id = f"{mdl['providerID']}/{model_id}"
            was_override = bool(MODEL)
            set_session(sid)
            # Keep the adopted session's model: clear the TalkMate model
            # override so _switch_model forces nothing unless picked here.
            if was_override:
                set_model("")
            with STATE_LOCK:
                STATE["result"] = None
                STATE["error"] = None
            return self._json({"ok": True, "session": sid,
                                "title": (sess.get("title") if isinstance(sess, dict) else None),
                                "model": model_id or None,
                                "modelReset": was_override})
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
        with STATE_LOCK:
            if STATE["busy"]:
                return self._json({"ok": False,
                                   "error": "The agent is still busy with a previous turn"}, 409)
            STATE.update(busy=True, started=time.time(), result=None, error=None,
                         activity="The agent is thinking…", events=[], cancelled=False, proc=None)
        run_chat_background(text)
        self._json({"ok": True, "started": True}, 202)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8918"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"TalkMate: http://127.0.0.1:{port}/  (OpenCode session '{SESSION}')", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
