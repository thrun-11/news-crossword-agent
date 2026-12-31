"""Builds one self-contained web page: play the puzzles, then see what was learned."""

import json
from pathlib import Path

from .storage import read

PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>News crossword</title>
<style>
:root { --ink:#1d2733; --soft:#5c6875; --line:#d5dce3; --paper:#fbfaf7; --card:#fff; --accent:#1f5f8b; --hit:#dff1e4; --good:#1d6b3a; --bad:#9c3d1c; --focus:#fff3c4 }
@media (prefers-color-scheme: dark) { :root { --ink:#e8ecf0; --soft:#a3afbb; --line:#36424e; --paper:#141a20; --card:#1c242c; --accent:#7fbbe3; --hit:#1e4029; --good:#84d49e; --bad:#f0a184; --focus:#4a4222 } }
* { box-sizing:border-box }
body { margin:0; background:var(--paper); color:var(--ink); font:16px/1.5 system-ui,sans-serif }
main { max-width:1040px; margin:auto; padding:24px 16px 64px }
h1 { font-size:1.7rem; margin:0 0 4px } h2 { font-size:1.2rem; margin:32px 0 8px } h3 { font-size:1rem; margin:16px 0 4px }
p { margin:4px 0 12px } .soft { color:var(--soft) }
button { font:inherit; padding:8px 14px; border:1px solid var(--line); border-radius:6px; background:var(--card); color:var(--ink); cursor:pointer }
button[aria-pressed=true] { background:var(--accent); color:var(--paper); border-color:var(--accent) }
.row { display:flex; flex-wrap:wrap; gap:8px; margin:8px 0 16px }
.play { display:grid; grid-template-columns:minmax(280px,440px) 1fr; gap:24px }
@media (max-width:760px) { .play { grid-template-columns:1fr } }
.grid { display:grid; grid-template-columns:repeat(9,1fr); gap:2px; aspect-ratio:1 }
.cell { position:relative; background:var(--card); border:1px solid var(--soft) }
.cell span { position:absolute; top:1px; left:3px; font-size:.62rem; color:var(--soft); pointer-events:none }
.cell input { width:100%; height:100%; border:0; background:none; color:var(--ink); text-align:center; text-transform:uppercase; font:600 1.15rem system-ui; padding:6px 0 0 }
.cell.on { background:var(--focus) } .cell.right { background:var(--hit) }
.cell input:focus { outline:2px solid var(--accent); outline-offset:-2px }
ol { list-style:none; margin:0; padding:0 } li { padding:4px 6px; border-radius:4px } li.on { background:var(--focus) } li[data-id] { cursor:pointer }
.scroll { overflow-x:auto } table { border-collapse:collapse; width:100%; font-size:.93rem }
th,td { text-align:left; padding:6px 10px 6px 0; border-bottom:1px solid var(--line); vertical-align:top } th { color:var(--soft); font-weight:600 }
a { color:var(--accent) } .good { color:var(--good) } .bad { color:var(--bad) } details { border-top:1px solid var(--line); padding:8px 0 } summary { cursor:pointer; font-weight:600 }
</style>
<main>
<h1>News crossword</h1>
<p class="soft">Each puzzle is written from one day of real news. A good one lets every reader solve 5 or 6 of the 8 words.</p>
<div class="row" id="tabs" role="group" aria-label="Choose a puzzle"></div>
<section class="play"><div><div class="grid" id="grid"></div>
<div class="row" style="margin-top:12px"><button id="check">Check</button><button id="reveal">Reveal</button><button id="clear">Clear</button></div>
<p id="status" role="status" class="soft"></p></div>
<div><h3>Across</h3><ol id="across"></ol><h3>Down</h3><ol id="down"></ol></div></section>
<details id="readers"><summary>How the three AI readers did (shows the answers)</summary><div class="scroll" id="plays"></div></details>
<section id="learning"></section>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent), $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e };
const WHO = {sports_fan:'Sports fan', entertainment_fan:'Entertainment fan', current_affairs_fan:'Current affairs fan'};
const table = (head, rows) => { const t = el('table'), h = t.appendChild(el('thead')).appendChild(el('tr')); head.forEach(x => h.append(el('th', x))); const b = t.appendChild(el('tbody')); rows.forEach(r => { const tr = b.appendChild(el('tr')); r.forEach(c => tr.append(c instanceof Node ? c : el('td', c))) }); return t };
const cellsOf = w => [...w.answer].map((_, i) => [w.row - 1 + (w.direction === 'down' ? i : 0), w.col - 1 + (w.direction === 'across' ? i : 0)] + '');
let P, inputs, active;
function pick(w) { active = w; document.querySelectorAll('.on').forEach(e => e.classList.remove('on')); if (!w) return; cellsOf(w).forEach(c => inputs[c].parentNode.classList.add('on')); document.querySelector(`li[data-id="${w.id}"]`).classList.add('on') }
function open(i) {
  P = D.puzzles[i]; inputs = {}; $('grid').replaceChildren(); $('status').textContent = '';
  [...$('tabs').children].forEach((b, k) => b.setAttribute('aria-pressed', k === i));
  P.grid.forEach((line, r) => [...line].forEach((ch, c) => {
    const box = $('grid').appendChild(el('div')); if (ch === '#') return; box.className = 'cell';
    const first = P.words.find(w => w.row === r + 1 && w.col === c + 1); if (first) box.append(el('span', parseInt(first.id)));
    const key = [r, c] + '', input = box.appendChild(el('input')); input.maxLength = 1; input.autocomplete = 'off'; input.setAttribute('aria-label', `Row ${r + 1}, column ${c + 1}`); inputs[key] = input;
    const here = P.words.filter(w => cellsOf(w).includes(key));
    input.onfocus = () => { if (!here.includes(active)) pick(here[0]); input.select() };
    input.onclick = () => { if (here.length > 1 && input.dataset.was === '1') pick(here.find(w => w !== active)); input.dataset.was = '1' };
    input.onblur = () => input.dataset.was = '';
    input.oninput = () => { input.value = input.value.replace(/[^a-z]/gi, '').toUpperCase(); box.classList.remove('right'); const run = cellsOf(active), n = run.indexOf(key); if (input.value && run[n + 1]) inputs[run[n + 1]].focus() };
    input.onkeydown = e => { const run = cellsOf(active), n = run.indexOf(key), step = {ArrowRight:[0,1], ArrowLeft:[0,-1], ArrowDown:[1,0], ArrowUp:[-1,0]}[e.key];
      if (e.key === 'Backspace' && !input.value && run[n - 1]) { inputs[run[n - 1]].focus(); e.preventDefault() }
      if (step) { const next = inputs[[r + step[0], c + step[1]] + '']; if (next) { next.focus(); e.preventDefault() } } };
  }));
  for (const d of ['across', 'down']) { $(d).replaceChildren(); P.words.filter(w => w.direction === d).forEach(w => { const li = el('li', `${parseInt(w.id)}. ${w.clue} (${w.answer.length})`); li.dataset.id = w.id; li.onclick = () => { pick(w); inputs[cellsOf(w)[0]].focus() }; $(d).append(li) }) }
  const guess = (g, w) => { const a = g.attempts.find(a => a.word === w.id); return !a ? el('td', 'not reached', 'soft') : a.guess === w.answer ? el('td', 'solved', 'good') : el('td', a.guess || 'blank', 'bad') };
  $('plays').replaceChildren(table(['Answer', 'Story', ...P.plays.map(g => `${WHO[g.persona]}: ${g.words_solved}${g.gave_up ? ', gave up' : ''}`)], P.words.map(w => { const td = el('td'), a = td.appendChild(el('a', w.source.title)); if (/^https?:/.test(w.source.url)) a.href = w.source.url; a.rel = 'noreferrer'; return [w.answer, td, ...P.plays.map(g => guess(g, w))] })));
  $('readers').open = false; pick(null);
}
const solved = () => P.words.filter(w => cellsOf(w).every((c, i) => inputs[c].value === w.answer[i]));
$('check').onclick = () => { const s = solved(); document.querySelectorAll('.right').forEach(e => e.classList.remove('right')); s.forEach(w => cellsOf(w).forEach(c => inputs[c].parentNode.classList.add('right'))); $('status').textContent = `${s.length} of 8 words right` };
$('reveal').onclick = () => { P.words.forEach(w => cellsOf(w).forEach((c, i) => inputs[c].value = w.answer[i])); $('status').textContent = 'Answers revealed' };
$('clear').onclick = () => { Object.values(inputs).forEach(i => { i.value = ''; i.parentNode.classList.remove('right') }); $('status').textContent = '' };
D.puzzles.forEach((p, i) => { const b = el('button', new Date(p.news_date + 'T00:00').toLocaleDateString('en-IN', {day:'numeric', month:'short'})); b.onclick = () => open(i); $('tabs').append(b) });
const L = $('learning');
if (D.log.length) {
  L.append(el('h2', 'What the creator learned'), el('p', 'After each round it reads the games and updates what it believes makes a clue easy or hard. It then picks the next eight clues to land every reader on 5 or 6.', 'soft'));
  const score = (e, w) => el('td', `${e.scores[w]} (expected ${e.expected[w].toFixed(1)})`, e.on_target.includes(w) ? 'good' : 'bad'), box = el('div', null, 'scroll');
  box.append(table(['Round', 'News of', ...Object.values(WHO)], D.log.map(e => [e.round, e.news_date, ...Object.keys(WHO).map(w => score(e, w))]))); L.append(box);
  D.log.forEach(e => { const d = L.appendChild(el('details')); d.append(el('summary', `After round ${e.round}`));
    const list = (title, items) => { if (!items.length) return; d.append(el('h3', title)); const u = d.appendChild(el('ul')); u.style.paddingLeft = '20px'; items.forEach(t => u.append(el('li', t))) };
    const plus = n => (n > 0 ? '+' : '') + n;
    list('Clues it planned', Object.entries(e.planned).map(([k, n]) => `${n} ${k}`));
    list('What it changed', e.changed.map(m => `${m.what}: ${plus(m.before)} to ${plus(m.after)}`));
    list('What it now believes, strongest first', e.believes.map(b => `${b.what}: makes a clue ${b.effect > 0 ? 'easier' : 'harder'} (${plus(b.effect)}, give or take ${b.doubt})`)) });
}
if (D.compare) {
  const C = D.compare, best = C.arms.trained, range = r => `${r[0]} to ${r[1]}`;
  L.append(el('h2', 'Did learning help?'), el('p', `The whole five-round training was repeated ${C.trainings} times on different days. Every creator then wrote puzzles for the same ${C.days.length} unseen days.`, 'soft'));
  const box = el('div', null, 'scroll'); box.append(table(['Creator', 'Games on target', 'Average miss from 5–6', 'Error in predicting scores'], Object.entries(C.arms).map(([k, a]) => [k, `${a.hits} of ${a.games} (${Math.round(100 * a.hits / a.games)}%)`, a.miss.toFixed(2), a.forecast_error.toFixed(2)]))); L.append(box);
  L.append(el('p', `Learning cut the average miss by ${best.miss_reduced_by} words (95% range ${range(best.miss_reduced_range)}) and the prediction error by ${best.forecast_error_reduced_by} (95% range ${range(best.forecast_error_reduced_range)}).`));
}
open(0);
</script>
</html>
"""


def build(out):
    """Gather whatever this run has produced so far into one page."""
    files = sorted(out.glob("final/final-*.json"))
    puzzles = [read(f) for f in files] or [
        read(f)["puzzle"]
        for f in sorted(out.glob("train/round-*/result.json"))
        + sorted(out.glob("try/*/*/result.json"))
    ]
    if not puzzles:
        raise ValueError("Nothing to show yet. Run train, final or try first.")
    log = out / "train/improvement.jsonl"
    summary = out / "compare/summary.json"
    data = {
        "puzzles": puzzles,
        "log": [json.loads(x) for x in log.read_text("utf-8").splitlines()]
        if log.exists()
        else [],
        "compare": read(summary) if summary.exists() else None,
    }
    # News text is untrusted. Escape it so it can never close the script tag.
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = Path(out) / "crossword.html"
    page.write_text(PAGE.replace("__DATA__", safe), encoding="utf-8")
    return page
