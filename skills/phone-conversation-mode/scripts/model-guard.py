#!/usr/bin/env python3
"""Model guard — keep the session model free and available.

Runs without an LLM: only the local OpenCode HTTP API (`/api/model` and
`/api/session`). On every heartbeat the current model is compared with the
catalogue. If it has disappeared, `enabled: false`, `status != active`, or is no
longer free (`cost` > 0), the guard switches to the first free/active model from
`modellen.json` in the state directory.

This is NOT a 429 handler: a rate limit is a different problem (too many calls)
and is not "solved" with a model switch. The guard only checks whether the model
itself still exists and is free.

Logs: `model-guard.log` (on every status change) and one line in `hartslag.log`
per fallback. Nothing is sent.

Testable with PHONE_MODE_DIR=<dir with its own session.txt> — see SKILL.md.
"""
import datetime
import json
import os
import subprocess
import sys
import time

HOME = os.environ.get("HOME", "")
DIR = os.environ.get("PHONE_MODE_DIR", os.path.join(HOME, "scratch", "phone-conversation-mode"))
# Own prefix: a bare OPENCODE env var is used by some harnesses for unrelated flags.
OPENCODE = os.environ.get("PHONE_MODE_OPENCODE", os.path.join(HOME, ".opencode", "bin", "opencode"))
CONFIG = os.path.join(DIR, "modellen.json")
STATE = os.path.join(DIR, "model-guard.json")
MIN_INTERVAL = 60  # seconds; damping so the guard does not log every 90 s

DEFAULT_FALLBACK = [
    "opencode/hy4-flash-free",
    "opencode/mimo-v2.6-flash-free",
    "openrouter/baidu/ernie-5.5-flash-preview:free",
]


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def append(name, line):
    with open(os.path.join(DIR, name), "a", encoding="utf-8") as handle:
        handle.write("%s %s\n" % (stamp(), line))


def load(path, default):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def save(path, value):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def api(method, path, data=None):
    command = [OPENCODE, "api", method, path]
    if data is not None:
        command += ["-d", json.dumps(data, separators=(",", ":"))]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:300])
    payload = json.loads(result.stdout)
    if isinstance(payload, dict) and "_tag" in payload:
        raise RuntimeError(str(payload)[:300])
    return payload["data"]


def switch(sid, provider, model_id):
    command = [
        OPENCODE, "api", "session.switchModel",
        "--param", "sessionID=%s" % sid,
        "-d", json.dumps({"model": {"id": model_id, "providerID": provider}},
                         separators=(",", ":")),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:300])


def free_and_active(model):
    if not model.get("enabled", True) or model.get("status") != "active":
        return False
    for entry in model.get("cost") or []:
        for key in ("input", "output"):
            if float(entry.get(key, 0) or 0) != 0:
                return False
        cache = entry.get("cache") or {}
        for key in ("read", "write"):
            if float(cache.get(key, 0) or 0) != 0:
                return False
    return True


def main():
    sid_file = os.path.join(DIR, "session.txt")
    if not os.path.exists(sid_file):
        return 0
    with open(sid_file, encoding="utf-8") as handle:
        sid = handle.read().strip()
    if not sid:  # mode off — do nothing
        return 0

    state = load(STATE, {})
    now = time.time()
    if now - float(state.get("last", 0)) < MIN_INTERVAL:
        return 0
    state["last"] = now

    config = load(CONFIG, {})
    fallback = config.get("fallback") or DEFAULT_FALLBACK

    session = api("GET", "/api/session/%s" % sid)
    current = session["model"]
    cur_id, cur_provider = current["id"], current["providerID"]
    current_ref = "%s/%s" % (cur_provider, cur_id)

    index = {}
    for model in api("GET", "/api/model"):
        index[(model["providerID"], model["modelID"])] = model
        index[(model["providerID"], model["id"])] = model

    present = index.get((cur_provider, cur_id))
    if present is not None and free_and_active(present):
        if state.get("status") != "ok":
            append("model-guard.log", "OK %s — free and active" % current_ref)
        state.update(status="ok", model=current_ref)
        save(STATE, state)
        return 0

    reason = ("model no longer free/active" if present is not None
              else "model no longer in catalogue (removed)")
    chosen = None
    for reference in fallback:
        provider, _, model_id = reference.partition("/")
        if (provider, model_id) == (cur_provider, cur_id):
            continue
        candidate = index.get((provider, model_id))
        if candidate is not None and free_and_active(candidate):
            chosen = (provider, candidate["modelID"])
            break

    if chosen is None:
        message = "NO FREE FALLBACK — %s: %s" % (current_ref, reason)
        if state.get("status") != "none":
            append("model-guard.log", message)
            append("hartslag.log", "MODEL-GUARD: " + message)
        state["status"] = "none"
        save(STATE, state)
        return 1

    provider, model_id = chosen
    switch(sid, provider, model_id)
    verify = api("GET", "/api/session/%s" % sid)["model"]
    if verify["id"] != model_id or verify["providerID"] != provider:
        raise RuntimeError("switch not confirmed: %s/%s" % (verify["providerID"], verify["id"]))

    message = "FALLBACK %s -> %s/%s — %s" % (current_ref, provider, model_id, reason)
    append("model-guard.log", message)
    append("hartslag.log", "MODEL-GUARD: " + message)
    state.update(status="validated", model="%s/%s" % (provider, model_id))
    save(STATE, state)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # noqa: BLE001 — the heartbeat must not stall
        append("model-guard.log", "GUARD-ERROR: %s" % str(error).replace("\n", " ")[:250])
        sys.exit(1)