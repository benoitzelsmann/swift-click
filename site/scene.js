/* Swift Click press scenes: a controller, a press, and what it does on screen.
   Every frame is a pure function of the scene's clock (render(t)), so a scene can be
   paused, scrubbed or exported frame by frame (tools/render_animations.py uses seek()).
   The page provides the words and the steps in <script type="application/json" class="scene-data">. */
(function () {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');

  // Press gestures: when the finger is down (ms from the press start) and when Swift Click recognises it.
  const GESTURES = {
    simple: {down: [[0, 170]], fire: 170},
    double: {down: [[0, 140], [280, 420]], fire: 420},
    long: {down: [[0, 900]], fire: 650},
    hold: {down: [[0, 2300]], fire: 1500},
  };
  const SCALE = 2400;   // the press track spans 2.4 s
  const LEAD = 350;     // quiet time before the press
  const TRAVEL = 420;   // signal from the controller to the screen
  const EFFECT = 900;   // the effect's own animation
  const REST = 1500;    // time to read the result
  const FADE = 260;

  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const ease = x => (x = clamp(x), x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const out = x => 1 - Math.pow(1 - clamp(x), 3);
  const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const svg = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };

  // ---- effects: each builds its DOM once and draws itself from p (0..1) and, for hold, h (held progress)
  const ICON = {
    up: '<path d="M12 19V5M5 12l7-7 7 7"/>', down: '<path d="M12 5v14M5 12l7 7 7-7"/>',
    play: '<path d="M8 5v14l11-7z" fill="currentColor" stroke="none"/>',
    pause: '<path d="M7 5h4v14H7zM13 5h4v14h-4z" fill="currentColor" stroke="none"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    music: '<path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    laptop: '<path d="M4 6h16v10H4zM2 19h20"/>',
  };
  const ic = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[name]}</svg>`;

  const EFFECTS = {
    gear(box, s) {
      const dir = s.dir || 1, from = s.from || 12;
      box.innerHTML = `<div class="fx-gear"><span class="fx-k">${s.word}</span><div class="roll"><div><span>${from}</span><span>${from + dir}</span></div></div>${ic(dir > 0 ? 'up' : 'down', 'arrow')}</div>`;
      const roll = box.querySelector('.roll>div'), arrow = box.querySelector('.arrow');
      return p => {
        roll.style.transform = `translateY(${-50 * ease(p)}%)`;
        arrow.style.opacity = String(clamp(p * 3) * (1 - clamp((p - .7) * 3) * .6));
        arrow.style.transform = `translateY(${(1 - out(p * 2)) * 14 * dir}px)`;
      };
    },
    junction(box, s) {
      // a road that forks in three, the chosen branch lights up and a rider dot takes it
      const side = s.side || 'left';
      const ends = {left: [26, 18], straight: [60, 8], right: [94, 18]};
      const paths = Object.entries(ends).map(([k, [x, y]]) =>
        `<path class="br ${k === side ? 'on' : ''}" d="M60 96 C60 66 60 58 ${60 + (x - 60) * .35} 46 S ${x} ${y + 14} ${x} ${y}"/>`).join('');
      box.innerHTML = `<svg class="fx-junction" viewBox="0 0 120 104" aria-hidden="true">${paths}<circle class="rider" r="5"/></svg>`;
      const on = box.querySelector('.br.on'), dot = box.querySelector('.rider'), len = on.getTotalLength();
      on.style.strokeDasharray = len; const rest = box.querySelectorAll('.br:not(.on)');
      return p => {
        on.style.strokeDashoffset = String(len * (1 - ease(p)));
        rest.forEach(r => r.style.opacity = String(1 - .55 * clamp(p * 2)));
        const pt = on.getPointAtLength(len * ease(clamp((p - .1) / .9)) * .92);
        dot.setAttribute('cx', pt.x); dot.setAttribute('cy', pt.y);
      };
    },
    erg(box, s) {
      const from = s.from || 100, step = s.step || 5;
      box.innerHTML = `<div class="fx-erg"><div class="fx-k">${s.word}</div><div class="val"><b>${from}</b><span>%</span></div><div class="meter"><i></i></div></div>`;
      const b = box.querySelector('b'), bar = box.querySelector('.meter i');
      return p => {
        const v = from + Math.round(step * ease(p));
        b.textContent = v; bar.style.width = (55 + (v - 100) * 3) + '%';
        b.style.color = p > 0 && p < 1 ? 'var(--accent)' : '';
      };
    },
    steer(box, s) {
      box.innerHTML = `<svg class="fx-steer" viewBox="0 0 120 104" aria-hidden="true"><path class="road" d="M38 104 L52 0 M82 104 L68 0"/><path class="lane" d="M60 104 L60 0"/><g class="who"><circle r="6"/></g></svg>`;
      const who = box.querySelector('.who');
      const dir = s.side === 'left' ? -1 : 1;
      return (p, h) => { // h: how far into the hold (0..1), p: after the release
        const x = 60 - 10 * dir + 20 * dir * ease(h == null ? p : h);
        who.setAttribute('transform', `translate(${x} 64)`);
      };
    },
    media(box, s) {
      box.innerHTML = `<div class="fx-media"><div class="art">${ic('music')}</div><div class="meta"><b>${s.title}</b><span>${s.artist}</span><div class="prog"><i></i></div></div><div class="pp">${ic('pause', 'a')}${ic('play', 'b')}</div></div>`;
      const a = box.querySelector('.pp .a'), b = box.querySelector('.pp .b'), prog = box.querySelector('.prog i'), pp = box.querySelector('.pp');
      return (p, h, local) => {
        // playing before the press (progress moves), paused after it
        const playing = p <= 0;
        a.style.opacity = playing ? '1' : '0'; b.style.opacity = playing ? '0' : '1';
        pp.style.transform = `scale(${1 + .18 * Math.sin(Math.PI * clamp(p * 2.2))})`;
        prog.style.width = (34 + Math.min(local, s.arrive) / 150) + '%';
      };
    },
    shot(box, s) {
      box.innerHTML = `<div class="fx-shot"><div class="scene-mini"><i></i><i></i><i></i></div><div class="flash"></div><div class="thumb"><div class="scene-mini"><i></i><i></i><i></i></div></div><div class="saved">${ic('check')}<span>${s.saved}</span></div></div>`;
      const flash = box.querySelector('.flash'), thumb = box.querySelector('.thumb'), saved = box.querySelector('.saved');
      return p => {
        flash.style.opacity = String(p > 0 ? Math.max(0, 1 - p * 5) * .95 : 0);
        const q = ease(clamp((p - .12) / .6));
        thumb.style.opacity = p > .08 ? '1' : '0';
        thumb.style.transform = `translate(${q * 34}%, ${q * 30}%) scale(${1 - .66 * q})`;
        saved.style.opacity = String(clamp((p - .55) * 4));
        saved.style.transform = `translateY(${(1 - out((p - .55) * 3)) * 8}px)`;
      };
    },
    interval(box, s) {
      const segs = [[0, 18, 2], [18, 34, 4], [34, 44, 2], [44, 62, 5], [62, 74, 2], [74, 100, 4]];
      box.innerHTML = `<div class="fx-int"><div class="fx-k">${s.word}</div><div class="wo">${segs.map(([a, b, h]) => `<i style="left:${a}%;width:${b - a}%;height:${h * 18}%"></i>`).join('')}<span class="cur"></span></div><div class="lbl"><span>${s.from}</span><span>${s.to}</span></div></div>`;
      const cur = box.querySelector('.cur'), bars = box.querySelectorAll('.wo i'), l = box.querySelectorAll('.lbl span');
      return p => {
        const x = 26 + (44 - 26) * ease(p);
        cur.style.left = x + '%';
        bars.forEach((b, i) => b.classList.toggle('now', i === (p < .5 ? 1 : 3)));
        l[0].style.opacity = String(1 - clamp(p * 2)); l[1].style.opacity = String(clamp(p * 2 - 1));
      };
    },
    replay(box, s) {
      box.innerHTML = `<div class="fx-replay"><div class="rec"><i></i>${s.rec}</div><div class="tape">${Array.from({length: 30}, () => '<i></i>').join('')}</div><div class="saved">${ic('check')}<span>${s.saved}</span></div></div>`;
      const ticks = box.querySelectorAll('.tape i'), saved = box.querySelector('.saved');
      return p => {
        const n = Math.round(30 * ease(p));
        ticks.forEach((t, i) => t.classList.toggle('on', i < n));
        saved.style.opacity = String(clamp((p - .6) * 4));
      };
    },
  };

  // ---- one scene
  function Scene(root) {
    const data = JSON.parse(root.querySelector('script.scene-data').textContent);
    const dev = data.device, apps = data.apps;
    root.classList.add('scene-ready');

    // controller
    const stage = el('div', 'sc-stage');
    const ctrl = el('div', 'sc-ctrl ' + (dev.kind || ''));
    const pic = el('div', 'sc-pic');
    pic.style.aspectRatio = dev.w + ' / ' + dev.h;
    const img = new Image(); img.src = dev.img; img.alt = ''; img.width = dev.w; img.height = dev.h; img.decoding = 'async';
    const over = svg('svg', {viewBox: `0 0 ${dev.w} ${dev.h}`, class: 'sc-over', 'aria-hidden': 'true'});
    const marks = {};
    for (const [k, t] of Object.entries(dev.targets)) {
      const g = svg('g', {class: 'tgt', style: `--k:${t.color || 'var(--accent)'}`});
      if (t.r) {
        g.append(svg('circle', {class: 'glow', cx: t.x, cy: t.y, r: t.r * 1.35}),
          svg('circle', {class: 'dim', cx: t.x, cy: t.y, r: t.r}),
          svg('circle', {class: 'ring', cx: t.x, cy: t.y, r: t.r * 1.35, pathLength: 100, transform: `rotate(-90 ${t.x} ${t.y})`}));
        for (let i = 0; i < 2; i++) g.append(svg('circle', {class: 'rip', cx: t.x, cy: t.y, r: t.r}));
      } else {
        const pad = Math.max(t.w, t.h) * .18;
        g.append(svg('rect', {class: 'glow', x: t.x - pad, y: t.y - pad, width: t.w + 2 * pad, height: t.h + 2 * pad, rx: Math.min(t.w, t.h) * .5}),
          svg('rect', {class: 'dim', x: t.x, y: t.y, width: t.w, height: t.h, rx: Math.min(t.w, t.h) * .35}));
        for (let i = 0; i < 2; i++) g.append(svg('rect', {class: 'rip', x: t.x, y: t.y, width: t.w, height: t.h, rx: Math.min(t.w, t.h) * .35}));
      }
      over.append(g); marks[k] = g;
    }
    pic.append(img, over); ctrl.append(pic);

    // what was pressed
    const pill = el('div', 'sc-press');
    pill.innerHTML = '<span class="key"></span><span class="who"></span><span class="how"></span><div class="track"></div>';
    const pKey = pill.querySelector('.key'), pWho = pill.querySelector('.who'), pHow = pill.querySelector('.how'), track = pill.querySelector('.track');
    ctrl.append(pill);

    // the link: controller -> Swift Click -> app
    const link = el('div', 'sc-link');
    link.innerHTML = `<div class="wire"><i class="dot"></i></div><div class="hub"><img src="${data.hub}" alt="" width="40" height="40"><span>Swift Click</span></div><div class="wire"><i class="dot"></i></div>`;
    const dots = link.querySelectorAll('.dot'), hub = link.querySelector('.hub');

    // the screen
    const screen = el('div', 'sc-screen');
    screen.innerHTML = '<div class="bar"><span class="logo"></span><b></b><span class="lights"><i></i><i></i><i></i></span></div><div class="body"></div><div class="act"><span class="logo"></span><span class="txt"></span></div>';
    const sLogo = screen.querySelector('.bar .logo'), sName = screen.querySelector('.bar b'), body = screen.querySelector('.body');
    const aLogo = screen.querySelector('.act .logo'), aTxt = screen.querySelector('.act .txt'), act = screen.querySelector('.act');

    stage.append(ctrl, link, screen);

    // controls
    const ui = el('div', 'sc-ui');
    const btn = el('button', 'sc-play'); btn.type = 'button';
    const dotsNav = el('div', 'sc-steps');
    ui.append(btn, dotsNav);
    root.append(stage, ui);

    // steps and their schedule
    const steps = data.steps.map((s, i) => {
      const g = GESTURES[s.press];
      const start = LEAD, fire = start + g.fire, end = start + g.down[g.down.length - 1][1];
      const arrive = fire + TRAVEL;
      const done = Math.max(arrive + EFFECT, end) + REST;
      const b = el('button'); b.type = 'button'; b.setAttribute('aria-label', `${i + 1}. ${s.label}`);
      dotsNav.append(b);
      return Object.assign({}, s, {g, start, fire, end, arrive, len: done + FADE, nav: b});
    });
    let at = 0; const starts = steps.map(s => (at += s.len) - s.len); const total = at;
    steps.forEach((s, i) => s.nav.addEventListener('click', () => { clock = starts[i] + (playing ? 0 : s.arrive + EFFECT + 200); last = performance.now(); render(clock); }));

    // build a step's screen
    let shown = -1, draw = null;
    function show(i) {
      if (i === shown) return; shown = i;
      const s = steps[i], app = apps[s.app];
      root.style.setProperty('--sk', dev.targets[s.key].color || 'var(--accent)');
      pKey.textContent = dev.targets[s.key].badge || s.key; pWho.textContent = dev.targets[s.key].name; pHow.textContent = data.gestures[s.press];
      sName.textContent = app.name; sLogo.innerHTML = app.logo ? `<img src="${app.logo}" alt="" width="22" height="22">` : ic(app.icon || 'laptop');
      aLogo.innerHTML = sLogo.innerHTML; aTxt.textContent = s.label;
      body.innerHTML = ''; draw = EFFECTS[s.fx](body, s);
      track.innerHTML = s.g.down.map(() => '<i></i>').join('') + `<b style="left:${s.g.fire / SCALE * 100}%"></b>`;
      Object.values(marks).forEach(m => m.classList.remove('on'));
      marks[s.key].classList.add('on');
      steps.forEach((x, j) => x.nav.setAttribute('aria-current', j === i ? 'step' : 'false'));
    }

    function render(t) {
      t = ((t % total) + total) % total;
      let i = 0; while (i < steps.length - 1 && t >= starts[i + 1]) i++;
      const s = steps[i], l = t - starts[i];
      show(i);
      // fade in/out of the whole step
      const vis = Math.min(clamp(l / FADE), clamp((s.len - l) / FADE));
      root.style.setProperty('--vis', vis.toFixed(3));
      // finger: down or up, ripples at each press start, ring for long and hold
      const pl = l - s.start; let down = false;
      const segs = track.querySelectorAll('i');
      s.g.down.forEach(([a, b], k) => {
        if (pl >= a && pl < b) down = true;
        const w = clamp((Math.min(pl, b) - a) / SCALE, 0, 1);
        segs[k].style.left = (a / SCALE * 100) + '%'; segs[k].style.width = (pl > a ? w * 100 : 0) + '%';
      });
      track.querySelector('b').classList.toggle('on', pl >= s.g.fire);
      const m = marks[s.key];
      m.classList.toggle('down', down);
      m.querySelectorAll('.rip').forEach((r, k) => {
        const a = s.g.down[k] ? s.g.down[k][0] : -1e9, q = (pl - a) / 600;
        r.style.opacity = String(q >= 0 && q < 1 ? (1 - q) * .9 : 0);
        r.style.transform = `scale(${1 + q * .9})`;
      });
      const ring = m.querySelector('.ring');
      if (ring) {
        const long = s.press === 'long' || s.press === 'hold';
        ring.style.opacity = long && pl > 0 && pl < s.end + 300 ? '1' : '0';
        ring.style.strokeDashoffset = String(100 - 100 * clamp(pl / s.g.fire));
      }
      // signal along the wires and through the hub
      const sp = (l - s.fire) / TRAVEL;
      dots[0].style.left = (clamp(sp * 2) * 100) + '%'; dots[0].style.opacity = sp > 0 && sp < .5 ? '1' : '0';
      dots[1].style.left = (clamp(sp * 2 - 1) * 100) + '%'; dots[1].style.opacity = sp >= .5 && sp < 1 ? '1' : '0';
      hub.classList.toggle('on', sp > .3 && sp < .9);
      // effect
      const p = (l - s.arrive) / EFFECT;
      const h = s.press === 'hold' ? clamp((l - s.arrive) / Math.max(1, s.end - s.arrive)) : null;
      draw(p < 0 ? 0 : Math.min(1, p), h, l);
      act.classList.toggle('on', p >= 0);
      screen.classList.toggle('hit', p >= 0 && p < .35);
    }

    // clock
    let clock = 0, last = 0, playing = !reduce.matches, inView = true, raf = 0;
    const L = data.ui;
    const setBtn = () => { btn.innerHTML = playing ? ic('pause') : ic('play'); btn.setAttribute('aria-label', playing ? L.pause : L.play); };
    function tick(now) {
      raf = 0;
      if (!playing || !inView) return;
      clock += Math.min(64, now - last); last = now;
      render(clock); raf = requestAnimationFrame(tick);
    }
    const run = () => { if (!raf && playing && inView) { last = performance.now(); raf = requestAnimationFrame(tick); } };
    btn.addEventListener('click', () => { playing = !playing; setBtn(); run(); });
    new IntersectionObserver(es => { inView = es[0].isIntersecting; run(); }, {threshold: .15}).observe(root);
    document.addEventListener('visibilitychange', () => { inView = !document.hidden; run(); });
    reduce.addEventListener && reduce.addEventListener('change', () => { playing = !reduce.matches; setBtn(); run(); });

    // still frame for reduced motion: the first step with its result on screen
    clock = playing ? 0 : steps[0].arrive + EFFECT + 200;
    setBtn(); render(clock); run();
    return {total, steps: steps.length, seek(t) { playing = false; setBtn(); root.classList.add('scrub'); clock = t; render(t); }, play() { root.classList.remove('scrub'); playing = true; setBtn(); run(); }};
  }

  window.SwiftScenes = [];
  const boot = () => document.querySelectorAll('.scene').forEach(r => window.SwiftScenes.push(Scene(r)));
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
