#!/usr/bin/env node
/**
 * tms-expiry-review.js — detect expired / near-expiry TMS tasks and present
 * them as a HITL review queue. NEVER auto-acts: it only prints the list; the
 * agent puts each item to the user, the user decides per task
 * (extend / remove -> done.md / park -> backlog.md), the agent applies it.
 *
 * Date format in a TMS line:
 *   `rev:YYYY-MM-DD` (or legacy `(DD/MM)`)              = created / last reviewed (freshness vs tier window)
 *   `due:YYYY-MM-DD` (or legacy `deadline DD/MM[/YYYY]`) = hard external date
 * Without `due:` / `deadline` -> tier window only (Ephemeral 7d · Sprint 21d · Strategic 90d).
 *
 * Missing year (8/12/2026):
 *   A deadline without `/YYYY` that lands >180 days in the past AND while today
 *   is in Oct–Dec is read as the NEXT year (a `deadline 5/1` written in
 *   December means 5 January, not a 337-day-old miss). The Oct–Dec gate stops a
 *   genuinely missed deadline from rolling forward again every autumn. Logged
 *   dates never point to the future -> that becomes the previous year.
 *   A `*` marks a shifted year; a footer warns about deadlines with no year.
 *
 * Verdicts:
 *   OVERDUE-HARD  deadline < today
 *   OVERDUE-TIER  created > tier window
 *   NEAR          created > 70% of window, or deadline within 14 days AHEAD
 *   OK            otherwise
 *
 * Flags: --json (machine-readable) · --today=DD/MM/YYYY (testing) · --include-backlog
 */
const fs = require('fs');
const path = require('path');
const os = require('os');

const TMS_DIR = path.join(os.homedir(), 'BRAIN', 'tms');
const MONTHS = { jan:0,feb:1,mrt:2,mar:2,apr:3,may:4,mei:4,jun:5,jul:6,aug:7,sep:8,okt:9,oct:9,nov:10,dec:11 };
const WINDOW = { Ephemeral:7, Sprint:21, Strategic:90, Eternal:Infinity };
const DAY = 1000*60*60*24;
const ROLLOVER_DAYS = 180; // see header: threshold above which a yearless deadline means "next year"

const argv = process.argv.slice(2);
const asJson = argv.includes('--json');
const includeBacklog = argv.includes('--include-backlog');
const todayArg = argv.find(a => a.startsWith('--today='));
let TODAY = new Date();
if (todayArg) {
  const [d,m,y] = todayArg.split('=')[1].split('/').map(Number);
  TODAY = new Date(y, (m||1)-1, d||1);
}
const YEAR_END = TODAY.getMonth() >= 9; // Oct-Dec: the season where "5/1" means January of next year
const NOW_YEAR = TODAY.getFullYear();
const ageDays = d => Math.floor((TODAY - d) / DAY);

function tierOf(line) {
  if (line.includes('[Ephemeral]')) return 'Ephemeral';
  if (line.includes('[Sprint]')) return 'Sprint';
  if (line.includes('[Strategic]')) return 'Strategic';
  if (line.includes('[Eternal]')) return 'Eternal';
  return null;
}

function parseIso(str) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(str);
  if (!m) return null;
  const y = +m[1], mo = +m[2], da = +m[3];
  const d = new Date(y, mo - 1, da);
  if (d.getFullYear() !== y || d.getMonth() !== mo - 1 || d.getDate() !== da) return null;
  return d;
}

function parseLogged(line) {
  const iso = line.match(/\brev:(\d{4}-\d{2}-\d{2})\b/);
  if (iso) return parseIso(iso[1]);
  const m = [...line.matchAll(/\((\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?\)/g)];
  if (!m.length) return null;
  const linkIdx = line.indexOf('](');
  const beforeLink = linkIdx === -1 ? m : m.filter(x => x.index < linkIdx);
  const g = beforeLink.length ? beforeLink[beforeLink.length - 1] : m[m.length - 1];
  const { date: d } = resolveDate(+g[1], +g[2], g[3] ? +g[3] : null, { deadline: false });
  return d === null || isNaN(d) ? null : d;
}

// Builds a date; without a year, the year is derived from the nature of the field.
// yearShifted = the derived year differs from the "naive" reading year (year rollover).
function resolveDate(day, month, year, { deadline }) {
  if (year) return { date: new Date(year, month-1, day), yearShifted: false, hasYear: true };
  const guess = new Date(NOW_YEAR, month-1, day);
  if (isNaN(guess)) return { date: null, yearShifted: false, hasYear: false };
  // Deadline written near year-end, long past -> January of next year.
  // The YEAR_END gate stops a genuinely missed deadline from rolling
  // forward again every autumn and becoming permanently invisible.
  if (deadline && YEAR_END && ageDays(guess) > ROLLOVER_DAYS) {
    return { date: new Date(NOW_YEAR + 1, month-1, day), yearShifted: true, hasYear: false };
  }
  // Created/last-reviewed: a future date cannot happen -> previous year.
  if (!deadline && guess > TODAY) {
    return { date: new Date(NOW_YEAR - 1, month-1, day), yearShifted: true, hasYear: false };
  }
  return { date: guess, yearShifted: false, hasYear: false };
}

function parseDeadlines(line) {
  const out = [];
  const isoRe = /\bdue:(\d{4}-\d{2}-\d{2})\b/g;
  let im;
  while ((im = isoRe.exec(line))) {
    const date = parseIso(im[1]);
    if (date) out.push({ date, yearShifted: false, hasYear: true });
  }
  const re = /\bdeadline\s*[:\s]*(\d{1,2})\/(\d{1,2})(?:\/(\d{4}))?/gi;
  let m;
  while ((m = re.exec(line))) {
    const { date, yearShifted, hasYear } = resolveDate(+m[1], +m[2], m[3] ? +m[3] : null, { deadline: true });
    if (date && !isNaN(date)) out.push({ date, yearShifted, hasYear });
  }
  return out;
}

const label = (d, shifted) => `${d.getDate()}/${d.getMonth()+1}${shifted ? `/${d.getFullYear()}*` : ''}`;
const ymd = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;

function verdictFor(line, tier) {
  const logged = parseLogged(line);
  const deadlines = parseDeadlines(line);
  const age = logged ? ageDays(logged) : null;

  const pastDl = deadlines.filter(x => x.date < TODAY).sort((a,b)=>a.date-b.date)[0];
  if (pastDl) return { verdict:'OVERDUE-HARD', reason:`deadline ${label(pastDl.date, pastDl.yearShifted)} passed (${ageDays(pastDl.date)}d ago)`, age, deadlines };

  // Days until the deadline: a future deadline used to give ageDays < 0 and
  // fell outside `a >= 0` — approaching deadlines were never reported.
  const daysUntil = d => -ageDays(d);
  const soon = deadlines.filter(x => { const u = daysUntil(x.date); return u >= 0 && u <= 14; }).sort((a,b)=>a.date-b.date)[0];
  const win = WINDOW[tier];
  if (soon) return { verdict:'NEAR', reason:`deadline ${label(soon.date, soon.yearShifted)} in ${daysUntil(soon.date)}d`, age, deadlines };

  if (logged && win !== Infinity && age > win) return { verdict:'OVERDUE-TIER', reason:`logged ${age}d > ${tier} window ${win}d`, age, deadlines };
  if (logged && win !== Infinity && age > win * 0.7) return { verdict:'NEAR', reason:`logged ${age}d (window ${win}d)`, age, deadlines };

  return { verdict:'OK', reason: logged ? `logged ${age}d ago` : 'no date', age, deadlines };
}

function scanFile(file) {
  if (!fs.existsSync(file)) return [];
  const lines = fs.readFileSync(file, 'utf8').split('\n');
  const rows = [];
  lines.forEach((raw, i) => {
    const line = raw.trim();
    if (!line.startsWith('- [ ]')) return;
    const tier = tierOf(line);
    if (!tier) return;
    const tm = line.match(/\*\*(.+?)\*\*/);
    const title = tm ? tm[1] : line.slice(0, 60);
    const v = verdictFor(line, tier);
    rows.push({ file: path.basename(file), line: i+1, tier, title, ...v });
  });
  return rows;
}

const files = [path.join(TMS_DIR,'todo.md'), path.join(TMS_DIR,'in-progress.md')];
if (includeBacklog) files.push(path.join(TMS_DIR,'backlog.md'));

let all = [];
for (const f of files) all = all.concat(scanFile(f));

const rank = { 'OVERDUE-HARD':0, 'OVERDUE-TIER':1, 'NEAR':2, 'OK':3 };
all.sort((a,b) => (rank[a.verdict]-rank[b.verdict]) || ((b.age||0)-(a.age||0)));

const flagged = all.filter(r => r.verdict !== 'OK');

if (asJson) {
  const items = flagged.map(r => ({
    ...r,
    deadlines: r.deadlines.map(x => ({ date: ymd(x.date), yearShifted: x.yearShifted, hasYear: x.hasYear })),
  }));
  console.log(JSON.stringify({ today: ymd(TODAY), total: all.length, flagged: flagged.length, items }, null, 2));
} else if (flagged.length === 0) {
  console.log('TMS expiry-review: OK — no expired/near-expiry [Ephemeral]/[Sprint]/[Strategic] tasks in todo.md + in-progress.md.');
} else {
  const BADGE = { 'OVERDUE-HARD':'🔴 OVERDUE (deadline)', 'OVERDUE-TIER':'🟠 OVER TIER', 'NEAR':'🟡 NEAR' };
  console.log(`TMS expiry-review — ${flagged.length} task(s) to review (HITL: extend / remove->done / park->backlog):\n`);
  for (const r of flagged) {
    const loggedPart = r.age != null ? `, logged ${r.age}d ago` : '';
    console.log(`${BADGE[r.verdict]} · ${r.file}:${r.line} · [${r.tier}]${loggedPart} — ${r.reason}`);
    console.log(`   «${r.title}»`);
  }
  if (flagged.some(r => r.deadlines.some(x => x.yearShifted))) {
    console.log('\n* year rollover: the year was missing from the line and shifted across the threshold (deadline -> next year, logged date -> previous year).');
  }
  const noYear = flagged.filter(r => r.deadlines.some(x => !x.hasYear)).length;
  if (noYear) {
    console.log(`⚠️  ${noYear} deadline(s) without a year — write \`due:YYYY-MM-DD\`: without a year the script has to guess.`);
  }
  console.log('\n→ Put each item to the user one by one; the user decides. Apply afterwards (never auto).');
}
process.exit(0);