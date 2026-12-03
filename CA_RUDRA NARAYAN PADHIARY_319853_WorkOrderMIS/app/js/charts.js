/* WO MIS — lightweight SVG charts (no external libraries) */
'use strict';
(function (M) {
  const E = M.esc;
  const CH = M.chart = {};
  const observers = new Map();
  CH.SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)'];
  CH.reset = () => { observers.forEach(o => o.disconnect()); observers.clear(); };

  // mount: wraps a figure with a legend + plot area and redraws on resize
  CH.mount = function (id, cfg, draw) {
    const host = document.getElementById(id); if (!host) return;
    const series = cfg.legend || [];
    host.innerHTML = (series.length > 1 ? '<div class="legend">' + series.map(s => '<span><i style="background:' + s.color + '"></i>' + E(s.name) + '</span>').join('') + '</div>' : '') + '<div class="plot"><svg role="img" aria-label="' + E(cfg.title || 'chart') + '"></svg></div>';
    const plot = host.querySelector('.plot'), svg = plot.querySelector('svg');
    const run = () => { const W = plot.clientWidth, H = plot.clientHeight; if (W < 20 || H < 20) return; svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H); svg.innerHTML = cfg.empty ? '<text x="' + W / 2 + '" y="' + H / 2 + '" class="empty-t" text-anchor="middle">' + E(cfg.empty) + '</text>' : draw(W, H); };
    const ro = new ResizeObserver(run); ro.observe(plot); observers.set(id, ro); run();
  };

  function nice(max) {
    if (!(max > 0)) return { max: 1, step: 0.25 };
    const raw = max / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag, step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
    return { max: Math.ceil(max / step) * step, step };
  }
  const short = v => { const a = Math.abs(v); if (a >= 1e7) return (v / 1e7).toFixed(a >= 1e8 ? 0 : 1) + 'Cr'; if (a >= 1e5) return (v / 1e5).toFixed(a >= 1e6 ? 0 : 1) + 'L'; if (a >= 1e3) return (v / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'k'; return String(M.r2(v)); };
  CH.short = short;
  const trunc = (s, n) => { s = String(s); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  const tip = s => ' data-tip="' + E(s) + '"';
  function roundTop(x, y, w, h, r) { r = Math.min(r, w / 2, h); if (h <= 0) return ''; return 'M' + x + ',' + (y + h) + 'V' + (y + r) + 'Q' + x + ',' + y + ' ' + (x + r) + ',' + y + 'H' + (x + w - r) + 'Q' + (x + w) + ',' + y + ' ' + (x + w) + ',' + (y + r) + 'V' + (y + h) + 'Z'; }
  function roundRight(x, y, w, h, r) { r = Math.min(r, h / 2, w); if (w <= 0) return ''; return 'M' + x + ',' + y + 'H' + (x + w - r) + 'Q' + (x + w) + ',' + y + ' ' + (x + w) + ',' + (y + r) + 'V' + (y + h - r) + 'Q' + (x + w) + ',' + (y + h) + ' ' + (x + w - r) + ',' + (y + h) + 'H' + x + 'Z'; }

  function yAxis(W, H, m, sc, fmt) {
    let s = '';
    for (let v = 0; v <= sc.max + 1e-9; v += sc.step) {
      const y = m.t + (H - m.t - m.b) * (1 - v / sc.max);
      s += '<line class="grid" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y + '" y2="' + y + '"/>';
      s += '<text class="tick" x="' + (m.l - 6) + '" y="' + (y + 4) + '" text-anchor="end">' + E(fmt ? fmt(v) : short(v)) + '</text>';
    }
    return s;
  }
  function xLabels(cats, x0, bw, y, W, xl) {
    if (xl) cats = xl;
    const maxCh = Math.max(3, Math.floor(bw / 6.2));
    const every = Math.max(1, Math.ceil(cats.length * 34 / Math.max(1, W)));
    return cats.map((c, i) => i % every ? '' : '<text class="tick" x="' + (x0 + bw * i + bw / 2) + '" y="' + y + '" text-anchor="middle">' + E(trunc(c, Math.max(maxCh * every, 4))) + '</text>').join('');
  }

  // grouped or stacked vertical bars
  CH.bar = function (id, o) {
    const series = o.series, cats = o.cats;
    const empty = !cats.length || series.every(s => s.vals.every(v => !v)) ? (o.emptyText || 'No data for the selected period') : '';
    CH.mount(id, { legend: series, title: o.title, empty }, (W, H) => {
      const m = { l: 52, r: 10, t: 10, b: 26 };
      if (W < 420) m.l = 40;
      const tot = o.stacked ? cats.map((_, i) => series.reduce((s, se) => s + Math.max(0, se.vals[i] || 0), 0)) : series.flatMap(s => s.vals);
      const sc = nice(Math.max(...tot, ...(o.refs || []).map(r => r.v), 0));
      const pw = W - m.l - m.r, ph = H - m.t - m.b, bw = pw / cats.length;
      let s = yAxis(W, H, m, sc, o.axisFmt);
      const gap = 2, inner = Math.min(bw * 0.72, o.stacked ? 44 : 22 * series.length + gap * (series.length - 1));
      cats.forEach((c, i) => {
        const x0 = m.l + bw * i + (bw - inner) / 2;
        if (o.stacked) {
          let acc = 0;
          series.forEach((se, k) => {
            const v = Math.max(0, se.vals[i] || 0); if (!v) return;
            const h = ph * v / sc.max, y = m.t + ph - ph * (acc + v) / sc.max;
            const top = k === series.length - 1 || series.slice(k + 1).every(z => !(z.vals[i] > 0));
            s += top ? '<path d="' + roundTop(x0, y, inner, h - (acc ? gap : 0), 4) + '" fill="' + se.color + '"' + tip(c + ' · ' + se.name + ': ' + (o.fmt || M.fq)(v)) + '/>'
              : '<rect x="' + x0 + '" y="' + y + '" width="' + inner + '" height="' + Math.max(0, h - (acc ? gap : 0)) + '" fill="' + se.color + '"' + tip(c + ' · ' + se.name + ': ' + (o.fmt || M.fq)(v)) + '/>';
            acc += v;
          });
        } else {
          const w = (inner - gap * (series.length - 1)) / series.length;
          series.forEach((se, k) => {
            const v = se.vals[i] || 0, h = ph * Math.max(0, v) / sc.max;
            const x = x0 + k * (w + gap);
            s += '<rect class="hit" x="' + x + '" y="' + m.t + '" width="' + w + '" height="' + ph + '"' + tip(c + ' · ' + se.name + ': ' + (o.fmt || M.fq)(v)) + '/>';
            s += '<path d="' + roundTop(x, m.t + ph - h, w, h, 4) + '" fill="' + se.color + '" pointer-events="none"/>';
          });
        }
      });
      (o.refs || []).forEach(r => { const y = m.t + ph * (1 - r.v / sc.max); s += '<line class="ref" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y + '" y2="' + y + '"/><text class="tick" x="' + (W - m.r) + '" y="' + (y - 4) + '" text-anchor="end">' + E(r.l) + '</text>'; });
      s += '<line class="axis" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + (m.t + ph) + '" y2="' + (m.t + ph) + '"/>';
      s += xLabels(cats, m.l, bw, H - 8, W, o.xl);
      return s;
    });
  };

  // horizontal ranked bars (one or more series, grouped)
  CH.hbar = function (id, o) {
    const series = o.series, cats = o.cats;
    const empty = !cats.length || series.every(s => s.vals.every(v => !v)) ? (o.emptyText || 'No data for the selected period') : '';
    CH.mount(id, { legend: series, title: o.title, empty }, (W, H) => {
      const lw = Math.min(150, W * 0.34), m = { l: lw, r: 56, t: 4, b: 4 };
      const pw = W - m.l - m.r, ph = H - m.t - m.b, bh = ph / cats.length;
      const mx = Math.max(...series.flatMap(s => s.vals), 0) || 1;
      const inner = Math.min(bh * 0.7, 14 * series.length + 2 * (series.length - 1));
      const h1 = (inner - 2 * (series.length - 1)) / series.length;
      let s = '';
      cats.forEach((c, i) => {
        const y0 = m.t + bh * i + (bh - inner) / 2;
        s += '<text class="tick" x="' + (m.l - 8) + '" y="' + (y0 + inner / 2 + 4) + '" text-anchor="end">' + E(trunc(c, Math.floor(lw / 6.4))) + '</text>';
        series.forEach((se, k) => {
          const v = se.vals[i] || 0, w = pw * Math.max(0, v) / mx, y = y0 + k * (h1 + 2);
          s += '<rect class="hit" x="' + m.l + '" y="' + y + '" width="' + pw + '" height="' + h1 + '"' + tip(c + ' · ' + se.name + ': ' + (o.fmt || M.fq)(v)) + '/>';
          s += '<path d="' + roundRight(m.l, y, w, h1, 4) + '" fill="' + se.color + '" pointer-events="none"/>';
          if (k === 0 || series.length === 1) s += '<text class="val" x="' + (m.l + w + 5) + '" y="' + (y + h1 / 2 + 4) + '">' + E((o.lab || short)(v)) + '</text>';
        });
      });
      s += '<line class="axis" x1="' + m.l + '" x2="' + m.l + '" y1="' + m.t + '" y2="' + (H - m.b) + '"/>';
      return s;
    });
  };

  // line chart with crosshair tooltips
  CH.line = function (id, o) {
    const series = o.series, cats = o.cats;
    const empty = !cats.length || series.every(s => s.vals.every(v => !v)) ? (o.emptyText || 'No data for the selected period') : '';
    CH.mount(id, { legend: series, title: o.title, empty }, (W, H) => {
      const m = { l: W < 420 ? 40 : 52, r: 12, t: 10, b: 26 };
      const sc = nice(Math.max(...series.flatMap(s => s.vals.map(v => v || 0)), 0));
      const pw = W - m.l - m.r, ph = H - m.t - m.b, n = cats.length;
      const X = i => m.l + (n === 1 ? pw / 2 : pw * i / (n - 1)), Y = v => m.t + ph * (1 - (v || 0) / sc.max);
      let s = yAxis(W, H, m, sc, o.axisFmt);
      s += '<line class="axis" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + (m.t + ph) + '" y2="' + (m.t + ph) + '"/>';
      series.forEach(se => {
        if (o.area) s += '<path d="M' + X(0) + ',' + (m.t + ph) + se.vals.map((v, i) => 'L' + X(i) + ',' + Y(v)).join('') + 'L' + X(n - 1) + ',' + (m.t + ph) + 'Z" fill="' + se.color + '" opacity=".12"/>';
        s += '<path d="' + se.vals.map((v, i) => (i ? 'L' : 'M') + X(i) + ',' + Y(v)).join('') + '" fill="none" stroke="' + se.color + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>';
        if (n <= 40) s += se.vals.map((v, i) => '<circle cx="' + X(i) + '" cy="' + Y(v) + '" r="3" fill="' + se.color + '" stroke="var(--card)" stroke-width="1.5"/>').join('');
      });
      const step = n > 1 ? pw / (n - 1) : pw;
      cats.forEach((c, i) => {
        const t = c + '\n' + series.map(se => se.name + ': ' + (o.fmt || M.fq)(se.vals[i] || 0)).join('\n');
        s += '<rect class="hit col" x="' + (X(i) - step / 2) + '" y="' + m.t + '" width="' + step + '" height="' + ph + '"' + tip(t) + '/>';
      });
      // x labels at sensible intervals
      const every = Math.max(1, Math.ceil(n * 46 / Math.max(1, pw)));
      cats.forEach((c, i) => { if (i % every === 0 || i === n - 1 && n > 1 && (n - 1) % every > every / 2) s += '<text class="tick" x="' + X(i) + '" y="' + (H - 8) + '" text-anchor="middle">' + E(trunc(o.xl ? o.xl[i] : c, 9)) + '</text>'; });
      return s;
    });
  };

  // donut (part-to-whole, few segments)
  CH.donut = function (id, o) {
    const items = o.items.filter(i => i.val > 0), total = items.reduce((s, i) => s + i.val, 0);
    CH.mount(id, { legend: o.items, title: o.title, empty: total ? '' : (o.emptyText || 'No data') }, (W, H) => {
      const R = Math.min(W, H) / 2 - 6, r = R * 0.62, cx = W / 2, cy = H / 2;
      let a0 = -Math.PI / 2, s = '';
      items.forEach(it => {
        const a1 = a0 + Math.PI * 2 * it.val / total - (items.length > 1 ? 0.02 : 0);
        const big = a1 - a0 > Math.PI ? 1 : 0;
        const p = (rad, a) => (cx + rad * Math.cos(a)) + ',' + (cy + rad * Math.sin(a));
        if (items.length === 1) s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + (R + r) / 2 + '" fill="none" stroke="' + it.color + '" stroke-width="' + (R - r) + '"' + tip(it.name + ': ' + (o.fmt || M.fq)(it.val) + ' (100%)') + '/>';
        else s += '<path d="M' + p(R, a0) + 'A' + R + ',' + R + ' 0 ' + big + ' 1 ' + p(R, a1) + 'L' + p(r, a1) + 'A' + r + ',' + r + ' 0 ' + big + ' 0 ' + p(r, a0) + 'Z" fill="' + it.color + '"' + tip(it.name + ': ' + (o.fmt || M.fq)(it.val) + ' (' + M.fp(it.val / total * 100) + ')') + '/>';
        a0 = a1 + (items.length > 1 ? 0.02 : 0);
      });
      s += '<text x="' + cx + '" y="' + (cy - 2) + '" text-anchor="middle" class="d-big">' + E(o.center || short(total)) + '</text><text x="' + cx + '" y="' + (cy + 16) + '" text-anchor="middle" class="tick">' + E(o.centerLabel || 'total') + '</text>';
      return s;
    });
  };

  // tooltip layer (works for every chart and heat map cell with data-tip)
  CH.initTips = function () {
    const tipEl = document.getElementById('tip');
    const show = (e, t) => { tipEl.textContent = t; tipEl.hidden = false; const r = tipEl.getBoundingClientRect(); let x = e.clientX + 14, y = e.clientY + 14; if (x + r.width > innerWidth - 8) x = e.clientX - r.width - 14; if (y + r.height > innerHeight - 8) y = e.clientY - r.height - 14; tipEl.style.left = x + 'px'; tipEl.style.top = y + 'px'; };
    document.addEventListener('mousemove', e => { const t = e.target.closest && e.target.closest('[data-tip]'); if (t) show(e, t.getAttribute('data-tip')); else tipEl.hidden = true; });
    document.addEventListener('touchstart', e => { const t = e.target.closest && e.target.closest('[data-tip]'); if (t && e.touches[0]) show(e.touches[0], t.getAttribute('data-tip')); else tipEl.hidden = true; }, { passive: true });
  };
})(window.M);
