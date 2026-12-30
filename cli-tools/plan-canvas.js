#!/usr/bin/env node
/**
 * plan-canvas.js — loopback-only interactive plan review for MACCHA.
 *
 * A single-file, zero-dependency Node tool (stdlib only). It renders a local
 * Markdown plan or HTML artifact in the browser, lets the user attach anchored
 * annotations and chat/verdict feedback, and hands that feedback to an agent as
 * JSON through a long-poll loop.
 *
 * Usage:
 *   plan-canvas open <artifact> [--no-browser] [--reopen]
 *   plan-canvas await <artifact> [--timeout=60000] [--peek]
 *   plan-canvas pending <artifact>
 *   plan-canvas reply <artifact> "<text>"
 *   plan-canvas end <artifact>
 *   plan-canvas sessions
 *   plan-canvas --serve          (internal: detached server)
 *
 * Environment:
 *   PLAN_CANVAS_PORT           loopback port (default 4517)
 *   PLAN_CANVAS_STATE_DIR      state directory (default ~/.config/maccha/plan-canvas)
 *   PLAN_CANVAS_IDLE_MS        idle self-shutdown (default 1800000)
 *   PLAN_CANVAS_AWAIT_TIMEOUT_MS  default await long-poll (default 60000)
 *   PLAN_CANVAS_NO_BROWSER=1   do not launch a browser on open
 *
 * Security: binds 127.0.0.1 only; validates Host and Origin on every request;
 * serves only registered session artifacts and sibling assets in the artifact's
 * own directory; never executes artifact content on the server.
 */
'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');
const { spawn } = require('child_process');

const VERSION = '0.1.0';
const CODE_HASH = crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex').slice(0, 12);
const APP = 'maccha-plan-canvas';
const HOST = '127.0.0.1';
const DEFAULT_PORT = Number(process.env.PLAN_CANVAS_PORT || 4517);
const IDLE_MS = Number(process.env.PLAN_CANVAS_IDLE_MS || 30 * 60 * 1000);
const DEFAULT_AWAIT_MS = Number(process.env.PLAN_CANVAS_AWAIT_TIMEOUT_MS || 60000);
const STATE_DIR = process.env.PLAN_CANVAS_STATE_DIR || path.join(os.homedir(), '.config', 'maccha', 'plan-canvas');
const SESSIONS_DIR = path.join(STATE_DIR, 'sessions');
const SERVER_FILE = path.join(STATE_DIR, 'server.json');
const KEY_RE = /^[a-f0-9]{12}$/;
const MAX_BODY = 1024 * 1024;

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------

function expandHome(p) {
  if (p === '~') return os.homedir();
  if (p.startsWith('~/')) return path.join(os.homedir(), p.slice(2));
  return p;
}

function ensureState() {
  fs.mkdirSync(SESSIONS_DIR, { recursive: true, mode: 0o700 });
  try { fs.chmodSync(STATE_DIR, 0o700); } catch (_) {}
  try { fs.chmodSync(SESSIONS_DIR, 0o700); } catch (_) {}
}

function readJson(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (_) { return fallback; }
}

function writeJsonAtomic(file, data) {
  const tmp = `${file}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), { mode: 0o600 });
  fs.renameSync(tmp, file);
}

function keyFor(realpath) {
  return crypto.createHash('sha256').update(realpath).digest('hex').slice(0, 12);
}

function uid() {
  return crypto.randomBytes(8).toString('hex');
}

function now() {
  return new Date().toISOString();
}

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function safeHref(href) {
  return /^(https?:\/\/|\/|\.\/|#)/i.test(href) ? href : '#';
}

function inlineMarkdown(text) {
  let s = escapeHtml(text);
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) =>
    `<a href="${escapeHtml(safeHref(href))}" target="_blank" rel="noopener noreferrer">${label}</a>`);
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  return s;
}

function anchorTag(tag, content, label, extraClass) {
  const cls = extraClass ? ` class="${extraClass}"` : '';
  const short = escapeHtml(String(label || '').replace(/\s+/g, ' ').trim().slice(0, 80));
  return `<${tag}${cls} data-anchor="a${anchorTag.seq++}" data-label="${short}">${content}</${tag}>`;
}

/** Minimal, safe Markdown renderer for plans: headings, tables, tasks, code, lists, quotes. */
function renderMarkdown(md) {
  anchorTag.seq = 1;
  const lines = String(md).replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) { i++; continue; }

    // Fenced code block
    const fence = line.match(/^\s*```\s*([\w-]*)/);
    if (fence) {
      const lang = fence[1] || '';
      const buf = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buf.push(lines[i++]);
      if (i < lines.length) i++;
      out.push(anchorTag('pre', `<code class="lang-${escapeHtml(lang)}">${escapeHtml(buf.join('\n'))}</code>`,
        `code (${lang || 'plain'})`, 'block code-block'));
      continue;
    }

    // Heading
    const heading = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (heading) {
      const level = heading[1].length;
      out.push(anchorTag(`h${level}`, inlineMarkdown(heading[2]), heading[2], 'block'));
      i++;
      continue;
    }

    // Horizontal rule
    if (/^\s*([-*_])\s*\1\s*\1[\s\1]*$/.test(line)) {
      out.push('<hr>');
      i++;
      continue;
    }

    // Table (header + separator)
    if (line.includes('|') && i + 1 < lines.length &&
        /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1]) && lines[i + 1].includes('-')) {
      const cells = row(line);
      const sep = row(lines[i + 1]);
      if (cells.length === sep.length) {
        const head = cells.map(c => `<th>${inlineMarkdown(c)}</th>`).join('');
        let body = '';
        i += 2;
        while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
          body += `<tr>${row(lines[i]).map(c => `<td>${inlineMarkdown(c)}</td>`).join('')}</tr>`;
          i++;
        }
        out.push(anchorTag('table', `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`,
          'table', 'block'));
        continue;
      }
    }

    // Blockquote
    if (/^\s*>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ''));
      out.push(anchorTag('blockquote', inlineMarkdown(buf.join(' ')), buf.join(' '), 'block'));
      continue;
    }

    // Lists (bullet, numbered, task)
    const bullet = /^\s*[-*+]\s+(.*)$/;
    const numbered = /^\s*\d+[.)]\s+(.*)$/;
    const isBullet = bullet.test(line);
    const isNumbered = !isBullet && numbered.test(line);
    if (isBullet || isNumbered) {
      const re = isBullet ? bullet : numbered;
      const tag = isBullet ? 'ul' : 'ol';
      const items = [];
      while (i < lines.length) {
        const m = lines[i].match(re);
        if (!m) break;
        let text = m[1];
        const task = text.match(/^\[([ xX])\]\s+(.*)$/);
        if (task) {
          const checked = task[1].toLowerCase() === 'x' ? ' checked' : '';
          items.push(anchorTag('li', `<input type="checkbox" disabled${checked}> <span>${inlineMarkdown(task[2])}</span>`,
            task[2], 'task'));
        } else {
          items.push(anchorTag('li', inlineMarkdown(text), text, ''));
        }
        i++;
      }
      out.push(`<${tag} class="block-list">${items.join('')}</${tag}>`);
      continue;
    }

    // Paragraph
    const buf = [];
    while (i < lines.length && lines[i].trim() &&
           !/^\s*```/.test(lines[i]) && !/^#{1,6}\s/.test(lines[i]) &&
           !/^\s*>/.test(lines[i]) && !bullet.test(lines[i]) && !numbered.test(lines[i]) &&
           !(lines[i].includes('|') && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1]))) {
      buf.push(lines[i++]);
    }
    const text = buf.join(' ');
    out.push(anchorTag('p', inlineMarkdown(text), text, 'block'));
  }

  return out.join('\n');
}

function row(line) {
  let s = line.trim();
  if (s.startsWith('|')) s = s.slice(1);
  if (s.endsWith('|')) s = s.slice(0, -1);
  return s.split('|').map(c => c.trim());
}

// ---------------------------------------------------------------------------
// Browser assets (external same-origin CSS + JS; no inline scripts)
// ---------------------------------------------------------------------------

const STYLE_CSS = `
:root { --bg:#12151c; --panel:#1b2029; --line:#2d3543; --fg:#e6eaf2; --muted:#9aa5b8; --accent:#6885e8; --ok:#4ec98b; --warn:#e8a34e; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.6 system-ui,-apple-system,sans-serif; display:flex; height:100vh; overflow:hidden; }
#main { flex:1; overflow:auto; padding:28px 36px 80px; }
#artifact { max-width:820px; margin:0 auto; }
#artifact [data-anchor] { cursor:pointer; border-radius:4px; transition:background .12s; }
#artifact [data-anchor]:hover { background:rgba(104,133,232,.10); outline:1px dashed rgba(104,133,232,.45); }
#artifact [data-anchor].selected { background:rgba(104,133,232,.20); outline:2px solid var(--accent); }
#artifact h1,#artifact h2,#artifact h3 { line-height:1.25; margin:1.4em 0 .55em; }
#artifact h1 { border-bottom:1px solid var(--line); padding-bottom:.3em; }
#artifact pre { background:var(--panel); border:1px solid var(--line); padding:14px 16px; overflow:auto; }
#artifact code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.9em; }
#artifact :not(pre) > code { background:var(--panel); padding:1px 5px; border-radius:3px; }
#artifact table { border-collapse:collapse; width:100%; margin:1em 0; }
#artifact th,#artifact td { border:1px solid var(--line); padding:8px 11px; text-align:left; }
#artifact th { background:var(--panel); }
#artifact blockquote { border-left:3px solid var(--accent); margin:1em 0; padding:.2em 1em; color:var(--muted); }
#artifact a { color:var(--accent); }
#rail { width:360px; border-left:1px solid var(--line); background:var(--panel); display:flex; flex-direction:column; }
#rail header { padding:14px 16px; border-bottom:1px solid var(--line); }
#rail h2 { margin:0 0 4px; font-size:15px; }
#status { color:var(--muted); font-size:12px; }
#feed { flex:1; overflow:auto; padding:14px 16px; }
.msg { border:1px solid var(--line); border-radius:6px; padding:9px 11px; margin-bottom:9px; background:rgba(255,255,255,.02); }
.msg .meta { font-size:11px; color:var(--muted); margin-bottom:4px; display:flex; justify-content:space-between; }
.msg .body { white-space:pre-wrap; word-break:break-word; }
.msg.annotation { border-left:3px solid var(--warn); }
.msg.verdict.approved { border-left:3px solid var(--ok); }
.msg.verdict.changes_requested { border-left:3px solid var(--warn); }
.msg.agent { border-left:3px solid var(--accent); }
blockquote.quote { margin:6px 0; padding:2px 8px; border-left:2px solid var(--line); color:var(--muted); font-size:12px; }
.form { border-top:1px solid var(--line); padding:12px 16px; }
textarea,input[type=text] { width:100%; background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:5px; padding:8px 10px; font:inherit; }
textarea { resize:vertical; min-height:62px; }
button { border:1px solid var(--line); background:var(--bg); color:var(--fg); border-radius:5px; padding:7px 11px; cursor:pointer; font:inherit; }
button:hover:not(:disabled) { border-color:var(--accent); }
button:disabled { opacity:.45; cursor:not-allowed; }
button.primary { background:var(--accent); border-color:var(--accent); color:#fff; }
button.approve { background:var(--ok); border-color:var(--ok); color:#0b1c14; font-weight:600; }
.row { display:flex; gap:8px; margin-top:8px; }
.row > * { flex:1; }
#composer { display:none; background:rgba(104,133,232,.08); }
#ended-banner { display:none; padding:10px 16px; background:rgba(78,201,139,.12); border-bottom:1px solid var(--ok); font-size:13px; }
`;

const SDK_JS = `
(function () {
  var key = document.body.getAttribute('data-session-key');
  var api = '/api/session/' + key;
  var selected = null;

  function post(url, data) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}) })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function selectorOf(node) {
    var parts = [];
    var cur = node;
    while (cur && cur.id !== 'artifact' && parts.length < 6) {
      var tag = cur.tagName.toLowerCase();
      var sib = 0, n = cur.previousElementSibling;
      while (n) { if (n.tagName === cur.tagName) sib++; n = n.previousElementSibling; }
      parts.unshift(tag + ':nth-of-type(' + (sib + 1) + ')');
      cur = cur.parentElement;
    }
    return '#artifact ' + parts.join(' > ');
  }
  function setStatus(text) { document.getElementById('status').textContent = text; }

  function refreshChat() {
    fetch(api + '/chat').then(function (r) { return r.json(); }).then(function (d) {
      var feed = document.getElementById('feed');
      feed.innerHTML = '';
      (d.chat || []).forEach(function (item) {
        var box = el('div', 'msg ' + (item.type || 'chat') + (item.verdict ? ' ' + item.verdict : ''));
        var meta = el('div', 'meta');
        meta.appendChild(el('span', '', item.type === 'agent' ? 'agent' : (item.type === 'verdict' ? 'verdict' : 'reviewer')));
        meta.appendChild(el('span', '', (item.ts || '').slice(11, 19)));
        box.appendChild(meta);
        if (item.anchor) box.appendChild(el('div', 'meta', '#' + item.anchor + ' ' + (item.label || '')));
        if (item.quote) box.appendChild(el('blockquote', 'quote', item.quote.slice(0, 220)));
        box.appendChild(el('div', 'body', item.text || item.comment || item.verdict || ''));
        feed.appendChild(box);
      });
      feed.scrollTop = feed.scrollHeight;
      if (d.endedBy) {
        document.getElementById('ended-banner').style.display = 'block';
        document.getElementById('ended-banner').textContent = 'Review ended by ' + d.endedBy + '.';
        document.querySelectorAll('#rail button, #rail textarea').forEach(function (n) { n.disabled = true; });
      }
      if (d.presence === 'waiting') setStatus('Agent is waiting for feedback');
      else if (d.presence === 'working') setStatus('Agent is working');
      else setStatus('Session ' + key + ' — click any element to annotate');
    }).catch(function () {});
  }

  function sendFeedback(items, endSession) {
    return post(api + '/feedback', { items: items, endSession: !!endSession })
      .then(refreshChat).catch(function (e) { setStatus('Send failed: ' + e.message); });
  }

  document.getElementById('artifact').addEventListener('click', function (ev) {
    var target = ev.target.closest('[data-anchor]');
    if (!target) return;
    document.querySelectorAll('#artifact [data-anchor].selected').forEach(function (n) { n.classList.remove('selected'); });
    target.classList.add('selected');
    selected = { anchor: target.getAttribute('data-anchor'), label: target.getAttribute('data-label') || '',
                 selector: selectorOf(target), quote: (target.textContent || '').trim().slice(0, 300) };
    document.getElementById('composer').style.display = 'block';
    document.getElementById('composer-label').textContent = '#' + selected.anchor + ' ' + selected.label;
    document.getElementById('annotation-note').focus();
  });

  document.getElementById('attach').addEventListener('click', function () {
    var note = document.getElementById('annotation-note').value.trim();
    if (!selected || !note) return;
    sendFeedback([{ type: 'annotation', anchor: selected.anchor, label: selected.label,
                    selector: selected.selector, quote: selected.quote, comment: note }]);
    document.getElementById('annotation-note').value = '';
    document.getElementById('composer').style.display = 'none';
    selected = null;
    document.querySelectorAll('#artifact [data-anchor].selected').forEach(function (n) { n.classList.remove('selected'); });
  });

  document.getElementById('chat-form').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var input = document.getElementById('chat-text');
    var text = input.value.trim();
    if (!text) return;
    input.value = '';
    sendFeedback([{ type: 'chat', text: text }]);
  });

  function verdict(value) {
    var note = document.getElementById('verdict-note').value.trim();
    sendFeedback([{ type: 'verdict', verdict: value, text: note || value }], value === 'approved');
  }
  document.getElementById('approve').addEventListener('click', function () { verdict('approved'); });
  document.getElementById('changes').addEventListener('click', function () { verdict('changes_requested'); });

  var es = new EventSource('/events/' + key);
  es.addEventListener('chat-sync', refreshChat);
  es.addEventListener('ended', refreshChat);
  es.addEventListener('presence', function (e) {
    try { var d = JSON.parse(e.data); if (d.presence === 'waiting') setStatus('Agent is waiting for feedback'); } catch (_) {}
  });
  es.addEventListener('reload', function () {
    fetch('/artifact/' + key).then(function (r) { return r.text(); }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, 'text/html');
      var fresh = doc.getElementById('artifact');
      if (fresh) document.getElementById('artifact').innerHTML = fresh.innerHTML;
    }).catch(function () {});
  });

  refreshChat();
})();
`;

function pageShell(key, title, bodyHtml) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(title)}</title><link rel="stylesheet" href="/style.css"></head>
<body data-session-key="${key}">${bodyHtml}
<script src="/sdk.js"></script></body></html>`;
}

function editorHtml(key, title) {
  return pageShell(key, title, `
<div id="main"><main id="artifact"></main></div>
<aside id="rail">
  <header><h2>Plan review</h2><div id="status">Session ${key}</div></header>
  <div id="ended-banner"></div>
  <div id="feed"></div>
  <div id="composer" class="form">
    <div id="composer-label" style="font-size:12px;color:var(--muted);margin-bottom:6px"></div>
    <textarea id="annotation-note" placeholder="Annotation for this section..."></textarea>
    <div class="row"><button id="attach" class="primary">Attach annotation</button></div>
  </div>
  <div class="form">
    <textarea id="verdict-note" placeholder="Optional verdict note..."></textarea>
    <div class="row"><button id="approve" class="approve">Approve plan</button><button id="changes">Request changes</button></div>
  </div>
  <form id="chat-form" class="form">
    <input id="chat-text" type="text" placeholder="Message the agent..." autocomplete="off">
  </form>
</aside>`);
}

function indexHtml(list) {
  const rows = list.map(s => `<li><a href="/artifact/${s.key}">${escapeHtml(s.file)}</a> — ${escapeHtml(s.endedBy ? 'ended by ' + s.endedBy : 'open')}</li>`).join('');
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${APP}</title>
<link rel="stylesheet" href="/style.css"></head><body data-session-key="">
<div id="main"><h1>${APP}</h1><p>Loopback plan review sessions.</p><ul>${rows || '<li>No open sessions</li>'}</ul></div></body></html>`;
}

// ---------------------------------------------------------------------------
// Server-side session state
// ---------------------------------------------------------------------------

const sessions = new Map();
const sseClients = new Map();
let lastActivity = Date.now();
const presence = new Map(); // key -> 'idle' | 'waiting' | 'working'

function touch() { lastActivity = Date.now(); }

function loadSessions() {
  ensureState();
  for (const name of fs.readdirSync(SESSIONS_DIR)) {
    if (!/^[a-f0-9]{12}\.json$/.test(name)) continue;
    const s = readJson(path.join(SESSIONS_DIR, name), null);
    if (s && s.key === name.slice(0, 12)) sessions.set(s.key, s);
  }
}

function saveSession(s) {
  ensureState();
  writeJsonAtomic(path.join(SESSIONS_DIR, `${s.key}.json`), s);
  touch();
}

function broadcast(key, event, data) {
  const clients = sseClients.get(key);
  if (!clients) return;
  const payload = `event: ${event}\ndata: ${JSON.stringify(data || {})}\n\n`;
  for (const res of clients) {
    try { res.write(payload); } catch (_) { clients.delete(res); }
  }
  touch();
}

function setPresence(key, value) {
  presence.set(key, value);
  broadcast(key, 'presence', { presence: value });
}

function findSession(fileOrKey) {
  if (KEY_RE.test(fileOrKey) && sessions.has(fileOrKey)) return sessions.get(fileOrKey);
  const abs = path.resolve(expandHome(fileOrKey));
  if (!fs.existsSync(abs)) return null;
  const key = keyFor(fs.realpathSync(abs));
  return sessions.get(key) || null;
}

function openSession(file, reopen) {
  const abs = path.resolve(expandHome(file));
  if (!fs.existsSync(abs)) return { status: 'missing', file: abs };
  const stat = fs.statSync(abs);
  if (!stat.isFile()) return { status: 'invalid', error: 'not a file', file: abs };
  const real = fs.realpathSync(abs);
  const key = keyFor(real);
  let s = sessions.get(key);
  if (s && s.endedBy && !reopen) return { status: 'user-ended', key, file: real };
  if (!s) {
    s = { key, file: real, realpath: real, createdAt: now(), updatedAt: now(),
          endedBy: null, chat: [], queue: [], inFlight: null, mtimeMs: stat.mtimeMs };
    sessions.set(key, s);
  } else {
    s.file = real;
    s.realpath = real;
    s.updatedAt = now();
    s.endedBy = null;
    s.mtimeMs = stat.mtimeMs;
  }
  saveSession(s);
  return { status: s.chat.length ? 'resumed' : 'opened', key, file: real, url: `http://${HOST}:${server.address().port}/artifact/${key}` };
}

function addFeedback(s, items, endSession) {
  const clean = [];
  for (const raw of (Array.isArray(items) ? items : [])) {
    if (!raw || typeof raw !== 'object') continue;
    const type = ['chat', 'annotation', 'verdict'].includes(raw.type) ? raw.type : 'chat';
    const item = {
      id: uid(), type, ts: now(),
      text: type === 'chat' ? String(raw.text || '').slice(0, 4000) : '',
      anchor: type === 'annotation' ? String(raw.anchor || '').slice(0, 40) : '',
      label: type === 'annotation' ? String(raw.label || '').slice(0, 160) : '',
      selector: type === 'annotation' ? String(raw.selector || '').slice(0, 400) : '',
      quote: type === 'annotation' ? String(raw.quote || '').slice(0, 600) : '',
      comment: type === 'annotation' ? String(raw.comment || '').slice(0, 4000) : '',
      verdict: type === 'verdict' ? (raw.verdict === 'approved' ? 'approved' : 'changes_requested') : ''
    };
    if (type === 'verdict' && !item.text) item.text = item.verdict;
    s.chat.push(item);
    s.queue.push(item);
    clean.push(item);
  }
  if (endSession) s.endedBy = 'user';
  s.updatedAt = now();
  saveSession(s);
  broadcast(s.key, 'chat-sync', { count: s.chat.length });
  if (endSession) broadcast(s.key, 'ended', { endedBy: 'user' });
  return clean;
}

function deliverable(s) {
  // Requeue an in-flight batch whose consumer disappeared (no ack within 20s).
  if (s.inFlight && Date.now() - s.inFlight.at > 20000) {
    s.queue = s.inFlight.items.concat(s.queue);
    s.inFlight = null;
    saveSession(s);
  }
}

function takeBatch(s) {
  deliverable(s);
  if (s.queue.length) {
    const items = s.queue.splice(0);
    s.inFlight = { ids: items.map(x => x.id), items, at: Date.now() };
    saveSession(s);
    return { status: s.endedBy ? 'ended' : 'feedback', items, sessionEnded: !!s.endedBy, endedBy: s.endedBy };
  }
  if (s.endedBy) return { status: 'ended', items: [], sessionEnded: true, endedBy: s.endedBy };
  return null;
}

// ---------------------------------------------------------------------------
// HTTP server
// ---------------------------------------------------------------------------

function allowedHost(req) {
  const port = server.address().port;
  const host = String(req.headers.host || '').toLowerCase();
  const ok = new Set([`${HOST}:${port}`, `localhost:${port}`, `[::1]:${port}`]);
  return ok.has(host);
}

function allowedOrigin(req) {
  const origin = req.headers.origin;
  if (!origin) return true; // CLI / curl (no browser Origin)
  const port = server.address().port;
  return origin === `http://${HOST}:${port}` || origin === `http://localhost:${port}`;
}

function send(res, code, body, contentType, extra) {
  const headers = Object.assign({
    'Content-Type': contentType || 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
  }, extra || {});
  res.writeHead(code, headers);
  res.end(typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = '';
    req.on('data', chunk => {
      data += chunk;
      if (data.length > MAX_BODY) { reject(new Error('body too large')); req.destroy(); }
    });
    req.on('end', () => {
      try { resolve(data ? JSON.parse(data) : {}); } catch (_) { reject(new Error('invalid JSON')); }
    });
    req.on('error', reject);
  });
}

const MIME = { '.css': 'text/css', '.js': 'application/javascript', '.html': 'text/html',
               '.md': 'text/markdown', '.png': 'image/png', '.jpg': 'image/jpeg',
               '.svg': 'image/svg+xml', '.txt': 'text/plain', '.json': 'application/json' };

const server = http.createServer(async (req, res) => {
  touch();
  if (!allowedHost(req) || !allowedOrigin(req)) return send(res, 403, { error: 'forbidden host or origin' });
  const url = new URL(req.url, `http://${HOST}:${server.address().port}`);
  const p = url.pathname;

  try {
    if (req.method === 'GET' && p === '/health') {
      return send(res, 200, { ok: true, app: APP, version: VERSION, codeHash: CODE_HASH });
    }
    if (req.method === 'GET' && (p === '/' || p === '/index.html')) {
      return send(res, 200, indexHtml(Array.from(sessions.values())), 'text/html; charset=utf-8');
    }
    if (req.method === 'GET' && p === '/style.css') {
      return send(res, 200, STYLE_CSS, 'text/css; charset=utf-8');
    }
    if (req.method === 'GET' && p === '/sdk.js') {
      return send(res, 200, SDK_JS, 'application/javascript; charset=utf-8');
    }
    if (req.method === 'GET' && p === '/api/sessions') {
      return send(res, 200, { sessions: Array.from(sessions.values()).map(s => ({
        key: s.key, file: s.file, endedBy: s.endedBy, queued: s.queue.length, updatedAt: s.updatedAt })) });
    }
    if (req.method === 'POST' && p === '/api/sessions') {
      const body = await readBody(req);
      const result = openSession(String(body.file || ''), !!body.reopen);
      if (result.status === 'missing' || result.status === 'invalid') return send(res, 404, result);
      if (result.status === 'user-ended') return send(res, 409, result);
      return send(res, 200, result);
    }
    if (req.method === 'POST' && p === '/api/end') {
      const body = await readBody(req);
      const s = findSession(String(body.file || ''));
      if (!s) return send(res, 404, { status: 'missing' });
      s.endedBy = 'agent';
      saveSession(s);
      broadcast(s.key, 'ended', { endedBy: 'agent' });
      return send(res, 200, { status: 'ended', key: s.key });
    }

    // /canvas/<key> -> 302 to the renderer page
    let m = p.match(/^\/canvas\/([a-f0-9]{12})$/);
    if (req.method === 'GET' && m) {
      if (!sessions.has(m[1])) return send(res, 404, { error: 'unknown session' });
      return send(res, 302, '', 'text/plain', { Location: `/artifact/${m[1]}` });
    }

    // /artifact/<key> or /artifact/<key>/<sibling asset>
    m = p.match(/^\/artifact\/([a-f0-9]{12})(?:\/(.+))?$/);
    if (req.method === 'GET' && m) {
      const s = sessions.get(m[1]);
      if (!s) return send(res, 404, { error: 'unknown session' });
      if (!fs.existsSync(s.realpath)) return send(res, 404, { error: 'artifact disappeared' });
      if (m[2]) {
        const dir = path.dirname(s.realpath);
        const target = path.resolve(dir, m[2]);
        if (target !== dir && !target.startsWith(dir + path.sep)) return send(res, 403, { error: 'outside artifact directory' });
        if (!fs.existsSync(target) || !fs.statSync(target).isFile()) return send(res, 404, { error: 'asset not found' });
        return send(res, 200, fs.readFileSync(target), MIME[path.extname(target).toLowerCase()] || 'application/octet-stream');
      }
      const content = fs.readFileSync(s.realpath, 'utf8');
      const isHtml = /\.html?$/i.test(s.realpath);
      const title = path.basename(s.realpath);
      const inner = isHtml ? content : renderMarkdown(content);
      const html = isHtml
        ? injectAssets(content, s.key)
        : editorHtml(s.key, title).replace('<main id="artifact"></main>', `<main id="artifact">${inner}</main>`);
      return send(res, 200, html, 'text/html; charset=utf-8');
    }

    // SSE stream
    m = p.match(/^\/events\/([a-f0-9]{12})$/);
    if (req.method === 'GET' && m) {
      const s = sessions.get(m[1]);
      if (!s) return send(res, 404, { error: 'unknown session' });
      res.writeHead(200, {
        'Content-Type': 'text/event-stream; charset=utf-8',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
        'X-Accel-Buffering': 'no'
      });
      res.write(`event: presence\ndata: ${JSON.stringify({ presence: presence.get(s.key) || 'idle' })}\n\n`);
      if (!sseClients.has(s.key)) sseClients.set(s.key, new Set());
      sseClients.get(s.key).add(res);
      const hb = setInterval(() => { try { res.write(': ping\n\n'); } catch (_) {} }, 20000);
      req.on('close', () => { clearInterval(hb); sseClients.get(s.key)?.delete(res); });
      return;
    }

    m = p.match(/^\/api\/session\/([a-f0-9]{12})\/(chat|feedback|delivered|aborted|reply|end)$/);
    if (m) {
      const s = sessions.get(m[1]);
      if (!s) return send(res, 404, { error: 'unknown session' });
      const action = m[2];
      if (action === 'chat' && req.method === 'GET') {
        return send(res, 200, { chat: s.chat, endedBy: s.endedBy, presence: presence.get(s.key) || 'idle' });
      }
      if (req.method !== 'POST') return send(res, 405, { error: 'method not allowed' });
      const body = await readBody(req);
      if (action === 'feedback') {
        if (s.endedBy) return send(res, 409, { error: 'session ended' });
        const items = addFeedback(s, body.items, !!body.endSession);
        return send(res, 200, { status: 'queued', count: items.length });
      }
      if (action === 'delivered') {
        const ids = new Set(Array.isArray(body.ids) ? body.ids : []);
        if (s.inFlight && s.inFlight.ids.every(id => ids.has(id))) s.inFlight = null;
        else if (s.inFlight) s.inFlight.ids = s.inFlight.ids.filter(id => !ids.has(id));
        saveSession(s);
        return send(res, 200, { status: 'delivered' });
      }
      if (action === 'aborted') {
        deliverable(s);
        if (s.inFlight) {
          s.queue = s.inFlight.items.concat(s.queue);
          s.inFlight = null;
          saveSession(s);
        }
        return send(res, 200, { status: 'requeued' });
      }
      if (action === 'reply') {
        const text = String(body.text || '').slice(0, 4000);
        if (text) {
          s.chat.push({ id: uid(), type: 'agent', text, ts: now() });
          s.updatedAt = now();
          saveSession(s);
          broadcast(s.key, 'chat-sync', { count: s.chat.length });
          broadcast(s.key, 'reload', {});
          setPresence(s.key, 'working');
        }
        return send(res, 200, { status: 'replied' });
      }
      if (action === 'end') {
        s.endedBy = 'agent';
        saveSession(s);
        broadcast(s.key, 'ended', { endedBy: 'agent' });
        return send(res, 200, { status: 'ended' });
      }
    }

    if (req.method === 'GET' && p === '/api/await') {
      const s = findSession(String(url.searchParams.get('file') || url.searchParams.get('key') || ''));
      if (!s) return send(res, 200, { status: 'missing', items: [] });
      const peek = url.searchParams.get('peek') === '1';
      if (peek) {
        deliverable(s);
        return send(res, 200, {
          status: s.queue.length ? 'feedback' : (s.endedBy ? 'ended' : 'empty'),
          items: s.queue, sessionEnded: !!s.endedBy, endedBy: s.endedBy
        });
      }
      setPresence(s.key, 'waiting');
      const timeoutMs = Math.min(Math.max(Number(url.searchParams.get('timeoutMs') || DEFAULT_AWAIT_MS) || DEFAULT_AWAIT_MS, 100), 600000);
      const deadline = Date.now() + timeoutMs;
      const immediate = takeBatch(s);
      if (immediate) {
        setPresence(s.key, 'idle');
        return send(res, 200, immediate);
      }
      let done = false;
      const finish = (result) => {
        if (done) return;
        done = true;
        clearInterval(timer);
        clearTimeout(hardTimeout);
        setPresence(s.key, 'idle');
        try { send(res, 200, result); } catch (_) {}
      };
      const timer = setInterval(() => {
        const r = takeBatch(s);
        if (r) finish(r);
        else if (Date.now() >= deadline) finish({ status: 'waiting', items: [], sessionEnded: false, endedBy: null });
        else touch();
      }, 200);
      const hardTimeout = setTimeout(() => finish({ status: 'waiting', items: [], sessionEnded: false, endedBy: null }), timeoutMs + 1000);
      req.on('close', () => {
        if (!done) {
          done = true;
          clearInterval(timer);
          clearTimeout(hardTimeout);
          setPresence(s.key, 'idle');
        }
      });
      return;
    }

    return send(res, 404, { error: 'not found' });
  } catch (err) {
    return send(res, 400, { error: err.message || 'bad request' });
  }
});

function injectAssets(html, key) {
  const link = '<link rel="stylesheet" href="/style.css">';
  const script = '<script src="/sdk.js"></script>';
  let out = html;
  if (/<\/head>/i.test(out)) out = out.replace(/<\/head>/i, `${link}\n</head>`);
  else out = link + '\n' + out;
  if (/<body\b[^>]*>/i.test(out)) {
    out = out.replace(/<body\b([^>]*)>/i, (_, attrs) =>
      `<body${attrs.replace(/\s*data-session-key="[^"]*"/gi, '')} data-session-key="${key}">`);
  } else {
    out = `<body data-session-key="${key}">\n${out}\n</body>`;
  }
  if (/<\/body>/i.test(out)) out = out.replace(/<\/body>/i, `${script}\n</body>`);
  else out += `\n${script}`;
  return out;
}

let idleTimer;
function startServer(port) {
  loadSessions();
  server.listen(port, HOST, () => {
    const actual = server.address().port;
    ensureState();
    writeJsonAtomic(SERVER_FILE, { pid: process.pid, port: actual, version: VERSION, codeHash: CODE_HASH, startedAt: now() });
    console.log(`${APP} ${VERSION} listening on http://${HOST}:${actual}`);
  });
  server.on('error', err => {
    console.error(`${APP}: ${err.message}`);
    process.exit(1);
  });
  idleTimer = setInterval(() => {
    const activeStreams = Array.from(sseClients.values()).reduce((n, set) => n + set.size, 0);
    if (Date.now() - lastActivity > IDLE_MS && activeStreams === 0) {
      try { const cur = readJson(SERVER_FILE, null); if (cur && cur.pid === process.pid) fs.unlinkSync(SERVER_FILE); } catch (_) {}
      server.close(() => process.exit(0));
    }
  }, 60000);
}

// ---------------------------------------------------------------------------
// Client CLI
// ---------------------------------------------------------------------------

function apiRequest(port, method, pathname, body) {
  return new Promise((resolve, reject) => {
    const data = body == null ? null : JSON.stringify(body);
    const req = http.request({
      host: HOST, port, method, path: pathname,
      headers: Object.assign({ Host: `${HOST}:${port}` },
        data ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data) } : {})
    }, res => {
      let out = '';
      res.on('data', c => { out += c; });
      res.on('end', () => {
        try { resolve({ status: res.statusCode, data: JSON.parse(out) }); }
        catch (_) { resolve({ status: res.statusCode, data: { raw: out } }); }
      });
    });
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

async function ensureServer() {
  ensureState();
  const info = readJson(SERVER_FILE, null);
  if (info && Number.isInteger(info.port) && info.version === VERSION && info.codeHash === CODE_HASH) {
    try {
      const r = await apiRequest(info.port, 'GET', '/health');
      if (r.status === 200 && r.data.app === APP && r.data.codeHash === CODE_HASH) return info.port;
    } catch (_) {}
  }
  // Never kill a foreign process: just claim the configured port (or fail clearly).
  const child = spawn(process.execPath, [__filename, '--serve'], {
    detached: true, stdio: 'ignore', env: process.env
  });
  child.unref();
  for (let i = 0; i < 40; i++) {
    await new Promise(r => setTimeout(r, 100));
    if (child.exitCode !== null) {
      throw new Error(`server failed to start on ${HOST}:${DEFAULT_PORT} (port in use or stale instance; stop it via ${SERVER_FILE} pid)`);
    }
    try {
      const r = await apiRequest(DEFAULT_PORT, 'GET', '/health');
      if (r.status === 200 && r.data.app === APP) {
        const registered = readJson(SERVER_FILE, null);
        if (registered && registered.pid === child.pid && r.data.codeHash === CODE_HASH) return DEFAULT_PORT;
        if (r.data.codeHash !== CODE_HASH) {
          throw new Error(`a stale server (${r.data.codeHash}) holds port ${DEFAULT_PORT}; stop it via ${SERVER_FILE} pid before retrying`);
        }
      }
    } catch (err) {
      if (err.message.includes('stale server')) throw err;
    }
  }
  throw new Error(`server did not become healthy on ${HOST}:${DEFAULT_PORT} (check ${SERVER_FILE})`);
}

function openBrowser(url) {
  if (process.env.PLAN_CANVAS_NO_BROWSER === '1') return;
  const cmd = process.platform === 'darwin' ? 'open' : (process.platform === 'win32' ? 'cmd' : 'xdg-open');
  const args = process.platform === 'win32' ? ['/c', 'start', '', url] : [url];
  try { spawn(cmd, args, { detached: true, stdio: 'ignore' }).unref(); } catch (_) {}
}

function argValue(argv, flag, fallback) {
  const hit = argv.find(a => a === flag || a.startsWith(`${flag}=`));
  if (!hit) return fallback;
  return hit.includes('=') ? hit.slice(hit.indexOf('=') + 1) : argv[argv.indexOf(hit) + 1];
}

async function main() {
  const argv = process.argv.slice(2);
  const cmd = argv[0];

  if (cmd === '--serve') return startServer(DEFAULT_PORT);
  if (!cmd || cmd === 'help' || cmd === '--help' || cmd === '-h') {
    console.log(`Usage:
  plan-canvas open <artifact> [--no-browser] [--reopen]
  plan-canvas await <artifact> [--timeout=60000] [--peek]
  plan-canvas pending <artifact>
  plan-canvas reply <artifact> "<text>"
  plan-canvas end <artifact>
  plan-canvas sessions
`);
    return;
  }

  const port = await ensureServer();
  const fileArg = cmd === 'sessions' ? null : (argv.slice(1).find(a => !a.startsWith('--')) || '');

  if (cmd === 'sessions') {
    const r = await apiRequest(port, 'GET', '/api/sessions');
    console.log(JSON.stringify(r.data));
    return;
  }
  if (!fileArg) throw new Error(`missing artifact path for '${cmd}'`);

  if (cmd === 'open') {
    const r = await apiRequest(port, 'POST', '/api/sessions', { file: fileArg, reopen: argv.includes('--reopen') });
    if (r.status === 409) throw new Error('session was ended by the user; use open --reopen to resume');
    if (r.status >= 400) throw new Error(r.data.error || `open failed (${r.status})`);
    if (!argv.includes('--no-browser')) openBrowser(r.data.url);
    console.log(JSON.stringify(r.data));
    return;
  }
  if (cmd === 'await' || cmd === 'pending') {
    const peek = cmd === 'pending' || argv.includes('--peek');
    const timeoutMs = Number(argValue(argv, '--timeout', DEFAULT_AWAIT_MS));
    const qs = `?file=${encodeURIComponent(fileArg)}${peek ? '&peek=1' : `&timeoutMs=${timeoutMs}`}`;
    const r = await apiRequest(port, 'GET', `/api/await${qs}`);
    console.log(JSON.stringify(r.data));
    return;
  }
  if (cmd === 'reply') {
    const text = argv.slice(2).filter(a => !a.startsWith('--')).join(' ').trim();
    if (!text) throw new Error('missing reply text');
    const r = await apiRequest(port, 'POST', '/api/session/' + await sessionKey(port, fileArg) + '/reply', { text });
    console.log(JSON.stringify(r.data));
    return;
  }
  if (cmd === 'end') {
    const r = await apiRequest(port, 'POST', '/api/end', { file: fileArg });
    console.log(JSON.stringify(r.data));
    return;
  }
  throw new Error(`unknown command: ${cmd}`);
}

async function sessionKey(port, fileArg) {
  const abs = path.resolve(expandHome(fileArg));
  if (!fs.existsSync(abs)) throw new Error('artifact not found');
  return keyFor(fs.realpathSync(abs));
}

if (require.main === module) {
  main().catch(err => {
    console.error(`plan-canvas: ${err.message}`);
    process.exit(1);
  });
}

module.exports = { renderMarkdown, keyFor, VERSION, APP };
