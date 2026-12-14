// Mochi, the site's lucky cat. Reacts to what the checker and the explorer find.
// Decorative: every result is also written to the page's status lines for screen readers.
(function () {
  const svg = document.getElementById("cat"), wrap = document.getElementById("catWrap"), bubble = document.getElementById("bubble");
  if (!svg || !window.Mochi) { window.neko = { say() {}, mood() {}, check() {}, busy() {}, fail() {}, trace() {} }; return; }
  const cat = Mochi.mount(svg, { initial: "idle", maneki: true });
  const IDLE = "Paste a policy. I'll sniff out the circulars that were replaced.";
  let sleepTimer, boops = 0;

  function say(text) {
    bubble.textContent = text;
    bubble.classList.remove("pop"); void bubble.offsetWidth; bubble.classList.add("pop");
  }
  function mood(m, text) {
    cat.set(m);
    if (text) say(text);
    clearTimeout(sleepTimer);
    if (m !== "sleepy") sleepTimer = setTimeout(() => mood("sleepy", "zz… paste something to wake me."), 30000);
  }
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  window.neko = {
    say, mood,
    busy(msg) { mood("curious", msg || "Sniffing the graph…"); },
    fail(msg) { mood("grumpy", "Hmph. " + String(msg || "That didn't work.").slice(0, 90)); },
    check(d) {
      if (!d.found) return mood("curious", d.unknown.length ? "I don't hold those numbers. Check them on sebi.gov.in." : "No circular numbers I know in that. Try the full number.");
      const sup = d.circulars.filter(c => c.status === "superseded").length;
      const reg = d.circulars.filter(c => c.status === "no_replacement" && c.regulations.length).length;
      const maybe = d.circulars.filter(c => c.status === "possibly_superseded").length;
      if (sup || reg) {
        const bits = [sup && `${plural(sup, "was", "were")} replaced`, reg && `${reg} ${reg === 1 ? "rests" : "rest"} on a repealed regulation`].filter(Boolean);
        if (d.found === 1) return mood("surprised", sup ? "This one was replaced. Cite the newer circular below." : "This one rests on a repealed regulation. Details below.");
        return mood("surprised", `Of ${d.found} circulars: ${bits.join(", ")}. Details below.`);
      }
      if (maybe) return mood("curious", `${plural(maybe, "circular is", "circulars are")} cited by newer ones. Worth a look below.`);
      mood("happy", `None of ${d.found === 1 ? "this one" : `these ${d.found}`} has a replacement in my graph. Lucky!`);
    },
    trace(d) {
      if (d.status === "superseded") mood("surprised", `Replaced by ${plural(d.replaced_by.length, "newer circular", "newer circulars")}.`);
      else if (d.replaces.length) mood("happy", `This one retired ${plural(d.replaces.length, "older circular", "older circulars")}.`);
      else mood("curious", "No replacement on record for this one.");
    },
  };

  function boop() {
    cat.boop(); boops++;
    if (cat.state === "sleepy") return mood("idle", IDLE);
    if (boops % 9 === 0) return mood("grumpy", "Enough boops. Paste a policy.");
    say(["mrrp!", "nya~", "prr…", "mew!"][boops % 4]);
    mood(cat.state === "grumpy" ? "idle" : cat.state);
  }
  wrap.addEventListener("click", boop);
  wrap.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); boop(); } });
  const cq = document.getElementById("cq");
  if (cq) cq.addEventListener("focus", () => { if (cat.state === "sleepy" || cat.state === "idle") mood("curious", "Paste away. I read circular numbers and dates."); });
  mood("idle", IDLE);
})();
