const $ = (s, el = document) => el.querySelector(s);
const cat = () => window.neko || { say() {}, mood() {}, check() {}, busy() {}, fail() {}, trace() {} };
const form = $("#ask"), q = $("#q"), go = $("#go"), statusEl = $("#status");
const NAMES = {
  graph_supersession: "HydraDB graph (ours)",
  hybrid_rerank: "Vector RAG, hybrid + rerank",
  graph_supersession_nolines: "Graph without path lines",
  dense: "Vector RAG, dense only",
  hybrid_rerank_inforce: "Vector RAG + dataset's in-force filter",
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// FastAPI validation errors arrive as a list of {msg}; other errors as a string.
const STATUS = { superseded: "Superseded", possibly_superseded: "Possibly superseded", no_replacement: "No replacement found" };
function detailText(x) { return Array.isArray(x) ? x.map(e => e.msg).join("; ") : (x ? String(x) : ""); }
function safeUrl(u) { return /^https?:\/\//i.test(String(u || "")); }
const HOW = { corpus: "confirmed by repeal wording in the circulars", public: "checked against SEBI's notification",
  known: "hand-checked", inferred: "inferred from the regulation's name and year, not checked" };
function setStatus(msg, err = false) { statusEl.textContent = msg; statusEl.classList.toggle("err", err); }

// "A supersedes B (issued 2024-01-02)" -> struck-through B, inserted A.
function trailItem(line) {
  const m = line.match(/^(.+?) supersedes (.+?)(?: \(issued (\d{4}-\d{2}-\d{2})\))?$/);
  if (m) return `<span class="new">${esc(m[1])}</span> replaced <span class="old">${esc(m[2])}</span>` +
    (m[3] ? `<span class="when">issued ${esc(m[3])}</span>` : "");
  const r = line.match(/^(.+?) relies on (.+?), which was repealed and replaced by (.+)$/);
  if (r) return `<span class="plain">${esc(r[1])}</span> was issued under <span class="old">${esc(r[2])}</span>, now replaced by <span class="new">${esc(r[3])}</span>`;
  return `<span class="plain">${esc(line)}</span>`;
}

function renderArm(a) {
  const node = $("#arm-tpl").content.firstElementChild.cloneNode(true);
  if (a.arm.startsWith("graph")) node.classList.add("graph");
  $("h3", node).textContent = NAMES[a.arm] || a.label;
  const t = a.timing;
  $(".meta", node).textContent = `${(t.retrieval_s + t.llm_s).toFixed(1)} s · $${a.cost_usd.toFixed(4)}${a.cached ? " · cached reply" : ""}`;

  const ans = $(".answer", node);
  ans.classList.toggle("abstain", a.abstain);
  const cites = a.citations.filter(n => a.evidence.some(e => e.n === n));
  ans.innerHTML = a.unavailable ? `<span class="subj">${esc(a.unavailable)}</span>`
    : esc(a.answer || "No answer.") + cites.map(n => `<sup>[${n}]</sup>`).join("");

  if (a.path.length) {
    $(".path", node).hidden = false;
    // Lines that touch a cited circular first; the rest stay one click away.
    const cited = new Set(a.sources.flatMap(s => [s.circular, ...s.successors]));
    const touches = l => [...cited].some(c => l.includes(c));
    const lines = [...a.path.filter(touches), ...a.path.filter(l => !touches(l))];
    const shown = Math.max(3, a.path.filter(touches).length);
    const trail = $(".trail", node);
    trail.innerHTML = lines.map((l, i) => `<li${i >= shown ? " hidden" : ""}>${trailItem(l)}</li>`).join("");
    if (lines.length > shown) {
      const more = document.createElement("button");
      more.type = "button"; more.className = "more";
      more.textContent = `Show ${lines.length - shown} more from the graph`;
      more.addEventListener("click", () => { trail.querySelectorAll("li[hidden]").forEach(li => li.hidden = false); more.remove(); });
      trail.after(more);
    }
  }

  const ul = $(".sources ul", node);
  $(".sources h4", node).textContent = a.unavailable ? "Circulars found" : "Cited circulars";
  if (!a.sources.length) ul.innerHTML = `<li class="subj">No circular cited.</li>`;
  for (const s of a.sources) {
    const li = document.createElement("li");
    const label = STATUS[s.status];
    const link = safeUrl(s.url) ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.circular)}</a>` : esc(s.circular);
    li.innerHTML = `<span class="cnum ${s.status}">${link}</span><span class="badge ${s.status}">${label}</span>` +
      `<span class="subj">${esc(s.date)} ${esc(s.subject)}</span>` +
      (s.successors.length ? `<span class="repl">${s.status === "possibly_superseded" ? "Cited by" : "Replaced by"} <span class="cnum in_force">${s.successors.map(esc).join(", ")}</span></span>` : "");
    ul.appendChild(li);
  }

  $(".evidence ol", node).innerHTML = a.evidence.map(e =>
    `<li><b>[${e.n}] ${esc(e.circular)}</b> ${esc(String(e.subject || "").slice(0, 120))}<br>${esc(e.text.slice(0, 420))}${e.text.length > 420 ? "…" : ""}</li>`).join("");
  return node;
}

async function ask(question) {
  go.disabled = true;
  setStatus("Searching 78,585 passages and walking the supersession graph…");
  cat().busy("Reading 78,585 passages…");
  try {
    const r = await fetch("/api/ask", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, compare: $("#compare").checked }),
    });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(detailText(body.detail) || `Request failed (${r.status}).`);
    const cols = $("#cols");
    cols.replaceChildren(...body.arms.map(renderArm));
    cols.classList.toggle("one", body.arms.length === 1);
    $("#results").hidden = false;
    setStatus("");
    cat().mood("happy", "Answers below, each with its sources.");
    $("#results").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  } catch (e) {
    setStatus(e.message, true); cat().fail(e.message);
  } finally {
    go.disabled = false;
  }
}

form.addEventListener("submit", e => { e.preventDefault(); if (q.value.trim()) ask(q.value.trim()); });
q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });

fetch("/api/examples").then(r => r.json()).then(xs => {
  const box = $("#examples");
  for (const x of xs) {
    const b = document.createElement("button");
    b.type = "button"; b.title = x; b.textContent = x.length > 72 ? x.slice(0, 70).trimEnd() + "…" : x;
    b.addEventListener("click", () => { q.value = x; ask(x); });
    box.appendChild(b);
  }
});

fetch("/api/benchmark").then(r => r.ok ? r.json() : null).then(d => {
  if (!d) return;
  const rows = Object.entries(d.arms).sort((a, b) => b[1].accuracy - a[1].accuracy);
  $("#bench tbody").innerHTML = rows.map(([k, v], i) =>
    `<tr class="${i === 0 ? "best" : ""}"><td>${esc(NAMES[k] || k)}</td><td>${v.accuracy.toFixed(3)}</td>` +
    `<td>${v.ci95[0].toFixed(2)} to ${v.ci95[1].toFixed(2)}</td><td>$${v.cost_per_q_usd.toFixed(4)}</td><td>${v.p50_s.toFixed(1)} s</td></tr>`).join("");
});

(async function waitReady() {
  try {
    const h = await (await fetch("/api/health")).json();
    if (h.error) return setStatus("The server failed to load its index: " + h.error, true);
    if (!h.ready) { setStatus("Loading the index and graph. Questions work in about a minute."); return setTimeout(waitReady, 4000); }
    if (statusEl.textContent.startsWith("Loading")) setStatus("");
  } catch { setTimeout(waitReady, 4000); }
})();

// Citation check: deterministic graph lookup, plus a plain-text proof file for an inspection record.
let lastCheck = null;
const cform = $("#check-form"), cq = $("#cq"), cstatus = $("#check-status");
$("#check-sample").addEventListener("click", () => {
  cq.value = "4.2 Disclosures for InvITs follow SEBI circular SEBI/HO/DDHS-PoD-2/P/CIR/2024/44. Client onboarding follows the " +
    "Master Circular for Stock Brokers SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/90 and SEBI/HO/MIRSD/DOP/P/CIR/2021/577.";
  cform.requestSubmit();
});
$("#brokers-sample").addEventListener("click", () => {
  cq.value = "Client onboarding follows the Master Circular for Stock Brokers, SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/90.";
  cform.requestSubmit(); cq.scrollIntoView({ behavior: "smooth", block: "center" });
});
async function runCheck(url, init, busy) {
  $("#check-go").disabled = true;
  cstatus.textContent = busy; cstatus.classList.remove("err"); cat().busy();
  try {
    const r = await fetch(url, init);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(detailText(d.detail) || `Request failed (${r.status}).`);
    renderCheck(d);
    return d;
  } catch (err) { cstatus.textContent = err.message; cstatus.classList.add("err"); cat().fail(err.message); return null; }
  finally { $("#check-go").disabled = false; }
}
cform.addEventListener("submit", e => {
  e.preventDefault();
  runCheck("/api/check", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: cq.value }) },
    "Looking up each circular in the graph…");
});
$("#cfile").addEventListener("change", e => {
  const f = e.target.files[0];
  e.target.value = "";  // choosing the same file again re-runs the check
  if (!f) return;
  if (f.size > 4e6) { cstatus.textContent = "Files up to 4 MB. Split the document or paste the relevant sections."; cstatus.classList.add("err"); return; }
  cq.value = "";
  runCheck("/api/check-file", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: f },
    `Reading ${f.name} and looking up each circular it cites…`).then(d => {
    if (d && d.found) cstatus.textContent = `${f.name}: ${d.found} circular${d.found === 1 ? "" : "s"} checked` +
      (d.truncated ? " (only the first 400,000 characters were read)." : ".");
  });
});
function renderCheck(d) {
    lastCheck = d;
    cat().check(d);
    const unk = $("#unknown");
    unk.hidden = !d.unknown.length;
    unk.textContent = d.unknown.length ? `Not in our corpus, so we cannot vouch for their status (check sebi.gov.in): ${d.unknown.join(", ")}` : "";
    if (!d.found) {
      cstatus.textContent = d.unknown.length ? unk.textContent : `No circular number from our ${d.corpus} circulars was found in that text.`;
      $("#check-out").hidden = true; return;
    }
    cstatus.textContent = "";
    $("#check-out tbody").innerHTML = d.circulars.map(c => {
      const label = c.status === "no_replacement" && c.regulations.length ? "Rests on a repealed regulation" : STATUS[c.status];
      const short = t => { t = String(t || ""); return t.length > 140 ? t.slice(0, 137).replace(/\s+\S*$/, "") + "…" : t; };
      const succ = c.successors.map(s => `<a class="cnum in_force" href="#c=${encodeURIComponent(s)}">${esc(s)}</a><span class="subj">${esc((c.successor_meta[s] || {}).date || "")} ${esc(short((c.successor_meta[s] || {}).subject))}</span>`).join("");
      const regs = c.regulations.map(r =>
        `<span class="regline">Issued under ${esc(r.old)}, since repealed and replaced by ${esc(r.new)} ` +
        `<span class="verif">(${esc(HOW[r.evidence] || r.evidence)})</span></span>`).join("") +
        c.regulation_notes.map(n => `<span class="regline verif">Not claimed: ${esc(n)}</span>`).join("") +
        (c.status === "superseded" ? `<span class="regline verif">A newer circular retires it in so many words. Cite the replacement instead.</span>` : "");
      const link = safeUrl(c.url) ? `<a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.circular)}</a>` : esc(c.circular);
      const via = c.matched_by_date ? `<span class="regline verif">Matched only by its issue date ("${esc(c.matched_by_date)}"): confirm this is the circular your policy means.</span>` : "";
      return `<tr><td><span class="cnum ${c.status}">${link}</span><span class="subj">${esc(c.date)} ${esc(short(c.subject))}</span>${via}` +
        `<a class="trace" href="#c=${encodeURIComponent(c.circular)}">See its full history</a></td>` +
        `<td><span class="badge ${c.status}${c.regulations.length && c.status === "no_replacement" ? " warn" : ""}">${label}</span>${regs}` +
        (c.status === "possibly_superseded" ? `<span class="regline verif">A newer circular cites it only as a reference, with no repeal wording nearby. Check before you rely on it.</span>` : "") + `</td>` +
        `<td>${c.status === "possibly_superseded" && succ ? `<span class="subj">Cited by:</span>` : ""}${succ || `<span class='subj'>No newer circular in our corpus (to ${esc(d.cutoff)})</span>`}</td></tr>`;
    }).join("");
    $("#check-out").hidden = false;
}
$("#export").addEventListener("click", () => {
  if (!lastCheck) return;
  const d = lastCheck;
  const lines = [`SEBIGraph audit note: circulars checked up to ${d.cutoff} only; anything SEBI issued later is not covered.`, `Generated: ${new Date().toISOString()}`,
    `Corpus: ${d.corpus} SEBI circulars issued up to ${d.cutoff} (dataset opnsrcntrbtrian/sebi-circulars, revision ${d.revision}).`,
    `Method: supersession graph built by SelfGraph from the circulars' text, stored in HydraDB. No language model involved.`,
    `Status reflects our corpus only. "No replacement found" is not proof a circular is in force. Not legal advice.`, ""];
  for (const c of d.circulars) {
    const st = c.status === "no_replacement" ? (c.regulations.length ? "RESTS ON A REPEALED REGULATION" : "no replacement found in corpus") : STATUS[c.status].toUpperCase() + (c.status === "possibly_superseded" ? " (cited only as a reference; verify)" : "");
    lines.push(`${c.circular} (${c.date}) ${String(c.subject).slice(0, 200)}`, `  Status: ${st}`);
    if (c.matched_by_date) lines.push(`  Matched by issue date only ("${c.matched_by_date}"): confirm it is the circular meant.`);
    for (const s of c.successors) lines.push(`  ${c.status === "possibly_superseded" ? "Cited by" : "Replaced by"}: ${s} (${(c.successor_meta[s] || {}).date || ""})`);
    for (const p of c.path) lines.push(`  Path: ${p}`);
    for (const r of c.regulations) lines.push(`  Basis: issued under ${r.old}, repealed and replaced by ${r.new} (${HOW[r.evidence] || r.evidence}${r.source ? ", " + r.source : ""})`);
    for (const n of c.regulation_notes) lines.push(`  Not claimed: ${n}`);
    if (c.url) lines.push(`  Source: ${c.url}`);
    lines.push("");
  }
  for (const u of d.unknown) lines.push(`${u}`, `  Status: NOT IN CORPUS, check sebi.gov.in`, "");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain" }));
  a.download = "sebigraph-audit-note.txt"; a.click(); URL.revokeObjectURL(a.href);
});

fetch("/api/info").then(r => r.json()).then(i => {
  if (safeUrl(i.repo)) $("#repo-link").href = i.repo; else $("#repo-link").hidden = true;
  if (i.contact) $("#pilot").href = `mailto:${encodeURIComponent(i.contact)}?subject=SEBIGraph%20pilot`;
  else $("#pilot").href = "#pilot-form";  // no contact address configured: the form below records the request
  if (i.mode === "lite") {  // serverless host: no request storage, no free-text answers
    $("#pilot-form").hidden = true;
    if (!i.contact) $("#pilot").hidden = true;
    $("#lite-note").hidden = false;
    if (i.snapshot) { $("#snap-note").hidden = false; document.querySelectorAll("[data-snapshot]").forEach(el => el.textContent = `exported ${i.snapshot.slice(0, 10)}`); }
  }
  if (!i.cutoff) return;
  document.querySelectorAll("[data-cutoff]").forEach(el => el.textContent = i.cutoff);
  document.querySelectorAll("[data-corpus]").forEach(el => el.textContent = i.corpus);
}).catch(() => {});

$("#pilot-form").addEventListener("submit", async e => {
  e.preventDefault();
  const f = new FormData(e.target), st = $("#pilot-status");
  try {
    const r = await fetch("/api/pilot", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ firm: f.get("firm"), policies: Number(f.get("policies")), email: f.get("email") }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(detailText(d.detail) || `Request failed (${r.status}).`);
    st.textContent = "Pilot requested. We will reply to that email."; e.target.reset();
  } catch (err) { st.textContent = err.message; }
});

// Explorer: search by number or subject words; #c=<number> opens one circular's history (shareable link).
const xstatus = $("#explore-status");
function xerr(msg) { xstatus.textContent = msg; xstatus.classList.toggle("err", !!msg); }
const cut = (t, n) => { t = String(t || ""); return t.length > n ? t.slice(0, n - 3).replace(/\s+\S*$/, "") + "…" : t; };
function briefList(items, rel) {  // long lists (a master circular retires dozens) show 8, the rest on request
  const html = items.map((b, i) => briefItem(b, rel).replace("<li>", i >= 8 ? "<li hidden>" : "<li>")).join("");
  const more = items.length > 8 ? `<button type="button" class="more" data-more>Show ${items.length - 8} more</button>` : "";
  return `<ul class="blist">${html}</ul>${more}`;
}
function briefItem(b, rel) {
  const note = b.weak ? `<span class="verif">${rel === "newer" ? "Cites it only as a reference, no repeal wording: not claimed as a replacement" : "Cited only as a reference, no repeal wording"}</span>` : "";
  return `<li><a class="cnum${b.weak ? "" : rel === "newer" ? " in_force" : " superseded"}" href="#c=${encodeURIComponent(b.circular)}">${esc(b.circular)}</a>` +
    `<span class="subj">${esc(b.date)} ${esc(cut(b.subject, 160))}</span>${note}</li>`;
}
async function showHistory(n) {
  const box = $("#history");
  xerr("Walking the graph…");
  try {
    const r = await fetch(`/api/circular?n=${encodeURIComponent(n)}`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(detailText(d.detail) || `Request failed (${r.status}).`);
    const label = d.status === "no_replacement" && d.regulations.length ? "Rests on a repealed regulation" : STATUS[d.status];
    const src = safeUrl(d.url) ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">Open on sebi.gov.in</a>` : "";
    const newer = d.replaced_by.length ? briefList(d.replaced_by, "newer")
      : `<p class="subj">No newer circular in our corpus retires it (corpus runs to ${esc(d.cutoff)}). We miss about 15% of replacements.</p>`;
    const older = d.replaces.length ? briefList(d.replaces, "older")
      : `<p class="subj">It does not retire any circular in our corpus.</p>`;
    const regs = d.regulations.map(g => `<li>Issued under <span class="old">${esc(g.old)}</span>, since repealed and replaced by ` +
      `<span class="new">${esc(g.new)}</span> <span class="verif">(${esc(HOW[g.evidence] || g.evidence)})</span></li>`).join("") +
      d.regulation_notes.map(t => `<li class="verif">Not claimed: ${esc(t)}</li>`).join("");
    box.innerHTML =
      `<header><h3><span class="cnum ${d.status}">${esc(d.circular)}</span><span class="badge ${d.status}${d.regulations.length && d.status === "no_replacement" ? " warn" : ""}">${label}</span></h3>` +
      `<p class="subj">${esc(d.date)}${d.dept ? " · " + esc(d.dept) : ""} ${src}</p><p class="hsubj">${esc(cut(d.subject, 400))}</p></header>` +
      (regs ? `<section><h4>Regulation it was issued under</h4><ul class="blist regs">${regs}</ul></section>` : "") +
      `<div class="tl"><section><h4>Replaced by</h4>${newer}</section><section><h4>It replaced (${d.replaces.length})</h4>${older}</section></div>` +
      (d.path.length ? `<section class="path"><h4>Supersession path, newest first</h4><ul class="trail">${d.path.map(l => `<li>${trailItem(l)}</li>`).join("")}</ul></section>` : "");
    box.querySelectorAll("[data-more]").forEach(b => b.addEventListener("click", () => {
      b.previousElementSibling.querySelectorAll("li[hidden]").forEach(li => li.hidden = false); b.remove();
    }));
    box.hidden = false; xerr(""); cat().trace(d);
    $("#explore").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  } catch (e) { xerr(e.message); }
}
$("#explore-form").addEventListener("submit", async e => {
  e.preventDefault();
  const v = $("#xq").value.trim(), hits = $("#hits");
  if (v.length < 3) return xerr("Type at least three characters.");
  xerr("Searching…");
  try {
    const r = await fetch(`/api/search?q=${encodeURIComponent(v)}`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(detailText(d.detail) || `Request failed (${r.status}).`);
    if (!d.length) { hits.hidden = true; return xerr("Nothing in our 728 circulars matches. Try fewer words or part of the number."); }
    if (d.length === 1) { hits.hidden = true; xerr(""); location.hash = `c=${encodeURIComponent(d[0].circular)}`; return; }
    hits.innerHTML = d.map(h => `<li><a href="#c=${encodeURIComponent(h.circular)}"><span class="cnum ${h.status}">${esc(h.circular)}</span>` +
      `<span class="badge ${h.status}">${STATUS[h.status]}</span><span class="subj">${esc(h.date)} ${esc(String(h.subject).slice(0, 140))}</span></a></li>`).join("");
    hits.hidden = false; xerr(`${d.length} match${d.length === 1 ? "" : "es"}${d.length === 12 ? " (first 12; add words to narrow)" : ""}. Pick one.`);
  } catch (err) { xerr(err.message); }
});
function route() {
  const m = location.hash.match(/^#c=(.+)$/);
  if (m) showHistory(decodeURIComponent(m[1]));
}
window.addEventListener("hashchange", route);
route();
