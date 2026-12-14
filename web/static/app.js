let ST = null, SRC = "wikipedia", lastSources = [];
let ck = {sources: [], sentences: []};

function mark(text, words) {
  let h = esc(text);
  (words || []).filter(w => w.length > 2).forEach(w => {
    h = h.replace(new RegExp(`\\b(${w.replace(/[^a-z0-9]/gi, "")}\\w*)`, "gi"), "<mark>$1</mark>");
  });
  return h;
}

function renderSources(list, note) {
  const el = $("#srcOut");
  if (!list.length) { el.innerHTML = `<div class="empty">${esc(note || "No matching passages found.")}</div>`; return; }
  el.innerHTML = list.map((s, i) => `
    <div class="src" data-i="${i}">
      <div class="hd"><b><span class="idb">${i + 1}</span> ${esc(s.label)}</b>${s.url && s.url.startsWith("https://") ? `<a href="${esc(s.url)}" target="_blank" rel="noopener" class="faint">open</a>` : ""}</div>
      <div class="tx">${mark(s.text, s.matched)}</div>
      <div class="ranks">
        <span class="pill">exact words #${s.keyword_rank ?? "–"}</span>
        <span class="pill">meaning #${s.meaning_rank ?? "–"}</span>
        ${s.matched && s.matched.length ? `<span class="pill g">matched: ${esc(s.matched.slice(0, 4).join(", "))}</span>` : ""}
      </div>
    </div>`).join("");
  $$(".src", el).forEach(d => d.addEventListener("click", e => { if (e.target.tagName !== "A") d.classList.toggle("open"); }));
}

function renderAnswer(a) {
  const n = a.sentences.length, ok = a.sentences.filter(s => s.ok).length;
  const idx = {}; (a.sources || []).forEach((s, i) => idx[s.id] = i + 1);
  const body = a.sentences.map(s => `<span class="s ${s.ok ? "" : "bad"}" title="${esc(s.ok ? "Backed by its source" : s.problems.join("; "))}">${esc(s.text)}${s.citations.map(c => `<sup>[${idx[c] ?? c}]</sup>`).join("")}</span>`).join(" ");
  return `<div class="ans">${body || "<i>The sources don't contain an answer to this.</i>"}</div>
    <div class="row" style="margin-top:8px;flex-wrap:wrap">
      <span class="pill ${ok === n ? "g" : ""}">${ok} of ${n} sentences backed by a source</span>
      ${a.repaired ? `<span class="pill">fixed once after a failed check</span>` : ""}
    </div>`;
}

async function ask() {
  const q = $("#q").value.trim();
  if (q.length < 3) { notify("Ask a question", "Type at least a few words.", "#ff9f0a"); return; }
  $("#askBtn").disabled = true;
  $("#srcOut").innerHTML = `<div class="empty"><span class="spin"></span> Searching ${SRC === "notes" ? "the sample notes" : "Wikipedia"}…</div>`;
  $("#askOut").innerHTML = "";
  try {
    const r = await api("/api/sources", {query: q, source: SRC});
    lastSources = r.results;
    renderSources(r.results);
    if (!ST.live) {
      $("#askOut").innerHTML = `<div class="list" style="font-size:13px">
        <div><b>${r.results.length} passages found.</b> These are what Lerno would answer from, shown on the right.</div>
        <div>Live answers are off on this copy of the site, because each answer is a paid call to Claude. <a href="#" data-open="w-live">How to turn them on</a></div>
        <div>You can still see the checking step at work in the <a href="#w-check">fact checker</a> below.</div></div>`;
      return;
    }
    if (!r.results.length) { $("#askOut").innerHTML = `<div class="empty">No sources found, so Lerno won't guess.</div>`; return; }
    $("#askOut").innerHTML = `<div class="empty"><span class="spin"></span> Writing and checking the answer…</div>`;
    const a = await api("/api/ask", {question: q, source: SRC});
    $("#askOut").innerHTML = renderAnswer(a);
    renderSources(a.sources.map(s => ({...s, matched: []})));
  } catch (e) {
    $("#askOut").innerHTML = `<div class="empty">${esc(e.message)}</div>`;
    if (!lastSources.length) $("#srcOut").innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  } finally { $("#askBtn").disabled = false; }
}

/* ---------- fact checker ---------- */
function loadExample(k) {
  const ex = ST.examples.check[k];
  ck = {sources: ex.sources.map(s => ({...s})), sentences: ex.sentences.map(s => ({text: s.text, citations: [...s.citations]}))};
  $$("#exSeg button").forEach(b => b.classList.toggle("on", b.dataset.k === k));
  drawChecker(); $("#checkOut").innerHTML = "";
}

function drawChecker() {
  $("#srcEdit").innerHTML = ck.sources.map((s, i) => `
    <div class="srcbox"><span class="idb">${s.id}</span>
      <div style="flex:1;min-width:0"><div class="faint" style="font-size:11px;margin-bottom:2px">${esc(s.label)}</div>
      <textarea class="field" rows="4" data-si="${i}" maxlength="4000">${esc(s.text)}</textarea></div></div>`).join("");
  const ids = ck.sources.map(s => s.id).concat([3]);
  $("#sentEdit").innerHTML = ck.sentences.map((s, i) => `
    <div class="sent"><input class="field" data-ti="${i}" maxlength="500" value="${esc(s.text)}">
      ${ids.map(id => `<button class="cite ${s.citations.includes(id) ? "on" : ""}" data-ci="${i}" data-id="${id}" title="${id === 3 ? "A source the tutor was never given" : "Cite source " + id}">${id}</button>`).join("")}
      <button class="x" data-del="${i}" title="Remove">×</button></div>`).join("");
  $$("#srcEdit textarea").forEach(t => t.addEventListener("input", () => ck.sources[t.dataset.si].text = t.value));
  $$("#sentEdit input").forEach(t => t.addEventListener("input", () => ck.sentences[t.dataset.ti].text = t.value));
  $$("#sentEdit .cite").forEach(b => b.addEventListener("click", () => {
    const c = ck.sentences[b.dataset.ci].citations, id = +b.dataset.id, j = c.indexOf(id);
    j >= 0 ? c.splice(j, 1) : c.push(id); b.classList.toggle("on");
  }));
  $$("#sentEdit .x").forEach(b => b.addEventListener("click", () => { ck.sentences.splice(+b.dataset.del, 1); drawChecker(); }));
}

async function runCheck() {
  const sentences = ck.sentences.filter(s => s.text.trim());
  const sources = ck.sources.filter(s => s.text.trim());
  if (!sentences.length || !sources.length) { notify("Nothing to check", "Add at least one source and one sentence.", "#ff9f0a"); return; }
  const thr = +$("#thr").value / 100;
  try {
    const r = await api("/api/check", {sources, sentences, min_support: thr});
    $("#checkOut").innerHTML = `<div class="res">${r.checks.map(c => `
      <div class="r ${c.ok ? "" : "bad"}">
        <div class="spread"><b>${c.ok ? "✓ Backed by its source" : "✕ Flagged"}</b><span class="faint">${c.citations.length ? "cites " + c.citations.join(", ") : "no citation"}</span></div>
        <div class="wds" style="margin-top:4px">${c.citations.length ? c.words.map(w => `<span class="${/[a-z0-9]/i.test(w.w) ? (w.found ? "hit" : "miss") : ""}">${esc(w.w)}</span>`).join(" ") : esc(c.text)}</div>
        <div class="meter"><i style="width:${(c.support * 100).toFixed(0)}%;background:${c.ok ? "#30b158" : "#ff453a"}"></i><b style="left:${thr * 100}%"></b></div>
        <div class="faint">${(c.support * 100).toFixed(0)}% of its words found in the cited text${c.problems.length ? " · " + esc(c.problems.join("; ")) : ""}</div>
      </div>`).join("")}</div>`;
    const ok = r.checks.filter(c => c.ok).length;
    gauge($("#scoreBox"), r.grounded_ratio, `${ok} of ${r.checks.length} backed`);
    notify(ok === r.checks.length ? "All sentences check out" : `${r.checks.length - ok} sentence${r.checks.length - ok > 1 ? "s" : ""} flagged`,
      ok === r.checks.length ? "Every sentence is backed by the source it cites." : "In the real tutor these go back to the model to be fixed.",
      ok === r.checks.length ? "#30b158" : "#ff453a");
  } catch (e) { notify("Couldn't check", e.message, "#ff453a"); }
}

/* ---------- safety scanner ---------- */
async function scan() {
  const code = $("#code").value;
  try {
    const r = await api("/api/safety", {code, scene_name: "ConceptScene"});
    $("#lock").className = "lock " + (r.ok ? "ok" : "no");
    $("#lock").textContent = r.ok ? "Safe to render" : `Blocked: ${r.errors.length} problem${r.errors.length > 1 ? "s" : ""}`;
    const flagged = new Set(r.lines);
    $("#safeOut").innerHTML = `<div class="codeview">${code.split("\n").map((l, i) => `<div class="${flagged.has(i + 1) ? "flag" : ""}"><span class="ln">${i + 1}</span>${esc(l)}</div>`).join("")}</div>
      ${r.errors.length ? `<div class="list" style="font-size:13px;margin-top:8px">${r.errors.map(e => `<div>✕ ${esc(e)}</div>`).join("")}</div>`
        : `<div class="faint" style="margin-top:8px">Checked ${r.checked_nodes} pieces of the code's syntax tree. Nothing outside the allowlist.</div>`}`;
  } catch (e) { notify("Couldn't scan", e.message, "#ff453a"); }
}

/* ---------- boot ---------- */
(async function boot() {
  startClock($("#clock"));
  try { ST = await api("/api/status"); } catch (e) { notify("The site couldn't load", e.message, "#ff453a"); return; }
  $("#statusKv").innerHTML = `
    <span>Live answers</span><b style="color:${ST.live ? "#30b158" : "var(--muted)"}">${ST.live ? "On" : "Off"}</b>
    <span>Sample notes</span><b>${ST.notes.length} notes, ${ST.note_chunks} passages</b>
    <span>Grounding rules</span><b>4</b>
    <span>Blocked names</span><b>${ST.rules.banned}</b>`;
  $("#liveState").textContent = ST.live ? "Live answers are on for this copy of the site." : "Live answers are off for this copy of the site.";
  $("#qChips").innerHTML = ST.examples.questions.map(q => `<button class="chip">${esc(q)}</button>`).join("");
  $$("#qChips .chip").forEach(c => c.addEventListener("click", () => { $("#q").value = c.textContent; ask(); }));
  $("#askBtn").addEventListener("click", ask);
  $("#q").addEventListener("keydown", e => { if (e.key === "Enter") ask(); });
  $$("#srcSeg button").forEach(b => b.addEventListener("click", () => {
    SRC = b.dataset.k; $$("#srcSeg button").forEach(x => x.classList.toggle("on", x === b));
  }));
  $("#exSeg").innerHTML = Object.entries(ST.examples.check).map(([k, v]) => `<button data-k="${k}">${esc(v.name)}</button>`).join("");
  $$("#exSeg button").forEach(b => b.addEventListener("click", () => loadExample(b.dataset.k)));
  $("#thr").addEventListener("input", e => $("#thrV").textContent = e.target.value + "%");
  $("#addSent").addEventListener("click", () => { if (ck.sentences.length < 12) { ck.sentences.push({text: "", citations: []}); drawChecker(); } });
  $("#checkBtn").addEventListener("click", runCheck);
  loadExample("number");
  runCheck();
  $("#codeChips").innerHTML = Object.entries(ST.examples.safety).map(([k, v]) => `<button class="chip" data-k="${k}">${esc(v.name)}</button>`).join("");
  $$("#codeChips .chip").forEach(c => c.addEventListener("click", () => { $("#code").value = ST.examples.safety[c.dataset.k].code; scan(); }));
  $("#code").value = ST.examples.safety.files.code;
  $("#scanBtn").addEventListener("click", scan);
  scan();
  SRC = "notes"; $$("#srcSeg button").forEach(x => x.classList.toggle("on", x.dataset.k === "notes"));
  ask();
})();
document.addEventListener("click", e => { if (e.target.closest("a[data-open]")) e.preventDefault(); });
