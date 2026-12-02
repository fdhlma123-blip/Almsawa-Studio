// Pure, deterministic motion presets: (p in 0..1) -> {o, x, y, s, rot, dash}
// No timers, no GSAP: output depends only on p, so seek(t) is exact and frame capture is reproducible.
(function (root) {
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const outCubic = p => 1 - Math.pow(1 - p, 3);
  const outBack = (p, k = 1.70158) => 1 + (k + 1) * Math.pow(p - 1, 3) + k * Math.pow(p - 1, 2);
  const inOutCubic = p => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);

  const presets = {
    none:        p => ({ o: 1 }),
    fade_in:     p => ({ o: outCubic(p) }),
    slide_up:    p => ({ o: outCubic(p), y: 90 * (1 - outCubic(p)) }),
    scale_in:    p => ({ o: clamp(p * 3), s: 0.55 + 0.45 * outBack(p) }),
    pop_in:      p => ({ o: clamp(p * 4), s: 0.3 + 0.7 * outBack(p, 2.4) }),
    kinetic_rise: p => ({ o: clamp(p * 2.5), y: 80 * (1 - outBack(p, 1.2)) }),   // used per word
    draw_stroke: p => ({ o: clamp(p * 6), dash: 1 - inOutCubic(p) }),
    shake_out:   p => ({ o: 1 - clamp((p - 0.7) * 3.3), x: Math.sin(p * 40) * 14 * (1 - p), rot: Math.sin(p * 30) * 2 }),
  };
  const cameras = {
    push_in: (p, amt) => 1 + amt * p,
    pull_out: (p, amt) => 1 + amt * (1 - p),
    none: () => 1,
  };
  // p in 0..1 across a window centred on the boundary between two scenes: cover (p<.5) then uncover (p>.5)
  const transitions = {
    flash_white: p => ({ o: Math.sin(Math.PI * p), c: '#fff', x: 0 }),
    fade_black:  p => ({ o: Math.sin(Math.PI * p), c: '#000', x: 0 }),
    dip_color:   p => ({ o: Math.sin(Math.PI * p), c: 'var(--accent)', x: 0 }),
    wipe_accent: p => ({ o: 1, c: 'var(--accent)', x: p < 0.5 ? 100 - 200 * p : -200 * (p - 0.5) }),
    wipe_custom: (p, tr) => { const pos = p < 0.5 ? 100 - 200 * p : -200 * (p - 0.5), d = (tr && tr.direction) || 'left';
      return { o: 1, c: (tr && tr.color) || '#ffb400', x: d === 'left' ? pos : d === 'right' ? -pos : 0, y: d === 'up' ? pos : d === 'down' ? -pos : 0 }; },
    wipe_dark:   p => ({ o: 1, c: '#05070f', x: p < 0.5 ? -100 + 200 * p : 200 * (p - 0.5) }),
  };
  root.MEFM_PRESETS = { presets, cameras, transitions, clamp };
})(typeof window !== 'undefined' ? window : globalThis);
