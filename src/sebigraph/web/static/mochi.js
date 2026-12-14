/* =====================================================================
   From the meow-meow design system (catcat). Maneki option added for SEBIGraph:
   collar, bell, koban coin and a beckoning paw.

   Mochi: a hand-built SVG cat and a small spring rig.
   The approach follows zubaan's Sunnu: named parts (data-part) with an
   origin, a pose per state, springs between poses, and "life" layered
   on top (blink, breath, gaze, boop). The code here is written fresh.

   Eyes:
   - every eye is one group: white, clipped pupil, upper and lower lid,
     outline. Scaling the eye scales all of it, so nothing slips out.
   - each eye aims at the pointer from its own centre, so the eyes go
     a bit cross-eyed when you point between them.
   - pupils stay inside the eye (offset clamped to the free radius).
   - with no pointer for a while, the eyes glance around on their own.
   - blinks sometimes come in pairs; a boop squeezes both eyes shut.
   ===================================================================== */
(function (root) {
  const C = { ink: '#1d1a24', cream: '#fdf8e6', pink: '#ee6b8b', blush: '#f7a3b6', sun: '#f6b33c', gold: '#c98a1c', red: '#b8345a' };
  const EYE_R = 40, PUPIL_RX = 18, PUPIL_RY = 22;
  const EYES = { L: [150, 192], R: [250, 192] };

  function eye(side, uid, fur, white, line, mark) {
    const [cx, cy] = EYES[side];
    const top = cy - EYE_R, bot = cy + EYE_R;
    return `
    <g data-part="eye${side}" data-origin="${cx} ${cy}">
      <circle cx="${cx}" cy="${cy}" r="${EYE_R}" fill="${white}"/>
      <g clip-path="url(#clip${side}${uid})">
        <g data-part="pupil${side}" data-origin="${cx} ${cy}">
          <ellipse cx="${cx}" cy="${cy}" rx="${PUPIL_RX}" ry="${PUPIL_RY}" fill="${C.ink}"/>
          <circle cx="${cx + 7}" cy="${cy - 9}" r="6.5" fill="#fff"/>
          <circle cx="${cx - 6}" cy="${cy + 8}" r="2.6" fill="#fff" opacity=".8"/>
        </g>
        <rect data-part="lid${side}" data-origin="${cx} ${top - 2}" x="${cx - 48}" y="${top - 2}" width="96" height="${EYE_R * 2 + 4}" fill="${fur}"/>
        <rect data-part="low${side}" data-origin="${cx} ${bot + 2}" x="${cx - 48}" y="${cy - 2}" width="96" height="${EYE_R + 4}" fill="${fur}"/>
      </g>
      <circle cx="${cx}" cy="${cy}" r="${EYE_R}" fill="none" stroke="${line}" stroke-width="5"/>
    </g>
    <g data-part="shut${side}" data-origin="${cx} ${cy}" opacity="0">
      <path d="M${cx - 24} ${cy + 2} Q${cx} ${cy + 20} ${cx + 24} ${cy + 2}" fill="none" stroke="${mark}" stroke-width="7" stroke-linecap="round"/>
    </g>
    <g data-part="happy${side}" data-origin="${cx} ${cy}" opacity="0">
      <path d="M${cx - 26} ${cy + 8} Q${cx} ${cy - 26} ${cx + 26} ${cy + 8}" fill="none" stroke="${mark}" stroke-width="8" stroke-linecap="round"/>
    </g>`;
  }

  function catSVG(uid, p = {}) {
    const fur = p.fur || C.ink, white = p.eye || C.cream, line = p.line || C.ink;
    const mark = p.mark || C.cream; // face-line colour, readable on the fur
    return `
    <defs>
      <clipPath id="clipL${uid}"><circle cx="${EYES.L[0]}" cy="${EYES.L[1]}" r="${EYE_R - 2}"/></clipPath>
      <clipPath id="clipR${uid}"><circle cx="${EYES.R[0]}" cy="${EYES.R[1]}" r="${EYE_R - 2}"/></clipPath>
    </defs>
    <ellipse data-part="shadow" data-origin="200 384" cx="200" cy="384" rx="118" ry="9" fill="${C.ink}" opacity=".18"/>
    <g data-part="tail" data-origin="284 344">
      <path d="M284 344 C346 344 370 292 350 252 C338 228 314 234 320 254" fill="none" stroke="${line}" stroke-width="34" stroke-linecap="round"/>
      <path d="M284 344 C346 344 370 292 350 252 C338 228 314 234 320 254" fill="none" stroke="${fur}" stroke-width="23" stroke-linecap="round"/>
    </g>
    <g data-part="body" data-origin="200 380">
      <path d="M110 380 C100 300 140 262 200 262 C260 262 300 300 290 380 Z" fill="${fur}" stroke="${line}" stroke-width="6" stroke-linejoin="round"/>
      <ellipse cx="200" cy="342" rx="44" ry="32" fill="${C.cream}" opacity=".95"/>
      ${p.maneki ? `
      <path d="M124 304 Q200 352 276 304" fill="none" stroke="${line}" stroke-width="22" stroke-linecap="round"/>
      <path d="M124 304 Q200 352 276 304" fill="none" stroke="${C.red}" stroke-width="13" stroke-linecap="round"/>
      <g data-part="bell" data-origin="200 326">
        <circle cx="200" cy="342" r="16" fill="${C.sun}" stroke="${line}" stroke-width="4.5"/>
        <path d="M185 339 H215" stroke="${line}" stroke-width="3" stroke-linecap="round"/>
        <circle cx="200" cy="349" r="3.4" fill="${line}"/><path d="M200 350 V357" stroke="${line}" stroke-width="3" stroke-linecap="round"/>
        <path d="M193 332 Q197 329 202 330" stroke="#fff" stroke-opacity=".7" stroke-width="3" fill="none" stroke-linecap="round"/>
      </g>
      <g data-part="coin" data-origin="258 372">
        <ellipse cx="258" cy="332" rx="33" ry="45" fill="${C.sun}" stroke="${line}" stroke-width="5"/>
        <ellipse cx="258" cy="332" rx="23" ry="34" fill="none" stroke="${C.gold}" stroke-width="2.5"/>
        <text x="258" y="344" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-weight="800" font-size="32" fill="${C.ink}">₹</text>
        <path d="M241 300 Q256 294 273 300" stroke="#fff" stroke-opacity=".55" stroke-width="4" fill="none" stroke-linecap="round"/>
      </g>` : `
      <g data-part="pawL" data-origin="160 378"><ellipse cx="160" cy="376" rx="24" ry="13" fill="${C.cream}" stroke="${line}" stroke-width="5"/><path d="M152 372v6M160 371v7M168 372v6" stroke="${line}" stroke-width="2.5" stroke-linecap="round" opacity=".5"/></g>`}
      <g data-part="pawR" data-origin="240 378"><ellipse cx="240" cy="376" rx="24" ry="13" fill="${C.cream}" stroke="${line}" stroke-width="5"/><path d="M232 372v6M240 371v7M248 372v6" stroke="${line}" stroke-width="2.5" stroke-linecap="round" opacity=".5"/></g>
      <g data-part="head" data-origin="200 272">
        <g data-part="earL" data-origin="118 146"><path d="M96 170 L104 62 L182 118 Z" fill="${fur}" stroke="${line}" stroke-width="6" stroke-linejoin="round"/><path d="M113 142 L117 93 L157 121 Z" fill="${C.pink}"/></g>
        <g data-part="earR" data-origin="282 146"><path d="M304 170 L296 62 L218 118 Z" fill="${fur}" stroke="${line}" stroke-width="6" stroke-linejoin="round"/><path d="M287 142 L283 93 L243 121 Z" fill="${C.pink}"/></g>
        <ellipse cx="200" cy="198" rx="124" ry="100" fill="${fur}" stroke="${line}" stroke-width="6"/>
        <path d="M146 108 Q172 99 200 100" stroke="#fff" stroke-opacity=".22" stroke-width="7" fill="none" stroke-linecap="round"/>
        <g data-part="cheeks" data-origin="200 238"><ellipse cx="116" cy="240" rx="18" ry="10" fill="${C.blush}"/><ellipse cx="284" cy="240" rx="18" ry="10" fill="${C.blush}"/></g>
        ${eye('L', uid, fur, white, line, mark)}
        ${eye('R', uid, fur, white, line, mark)}
        <g data-part="browL" data-origin="150 146" opacity="0"><path d="M116 140 L178 154" stroke="${mark}" stroke-width="7" stroke-linecap="round"/></g>
        <g data-part="browR" data-origin="250 146" opacity="0"><path d="M284 140 L222 154" stroke="${mark}" stroke-width="7" stroke-linecap="round"/></g>
        <path d="M189 236 L211 236 L200 248 Z" fill="${C.pink}" stroke="${C.pink}" stroke-width="4" stroke-linejoin="round"/>
        <g data-part="mouth" data-origin="200 256"><path d="M200 248 Q200 262 186 262 M200 248 Q200 262 214 262" fill="none" stroke="${mark}" stroke-width="4.5" stroke-linecap="round"/></g>
        <g data-part="mouthO" data-origin="200 264" opacity="0"><ellipse cx="200" cy="265" rx="9" ry="11" fill="${C.pink}" stroke="${mark}" stroke-width="3.5"/></g>
        <g data-part="whiskers" data-origin="200 244" stroke="${mark}" stroke-width="3" stroke-linecap="round" opacity=".85">
          <path d="M80 226 L40 218 M80 240 L38 244 M320 226 L360 218 M320 240 L362 244"/></g>
      </g>
      ${p.maneki ? `
      <g data-part="wave" data-origin="130 322">
        <path d="M130 324 C104 302 72 268 60 224" fill="none" stroke="${line}" stroke-width="40" stroke-linecap="round"/>
        <path d="M130 324 C104 302 72 268 60 224" fill="none" stroke="${fur}" stroke-width="29" stroke-linecap="round"/>
        <ellipse cx="57" cy="204" rx="28" ry="30" fill="${C.cream}" stroke="${line}" stroke-width="5"/>
        <ellipse cx="57" cy="213" rx="11" ry="8.5" fill="${C.pink}"/>
        <circle cx="44" cy="193" r="4.8" fill="${C.pink}"/><circle cx="57" cy="187" r="4.8" fill="${C.pink}"/><circle cx="70" cy="193" r="4.8" fill="${C.pink}"/>
      </g>` : ''}
    </g>
    <g data-part="zzz" data-origin="320 90" opacity="0" font-family="Plus Jakarta Sans, sans-serif" font-weight="800" fill="${C.ink}">
      <text x="300" y="100" font-size="34">z</text><text x="330" y="70" font-size="24">z</text><text x="352" y="48" font-size="16">z</text></g>
    <g data-part="hearts" data-origin="200 60" opacity="0" fill="${C.pink}">
      <path d="M86 74 c-10-14 -30-4 -18 12 l18 16 18-16 c12-16 -8-26 -18-12z"/>
      <path d="M314 56 c-8-11 -24-3 -14 10 l14 12 14-12 c10-13 -6-21 -14-10z"/></g>`;
  }

  /* lids: 0 = open, 1 = shut. Upper lid scales down from the top, lower lid up from the bottom. */
  const lids = (up, low = 0, tilt = 0) => ({
    lidL: { scaleY: up, rotate: -tilt }, lidR: { scaleY: up, rotate: tilt },
    lowL: { scaleY: low }, lowR: { scaleY: low },
  });
  const merge = (...o) => o.reduce((a, b) => { for (const k in b) a[k] = typeof b[k] === 'object' ? Object.assign({}, a[k], b[k]) : b[k]; return a; }, {});

  const POSES = {
    idle: merge(lids(.12, 0), { lowL: { scaleY: 0 }, lowR: { scaleY: 0 } }),
    happy: merge(lids(0), {
      eyeL: { opacity: 0, scale: .8 }, eyeR: { opacity: 0, scale: .8 }, happyL: { opacity: 1 }, happyR: { opacity: 1 },
      earL: { rotate: -6 }, earR: { rotate: 6 }, mouthO: { opacity: 1 }, mouth: { opacity: 0 },
      body: { scaleY: 1.04, y: -6 }, hearts: { opacity: 1, y: -10 }, cheeks: { scale: 1.3 }, head: { rotate: -4 },
      $tail: 2.2, $blink: false, $wave: 1.7,
    }),
    curious: merge(lids(0, 0), {
      eyeL: { scale: 1.1 }, eyeR: { scale: 1.1 }, pupilL: { scale: 1.2 }, pupilR: { scale: 1.2 },
      earL: { rotate: 8, y: -8 }, earR: { rotate: -8, y: -8 }, head: { rotate: 8, y: -6 },
      mouthO: { opacity: 1, scale: .6 }, mouth: { opacity: 0 }, $gaze: 1.25,
    }),
    grumpy: merge(lids(.46, .28, 14), {
      browL: { opacity: 1 }, browR: { opacity: 1 }, pupilL: { scale: .85 }, pupilR: { scale: .85 },
      earL: { rotate: -30, y: 16 }, earR: { rotate: 30, y: 16 }, mouth: { scaleY: -1, y: 8 },
      body: { scaleX: 1.04, y: 4 }, tail: { rotate: -30 }, cheeks: { opacity: 0 }, $gaze: .5, $tail: .4, $wave: .15,
    }),
    sleepy: merge(lids(1, .2), {
      eyeL: { opacity: 0, scale: .85 }, eyeR: { opacity: 0, scale: .85 }, shutL: { opacity: 1 }, shutR: { opacity: 1 },
      head: { rotate: -6, y: 16 }, earL: { rotate: -10, y: 6 }, earR: { rotate: 10, y: 6 },
      body: { y: 8 }, zzz: { opacity: 1 }, tail: { rotate: 20 }, wave: { rotate: 26 }, $gaze: 0, $breath: 2.5, $tail: .2, $blink: false, $wave: 0,
    }),
    love: merge(lids(0, 0), {
      eyeL: { scale: 1.06 }, eyeR: { scale: 1.06 }, pupilL: { scale: 1.18 }, pupilR: { scale: 1.18 },
      hearts: { opacity: 1, y: -14 }, cheeks: { scale: 1.4 }, mouthO: { opacity: 1, scale: .7 }, mouth: { opacity: 0 },
      head: { rotate: -3 }, earL: { rotate: -5 }, earR: { rotate: 5 }, body: { scaleY: 1.03, y: -4 }, $tail: 2, $gaze: .4,
    }),
    surprised: merge(lids(0, 0), {
      eyeL: { scale: 1.2 }, eyeR: { scale: 1.2 }, pupilL: { scale: .68 }, pupilR: { scale: .68 },
      earL: { rotate: 10, y: -10 }, earR: { rotate: -10, y: -10 }, head: { y: -8 },
      mouthO: { opacity: 1, scale: .95 }, mouth: { opacity: 0 }, body: { y: -6 }, whiskers: { rotate: -3 },
      $blink: false, $gaze: 1.1, $wave: 0, wave: { rotate: -14 },
    }),
    loaf: merge(lids(.5, .12), {
      head: { y: 5 }, body: { scaleX: 1.09, scaleY: .9, y: 11 }, pawL: { opacity: 0 }, pawR: { opacity: 0 },
      tail: { rotate: 8 }, cheeks: { scale: 1.12 }, earL: { rotate: -4 }, earR: { rotate: 4 },
      $breath: 1.3, $tail: .5, $gaze: .3,
    }),
  };

  const SPRING = { k: 240, d: 17 };      // a touch under critical: small overshoot, reads alive
  const instances = new Set();
  const ptr = { x: 0, y: 0, t: -1e9 };
  const onPtr = e => { ptr.x = e.clientX; ptr.y = e.clientY; ptr.t = performance.now(); };
  root.addEventListener('pointermove', onPtr, { passive: true });
  root.addEventListener('pointerdown', onPtr, { passive: true });
  const reduced = root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function mount(svg, opts = {}) {
    const uid = Math.random().toString(36).slice(2, 8);
    svg.innerHTML = catSVG(uid, Object.assign({ maneki: !!opts.maneki }, opts.palette));
    const parts = {};
    svg.querySelectorAll('[data-part]').forEach(el => {
      const [ox, oy] = (el.dataset.origin || '0 0').split(' ').map(Number);
      const v = { x: 0, y: 0, rotate: 0, scale: 1, scaleX: 1, scaleY: 1, opacity: +(el.getAttribute('opacity') ?? 1) };
      parts[el.dataset.part] = { el, ox, oy, base: { ...v }, cur: { ...v }, tgt: { ...v }, vel: { x: 0, y: 0, rotate: 0, scale: 0, scaleX: 0, scaleY: 0, opacity: 0 } };
    });
    // lids start open; lowers start at 0
    for (const k of ['lidL', 'lidR', 'lowL', 'lowR']) { parts[k].base.scaleY = 0; parts[k].cur.scaleY = 0; }

    let state = 'idle', meta = {};
    const look = { L: { x: 0, y: 0 }, R: { x: 0, y: 0 } };     // smoothed pupil offsets
    const wander = { x: 0, y: 0, next: 0 };
    let blinkAt = 1.5 + Math.random() * 2, blinkStart = -1, doubleBlink = false, boopT = 9;
    const t0 = performance.now();

    function set(name) {
      state = POSES[name] ? name : 'idle';
      const pose = POSES[state];
      meta = { gaze: 1, breath: 1, tail: 1, blink: true, wave: 1 };
      for (const [k, p] of Object.entries(parts)) p.tgt = { ...p.base, ...(POSES.idle[k] || {}), ...(pose[k] || {}) };
      for (const k in pose) if (k[0] === '$') meta[k.slice(1)] = pose[k];
      if (reduced) snap();
    }
    const boop = () => { boopT = 0; };

    // where an eye centre sits on screen (follows any viewBox / CSS sizing)
    const pt = svg.createSVGPoint();
    function eyeScreen(side) {
      const m = svg.getScreenCTM(); if (!m) return null;
      pt.x = EYES[side][0]; pt.y = EYES[side][1];
      const s = pt.matrixTransform(m);
      return { x: s.x, y: s.y, unit: Math.hypot(m.a, m.b) }; // unit = screen px per svg unit
    }

    function tick(now, dt) {
      const t = (now - t0) / 1000;
      const sec = now / 1000;

      // ---- gaze ----
      const free = (EYE_R - 3) - PUPIL_RY * (parts.pupilL.cur.scale || 1);     // room the pupil can travel
      const active = now - ptr.t < 2600;
      if (!active && sec > wander.next) {                  // idle glance somewhere new
        const a = Math.random() * Math.PI * 2, r = Math.random() < .3 ? 0 : .5 + Math.random() * .5;
        wander.x = Math.cos(a) * r; wander.y = Math.sin(a) * r * .7;
        wander.next = sec + .8 + Math.random() * 2.4;
      }
      for (const side of ['L', 'R']) {
        let tx = 0, ty = 0;
        if (active) {
          const e = eyeScreen(side);
          if (e) {
            const dx = (ptr.x - e.x) / e.unit, dy = (ptr.y - e.y) / e.unit;       // in svg units
            const d = Math.hypot(dx, dy) || 1;
            const reach = Math.min(1, d / 140);                                  // close = less travel
            tx = dx / d * reach; ty = dy / d * reach;
          }
        } else { tx = wander.x; ty = wander.y; }
        const g = Math.max(0, free) * meta.gaze;
        tx *= g; ty *= g;
        const mag = Math.hypot(tx, ty), lim = Math.max(0, free);
        if (mag > lim) { tx *= lim / mag; ty *= lim / mag; }
        // saccade-like: fast catch-up
        const k = active ? 1 - Math.exp(-dt * 22) : 1 - Math.exp(-dt * 14);
        look[side].x += (tx - look[side].x) * k;
        look[side].y += (ty - look[side].y) * k;
      }

      // ---- blink ----
      let blink = 0;
      if (meta.blink && !reduced) {
        if (blinkStart < 0 && t > blinkAt) blinkStart = t;
        if (blinkStart >= 0) {
          const b = (t - blinkStart) / .15;
          blink = b < 1 ? Math.sin(b * Math.PI) : 0;
          if (b >= 1) {
            blinkStart = -1;
            if (!doubleBlink && Math.random() < .25) { doubleBlink = true; blinkAt = t + .12; }
            else { doubleBlink = false; blinkAt = t + 2 + Math.random() * 3.5; }
          }
        }
      }
      boopT += dt;
      const bp = boopT < .55 ? Math.sin(boopT / .55 * Math.PI) * Math.exp(-boopT * 3.5) : 0;
      blink = Math.max(blink, Math.min(1, bp * 2.2));                    // squeeze shut on boop
      const breath = reduced ? 0 : Math.sin(t * 2 * Math.PI / (meta.breath > 1.5 ? 4.5 : 3)) * meta.breath;
      const avgLook = { x: (look.L.x + look.R.x) / 2, y: (look.L.y + look.R.y) / 2 };

      for (const [k, p] of Object.entries(parts)) {
        for (const prop in p.cur) {
          const a = SPRING.k * (p.tgt[prop] - p.cur[prop]) - SPRING.d * p.vel[prop];
          p.vel[prop] += a * dt; p.cur[prop] += p.vel[prop] * dt;
        }
        const c = p.cur;
        let x = c.x, y = c.y, rot = c.rotate, sx = c.scale * c.scaleX, sy = c.scale * c.scaleY;
        if (k === 'pupilL') { x += look.L.x; y += look.L.y; }
        else if (k === 'pupilR') { x += look.R.x; y += look.R.y; }
        else if (k === 'head') { x += avgLook.x * .5; y += avgLook.y * .35; rot += avgLook.x * .25; }
        else if (k === 'body') { sy += breath * .008 - bp * .12; sx += bp * .1; }
        else if (k === 'shadow') { sx += bp * .12; }
        else if (k === 'tail' && !reduced) rot += Math.sin(t * meta.tail * 2.4) * 10 * Math.min(meta.tail, 1.4);
        else if (k === 'wave' && !reduced) rot += (Math.sin(t * 3.4) * .5 + .5) * 14 * meta.wave - 4;  // beckon: paw dips toward you
        else if (k === 'bell' && !reduced) rot += Math.sin(t * 3.4 - .8) * 7 * meta.wave;
        else if (k === 'whiskers' && !reduced) rot += Math.sin(t * 1.3) * 1.5;
        else if (k === 'zzz' && !reduced) y -= (t * 14) % 20;
        else if (k === 'lidL' || k === 'lidR') sy = Math.min(1, Math.max(0, c.scaleY) + (1 - Math.max(0, c.scaleY)) * blink);
        else if (k === 'lowL' || k === 'lowR') sy = Math.min(1, Math.max(0, c.scaleY) + bp * .5);
        p.el.setAttribute('transform',
          `translate(${(p.ox + x).toFixed(2)} ${(p.oy + y).toFixed(2)}) rotate(${rot.toFixed(2)}) scale(${sx.toFixed(3)} ${sy.toFixed(3)}) translate(${-p.ox} ${-p.oy})`);
        p.el.setAttribute('opacity', Math.max(0, Math.min(1, c.opacity)).toFixed(3));
      }
    }

    function snap() {                                   // jump straight to the pose (tests, reduced motion)
      for (const p of Object.values(parts)) { p.cur = { ...p.tgt }; for (const k in p.vel) p.vel[k] = 0; }
      tick(performance.now(), 0);
    }
    const inst = { set, boop, snap, tick, svg, get state() { return state; } };
    set(opts.initial || 'idle');
    snap();                                                          // start in pose, no fly-in
    instances.add(inst);
    return inst;
  }

  // one shared loop for every cat on the page
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(.04, (now - last) / 1000); last = now;
    if (!document.hidden) for (const i of instances) i.tick(now, dt);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  root.Mochi = { mount, POSES, instances, MOODS: Object.keys(POSES) };
})(window);
