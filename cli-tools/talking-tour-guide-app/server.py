#!/usr/bin/env python3
"""Talking tour-guide — a voice-narrated browser tour, local and dependency-free.

Serves a small page (index.html) that reads a tour aloud through the
browser's built-in speechSynthesis voices, and at every stop lets the real
browser tab in the `browse` CLI session "talking-tour-guide-hf" navigate along to the
current stop. The bundled tour walks through Hugging Face; define your own
by editing BASE and STEPS below (only STEPS paths can be navigated to).

No text-to-speech API is involved: voices belong to the browser itself, so
there is no generation cost and no usage ceiling. Python 3 standard library
only — nothing to install.

Start:  ./talking-tour-guide            (from cli-tools/, or run this file directly)
Open:   http://127.0.0.1:8917/   (override the port with PORT=...)
"""
import json, os, subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
SESSION = "talking-tour-guide-hf"
BASE = "https://huggingface.co"

STEPS = [
    {"path": "/", "title": "Home",
     "say": "Welcome to Hugging Face. Look at your other tab, in the talking-tour-guide-hf group. "
            "This is your home page: a living feed of new models from creators you follow. "
            "At the top you see the search bar, and below it the buttons Models, Datasets, Spaces, Papers and Collections. "
            "We will walk through them one by one, and I will talk you through it.",
     "look": "Feed with trending releases; navigation at the top."},
    {"path": "/models", "title": "Models",
     "say": "This is the heart of Hugging Face: the models. There are more than 3.3 million of them. "
            "You can filter by task, such as generating text or making images, and sort by trending. "
            "For every model you see its size in billions of parameters, for example 57B, "
            "how often it was downloaded, and how many likes it has. "
            "At the top right now is Qwen, a model that understands both text and images.",
     "look": "Model counter, filters on the left, trending list with sizes such as 57B."},
    {"path": "/datasets", "title": "Datasets",
     "say": "Models do not learn from nothing. Here are the datasets: over a million collections "
            "to train and test models with. Some are benchmarks, yardsticks for how capable a model really is. "
            "For many datasets you can browse the rows right in your browser, in the viewer, without downloading anything.",
     "look": "Dataset counter; many cards have a Viewer button."},
    {"path": "/spaces", "title": "Spaces",
     "say": "Spaces are the most fun part: this is the app store of the AI world. "
            "Anyone can put a small web application here that runs on a model. "
            "So not theory, but real demos: generating images, making video, translating text, cloning voices. "
            "You open a Space and you try the model immediately, right in your browser.",
     "look": "Categories such as Image Generation and Chatbots; Spaces of the week."},
    {"path": "/papers", "title": "Papers",
     "say": "Hugging Face also follows the research closely. On the Papers page you find the newest AI research papers every day, "
            "selected by the research community itself. When a paper belongs to a model, "
            "you can usually find that model right after under Models.",
     "look": "Daily Papers with titles and votes from the community."},
    {"path": "/collections", "title": "Collections",
     "say": "With so much on offer you sometimes need a guide. Collections are bundled lists, made by creators or by the community. "
            "Here you find a bundle around the Qwen model we saw earlier, complete with all its variants. "
            "Think of them as playlists, but for AI models.",
     "look": "Trending collections this week, for example Qwen4."},
    {"path": "/Qwen/Qwen4-35B-A3B", "title": "One model up close",
     "say": "Finally, one model up close: Qwen Qwen4 35B. "
            "At the top you see the maker's name, the like count and the follower count. "
            "The Model card tab explains what the model can do, Files holds the actual weights, "
            "and Community is where people discuss it. With the Deploy or Use this model button you can run it yourself, "
            "locally or in the cloud. That concludes the tour. So, where shall we dive deeper?",
     "look": "Tabs Model card / Files / Community, and the Deploy and Use this model buttons."},
]

ALLOWED = {s["path"] for s in STEPS}

def browse_goto(path: str) -> str:
    if path not in ALLOWED:
        raise ValueError(f"path not allowed: {path}")
    code = ("await page.goto(%s); await page.waitForTimeout(1800); "
            "return {url: page.url(), title: await page.title()}") % json.dumps(BASE + path)
    out = subprocess.run(["browse", "execute", "--session", SESSION, code],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError((out.stdout + out.stderr)[:600])
    return (out.stdout + out.stderr)[:600]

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
        elif self.path == "/api/steps":
            self._json({"steps": STEPS, "session": SESSION})
        elif self.path == "/api/status":
            try:
                out = subprocess.run(["browse", "status"], capture_output=True, text=True, timeout=15)
                ok = "Extension: connected" in (out.stdout + out.stderr)
                self._json({"browseConnected": ok, "detail": (out.stdout + out.stderr)[:800]})
            except Exception as e:
                self._json({"browseConnected": False, "detail": str(e)}, 200)
        else:
            self._json({"error": "not found"}, 404)
    def do_POST(self):
        if self.path != "/api/go":
            return self._json({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n) or b"{}")
        idx = data.get("index")
        if not isinstance(idx, int) or not (0 <= idx < len(STEPS)):
            return self._json({"error": "invalid index"}, 400)
        try:
            detail = browse_goto(STEPS[idx]["path"])
            self._json({"ok": True, "index": idx, "path": STEPS[idx]["path"], "detail": detail})
        except Exception as e:
            self._json({"ok": False, "index": idx, "error": str(e)}, 502)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8917"))
    print(f"Talking tour-guide: http://127.0.0.1:{port}/  (browse session '{SESSION}')")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
