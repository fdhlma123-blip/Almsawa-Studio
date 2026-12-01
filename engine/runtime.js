// Builds the DOM from window.__TIMELINE__ and exposes window.seek(t). All Arabic text is shaped by Chromium.
(function () {
  const { presets, cameras, transitions, clamp } = window.MEFM_PRESETS;
  const TL = window.__TIMELINE__, ICONS = window.__ICONS__ || {};
  const stage = document.getElementById('stage');
  const reg = { scenes: [], elements: [] };
  const oc = p => 1 - Math.pow(1 - p, 3);

  function el(tag, cls, parent) { const e = document.createElement(tag); if (cls) e.className = cls; if (parent) parent.appendChild(e); return e; }

  function buildElement(spec, scene, container) {
    const wrap = el('div', `el el-${spec.type} id-${spec.id}`, container);
    const fx = el('div', 'fx', wrap);
    let words = null;
    if (spec.type === 'text') {
      const mode = spec.split || 'words';
      fx.setAttribute('dir', 'rtl');
      if (mode === 'words') {            // split by WORDS only: splitting Arabic by letters breaks joining
        words = spec.text.split(/\s+/).filter(Boolean).map(w => { const s = el('span', 'w', fx); s.textContent = w; fx.appendChild(document.createTextNode(' ')); return s; });
      } else fx.textContent = spec.text;
    } else if (spec.type === 'mockup') {
      fx.innerHTML = '<div class="phone"><div class="notch"></div><div class="screen"><div class="photo"></div><div class="bar"></div></div></div>';
    } else if (spec.type === 'icon') {
      fx.innerHTML = ICONS[spec.id] || '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
    }
    let update = null;
    if (spec.type === 'chat') {
      fx.classList.add('chat'); const step = spec.step || 0.7;
      const bubs = spec.messages.map(m => { const b = el('div', 'bubble ' + (m.side || 'them'), fx); b.setAttribute('dir', 'rtl'); b.textContent = m.text; return b; });
      update = t => bubs.forEach((b, i) => { const p = clamp((t - spec.start - i * step) / 0.45); b.style.opacity = p <= 0 ? 0 : oc(p); b.style.transform = `translateY(${40 * (1 - p)}px) scale(${0.9 + 0.1 * p})`; });
    } else if (spec.type === 'stat') {
      fx.classList.add('stat'); const num = el('div', 'num', fx); const lab = el('div', 'lab', fx);
      lab.setAttribute('dir', 'rtl'); lab.textContent = spec.label || '';
      const toAr = x => String(x).replace(/\d/g, d => '٠١٢٣٤٥٦٧٨٩'[d]);
      update = t => { const p = clamp((t - spec.start) / (spec.duration || 1.2)); let txt = String(Math.round(spec.value * oc(p)));
        if (spec.digits === 'arabic') txt = toAr(txt);
        num.textContent = ''; const b = document.createElement('bdi'); b.setAttribute('dir', 'ltr'); b.textContent = (spec.prefix || '') + txt + (spec.suffix || ''); num.appendChild(b); };
    } else if (spec.type === 'compare') {
      fx.classList.add('compare');
      const cards = ['left', 'right'].map(k => { const c = el('div', 'card ' + k, fx); c.setAttribute('dir', 'rtl');
        const h = el('div', 'ct', c); h.textContent = spec[k].title; const d = el('div', 'cd', c); d.textContent = spec[k].text; return c; });
      update = t => cards.forEach((c, i) => { const st = presets.scale_in(clamp((t - spec.start - i * 0.35) / 0.5)); c.style.opacity = st.o; c.style.transform = `scale(${st.s})`; });
    }
    return { spec, wrap, fx, words, update, start: spec.start, dur: spec.duration || 0.8 };
  }

  function buildScene(sc) {
    const root = el('div', `scene tpl-${sc.template}`, stage);
    const inner = el('div', 'scene-inner', root);
    const els = sc.elements.map(e => buildElement(e, sc, inner));
    els.forEach(e => reg.elements.push(e));
    reg.scenes.push({ sc, root, inner, els });
  }
  TL.scenes.forEach(buildScene);

  // captions: chunks of <=4 words, active word highlighted
  const capBox = el('div', 'captions', stage); capBox.setAttribute('dir', 'rtl');
  const chunks = []; for (let i = 0; i < TL.words.length; i += 4) chunks.push(TL.words.slice(i, i + 4));
  const capEls = chunks.map(ch => { const d = el('div', 'chunk', capBox); const ws = ch.map(w => { const s = el('span', 'cw', d); s.textContent = w.text; d.appendChild(document.createTextNode(' ')); return s; }); return { ch, d, ws }; });
  const flash = el('div', 'flash', stage);

  function apply(node, st, base) {
    node.style.opacity = st.o === undefined ? 1 : st.o;
    const t = [];
    if (st.x) t.push(`translateX(${st.x}px)`); if (st.y) t.push(`translateY(${st.y}px)`);
    if (st.s !== undefined) t.push(`scale(${st.s})`); if (st.rot) t.push(`rotate(${st.rot}deg)`);
    node.style.transform = t.join(' ');
    if (st.dash !== undefined) node.querySelectorAll('path,circle,line,polyline').forEach(p => { p.style.strokeDasharray = 1; p.style.strokeDashoffset = st.dash; });
  }

  window.seek = function (t) {
    let flashO = 0;
    reg.scenes.forEach(({ sc, root, inner, els }) => {
      const on = t >= sc.start && t < sc.end;
      root.style.display = on ? 'flex' : 'none';
      if (!on) return;
      const cam = sc.camera ? (cameras[sc.camera.preset] || cameras.none) : cameras.none;
      const sp = clamp((t - sc.start) / Math.max(0.001, sc.end - sc.start));
      inner.style.transform = `scale(${cam(sp, (sc.camera && sc.camera.amount) || 0.05)})`;
      els.forEach(e => {
        const p = clamp((t - e.start) / e.dur);
        if (t < e.start) { e.fx.style.opacity = 0; if (e.words) e.words.forEach(w => w.style.opacity = 0); return; }
        if (e.update) { e.fx.style.opacity = 1; e.fx.style.transform = ''; e.update(t); return; }
        const pr = presets[e.spec.preset] || presets.none;
        if (e.words && e.spec.preset === 'kinetic_rise') {
          e.fx.style.opacity = 1; e.fx.style.transform = '';
          const per = e.dur / Math.max(1, e.words.length) * 0.6, span = e.dur - per * (e.words.length - 1) * 0 ;
          e.words.forEach((w, i) => { const wp = clamp((t - e.start - i * per) / Math.max(0.05, e.dur * 0.5)); apply(w, pr(wp)); });
        } else apply(e.fx, pr(p));
      });
      if (sc.transition_out) {
        const d = sc.transition_out.duration || 0.4, k = transitions[sc.transition_out.preset];
        if (k && t > sc.end - d) flashO = Math.max(flashO, k(clamp((t - (sc.end - d)) / d)));
      }
    });
    flash.style.opacity = flashO;
    capEls.forEach(({ ch, d, ws }) => {
      const idx = capEls.findIndex(c => c.d === d), nxt = capEls[idx + 1];
      const hideAt = Math.min(ch[ch.length - 1].end + 0.25, nxt ? nxt.ch[0].start - 0.05 : Infinity);   // never show two chunks at once
      const on = t >= ch[0].start - 0.05 && t < hideAt;
      d.style.display = on ? 'block' : 'none';
      if (on) ws.forEach((s, i) => s.classList.toggle('active', t >= ch[i].start && t < ch[i].end + 0.05));
    });
  };
  window.__reg = reg;
  window.seek(0);
})();
