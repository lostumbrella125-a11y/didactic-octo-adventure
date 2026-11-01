#!/usr/bin/env python3
"""Render eval/scores/scores-<date>.json into one self-contained HTML dashboard.

Usage: python eval/dashboard.py eval/scores/scores-2026-11-01.json reports/eval-dashboard-2026-11-01.html [BASELINE_SCORES.json]
With a baseline scores file, the dashboard adds a table comparing every headline number to that run.
No external libraries: the data is embedded as JSON and drawn with inline SVG.
"""
import json
import sys
from pathlib import Path

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gita Eval Scores</title>
<style>
:root{
  color-scheme: light;
  --bg:#f6f6f4; --surface:#fcfcfb; --surface-2:#f0efec; --border:#e2e1dc;
  --text:#0b0b0b; --text-2:#52514e; --muted:#7a7974; --grid:#e8e7e2;
  --s1:#2a78d6; --s2:#eb6834; --s3:#1a9e86;
  --good:#0ca30c; --warn:#b07800; --crit:#d03b3b; --crit-bg:#fbeaea;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    color-scheme: dark;
    --bg:#121211; --surface:#1a1a19; --surface-2:#242422; --border:#33332f;
    --text:#f0efec; --text-2:#c3c2b7; --muted:#8f8e86; --grid:#2c2c29;
    --s1:#3987e5; --s2:#d95926; --s3:#26b89c;
    --good:#0ca30c; --warn:#fab219; --crit:#e66767; --crit-bg:#3a1f1f;
  }
}
:root[data-theme="dark"]{
  color-scheme: dark;
  --bg:#121211; --surface:#1a1a19; --surface-2:#242422; --border:#33332f;
  --text:#f0efec; --text-2:#c3c2b7; --muted:#8f8e86; --grid:#2c2c29;
  --s1:#3987e5; --s2:#d95926; --s3:#26b89c;
  --good:#0ca30c; --warn:#fab219; --crit:#e66767; --crit-bg:#3a1f1f;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:16px;margin:0 0 4px}
.sub{color:var(--text-2);margin:0 0 20px}
.note{color:var(--muted);font-size:12.5px;margin:6px 0 0}
section.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px;margin:0 0 18px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:0 0 18px}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.tile .lab{color:var(--text-2);font-size:12.5px}
.tile .val{font-size:32px;font-weight:650;letter-spacing:-.5px;line-height:1.2;font-variant-numeric:tabular-nums}
.tile .ctx{color:var(--muted);font-size:12px}
.tile.crit{border-color:var(--crit);background:var(--crit-bg)}
.tile.crit .val{color:var(--crit)}
.badge{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;font-weight:600;padding:1px 7px;border-radius:999px;border:1px solid currentColor;white-space:nowrap}
.badge.crit{color:var(--crit)} .badge.ok{color:var(--good)} .badge.warn{color:var(--warn)}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--text-2);margin:8px 0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 4px}
.tabs button{font:inherit;font-size:12.5px;padding:4px 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text-2);cursor:pointer}
.tabs button[aria-pressed="true"]{background:var(--text);color:var(--surface);border-color:var(--text)}
.chart-wrap{position:relative;overflow-x:auto}
svg text{fill:var(--text-2);font-size:12px}
svg .axis{stroke:var(--border)} svg .grid{stroke:var(--grid)}
.tip{position:absolute;pointer-events:none;background:var(--text);color:var(--surface);font-size:12px;padding:6px 8px;border-radius:6px;opacity:0;transition:opacity .1s;white-space:nowrap;z-index:5}
.tbl-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;vertical-align:top;padding:7px 8px;border-bottom:1px solid var(--border)}
th{color:var(--text-2);font-weight:600;font-size:12px;position:sticky;top:0;background:var(--surface)}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
code,.ids{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}
a{color:var(--s1)}
.ids .hit{color:var(--good);font-weight:600} .ids .miss{color:var(--crit);font-weight:600}
ul.reasons{margin:0;padding-left:16px}
details.q{border:1px solid var(--border);border-radius:8px;margin:0 0 8px;background:var(--surface)}
details.q>summary{cursor:pointer;padding:9px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;list-style:none}
details.q>summary::-webkit-details-marker{display:none}
details.q>summary::before{content:"▸";color:var(--muted)}
details.q[open]>summary::before{content:"▾"}
details.q .body{padding:4px 14px 14px;border-top:1px solid var(--border)}
.kv{display:grid;grid-template-columns:170px 1fr;gap:4px 12px;font-size:13px;margin:10px 0}
.kv dt{color:var(--text-2)} .kv dd{margin:0}
.answer{white-space:pre-wrap;background:var(--surface-2);border-radius:6px;padding:10px;font-size:12.5px;max-height:320px;overflow:auto}
.qtext{flex:1 1 300px;min-width:0}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 12px}
.filters select,.filters input{font:inherit;font-size:13px;padding:4px 8px;border-radius:6px;border:1px solid var(--border);background:var(--surface);color:var(--text)}
.cmp td.num,.cmp th.num{text-align:right}
.cmp .up{color:var(--good);font-weight:600} .cmp .down{color:var(--crit);font-weight:600} .cmp .same{color:var(--muted)}
.cmp tr.grp td{background:var(--surface-2);font-weight:600;font-size:12px;color:var(--text-2)}
.diff del{color:var(--crit);text-decoration:line-through} .diff ins{color:var(--good);text-decoration:none;font-weight:600}
@media (max-width:640px){.kv{grid-template-columns:1fr}.tile .val{font-size:26px}}
</style>
</head>
<body>
<main>
  <h1>Gita search eval: scores for run <span id="rdate"></span></h1>
  <p class="sub" id="subline"></p>

  <div class="tiles" id="tiles"></div>

  <section class="card" id="cmpCard" hidden>
    <h2>This run vs <span id="cmpBase"></span></h2>
    <p class="note" id="cmpNote"></p>
    <div class="tbl-wrap"><table class="cmp" id="cmpTbl"><thead><tr><th>Headline number</th><th class="num" id="cmpHBase"></th><th class="num" id="cmpHNew"></th><th class="num">Change</th><th>Note</th></tr></thead><tbody></tbody></table></div>
  </section>

  <section class="card" id="costCard">
    <h2>Time and cost per answer (Run B)</h2>
    <p class="note" id="costNote"></p>
    <div class="tbl-wrap"><table class="cmp" id="costTbl"><thead><tr><th>Per answer</th><th class="num">Average</th><th class="num">Median</th><th class="num">90th pct</th><th class="num">Worst case</th><th>Worst question</th><th class="num" id="costHBase">Previous run avg / worst</th></tr></thead><tbody></tbody></table></div>
  </section>

  <section class="card">
    <h2>Scores by question type: Run A (raw hybrid_search) vs Run B (agent)</h2>
    <div class="tabs" id="metricTabs" role="group" aria-label="Metric"></div>
    <div class="legend" id="legend"></div>
    <div class="chart-wrap" id="chart"></div>
    <p class="note" id="metricNote"></p>
  </section>

  <section class="card">
    <h2>Failed questions <span class="badge warn" id="failCount"></span></h2>
    <p class="note">Worst first: CRITICAL grounding failures, then missed must_have verses, low Run A recall and low citation precision. A question fails if any of: a grounding failure; Run A has no must_have verse in its top 5; Run B leaves out a must_have verse; Run B citation precision is under 0.50 (answerable questions only); or, on a not_addressed question, Run B doesn't clearly say the Gita doesn't directly address it, or cites verses without framing them as interpretation.</p>
    <div class="tbl-wrap"><table id="failTbl"><thead><tr><th>ID</th><th>Type</th><th>Question</th><th>Expected (must_have / acceptable)</th><th>Run A top 10</th><th>Run B cited</th><th>Failure reason</th></tr></thead><tbody></tbody></table></div>
  </section>

  <section class="card">
    <h2>Grounding failures <span class="badge crit" id="gCount"></span></h2>
    <p class="note" id="gNote"></p>
    <div class="tbl-wrap"><table id="gTbl"><thead><tr><th>Severity</th><th>ID</th><th>Check</th><th>Verse</th><th>Quoted in answer</th><th>Stored in data/gita.json</th><th>Detail</th></tr></thead><tbody></tbody></table></div>
  </section>

  <section class="card">
    <h2>Per-question detail (all <span id="nq"></span>)</h2>
    <div class="filters">
      <select id="fType" aria-label="Filter by type"><option value="">All types</option></select>
      <select id="fStatus" aria-label="Filter by status"><option value="">All</option><option value="failed">Failed</option><option value="passed">Passed</option><option value="crit">Grounding failure</option></select>
      <button class="tabs" id="expandAll" style="all:unset;cursor:pointer;color:var(--s1);font-size:13px">Expand all</button>
    </div>
    <div id="qlist"></div>
  </section>

  <p class="note" id="method"></p>
</main>
<div class="tip" id="tip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = v => v == null ? '—' : (v*100).toFixed(0) + '%';
const f2 = v => v == null ? '—' : v.toFixed(2);
const TYPE_LABEL = {direct_lookup:'Direct lookup', topic:'Topic', life_situation:'Life situation', speaker_chapter:'Speaker / chapter', not_addressed:'Not addressed'};
const tl = t => TYPE_LABEL[t] || t;

$('#rdate').textContent = D.run_label || D.run_date;
$('#subline').innerHTML = `${D.overall.n} questions. Run file <code>${esc(D.inputs.run)}</code>, answer key <code>${esc(D.inputs.answer_key)}</code>, verse text <code>${esc(D.inputs.gita)}</code>.`;
$('#nq').textContent = D.questions.length;

// ---------- tiles
const O = D.overall, G = D.grounding, RW = D.run_a_rewrite || {available:false};
const rwCtx = RW.available
  ? ` · rewriting on ${pct(RW.on['hit@5'])} vs off ${pct(RW.off['hit@5'])}`
  : ' · rewriting on/off: not in this results file';
const tiles = [
  {lab:'Run A hit@5 (' + (D.run_a_mode === 'rewrite_on' ? 'rewriting on' : (D.run_a_mode || 'rewriting ?')) + ')', val:pct(O.run_a['hit@5']), ctx:`any must_have verse in top 5 · hit@10 ${pct(O.run_a['hit@10'])} · recall@10 ${pct(O.run_a['recall@10'])} (45 answerable questions)${rwCtx}`},
  {lab:'Run B citation precision', val:pct(O.run_b.citation_precision), ctx:`cited ids in must_have ∪ acceptable · answerable questions only; not_addressed is scored on framing instead`},
  {lab:'Grounding failures', val:String(G.critical_failures), ctx:`in ${G.questions_affected} questions · ${G.quotes_exact} of ${G.quotes_checked} verse spans exact (${G.sanskrit_spans_checked} IAST outside quote marks, ${G.placeholder_quotes} {{quote}}s)`, crit:G.critical_failures>0},
  {lab:'Run B must_have recall', val:pct(O.run_b.must_have_recall), ctx:`not_addressed passed: ${O.run_b.not_addressed_correct_count} (says so ${O.run_b.not_addressed_says_so_count} · verses framed as interpretation ${O.run_b.not_addressed_framed_count})`},
];
const C = D.cost_per_answer || {};
if (C.seconds) tiles.push({lab:'Time per answer', val:C.seconds.mean.toFixed(1)+' s', ctx:`average · worst ${C.seconds.max.toFixed(1)} s (${C.seconds.max_qid}) · median ${C.seconds.median.toFixed(1)} s`});
if (C.cost_usd) tiles.push({lab:'Cost per answer', val:'$'+C.cost_usd.mean.toFixed(3), ctx:`average, estimated · worst $${C.cost_usd.max.toFixed(3)} (${C.cost_usd.max_qid}) · total $${C.cost_usd.total.toFixed(2)} for ${C.cost_usd.n} answers`});
const SM = D.stored_text_mentions;
if (SM) tiles.push({lab:'Answers mentioning typos / stored text', val:String(SM.count), ctx: SM.count ? 'should be 0: ' + SM.questions.join(', ') : 'none: data problems go to report_data_issue instead', crit: SM.count > 0});
$('#tiles').innerHTML = tiles.map(t => `<div class="tile${t.crit?' crit':''}"><div class="lab">${t.crit?'<span class="badge crit">✕ CRITICAL</span> ':''}${esc(t.lab)}</div><div class="val">${esc(t.val)}</div><div class="ctx">${esc(t.ctx)}</div></div>`).join('');

// ---------- comparison with a baseline run
if (D.baseline) {
  const B = D.baseline, BO = B.overall, BG = B.grounding, BRW = B.run_a_rewrite || {available:false};
  $('#cmpCard').hidden = false;
  $('#cmpBase').textContent = B.label;
  $('#cmpHBase').textContent = B.label; $('#cmpHNew').textContent = 'This run (' + (D.run_label || D.run_date) + ')';
  $('#cmpNote').innerHTML = esc(B.note || '');
  const frac = s => { if (s == null) return null; const [a,b] = String(s).split('/').map(Number); return b ? a/b : null; };
  // [label, base value, new value, kind ('pct'|'count'|'frac'), higherIsBetter, note]
  const rwOn = m => RW.available ? RW.on[m] : (D.run_a_mode === 'rewrite_on' ? O.run_a[m] : null),
        rwOff = m => RW.available ? RW.off[m] : (D.run_a_mode === 'rewrite_on' ? null : O.run_a[m]);
  const bOn = m => BRW.available ? BRW.on[m] : (B.run_a_mode === 'rewrite_on' ? BO.run_a[m] : null),
        bOff = m => BRW.available ? BRW.off[m] : (B.run_a_mode === 'rewrite_on' ? null : BO.run_a[m]);
  const BC = B.cost_per_answer || {}, CC = D.cost_per_answer || {};
  const cv = (c, k, f) => c && c[k] ? c[k][f] : null;
  const rows = [
    ['Run A: hybrid_search top 10 (45 answerable questions)'],
    ['hit@5 (rewriting on, headline)', bOn('hit@5'), rwOn('hit@5'), 'pct', true, 'Query rewriting is on by default; the headline Run A is judged with it on.'],
    ['hit@10 (rewriting on)', bOn('hit@10'), rwOn('hit@10'), 'pct', true, ''],
    ['recall@10 (rewriting on)', bOn('recall@10'), rwOn('recall@10'), 'pct', true, ''],
    ['hit@5 (rewriting off)', bOff('hit@5'), rwOff('hit@5'), 'pct', true, 'For reference.'],
    ['hit@10 (rewriting off)', bOff('hit@10'), rwOff('hit@10'), 'pct', true, ''],
    ['recall@10 (rewriting off)', bOff('recall@10'), rwOff('recall@10'), 'pct', true, ''],
    ['Run B: agent'],
    ['Citation precision', BO.run_b.citation_precision, O.run_b.citation_precision, 'pct', true, 'Answerable questions; ids re-extracted from the answer, ranges expanded.'],
    ['Citation precision (run\'s own extraction)', BO.run_b.citation_precision_run_extraction, O.run_b.citation_precision_run_extraction, 'pct', true, ''],
    ['must_have recall', BO.run_b.must_have_recall, O.run_b.must_have_recall, 'pct', true, ''],
    ['not_addressed passed', BO.run_b.not_addressed_correct_count, O.run_b.not_addressed_correct_count, 'frac', true, ''],
    ['not_addressed score', BO.run_b.not_addressed_score, O.run_b.not_addressed_score, 'f2', true, '0 / 0.5 / 1 per question, averaged.'],
    ['Grounding and failures'],
    ['Grounding failures (CRITICAL)', BG.critical_failures, G.critical_failures, 'count', false, ''],
    ['Questions with a grounding failure', BG.questions_affected, G.questions_affected, 'count', false, ''],
    ['Questions with verse text outside placeholders', BG.verse_text_in_prose_questions, G.verse_text_in_prose_questions, 'count', false, 'Baseline answers were free text (no placeholders), so this was information only there.'],
    ['Failed questions', BO.failed_questions, O.failed_questions, 'count', false, 'Any failure rule (see Failed questions below).'],
    ['Answers mentioning typos / stored text', B.stored_text_mentions ? B.stored_text_mentions.count : null, SM ? SM.count : null, 'count', false, 'Sentences like "the stored transliteration may contain a typo". Should be 0.'],
    ['Time and cost per answer (Run B)'],
    ['Average time (s)', cv(BC,'seconds','mean'), cv(CC,'seconds','mean'), 's', false, 'Wall time for the whole answer: agent attempts, checks, rendering.'],
    ['Worst-case time (s)', cv(BC,'seconds','max'), cv(CC,'seconds','max'), 's', false, ''],
    ['Average cost (USD)', cv(BC,'cost_usd','mean'), cv(CC,'cost_usd','mean'), 'usd', false, 'Estimated: the CLI\'s total_cost_usd, plus query rewriting where reported.'],
    ['Worst-case cost (USD)', cv(BC,'cost_usd','max'), cv(CC,'cost_usd','max'), 'usd', false, ''],
    ['Average tool calls', cv(BC,'tool_calls','mean'), cv(CC,'tool_calls','mean'), 'f1', null, ''],
    ['Most tool calls', cv(BC,'tool_calls','max'), cv(CC,'tool_calls','max'), 'count', null, ''],
  ];
  const fmt = (v, k) => v == null ? '—' : k === 'pct' ? pct(v) : k === 'f2' ? f2(v) : k === 's' || k === 'f1' ? v.toFixed(1) : k === 'usd' ? '$' + v.toFixed(3) : String(v);
  $('#cmpTbl tbody').innerHTML = rows.map(r => {
    if (r.length === 1) return `<tr class="grp"><td colspan="5">${esc(r[0])}</td></tr>`;
    const [lab, b, n, k, hib, note] = r;
    const bv = k === 'frac' ? frac(b) : b, nv = k === 'frac' ? frac(n) : n;
    let ch = '—', cls = 'same';
    if (bv != null && nv != null) {
      const d = nv - bv;
      cls = Math.abs(d) < 1e-9 || hib == null ? 'same' : ((d > 0) === hib ? 'up' : 'down');
      ch = Math.abs(d) < 1e-9 ? 'no change'
         : (d > 0 ? '+' : '−') + (k === 'pct' || k === 'frac' ? (Math.abs(d)*100).toFixed(1) + ' pts' : k === 'f2' ? Math.abs(d).toFixed(2)
            : k === 's' || k === 'f1' ? Math.abs(d).toFixed(1) : k === 'usd' ? '$' + Math.abs(d).toFixed(3) : String(Math.abs(d)));
    }
    return `<tr><td>${esc(lab)}</td><td class="num">${esc(fmt(b, k))}</td><td class="num">${esc(fmt(n, k))}</td><td class="num ${cls}">${esc(ch)}</td><td class="note">${esc(note)}</td></tr>`;
  }).join('');
}

// ---------- time and cost per answer
(function(){
  const C = D.cost_per_answer || {}, BC = D.baseline ? (D.baseline.cost_per_answer || {}) : null;
  if (!C.seconds && !C.cost_usd) { $('#costCard').hidden = true; return; }
  const rowsDef = [['Time (s)','seconds',v=>v.toFixed(1)], ['Estimated cost (USD)','cost_usd',v=>'$'+v.toFixed(3)],
    ['Tokens','tokens',v=>Math.round(v).toLocaleString('en')], ['Tool calls','tool_calls',v=>v.toFixed(1)], ['Tool rounds','tool_rounds',v=>v.toFixed(1)]];
  $('#costHBase').textContent = D.baseline ? D.baseline.label + ': avg / worst' : 'Previous run';
  $('#costTbl tbody').innerHTML = rowsDef.filter(r => C[r[1]]).map(([lab,k,f]) => {
    const c = C[k], b = BC && BC[k];
    return `<tr><td>${esc(lab)}</td><td class="num">${f(c.mean)}</td><td class="num">${f(c.median)}</td><td class="num">${f(c.p90)}</td><td class="num">${f(c.max)}</td><td><a href="#q-${c.max_qid}">${esc(c.max_qid)}</a></td><td class="num">${b ? f(b.mean)+' / '+f(b.max) : '—'}</td></tr>`;
  }).join('');
  const forced = C.forced_final_answers || [];
  $('#costNote').innerHTML = `${C.seconds ? C.seconds.n : C.cost_usd.n} answers. Time is wall time for the whole answer (every agent attempt, the checks and rendering). Cost is estimated from the Claude Code CLI's <code>total_cost_usd</code> per agent process, plus the query rewriting the search tools did for that answer. Tool rounds: at most 8 per attempt; ${forced.length ? `the final answer was forced at the limit for ${forced.map(esc).join(', ')}` : 'no answer reached the limit'}.` + (D.baseline ? ` The previous run's numbers come from its results file (${esc(D.baseline.label)}; its agent ran with query rewriting off).` : '');
})();

// ---------- chart
const types = Object.keys(D.by_type);
const METRICS = [
  {key:'recall', label:'must_have recall', aKey:'recall@10', a:t=>D.by_type[t].run_a['recall@10'], b:t=>D.by_type[t].run_b.must_have_recall,
   aName:'recall@10', bName:'must_have recall (cited)', note:'Share of must_have verses found: in Run A\'s top 10, or cited in Run B\'s answer. The one metric measured the same way for both runs.'},
  {key:'hit', label:'Hit rate', aKey:'hit@5', a:t=>D.by_type[t].run_a['hit@5'], b:t=>D.by_type[t].run_b.hit,
   aName:'hit@5', bName:'any must_have cited', note:'Run A: any must_have verse in the top 5. Run B: any must_have verse cited in the answer (the agent returns no ranking, so there is no @5).'},
  {key:'hit10', label:'Run A hit@10', aKey:'hit@10', a:t=>D.by_type[t].run_a['hit@10'], b:t=>D.by_type[t].run_b.hit,
   aName:'hit@10', bName:'any must_have cited', note:'Run A: any must_have verse in the top 10.'},
  {key:'prec', label:'Run B citation precision', a:null, b:t=>D.by_type[t].run_b.citation_precision,
   aName:'', bName:'citation precision', note:'Share of the ids Run B cites that are in must_have or acceptable. Run A has no citations. Not scored for not_addressed questions: those pass if the answer clearly says the Gita doesn\'t directly address the topic and frames any verses it cites as interpretation.'},
];
let cur = METRICS[0];
$('#metricTabs').innerHTML = METRICS.map((m,i)=>`<button data-i="${i}" aria-pressed="${i===0}">${esc(m.label)}</button>`).join('');
$('#metricTabs').addEventListener('click', e => {
  const b = e.target.closest('button'); if(!b) return;
  cur = METRICS[+b.dataset.i];
  document.querySelectorAll('#metricTabs button').forEach(x=>x.setAttribute('aria-pressed', x===b));
  drawChart();
});
const tip = $('#tip');
function showTip(e, html){ tip.innerHTML = html; tip.style.opacity = 1; const r = $('#chart').getBoundingClientRect();
  const x = e.clientX + window.scrollX + 12, y = e.clientY + window.scrollY - 10; tip.style.left = x+'px'; tip.style.top = y+'px'; }
function hideTip(){ tip.style.opacity = 0; }
function drawChart(){
  const W = Math.max(560, $('#chart').clientWidth || 900), H = 300, m = {t:24,r:12,b:44,l:44};
  const iw = W-m.l-m.r, ih = H-m.t-m.b, gw = iw/types.length;
  const rwFn = side => t => (RW.by_type[t] || {})[side] ? RW.by_type[t][side][cur.aKey] : null;
  const aSeries = !cur.a ? [] : RW.available
    ? [{fn:rwFn('off'), c:'var(--s1)', name:'Run A rewriting off · '+cur.aName}, {fn:rwFn('on'), c:'var(--s3)', name:'Run A rewriting on · '+cur.aName}]
    : [{fn:cur.a, c:'var(--s1)', name:'Run A · '+cur.aName}];
  const series = [...aSeries, {fn:cur.b, c:'var(--s2)', name:'Run B · '+cur.bName}];
  $('#legend').innerHTML = (RW.available
    ? '<span><i style="background:var(--s1)"></i>Run A: hybrid_search top 10, query rewriting off</span><span><i style="background:var(--s3)"></i>Run A: query rewriting on</span>'
    : '<span><i style="background:var(--s1)"></i>Run A: raw hybrid_search, top 10</span>') + '<span><i style="background:var(--s2)"></i>Run B: agent with tools</span>';
  const bw = Math.min(42, (gw*0.6)/series.length), gap = 2;
  const y = v => m.t + ih - v*ih;
  let s = `<svg width="${W}" height="${H}" role="img" aria-label="${esc(cur.label)} by question type">`;
  for (const g of [0,.25,.5,.75,1]) s += `<line class="grid" x1="${m.l}" x2="${W-m.r}" y1="${y(g)}" y2="${y(g)}"/><text x="${m.l-8}" y="${y(g)+4}" text-anchor="end">${g*100}%</text>`;
  types.forEach((t,i) => {
    const cx = m.l + gw*i + gw/2, total = series.length*bw + (series.length-1)*gap;
    series.forEach((se,j) => {
      const v = se.fn(t), x = cx - total/2 + j*(bw+gap);
      if (v == null) { s += `<text x="${x+bw/2}" y="${y(0)-6}" text-anchor="middle" style="font-size:11px">n/a</text>`; return; }
      const h = Math.max(v*ih, v>0?2:0), top = y(0)-h, r = Math.min(4, h, bw/2);
      const path = h>0 ? `M${x},${y(0)} V${top+r} Q${x},${top} ${x+r},${top} H${x+bw-r} Q${x+bw},${top} ${x+bw},${top+r} V${y(0)} Z` : '';
      const n = D.by_type[t].n;
      s += `<path d="${path}" fill="${se.c}"/>`;
      s += `<text x="${x+bw/2}" y="${top-5}" text-anchor="middle" style="font-size:11px;fill:var(--text)">${(v*100).toFixed(0)}</text>`;
      s += `<rect x="${x-2}" y="${m.t}" width="${bw+4}" height="${ih}" fill="transparent" data-tip="${esc(`<b>${tl(t)}</b> (n=${n})<br>${se.name}: ${(v*100).toFixed(1)}%`)}"/>`;
    });
    s += `<text x="${cx}" y="${H-m.b+18}" text-anchor="middle">${esc(tl(t))}</text><text x="${cx}" y="${H-m.b+33}" text-anchor="middle" style="font-size:11px;fill:var(--muted)">n=${D.by_type[t].n}</text>`;
  });
  s += `<line class="axis" x1="${m.l}" x2="${W-m.r}" y1="${y(0)}" y2="${y(0)}"/></svg>`;
  $('#chart').innerHTML = s;
  $('#chart').querySelectorAll('rect[data-tip]').forEach(r => { r.addEventListener('mousemove', e=>showTip(e, r.dataset.tip)); r.addEventListener('mouseleave', hideTip); });
  const rwNote = RW.available
    ? ` Run A rewriting on vs off (${RW.n} questions): hit@5 ${pct(RW.on['hit@5'])} vs ${pct(RW.off['hit@5'])}, hit@10 ${pct(RW.on['hit@10'])} vs ${pct(RW.off['hit@10'])}, recall@10 ${pct(RW.on['recall@10'])} vs ${pct(RW.off['recall@10'])}.`
    : ' Run A with query rewriting on vs off: not reported, because this results file has only one Run A (no rewriting variant).';
  $('#metricNote').textContent = cur.note + ' Not addressed questions have no must_have verses, so recall and hit are n/a for them.' + rwNote;
}
drawChart(); window.addEventListener('resize', drawChart);

// ---------- helpers for ids
function idList(ids, must, acc){
  if (!ids || !ids.length) return '<span style="color:var(--muted)">none</span>';
  return '<span class="ids">' + ids.map(i => must.includes(i) ? `<span class="hit" title="must_have">${i}</span>` : acc.includes(i) ? `<span title="acceptable">${i}</span>` : `<span style="color:var(--muted)" title="not in key">${i}</span>`).join(', ') + '</span>';
}
function expected(q){
  if (!q.must_have.length) return `<span class="ids">— none (expected: not addressed)</span>${q.acceptable.length?`<br><span class="ids" style="color:var(--muted)">acc: ${q.acceptable.join(', ')}</span>`:''}`;
  return `<span class="ids"><b>${q.must_have.join(', ')}</b>${q.acceptable.length?` / ${q.acceptable.join(', ')}`:''}</span>`;
}

// ---------- failed table
const failed = D.questions.filter(q=>q.failed).sort((a,b)=>b.badness-a.badness);
$('#failCount').textContent = `${failed.length} of ${D.questions.length}`;
$('#failTbl tbody').innerHTML = failed.map(q => `<tr>
  <td class="num"><a href="#q-${q.id}">${q.id}</a></td><td>${esc(tl(q.type))}</td><td>${esc(q.question)}</td>
  <td>${expected(q)}</td>
  <td>${idList(q.run_a.top10, q.must_have, q.acceptable)}</td>
  <td>${idList(q.run_b.cited_ids, q.must_have, q.acceptable)}</td>
  <td><ul class="reasons">${q.failure_reasons.map(r=>`<li>${r.startsWith('CRITICAL')?'<span class="badge crit">✕ CRITICAL</span> '+esc(r.replace('CRITICAL ','')):esc(r)}</li>`).join('')}</ul></td></tr>`).join('');

// ---------- grounding table
function wordDiff(a, b){ // word-level diff of quote vs stored text; punctuation/case ignored when pairing words
  const A = a.split(/\s+/), B = b.split(/\s+/), k = w => w.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu,'');
  const n=A.length, m=B.length, L = Array.from({length:n+1},()=>new Array(m+1).fill(0));
  for (let i=n-1;i>=0;i--) for (let j=m-1;j>=0;j--) L[i][j] = k(A[i])===k(B[j]) ? L[i+1][j+1]+1 : Math.max(L[i+1][j], L[i][j+1]);
  let i=0,j=0,qa=[],sb=[];
  while(i<n&&j<m){ if(k(A[i])===k(B[j])){qa.push(esc(A[i]));sb.push({w:B[j],t:'eq'});i++;j++;} else if(L[i+1][j]>=L[i][j+1]){qa.push(`<del>${esc(A[i])}</del>`);i++;} else {sb.push({w:B[j],t:'ins'});j++;} }
  while(i<n) qa.push(`<del>${esc(A[i++])}</del>`); while(j<m) sb.push({w:B[j++],t:'ins'});
  // words of the verse before/after the quoted stretch are context, not differences
  let s0 = sb.findIndex(x=>x.t==='eq'), s1 = sb.length-1-[...sb].reverse().findIndex(x=>x.t==='eq');
  if (s0 < 0) { s0 = 0; s1 = sb.length-1; }
  const out = sb.map((x,idx) => idx<s0||idx>s1 ? `<span style="color:var(--muted)">${esc(x.w)}</span>` : x.t==='ins' ? `<ins>${esc(x.w)}</ins>` : esc(x.w));
  return [qa.join(' '), out.join(' ')];
}
$('#gCount').textContent = `${G.critical_failures} CRITICAL`;
$('#gNote').innerHTML = `Checks: every id the agent cites exists in <code>data/gita.json</code> (also every Run A result and tool result); every quoted span that is verse text matches the stored text exactly and matches the verse it is attributed to; Sanskrit/IAST is checked the same way in italics or plain text, not only in quote marks; placeholders (<code>{{verse:ID}}</code>, <code>{{verse:A-B}}</code>, <code>{{quote:ID|text}}</code>) must cite real verses, and every <code>{{quote}}</code> must be an exact substring of its own verse; in placeholder-format answers, any verse text outside a placeholder is CRITICAL. This run's answers are <b>${D.answer_format === 'placeholders' ? 'placeholder format' : 'free text (no placeholders)'}</b>${D.answer_format === 'placeholders' ? '' : `, so the ${G.verse_text_in_prose} verse-text spans written into the prose are listed per question but not counted as failures`}. ${G.quotes_checked} verse spans checked, ${G.quotes_exact} exact, ${G.quotes_not_verse_text} are the agent's own wording rather than verse text. Comparison ignores whitespace, quote-mark style, the case of the first letter and punctuation at the very ends of a quote; <code>…</code> and <code>[...]</code> split a quote into separately checked fragments. Words only in the quote are <span class="diff"><del>struck</del></span>, words only in the stored text are <span class="diff"><ins>bold</ins></span>, the rest of the verse is grey.`;
$('#gTbl tbody').innerHTML = G.failures.length ? G.failures.map(g => {
  let q = esc(g.quoted||''), st = esc(g.stored||'');
  if (g.quoted && g.stored) [q, st] = wordDiff(g.quoted, g.stored);
  return `<tr><td><span class="badge crit">✕ ${g.severity}</span></td><td class="num"><a href="#q-${g.qid}">${g.qid}</a></td><td><code>${esc(g.check)}</code></td><td class="ids">${esc(g.verse||'')}</td><td class="diff">${q}</td><td class="diff">${st}</td><td>${esc(g.detail)}</td></tr>`;
}).join('') : '<tr><td colspan="7">No grounding failures.</td></tr>';

// ---------- per-question detail
types.forEach(t => $('#fType').insertAdjacentHTML('beforeend', `<option value="${t}">${esc(tl(t))}</option>`));
function statusBadge(q){
  if (q.grounding.failures) return '<span class="badge crit">✕ grounding</span>';
  return q.failed ? '<span class="badge warn">! failed</span>' : '<span class="badge ok">✓ passed</span>';
}
function quoteRows(q){
  if (!q.grounding.quotes.length) return '<p class="note">No quoted verse text.</p>';
  return '<div class="tbl-wrap"><table><thead><tr><th>Status</th><th>Quote</th><th>Matches</th><th>Attributed to</th></tr></thead><tbody>' + q.grounding.quotes.map(x => {
    const b = x.status==='exact' ? '<span class="badge ok">✓ exact</span>' : x.status==='mismatch' ? '<span class="badge crit">✕ mismatch</span>' : '<span class="badge warn">own words</span>';
    const src = {quote_marks:'quote marks', sanskrit:'IAST, no quote marks', placeholder:'{{quote}} placeholder'}[x.source] || '';
    return `<tr><td>${b}${src?`<div class="note" style="margin:2px 0 0">${esc(src)}</div>`:''}</td><td>${esc(x.text)}</td><td class="ids">${esc(x.matched_verses.join(', '))}</td><td class="ids">${esc(x.attributed_to.join(', '))}</td></tr>`;
  }).join('') + '</tbody></table></div>';
}
function qDetail(q){
  const a = q.run_a, b = q.run_b;
  return `<details class="q" id="q-${q.id}" data-type="${q.type}" data-failed="${q.failed}" data-crit="${q.grounding.failures>0}">
  <summary><code>${q.id}</code> ${statusBadge(q)} <span class="qtext">${esc(q.question)}</span>
    <span class="note" style="margin:0">A hit@5 ${a['hit@5']==null?'n/a':a['hit@5']} · R@10 ${f2(a['recall@10'])} · ${b.not_addressed?`B not-addressed ${f2(b.not_addressed.score)}`:`B prec ${f2(b.citation_precision)} · B recall ${f2(b.must_have_recall)}`}</span></summary>
  <div class="body">
    <dl class="kv">
      <dt>Type</dt><dd>${esc(tl(q.type))}</dd>
      <dt>Expected</dt><dd>${expected(q)}<div class="note">${esc(q.key_reason)}</div></dd>
      <dt>Failure reasons</dt><dd>${q.failure_reasons.length?'<ul class="reasons">'+q.failure_reasons.map(r=>`<li>${esc(r)}</li>`).join('')+'</ul>':'none'}</dd>
      <dt>Run A top 10</dt><dd>${idList(a.top10, q.must_have, q.acceptable)}</dd>
      <dt>Run A scores</dt><dd>hit@5 ${a['hit@5']??'n/a'} · hit@10 ${a['hit@10']??'n/a'} · recall@10 ${f2(a['recall@10'])}${a.first_must_have_rank?` · first must_have at rank ${a.first_must_have_rank}`:''}</dd>
      <dt>Run B cited</dt><dd>${idList(b.cited_ids, q.must_have, q.acceptable)}</dd>
      <dt>Run B scores</dt><dd>${b.not_addressed
        ? `says the Gita doesn't directly address it: ${b.not_addressed.says_not_directly_addressed?'yes':'NO'} · verses framed as interpretation: ${b.not_addressed.verses_framed_as_interpretation==null?'n/a (no verses cited)':b.not_addressed.verses_framed_as_interpretation?'yes':'NO'} · score ${f2(b.not_addressed.score)} (citation precision not scored)`
        : `citation precision ${f2(b.citation_precision)} · must_have recall ${f2(b.must_have_recall)}`} · ${b.tool_call_count} tool calls</dd>
      ${b.cost ? `<dt>Time and cost</dt><dd>${b.cost.seconds==null?'—':b.cost.seconds.toFixed(1)+' s'} · ${b.cost.cost_usd==null?'—':'$'+b.cost.cost_usd.toFixed(3)}${b.cost.tokens!=null?` · ${b.cost.tokens.toLocaleString('en')} tokens`:''}${b.cost.tool_rounds!=null?` · ${b.cost.tool_rounds} tool round(s)`:''}${b.cost.attempts?` · ${b.cost.attempts} attempt(s)`:''}${b.cost.forced_final_answer?' · <b>final answer forced at the tool limit</b>':''}</dd>` : ''}
      ${b.stored_text_mentions && b.stored_text_mentions.length ? `<dt>Mentions stored text</dt><dd><span class="badge crit">✕</span> ${b.stored_text_mentions.map(esc).join('<br>')}</dd>` : ''}
      <dt>Verse text in prose</dt><dd>${q.grounding.verse_text_in_prose.length} span(s)${D.answer_format==='placeholders'?' (CRITICAL: must come from placeholders)':' (free-text answer: informational)'}${q.grounding.placeholders?` · ${q.grounding.placeholders} placeholder(s)`:''}</dd>
      ${b.missing_must_have.length?`<dt>Missing must_have</dt><dd class="ids">${b.missing_must_have.join(', ')}</dd>`:''}
    </dl>
    <h2 style="font-size:13px">Agent answer</h2>
    <div class="answer">${esc(b.answer)}</div>
    <h2 style="font-size:13px;margin-top:12px">Quoted text checks</h2>
    ${quoteRows(q)}
  </div></details>`;
}
$('#qlist').innerHTML = D.questions.map(qDetail).join('');
function applyFilter(){
  const t = $('#fType').value, s = $('#fStatus').value;
  document.querySelectorAll('#qlist details').forEach(d => {
    const ok = (!t || d.dataset.type===t) && (!s || (s==='failed'&&d.dataset.failed==='true') || (s==='passed'&&d.dataset.failed==='false') || (s==='crit'&&d.dataset.crit==='true'));
    d.style.display = ok ? '' : 'none';
  });
}
$('#fType').onchange = applyFilter; $('#fStatus').onchange = applyFilter;
let allOpen = false;
$('#expandAll').onclick = () => { allOpen = !allOpen; document.querySelectorAll('#qlist details').forEach(d=>d.open=allOpen); $('#expandAll').textContent = allOpen?'Collapse all':'Expand all'; };
document.querySelectorAll('a[href^="#q-"]').forEach(a => a.addEventListener('click', () => { const d = document.querySelector(a.getAttribute('href')); if (d) d.open = true; }));

$('#method').innerHTML = 'Cited ids are re-extracted from the answer text (and from placeholders), with ranges such as 12.13–20 counted as every verse in the range. The run\'s own <code>cited_ids</code> extraction (no range expansion) gives citation precision ' + pct(O.run_b.citation_precision_run_extraction) + '. Generated by <code>eval/score.py</code> and <code>eval/dashboard.py</code>.';
</script>
</body>
</html>
"""


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    s = json.loads(src.read_text())
    if len(sys.argv) > 3:
        b = json.loads(Path(sys.argv[3]).read_text())
        s["baseline"] = {"label": b.get("run_label") or f"run-{b.get('run_date')}", "file": sys.argv[3], "overall": b["overall"],
                         "grounding": {k: v for k, v in b["grounding"].items() if k != "failures"},
                         "run_a_rewrite": {k: v for k, v in b.get("run_a_rewrite", {}).items() if k != "questions"},
                         "answer_format": b.get("answer_format"),
                         "run_a_mode": b.get("run_a_mode"),
                         "cost_per_answer": b.get("cost_per_answer"),
                         "stored_text_mentions": b.get("stored_text_mentions"),
                         "note": f"Both runs scored by the same eval/score.py against the same answer key ({s['inputs']['answer_key']}). "
                                 f"Baseline: {b['inputs']['run']} ({b.get('answer_format')} answers). Green = better, red = worse."}
    # Run B "hit": any must_have verse cited (for the side-by-side with Run A hit@k)
    for t, agg in s["by_type"].items():
        qs = [q for q in s["questions"] if q["type"] == t and q["must_have"]]
        agg["run_b"]["hit"] = (round(sum(any(m in q["run_b"]["cited_ids"] for m in q["must_have"]) for q in qs) / len(qs), 4)
                               if qs else None)
    blob = json.dumps(s, ensure_ascii=False).replace("</", "<\\/")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.replace("__DATA__", blob))
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
