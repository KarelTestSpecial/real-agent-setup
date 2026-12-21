#!/usr/bin/env node
/**
 * tms-sort.js — deterministic sort, migration, and agenda tool for TMS (todo.md).
 *
 * Structure (Option A + Flavour 2):
 *   - Header + `# CRON JOBS` remain untouched at the top.
 *   - `## ⏰ Deadlines` (flat, no subsections): all tasks with `due:YYYY-MM-DD`
 *     (or legacy `deadline DD/MM[/YYYY]`), sorted ascending by deadline.
 *   - Existing `## ` theme sections below: tasks without a hard deadline,
 *     sorted ascending within each section by `rev:YYYY-MM-DD` (oldest first;
 *     tasks without a revision date at the bottom in original order).
 *
 * Metadata tags (at the end of each line, before `[link]`):
 *   - `due:YYYY-MM-DD` = hard external deadline
 *   - `rev:YYYY-MM-DD` = created / last reviewed
 *
 * HITL: default = dry run (shows result/diff and checks, writes nothing).
 *       Only with `--apply` is `todo.md` updated atomically (with backup in ~/scratch/).
 *
 * Usage:
 *   node ~/INFRA/maintenance/tms-sort.js                     # dry run + checks
 *   node ~/INFRA/maintenance/tms-sort.js --migrate           # dry run incl. legacy -> due:/rev:
 *   node ~/INFRA/maintenance/tms-sort.js --apply             # write todo.md (after approval)
 *   node ~/INFRA/maintenance/tms-sort.js --migrate --apply
 *   node ~/INFRA/maintenance/tms-sort.js --diff              # show short summary + checks only
 *   node ~/INFRA/maintenance/tms-sort.js --agenda [--days=N] # chronological overview (default 14d)
 *   node ~/INFRA/maintenance/tms-sort.js --file=PATH         # test on another file
 */
const fs = require('fs');
const path = require('path');
const os = require('os');

const HOME = os.homedir();
const TMS_DIR = path.join(HOME, 'BRAIN', 'tms');
const DEFAULT_TODO = path.join(TMS_DIR, 'todo.md');
const LINE_LIMIT_CFG = path.join(HOME, '.config', 'maccha', 'tms_line_limit.json');
const SCRATCH_DIR = path.join(HOME, 'scratch');

const DEADLINES_HEADING = '## ⏰ Deadlines';
const DAY_MS = 1000 * 60 * 60 * 24;
const ROLLOVER_DAYS = 180;
const MAX_TODO_LINES_WARN = 100;

const argv = process.argv.slice(2);
const doApply = argv.includes('--apply');
const doMigrate = argv.includes('--migrate');
const doSummary = argv.includes('--summary') || argv.includes('--diff');
const doAgenda = argv.includes('--agenda');
const includeBacklog = argv.includes('--include-backlog');
const asJson = argv.includes('--json');
const fileArg = argv.find(a => a.startsWith('--file='));
const todayArg = argv.find(a => a.startsWith('--today='));
const daysArg = argv.find(a => a.startsWith('--days='));

let TODAY = new Date();
TODAY = new Date(TODAY.getFullYear(), TODAY.getMonth(), TODAY.getDate());
if (todayArg) {
  const [d, m, y] = todayArg.slice('--today='.length).split('/').map(Number);
  TODAY = new Date(y, (m || 1) - 1, d || 1);
}
const NOW_YEAR = TODAY.getFullYear();
const YEAR_END = TODAY.getMonth() >= 9;

function loadLineLimit() {
  try {
    const raw = JSON.parse(fs.readFileSync(LINE_LIMIT_CFG, 'utf8'));
    if (Number.isFinite(raw.max_line_chars) && raw.max_line_chars > 0) return raw.max_line_chars;
  } catch {}
  return 360;
}
const MAX_LINE_CHARS = loadLineLimit();
const charLen = s => [...s].length;

function pad2(n) { return String(n).padStart(2, '0'); }
function formatIso(d) { return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; }

function parseIso(str) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(str);
  if (!m) return null;
  const y = +m[1], mo = +m[2], da = +m[3];
  const d = new Date(y, mo - 1, da);
  if (d.getFullYear() !== y || d.getMonth() !== mo - 1 || d.getDate() !== da) return null;
  return d;
}

function resolveLegacyDate(day, month, year, { isDeadline }) {
  if (year) {
    const d = new Date(year, month - 1, day);
    if (d.getFullYear() !== year || d.getMonth() !== month - 1 || d.getDate() !== day) return null;
    return d;
  }
  const guess = new Date(NOW_YEAR, month - 1, day);
  if (guess.getFullYear() !== NOW_YEAR || guess.getMonth() !== month - 1 || guess.getDate() !== day) return null;
  const ageDays = Math.floor((TODAY - guess) / DAY_MS);
  if (isDeadline && YEAR_END && ageDays > ROLLOVER_DAYS) {
    return new Date(NOW_YEAR + 1, month - 1, day);
  }
  if (!isDeadline && guess > TODAY) {
    return new Date(NOW_YEAR - 1, month - 1, day);
  }
  return guess;
}

function extractDue(line) {
  const iso = [...line.matchAll(/\bdue:(\d{4}-\d{2}-\d{2})\b/g)];
  if (iso.length) {
    const d = parseIso(iso[0][1]);
    return { iso: d ? formatIso(d) : null, count: iso.length, legacy: false };
  }
  const leg = [...line.matchAll(/\bdeadline\s*[:\s]*(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?/gi)];
  if (leg.length) {
    const g = leg[0];
    const d = resolveLegacyDate(+g[1], +g[2], g[3] ? +g[3] : null, { isDeadline: true });
    return { iso: d ? formatIso(d) : null, count: leg.length, legacy: true };
  }
  return { iso: null, count: 0, legacy: false };
}

function extractRev(line) {
  const iso = [...line.matchAll(/\brev:(\d{4}-\d{2}-\d{2})\b/g)];
  if (iso.length) {
    const d = parseIso(iso[0][1]);
    return { iso: d ? formatIso(d) : null, count: iso.length, legacy: false };
  }
  const re = /\((\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?\)/g;
  const matches = [...line.matchAll(re)];
  if (!matches.length) return { iso: null, count: 0, legacy: false };
  const linkIdx = line.indexOf('](');
  const beforeLink = linkIdx === -1 ? matches : matches.filter(m => m.index < linkIdx);
  const g = beforeLink.length ? beforeLink[beforeLink.length - 1] : matches[matches.length - 1];
  const d = resolveLegacyDate(+g[1], +g[2], g[3] ? +g[3] : null, { isDeadline: false });
  return { iso: d ? formatIso(d) : null, count: 1, legacy: true };
}

function tierOf(line) {
  if (line.includes('[Ephemeral]')) return 'Ephemeral';
  if (line.includes('[Sprint]')) return 'Sprint';
  if (line.includes('[Strategic]')) return 'Strategic';
  if (line.includes('[Eternal]')) return 'Eternal';
  return null;
}

function titleOf(line) {
  const m = line.match(/\*\*(.+?)\*\*/);
  return m ? m[1] : line.replace(/^- \[[ /x]\]\s*/, '').slice(0, 70);
}

/**
 * Converts a legacy TMS line to explicit `due:YYYY-MM-DD` / `rev:YYYY-MM-DD` tags.
 * Leaves lines that already use `due:` / `rev:` untouched.
 */
function migrateLine(line) {
  if (!/^- \[[ /]\]/.test(line.trimStart())) return line;
  let out = line;

  // 1. Legacy `deadline DD/MM[/YYYY]` -> `due:YYYY-MM-DD`
  if (!/\bdue:\d{4}-\d{2}-\d{2}\b/.test(out)) {
    out = out.replace(/\bdeadline\s*[:\s]*(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?/i, (full, d, m, y) => {
      const parsed = resolveLegacyDate(+d, +m, y ? +y : null, { isDeadline: true });
      return parsed ? `due:${formatIso(parsed)}` : full;
    });
  }

  // 2. Trailing `(DD/MM[/YYYY])` before `[link]` (or at the end) -> `rev:YYYY-MM-DD`
  if (!/\brev:\d{4}-\d{2}-\d{2}\b/.test(out)) {
    const linkIdx = out.indexOf('](');
    const matches = [...out.matchAll(/\((\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?\)/g)];
    const beforeLink = linkIdx === -1 ? matches : matches.filter(m => m.index < linkIdx);
    if (beforeLink.length) {
      const g = beforeLink[beforeLink.length - 1];
      const parsed = resolveLegacyDate(+g[1], +g[2], g[3] ? +g[3] : null, { isDeadline: false });
      if (parsed) {
        out = out.slice(0, g.index) + `rev:${formatIso(parsed)}` + out.slice(g.index + g[0].length);
      }
    }
  }

  // Collapse duplicate spaces
  return out.replace(/ {2,}/g, ' ').replace(/ \./g, '.').trimEnd();
}

function isTaskLine(line) {
  return /^- \[[ /]\]/.test(line);
}

function isAnyTaskLine(line) {
  return /^- \[[ /]\]/.test(line.trimStart());
}

function parseDocument(rawText) {
  const lines = rawText.replace(/\r\n/g, '\n').split('\n');
  const preamble = [];
  let cronSection = null; // { heading, intro: [], tasks: [{ line, children: [] }] }
  const beforeThemeH1 = []; // verbatim `# ` blocks between CRON JOBS and first `## `
  const afterThemeH1 = [];  // verbatim `# ` blocks after `## ` sections
  const sections = [];    // [{ heading, isDeadlines, intro: [], tasks: [{ line, children: [] }] }]
  let current = null;
  let currentH1 = null;
  let lastTask = null;

  for (const line of lines) {
    if (/^#\s+CRON JOBS\b/i.test(line)) {
      cronSection = { heading: line, intro: [], tasks: [] };
      current = cronSection;
      currentH1 = null;
      lastTask = null;
      continue;
    }
    if (/^##\s+/.test(line)) {
      const sec = {
        heading: line,
        isDeadlines: /^##\s+.*Deadlines\b/i.test(line),
        intro: [],
        tasks: [],
      };
      sections.push(sec);
      current = sec;
      currentH1 = null;
      lastTask = null;
      continue;
    }
    // Preserve additional `# ` sections (e.g. `# 🎯 PRIORITIES`) verbatim
    // instead of swallowing them into the preceding section's intro.
    if (/^#\s+/.test(line) && (current || currentH1)) {
      currentH1 = { heading: line, lines: [] };
      if (sections.length === 0) beforeThemeH1.push(currentH1);
      else afterThemeH1.push(currentH1);
      current = null;
      lastTask = null;
      continue;
    }
    if (currentH1) {
      currentH1.lines.push(line);
      continue;
    }
    if (!current) {
      preamble.push(line);
      continue;
    }
    if (isTaskLine(line)) {
      const task = { line, children: [] };
      current.tasks.push(task);
      lastTask = task;
    } else if (lastTask && /^\s+\S/.test(line)) {
      // Keep indented subtasks / continuation lines attached to their parent task.
      lastTask.children.push(line);
    } else if (line.trim() !== '') {
      current.intro.push(line);
      lastTask = null;
    } else {
      lastTask = null;
    }
  }

  return { preamble, cronSection, beforeThemeH1, afterThemeH1, sections };
}

function trimTrailingBlanks(arr) {
  const out = [...arr];
  while (out.length && out[out.length - 1].trim() === '') out.pop();
  return out;
}

function emitTask(out, task) {
  out.push(task.line);
  if (task.children.length) out.push(...task.children);
}

function countTasksInList(tasks) {
  let n = 0;
  for (const t of tasks) {
    if (isAnyTaskLine(t.line)) n++;
    for (const c of t.children) {
      if (isAnyTaskLine(c)) n++;
    }
  }
  return n;
}

function sortTodo(rawText, { migrate }) {
  const doc = parseDocument(rawText);
  const warnings = [];
  let inputTaskCount = 0;

  // CRON JOBS: preserve order, optionally migrate top-level lines
  if (doc.cronSection) {
    inputTaskCount += countTasksInList(doc.cronSection.tasks);
    if (migrate) {
      doc.cronSection.tasks = doc.cronSection.tasks.map(t => ({
        line: migrateLine(t.line),
        children: t.children,
      }));
    }
  }

  for (const h1 of [...doc.beforeThemeH1, ...doc.afterThemeH1]) {
    inputTaskCount += h1.lines.filter(isAnyTaskLine).length;
  }

  // Collect all tasks from Deadlines + theme sections
  const hadDeadlinesSection = doc.sections.some(s => s.isDeadlines);
  const deadlineTasks = [];
  const strayInDeadlines = [];
  const themeSections = [];
  let seq = 0;

  for (const sec of doc.sections) {
    inputTaskCount += countTasksInList(sec.tasks);
    const processed = sec.tasks.map(task => {
      const line = migrate ? migrateLine(task.line) : task.line;
      const due = extractDue(line);
      const rev = extractRev(line);
      const tier = tierOf(line);
      const idx = seq++;

      if (due.count > 1) warnings.push(`Multiple due tags in: «${titleOf(line)}»`);
      if (rev.count > 1) warnings.push(`Multiple rev tags in: «${titleOf(line)}»`);
      if (tier && tier !== 'Eternal' && !rev.iso) {
        warnings.push(`Missing rev date on [${tier}] task: «${titleOf(line)}»`);
      }
      return { line, children: task.children, due: due.iso, rev: rev.iso, idx };
    });

    if (sec.isDeadlines) {
      for (const item of processed) {
        if (item.due) deadlineTasks.push(item);
        else {
          strayInDeadlines.push(item);
          warnings.push(`Task in Deadlines without due tag (move manually to a theme section): «${titleOf(item.line)}»`);
        }
      }
    } else {
      const withoutDue = [];
      for (const item of processed) {
        if (item.due) deadlineTasks.push(item);
        else withoutDue.push(item);
      }
      withoutDue.sort((a, b) => {
        if (a.rev && b.rev) return a.rev.localeCompare(b.rev) || (a.idx - b.idx);
        if (a.rev) return -1;
        if (b.rev) return 1;
        return a.idx - b.idx;
      });
      themeSections.push({ heading: sec.heading, intro: sec.intro, tasks: withoutDue });
    }
  }

  // Sort all hard deadlines ascending by due, tie-break on rev, then original order
  deadlineTasks.sort((a, b) => {
    const cmp = a.due.localeCompare(b.due);
    if (cmp !== 0) return cmp;
    if (a.rev && b.rev) return a.rev.localeCompare(b.rev) || (a.idx - b.idx);
    return a.idx - b.idx;
  });

  // Build output
  const out = [];
  const preamble = trimTrailingBlanks(doc.preamble);
  out.push(...preamble);

  if (doc.cronSection) {
    out.push('');
    out.push(doc.cronSection.heading);
    if (doc.cronSection.intro.length) out.push(...doc.cronSection.intro);
    if (doc.cronSection.tasks.length) {
      out.push('');
      for (const t of doc.cronSection.tasks) emitTask(out, t);
    }
  }

  for (const h1 of doc.beforeThemeH1) {
    out.push('');
    out.push(h1.heading);
    out.push(...trimTrailingBlanks(h1.lines));
  }

  // Flat Deadlines section at the top (only if present or non-empty)
  const allDeadlines = [...deadlineTasks, ...strayInDeadlines];
  if (hadDeadlinesSection || allDeadlines.length > 0) {
    out.push('');
    out.push(DEADLINES_HEADING);
    if (allDeadlines.length) {
      out.push('');
      for (const t of allDeadlines) emitTask(out, t);
    }
  }

  // Theme sections
  for (const sec of themeSections) {
    out.push('');
    out.push(sec.heading);
    if (sec.intro.length) out.push(...sec.intro);
    if (sec.tasks.length) {
      out.push('');
      for (const t of sec.tasks) emitTask(out, t);
    }
  }

  for (const h1 of doc.afterThemeH1) {
    out.push('');
    out.push(h1.heading);
    out.push(...trimTrailingBlanks(h1.lines));
  }

  const outputText = out.join('\n') + '\n';
  const outputLines = out;
  const outputTaskCount = outputLines.filter(isAnyTaskLine).length;

  // Hard safety checks
  const errors = [];
  if (outputTaskCount !== inputTaskCount) {
    errors.push(`Task count mismatch: in=${inputTaskCount}, out=${outputTaskCount}`);
  }
  outputLines.forEach((l, i) => {
    const len = charLen(l);
    if (len > MAX_LINE_CHARS) {
      errors.push(`Line ${i + 1} exceeds limit (${len} > ${MAX_LINE_CHARS} chars): ${l.slice(0, 70)}...`);
    }
  });
  if (outputLines.length > MAX_TODO_LINES_WARN) {
    warnings.push(`todo.md has ${outputLines.length} lines (warning threshold ${MAX_TODO_LINES_WARN})`);
  }

  return {
    outputText,
    lineCount: outputLines.length,
    maxLineChars: Math.max(0, ...outputLines.map(charLen)),
    inputTaskCount,
    outputTaskCount,
    deadlineCount: deadlineTasks.length,
    warnings,
    errors,
  };
}

function nextBackupPath(baseName) {
  const stamp = `${TODAY.getFullYear()}${pad2(TODAY.getMonth() + 1)}${pad2(TODAY.getDate())}`;
  fs.mkdirSync(SCRATCH_DIR, { recursive: true });
  let n = 1;
  while (fs.existsSync(path.join(SCRATCH_DIR, `${baseName}_${stamp}_${n}.md`))) n++;
  return path.join(SCRATCH_DIR, `${baseName}_${stamp}_${n}.md`);
}

function runAgenda() {
  const days = daysArg ? parseInt(daysArg.slice('--days='.length), 10) : 14;
  const horizonDays = Number.isFinite(days) ? days : 14;
  const files = fileArg
    ? [fileArg.slice('--file='.length)]
    : [path.join(TMS_DIR, 'todo.md'), path.join(TMS_DIR, 'in-progress.md')];
  if (!fileArg && includeBacklog) files.push(path.join(TMS_DIR, 'backlog.md'));

  const withDue = [];
  const withoutDue = [];
  const todayIso = formatIso(TODAY);

  for (const file of files) {
    if (!fs.existsSync(file)) continue;
    const base = path.basename(file);
    let section = '';
    const lines = fs.readFileSync(file, 'utf8').split('\n');
    for (const raw of lines) {
      if (/^#{1,2}\s+/.test(raw)) { section = raw.replace(/^#{1,2}\s+/, '').trim(); continue; }
      if (!isTaskLine(raw)) continue;
      const due = extractDue(raw);
      const rev = extractRev(raw);
      const item = {
        file: base,
        section,
        tier: tierOf(raw),
        urgent: raw.includes('🔥'),
        title: titleOf(raw),
        due: due.iso,
        rev: rev.iso,
      };
      if (item.due) {
        const d = parseIso(item.due);
        item.daysUntil = d ? Math.round((d - TODAY) / DAY_MS) : null;
        withDue.push(item);
      } else {
        withoutDue.push(item);
      }
    }
  }

  withDue.sort((a, b) => a.due.localeCompare(b.due));
  const inWindow = horizonDays > 0
    ? withDue.filter(x => x.daysUntil !== null && x.daysUntil <= horizonDays)
    : withDue;
  const later = horizonDays > 0
    ? withDue.filter(x => x.daysUntil !== null && x.daysUntil > horizonDays)
    : [];

  if (asJson) {
    console.log(JSON.stringify({ today: todayIso, horizonDays, inWindow, later, withoutDueCount: withoutDue.length, withoutDue }, null, 2));
    return;
  }

  console.log(`Chronological agenda (as of ${todayIso}, window ${horizonDays} days):`);
  console.log('');
  if (!inWindow.length) {
    console.log('No hard deadlines within this window.');
  } else {
    let curDate = null;
    for (const it of inWindow) {
      if (it.due !== curDate) {
        curDate = it.due;
        const rel = it.daysUntil < 0
          ? `${Math.abs(it.daysUntil)} days overdue`
          : it.daysUntil === 0 ? 'today' : `in ${it.daysUntil} days`;
        console.log(`${curDate} (${rel}):`);
      }
      const mark = it.urgent ? ' [urgent]' : '';
      console.log(`  - ${it.title}${mark} (${it.file})`);
    }
  }
  if (later.length) {
    console.log('');
    console.log(`Later (beyond ${horizonDays} days):`);
    for (const it of later) {
      console.log(`  - ${it.due}: ${it.title} (${it.file})`);
    }
  }
  console.log('');
  const urgentOpen = withoutDue.filter(x => x.urgent);
  console.log(`Open items without a hard deadline: ${withoutDue.length} total, of which ${urgentOpen.length} urgent.`);
  for (const it of urgentOpen) {
    console.log(`  - ${it.title}${it.rev ? ` (reviewed ${it.rev})` : ''}`);
  }
}

if (doAgenda) {
  runAgenda();
  process.exit(0);
}

const targetPath = fileArg ? fileArg.slice('--file='.length) : DEFAULT_TODO;
if (!fs.existsSync(targetPath)) {
  console.error(`❌ File not found: ${targetPath}`);
  process.exit(1);
}

const original = fs.readFileSync(targetPath, 'utf8');
const res = sortTodo(original, { migrate: doMigrate });

if (res.errors.length) {
  console.error('❌ Validation errors — nothing written:');
  res.errors.forEach(e => console.error('   ' + e));
  process.exit(1);
}

if (doApply) {
  const backup = nextBackupPath(path.basename(targetPath, path.extname(targetPath)));
  fs.writeFileSync(backup, original, 'utf8');
  const tmp = `${targetPath}.tmp.${process.pid}`;
  fs.writeFileSync(tmp, res.outputText, 'utf8');
  fs.renameSync(tmp, targetPath);
  console.log(`✅ ${targetPath} updated (${res.outputTaskCount} tasks, ${res.deadlineCount} in Deadlines, ${res.lineCount} lines, max ${res.maxLineChars}/${MAX_LINE_CHARS} chars).`);
  console.log(`   Backup: ${backup}`);
  if (res.warnings.length) {
    console.log('⚠️ Warnings:');
    res.warnings.forEach(w => console.log('   - ' + w));
  }
  process.exit(0);
}

if (doSummary) {
  console.log(`Dry run ${targetPath}: ${res.outputTaskCount} tasks (${res.deadlineCount} with deadline), ${res.lineCount} lines, max ${res.maxLineChars}/${MAX_LINE_CHARS} chars.`);
  if (res.warnings.length) {
    console.log('⚠️ Warnings:');
    res.warnings.forEach(w => console.log('   - ' + w));
  }
  process.exit(0);
}

// Default dry run: print the full result + checks
process.stdout.write(res.outputText);
console.error(`\n--- DRY RUN (nothing written; pass --apply after approval) ---`);
console.error(`Tasks: ${res.outputTaskCount} (${res.deadlineCount} in Deadlines) · Lines: ${res.lineCount}/${MAX_TODO_LINES_WARN} · Max line length: ${res.maxLineChars}/${MAX_LINE_CHARS} chars`);
if (res.warnings.length) {
  console.error('Warnings:');
  res.warnings.forEach(w => console.error('  ⚠️ ' + w));
}
