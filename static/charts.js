// Gemeinsame Diagramm-Helfer (Chart.js 4 + Annotation-Plugin) – Optik „Data Grammar“
// Jeder Graph übernimmt die Farben seines Abschnitts (data-theme: pink / beige / green / orange).
// Die Rollen entsprechen denen in static/style.css.
const PAL = { violet: '#6264c4', pink: '#ec66a6', cyan: '#5ec7df', yellow: '#ebe47c', black: '#181818', white: '#f7f7f5' };
PAL.ink = PAL.black; PAL.cream = PAL.white;   // Kurznamen für dunkle/helle Schrift
const THEMES = (p => {
  const { violet: V, pink: K, cyan: C, yellow: Y, black: B, white: W } = p;
  return {
    violet: { bg: V, fg: B, main: Y, base: C, mark: B, onmark: W, alt: K, neutral: C, warn: Y, alert: K, good: W, ring: W, ln: B,
              band: 'rgba(247,247,245,.25)', sport: 'rgba(247,247,245,.3)',
              cat: [Y, K, C, W, B], seq: [B, K, C, Y], stress: [C, W, Y, K, B], ramp: [C, Y, K], sport3: [K, Y, C] },
    pink:   { bg: K, fg: B, main: V, base: Y, mark: B, onmark: W, alt: C, neutral: W, warn: Y, alert: B, good: C, ring: W, ln: B,
              band: 'rgba(247,247,245,.3)', sport: 'rgba(24,24,24,.12)',
              cat: [V, Y, C, W, B], seq: [B, V, C, Y], stress: [C, W, Y, V, B], ramp: [Y, C, V], sport3: [V, Y, C] },
    cyan:   { bg: C, fg: B, main: K, base: Y, mark: B, onmark: W, alt: V, neutral: W, warn: Y, alert: K, good: V, ring: B, ln: B,
              band: 'rgba(247,247,245,.35)', sport: 'rgba(24,24,24,.1)',
              cat: [K, V, Y, W, B], seq: [B, V, K, Y], stress: [V, W, Y, K, B], ramp: [Y, K, V], sport3: [K, V, Y] },
    yellow: { bg: Y, fg: B, main: V, base: C, mark: B, onmark: W, alt: K, neutral: W, warn: K, alert: B, good: C, ring: B, ln: B,
              band: 'rgba(247,247,245,.4)', sport: 'rgba(24,24,24,.1)',
              cat: [V, K, C, W, B], seq: [B, V, K, C], stress: [C, W, K, V, B], ramp: [C, K, V], sport3: [K, V, C] },
    black:  { bg: B, fg: W, main: Y, base: V, mark: K, onmark: B, alt: C, neutral: C, warn: Y, alert: K, good: W, ring: W, ln: 'rgba(0,0,0,0)',
              band: 'rgba(247,247,245,.12)', sport: 'rgba(247,247,245,.15)',
              cat: [Y, K, C, V, W], seq: [V, C, Y, W], stress: [V, C, Y, K, W], ramp: [C, Y, K], sport3: [K, Y, C] },
    white:  { bg: W, fg: B, main: V, base: C, mark: B, onmark: W, alt: K, neutral: C, warn: Y, alert: K, good: V, ring: B, ln: B,
              band: 'rgba(94,199,223,.25)', sport: 'rgba(235,228,124,.55)',
              cat: [V, K, C, Y, B], seq: [B, V, C, Y], stress: [V, C, Y, K, B], ramp: [C, K, V], sport3: [K, V, C] },
  };
})(PAL);

const MONO = '"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace';
Chart.defaults.font.family = MONO;
Chart.defaults.font.size = 10.5;
Chart.defaults.animation = false;
Chart.defaults.elements.bar.borderRadius = 0;
Chart.defaults.elements.bar.borderWidth = 1;          // dünne dunkle Kontur wie in der Vorlage
Chart.defaults.elements.bar.borderColor = PAL.black;
Chart.defaults.elements.line.tension = 0;
Chart.defaults.elements.line.borderJoinStyle = 'round';
Chart.defaults.elements.line.borderCapStyle = 'round';
Chart.defaults.plugins.legend.labels.boxWidth = 10;
Chart.defaults.plugins.legend.labels.boxHeight = 10;
Chart.defaults.datasets.line.backgroundColor = ctx => ctx.dataset.borderColor;  // Legendenkästchen in Linienfarbe

function theme(el) {
  const n = el && el.closest ? (el.closest('[data-theme]') || {}).dataset?.theme : null;
  return THEMES[n] || THEMES.violet;
}
// Karo-Muster = Kennzeichen für „vorher“: feines Raster auf getönter Fläche (als Canvas-Muster für Chart.js)
const _karo = {};
function karo(fill, line = 'rgba(24,24,24,.55)', size = 7) {
  const key = fill + '|' + line + '|' + size;
  if (_karo[key]) return _karo[key];
  const dpr = window.devicePixelRatio || 1, c = document.createElement('canvas');
  c.width = c.height = Math.round(size * dpr);
  const g = c.getContext('2d'); g.scale(dpr, dpr);
  g.fillStyle = fill; g.fillRect(0, 0, size, size);
  g.strokeStyle = line; g.lineWidth = .8; g.beginPath();
  g.moveTo(size - .4, 0); g.lineTo(size - .4, size); g.moveTo(0, size - .4); g.lineTo(size, size - .4); g.stroke();
  const pat = g.createPattern(c, 'repeat');
  if (dpr !== 1 && pat.setTransform && window.DOMMatrix) pat.setTransform(new DOMMatrix().scale(1 / dpr));
  return (_karo[key] = pat);
}
function hexA(h, a) { const n = parseInt(h.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; }

// Achsen: gepunktetes Raster, keine y-Linie, dicke Grundlinie unten (wie „Line“ im Katalog)
// kind: 'y' | 'x' (ohne senkrechtes Raster) | 'xl' (mit senkrechtem Punktraster, für Linien)
function ax(T, kind, extra = {}) {
  const dotted = { grid: { color: hexA(T.fg, .28), lineWidth: 1 }, border: { display: false } };
  const base = kind === 'y' ? dotted
    : kind === 'xl' ? { grid: dotted.grid, border: { display: true, color: T.fg, width: 1.5 } }
    : { grid: { display: false }, border: { color: T.fg, width: 1.5 } };
  const { title, ticks, ...rest } = extra;
  return { ...base, ...rest, ticks: { color: T.fg, ...(ticks || {}) },
           ...(title ? { title: { display: true, text: title, color: T.fg } } : {}) };
}
const tip = (T, extra = {}) => ({ backgroundColor: T.fg, titleColor: T.bg, bodyColor: T.bg, footerColor: T.bg,
  cornerRadius: 0, padding: 9, boxPadding: 4, titleFont: { family: MONO, weight: '500' }, ...extra });
const lbl = (T, content, position, bg, fg) => ({ display: true, content, position, backgroundColor: bg || T.mark,
  color: fg || T.onmark, font: { size: 10, family: MONO }, padding: 4, borderRadius: 0 });
const opts = (T, o) => ({ maintainAspectRatio: false, color: T.fg, ...o });

// Legende rechts außen: jeder Graph schreibt seine Einträge in die Spalte .cr-leg der Zeile (.cr), in der er steht.
// items: [{ label, color, kind: 'box' | 'line' | 'dash' | 'dot' }]
const HL = { legend: { display: false }, htmlLegend: { enabled: true } };
function putLegend(anchor, items, key) {
  const col = anchor.closest('.cr') && anchor.closest('.cr').querySelector(':scope > .cr-leg');
  if (!col) return;
  const html = items.map(it => `<div class="lg-item"><i class="${it.kind || 'box'}" style="--k:${typeof it.color === 'string' ? it.color : 'transparent'}"></i>${String(it.label)
    .replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))}</div>`).join('');
  let box = col.querySelector(`[data-lg="${key}"]`);
  // gleiche Legende (z. B. Schlaf pro Woche / pro Nacht) nur einmal zeigen
  if (!box && [...col.querySelectorAll('[data-lg]')].some(b => b.innerHTML === html)) return;
  if (!box) { box = document.createElement('div'); box.dataset.lg = key; col.appendChild(box); }
  box.innerHTML = html;
}
Chart.register({
  id: 'htmlLegend', defaults: { enabled: false },
  afterUpdate(chart, args, o) {
    if (!o.enabled) return;
    const type = chart.config.type;
    const items = chart.data.datasets.filter(d => d.label).map(d => {
      const t = d.type || type, line = t === 'line' && d.showLine !== false;
      const c = d.legendColor || (line ? d.borderColor : (Array.isArray(d.backgroundColor) ? d.backgroundColor[0] : d.backgroundColor));
      if (d.legendKind) return { label: d.label, color: d.borderColor, kind: d.legendKind };
      if (d.legendColor) return { label: d.label, color: c, kind: 'karo' };
      return { label: d.label, color: c, kind: line ? (d.borderDash && d.borderDash.length ? 'dash' : 'line') : (t === 'scatter' || t === 'bubble' ? 'dot' : 'box') };
    });
    putLegend(chart.canvas, items, chart.canvas.id || chart.id);
  }
});

// Quer gelegter Graph (Handy hochkant, .gt-dlg.land): Tipp-Position in die gedrehte Fläche umrechnen
Chart.register({ id: 'rotFix', beforeEvent(chart, args) {
  const c = chart.canvas, n = args.event.native;
  if (!n || !c.closest('.gt-dlg.land')) return;
  const p = (n.touches && n.touches[0]) || (n.changedTouches && n.changedTouches[0]) || n;
  if (p.clientX == null) return;
  const r = c.getBoundingClientRect();
  args.event.x = p.clientY - r.top; args.event.y = r.right - p.clientX;
} });

function rolling(values, n = 7) {
  return values.map((_, i) => {
    const w = values.slice(Math.max(0, i - n + 1), i + 1).filter(v => v != null);
    return w.length >= Math.min(3, i + 1) ? +(w.reduce((a, b) => a + b, 0) / w.length).toFixed(2) : null;
  });
}

function fmtDay(s) { const [y, m, d] = s.split('-'); return `${d}.${m}.`; }

function medAnnotations(T, meds, labels) {
  const out = {};
  (meds || []).forEach((m, i) => {
    let idx = labels.findIndex(d => d >= m.date);
    if (idx < 0) return;
    out['med' + i] = {
      type: 'line', xMin: idx - 0.5, xMax: idx - 0.5, borderColor: T.mark, borderWidth: 2,
      borderDash: i === 0 ? [] : [4, 3],
      label: lbl(T, (i === 0 ? 'Start ' : '') + (m.dose || ''), i % 2 ? 'end' : 'start')
    };
  });
  return out;
}

// Tageswerte (Punkte) + 7-Tage-Mittel (Linie) + Vergleichs-Mittelwert (gestrichelt)
function trendChart(el, { labels, values, meds, unit, baseMean, baseSd }) {
  const T = theme(el);
  const ann = medAnnotations(T, meds, labels);
  if (baseMean != null && baseSd) {
    ann.band = { type: 'box', yMin: baseMean - baseSd, yMax: baseMean + baseSd, backgroundColor: karo(T.band, hexA(T.fg, .18), 8),
                 borderWidth: 0, drawTime: 'beforeDatasetsDraw' };
  }
  if (baseMean != null) {
    ann.base = { type: 'line', yMin: baseMean, yMax: baseMean, borderColor: T.fg, borderWidth: 1.5,
                 borderDash: [5, 4], label: lbl(T, 'Ø vorher', 'end', T.fg, T.bg) };
  }
  return new Chart(el, {
    type: 'line',
    data: {
      labels: labels.map(fmtDay),
      datasets: [
        { label: 'Tageswert', data: values, showLine: false, pointRadius: 2.5,
          pointBackgroundColor: hexA(T.main, .4), pointBorderWidth: 0 },
        { label: '7-Tage-Mittel', data: rolling(values), borderColor: T.main, borderWidth: 2,
          pointRadius: 0, spanGaps: true },
      ]
    },
    options: opts(T, {
      plugins: { legend: { display: false }, annotation: { annotations: ann },
                 tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${c.parsed.y} ${unit || ''}` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }), y: ax(T, 'y') }
    })
  });
}

function symptomChart(el, { labels, sets, meds }) {
  const T = theme(el), n = T.cat.length;
  return new Chart(el, {
    type: 'line',
    data: {
      labels: labels.map(fmtDay),
      datasets: sets.map((s, i) => ({
        label: s.label, data: rolling(s.values, 3), borderColor: T.cat[i % n], borderDash: i >= n ? [4, 3] : [],
        borderWidth: 2.5, pointRadius: 0, spanGaps: true }))
    },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T),
                 annotation: { annotations: medAnnotations(T, meds, labels) } },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }), y: ax(T, 'y', { min: 0, max: 10 }) }
    })
  });
}

function hourlyChart(el, { hourly, intake }) {
  const T = theme(el);
  const labels = [...Array(24).keys()].map(h => h + ' Uhr');
  const ann = {};
  if (intake != null) ann.intake = { type: 'line', xMin: intake, xMax: intake, borderColor: T.mark,
    borderWidth: 2, label: lbl(T, 'Einnahme (Median)', 'start') };
  return new Chart(el, {
    type: 'line',
    data: { labels, datasets: [
      { label: 'vor Medikament', data: hourly.base, borderColor: T.base, borderWidth: 2, pointRadius: 0, spanGaps: true },
      { label: 'mit Medikament', data: hourly.med, borderColor: T.main, borderWidth: 2, pointRadius: 0, spanGaps: true },
    ] },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T), annotation: { annotations: ann } },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 12, maxRotation: 0 } }), y: ax(T, 'y', { title: 'bpm' }) } })
  });
}

function sportChart(el, sport) {
  const T = theme(el);
  const pts = a => a.map(([x, y]) => ({ x: +x.toFixed(2), y }));
  return new Chart(el, {
    type: 'scatter',
    data: { datasets: [
      { label: 'vor Medikament', data: pts(sport.base), backgroundColor: hexA(T.fg, .45) },
      { label: 'mit Medikament', data: pts(sport.med), backgroundColor: T.main },
    ] },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T) },
      scales: { x: ax(T, 'xl', { title: 'Ø Geschwindigkeit (km/h)' }), y: ax(T, 'y', { title: 'Ø Puls (bpm)' }) } })
  });
}

// Alle Schlafdaten in einem Diagramm: Schlafphasen gestapelt + Schlafwert + Schlafpuls
function sleepChart(el, { S, meds }) {
  const T = theme(el);
  const ann = medAnnotations(T, meds, S.dates);
  return new Chart(el, {
    data: {
      labels: S.dates.map(fmtDay),
      datasets: [
        { type: 'bar', label: 'Tiefschlaf', data: S.deep_h, backgroundColor: T.seq[0], stack: 's', yAxisID: 'y' },
        { type: 'bar', label: 'REM', data: S.rem_h, backgroundColor: T.seq[1], stack: 's', yAxisID: 'y' },
        { type: 'bar', label: 'Leicht', data: S.light_h, backgroundColor: T.seq[2], stack: 's', yAxisID: 'y' },
        { type: 'bar', label: 'Wach', data: S.awake_h, backgroundColor: T.seq[3], stack: 's', yAxisID: 'y' },
        { type: 'line', label: 'Schlafwert (7-T.)', data: rolling(S.sleep_score), borderColor: T.fg, borderWidth: 2,
          pointRadius: 0, spanGaps: true, yAxisID: 'y2' },
        { type: 'line', label: 'Ø Puls im Schlaf (7-T.)', data: rolling(S.sleep_avg_hr), borderColor: T.alert, borderWidth: 2,
          borderDash: [4, 3], pointRadius: 0, spanGaps: true, yAxisID: 'y2' },
      ]
    },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: ann },
                 tooltip: tip(T, { mode: 'index', intersect: false }) },
      scales: {
        x: ax(T, 'x', { stacked: true, ticks: { maxTicksLimit: 10, maxRotation: 0 } }),
        y: ax(T, 'y', { stacked: true, title: 'Stunden' }),
        y2: { position: 'right', min: 40, max: 100, grid: { display: false }, border: { display: false },
              ticks: { color: T.fg }, title: { display: true, text: 'Schlafwert / bpm', color: T.fg } }
      }
    })
  });
}

// Wirkkurve als einfaches Modell für den Blutspiegel (Ein-Kompartiment-Modell).
// Die Werte je Präparat stehen in meds.py: pk = { half_life_h, parts: [{ frac, ka, lag } | { frac, zero: [von, bis] }] }
// – z. B. Medikinet retard mit zwei Schüben, Concerta mit gleichmäßiger Freisetzung. null = keine Kurve.
// Gezeigt in % vom Maximum – eine Durchschnittskurve, kein Messwert.
function pkRaw(t, pk) {
  const ke = Math.LN2 / pk.half_life_h;
  return pk.parts.reduce((c, p) => {
    if (p.zero) {
      const [a, b] = p.zero, r = p.frac / (b - a);
      return t <= a ? c : c + r / ke * (1 - Math.exp(-ke * (Math.min(t, b) - a))) * (t > b ? Math.exp(-ke * (t - b)) : 1);
    }
    const x = t - (p.lag || 0);
    return x <= 0 ? c : c + p.frac * p.ka / (p.ka - ke) * (Math.exp(-ke * x) - Math.exp(-p.ka * x));
  }, 0);
}
const PK_MAX = new WeakMap();   // je Kurve: [Maximum, Zeitpunkt in h]
function pkPeak(pk) {
  if (!PK_MAX.has(pk)) { let m = 0, tm = 0; for (let t = 0.05; t <= 36; t += 0.05) { const v = pkRaw(t, pk); if (v > m) { m = v; tm = t; } } PK_MAX.set(pk, [m, tm]); }
  return PK_MAX.get(pk);
}
function pkLevel(t, pk) { return !pk || t <= 0 ? 0 : pkRaw(t, pk) / pkPeak(pk)[0] * 100; }
function pkTmax(pk) { return pkPeak(pk)[1]; }
const medLabel = med => (med && med.name) || 'Medikament';
// Kurven aller gleichzeitig genommenen Präparate (A.med_curves); ohne Angabe nur das Hauptmedikament
const medCurves = (med, curves) => (curves || (med ? [{ name: med.name, pk: med.pk, offset_h: 0, main: true }] : [])).filter(c => c.pk);
const curveColor = (T, i) => [T.alt, T.fg, T.base, T.mark][i % 4];   // nicht Rot: das ist der Rebound
function pearson(a, b) {
  const n = a.length; if (n < 4) return null;
  const ma = a.reduce((x, y) => x + y, 0) / n, mb = b.reduce((x, y) => x + y, 0) / n;
  let sab = 0, sa = 0, sb = 0;
  for (let i = 0; i < n; i++) { sab += (a[i] - ma) * (b[i] - mb); sa += (a[i] - ma) ** 2; sb += (b[i] - mb) ** 2; }
  return sa && sb ? sab / Math.sqrt(sa * sb) : null;
}

// Puls relativ zur Einnahme: vorher (ohne Medikament, gleicher Abstand zum Aufwachen) vs. mit Medikament,
// dazu die Modell-Wirkkurve (rechte Achse) und – falls im Tagebuch eingetragen – wann die Wirkung meist nachließ.
function intakeCurveChart(el, curve, { wearOffH = null, note = null, med = null, curves = null } = {}) {
  const T = theme(el), CV = medCurves(med, curves), main = CV.find(c => c.main), pk = main ? main.pk : null;
  const zero = curve.labels.indexOf('Einnahme');
  const tOf = i => (i - zero) * 0.5 + 0.25;   // Mitte des halbstündigen Fensters, in h nach Einnahme
  const level = curve.labels.map((_, i) => +pkLevel(tOf(i), pk).toFixed(1));
  const extra = CV.filter(c => !c.main).map((c, k) => ({ label: `Wirkkurve ${c.name} (Modell${c.time_known === false ? ', Einnahme wie Hauptmedikament' : ''})`,
    data: curve.labels.map((_, i) => +pkLevel(tOf(i) - c.offset_h, c.pk).toFixed(1)), borderColor: curveColor(T, k + 1), borderWidth: 1.5,
    borderDash: [5, 3], pointRadius: 0, yAxisID: 'y2' }));
  const anyPk = pk || extra.length;
  const ann = { i: { type: 'line', xMin: zero - .5, xMax: zero - .5, borderColor: T.mark, borderWidth: 2, label: lbl(T, 'Einnahme', 'start') } };
  if (wearOffH != null && wearOffH > 0) {
    const x = zero - .5 + wearOffH * 2;
    ann.wear = { type: 'line', xMin: x, xMax: x, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4],
                 label: lbl(T, 'Wirkung ließ nach (Ø Tagebuch)', 'end', T.fg, T.bg) };
  }
  // Zusammenhang: Pulsanstieg ggü. vorher vs. Modellspiegel (nur nach der Einnahme)
  if (note && !pk) note.textContent = '';
  if (note && pk) {
    const d = [], c = [];
    curve.labels.forEach((_, i) => { if (i >= zero && curve.med[i] != null && curve.base[i] != null) { d.push(curve.med[i] - curve.base[i]); c.push(level[i]); } });
    const r = pearson(d, c);
    let txt = '';
    if (r != null) {
      const iMax = d.indexOf(Math.max(...d));
      const hMax = (iMax * 0.5 + 0.25).toFixed(1).replace('.', ',');
      const word = Math.abs(r) >= .7 ? 'deutlich' : Math.abs(r) >= .4 ? 'mäßig' : 'kaum';
      txt = `Puls-Anstieg ggü. vorher folgt der Wirkkurve ${word} (r = ${r.toFixed(2).replace('.', ',')}). ` +
            `Stärkster Anstieg ≈ ${hMax} h nach Einnahme (+${Math.round(Math.max(...d))} bpm), Modell-Maximum ≈ ${Math.round(pkTmax(pk))} h.`;
    }
    note.textContent = txt;
  }
  return new Chart(el, {
    type: 'line',
    data: { labels: curve.labels, datasets: [
      { label: 'ohne Medikament (vorher)', data: curve.base, borderColor: T.base, borderWidth: 2, pointRadius: 0, spanGaps: true, yAxisID: 'y' },
      { label: 'mit Medikament', data: curve.med, borderColor: T.main, borderWidth: 2.5, pointRadius: 0, spanGaps: true, yAxisID: 'y' },
      ...(pk ? [{ label: `Wirkkurve ${main.name} (Modell, % vom Max.)`, data: level, borderColor: T.alt, borderWidth: 1.5, borderDash: [2, 3],
                  backgroundColor: hexA(T.alt, .16), legendColor: undefined, fill: 'origin', pointRadius: 0, yAxisID: 'y2' }] : []),
      ...extra,
    ] },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { callbacks: { label: c => c.dataset.yAxisID === 'y2' ? `${c.dataset.label.replace(/ \(Modell.*$/, '')} (Modell): ${Math.round(c.parsed.y)} %`
                                                                                : `${c.dataset.label}: ${c.parsed.y} bpm` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 9, maxRotation: 0 } }), y: ax(T, 'y', { title: 'bpm' }),
                ...(anyPk ? { y2: { position: 'right', min: 0, max: 100, grid: { display: false }, border: { display: false },
                       ticks: { color: T.fg, stepSize: 25, callback: v => v + ' %' }, title: { display: true, text: 'Wirkstoffspiegel (Modell)', color: T.fg } } } : {}) } })
  });
}

// Ein typischer Tag nach Uhrzeit: Wirkkurve (Modell) ab der üblichen Einnahme, wann die Wirkung laut Tagebuch
// meist nachlässt und wie stark der Rebound danach ist. Kasten = Zeit für leichte statt schwierige Aufgaben.
const REBOUND_H = 2;   // Rebound dauert meist 1–2 h nach dem Nachlassen
function reboundDayChart(el, intake, { note = null, med = null, curves = null } = {}) {
  const T = theme(el), CV = medCurves(med, curves), main = CV.find(c => c.main), pk = main ? main.pk : null;
  const I = intake.median != null ? intake.median : 7.5 * 60;
  const t0 = Math.floor(I / 60 - 1) * 60, n = 18 * 4;                 // 1 h vor Einnahme bis +17 h, 15-Min.-Schritte
  const hm = m => { m = ((Math.round(m) % 1440) + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };
  const xi = m => (m - t0) / 15;
  const mins = [...Array(n + 1).keys()].map(i => t0 + i * 15);
  const level = pk ? mins.map(m => +pkLevel((m - I) / 60, pk).toFixed(1)) : null;
  // Nachlassen: Ø aus dem Tagebuch, sonst Modell (Spiegel nach dem Maximum unter 50 %) bzw. übliche Wirkdauer
  let W = intake.wear_off_median, fromModel = false;
  if (W == null || W <= I) {
    fromModel = true;
    let k = -1;
    if (level) { const iMax = level.indexOf(Math.max(...level)); k = level.findIndex((v, i) => i > iMax && v < 50); }
    W = k > 0 ? mins[k] : I + ((med && med.duration_h) || 10) * 60;
  }
  const R = intake.rebound ? intake.rebound.mean : null;
  const reb = mins.map(m => R == null || m < W || m > W + REBOUND_H * 60 ? null
                            : +(R * 10 * Math.sin(Math.PI * (m - W) / (REBOUND_H * 60))).toFixed(1));
  const word = R == null ? null : R <= 3 ? 'leicht' : R <= 6 ? 'mittel' : 'stark';
  // Ø Puls seit Start relativ zur Einnahme (30-Min.-Schritte aus „Puls rund um die Einnahme“), nur angedeutet
  const C = intake.curve || {}, zero = (C.labels || []).indexOf('Einnahme');
  const pulse = mins.map(m => { const r = m - I, v = zero < 0 || ((r % 30) + 30) % 30 >= 15 ? null : (C.med || [])[zero + Math.floor(r / 30)];
    return v == null ? null : v; });   // ein Punkt je 30 Min., dazwischen weich verbunden
  const hasPulse = pulse.filter(v => v != null).length >= 6;
  const easyFrom = W - 30, easyTo = W + REBOUND_H * 60;
  const ann = {
    easy: { type: 'box', xMin: xi(easyFrom), xMax: xi(easyTo), backgroundColor: T.band, borderWidth: 0,
            label: { display: true, content: ['keine schwierigen', 'Aufgaben'], position: { x: 'center', y: 'start' },
                     color: T.fg, font: { size: 10, family: MONO } } },
    i: { type: 'line', xMin: xi(I), xMax: xi(I), borderColor: T.mark, borderWidth: 2, label: lbl(T, 'Einnahme', 'start') },
    w: { type: 'line', xMin: xi(W), xMax: xi(W), borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4],
         label: lbl(T, 'lässt nach' + (fromModel ? (pk ? ' (Modell)' : ' (geschätzt)') : ''), 'start', T.fg, T.bg) },
  };
  if (note) {
    note.textContent = (fromModel ? `Noch kein „Wirkung ließ nach“ im Tagebuch – Zeitpunkt ${pk ? 'aus dem Modell' : 'aus der üblichen Wirkdauer'} (≈ ${hm(W)}). `
                                  : `Wirkung lässt im Ø um ${hm(W)} nach (${intake.wear_off_n} Tage). `) +
      (R != null ? `Rebound Ø ${R.toFixed(1).replace('.', ',')}/10 (${word}, ${intake.rebound.n} Tage). ` : 'Noch kein Rebound eingetragen. ') +
      `Schwieriges besser vor ${hm(easyFrom)} erledigen, bis ca. ${hm(easyTo)} eher Leichtes.`;
  }
  return new Chart(el, {
    type: 'line',
    data: { labels: mins.map(hm), datasets: [
      ...(level ? [{ label: `Wirkung ${main.name} (Modell, % vom Max.)`, data: level, borderColor: T.main, borderWidth: 2,
        backgroundColor: hexA(T.main, .22), fill: 'origin', pointRadius: 0 }] : []),
      ...CV.filter(c => !c.main).map((c, k) => ({ label: `Wirkung ${c.name} (Modell, % vom Max.)`,
        data: mins.map(m => +pkLevel((m - I) / 60 - c.offset_h, c.pk).toFixed(1)), borderColor: curveColor(T, k + 1),
        borderWidth: 1.5, borderDash: [5, 3], pointRadius: 0 })),
      { label: `Rebound (Ø ${R != null ? R.toFixed(1).replace('.', ',') : '–'}/10)`, data: reb, borderColor: T.alert, borderWidth: 2,
        backgroundColor: hexA(T.alert, .45), fill: 'origin', pointRadius: 0, spanGaps: false, tension: .4 },
      ...(hasPulse ? [{ label: 'Puls Ø seit Start (bpm, rechts)', data: pulse, borderColor: hexA(T.fg, .45), borderWidth: 1.5,
        pointRadius: 0, spanGaps: true, tension: .3, yAxisID: 'y1', _bpm: true }] : []),
    ] },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { filter: c => c.parsed.y != null,
          callbacks: { label: c => c.dataset._bpm ? `Puls Ø seit Start: ${Math.round(c.parsed.y)} bpm`
                                 : c.dataset.label.startsWith('Wirkung') ? `${c.dataset.label.replace(/ \(Modell.*$/, '')} (Modell): ${Math.round(c.parsed.y)} %`
                                                        : `Rebound: ${(c.parsed.y / 10).toFixed(1).replace('.', ',')}/10` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 10, maxRotation: 0 } }),
                y: ax(T, 'y', { min: 0, max: 100, title: CV.length ? 'Wirkung % · Rebound ×10' : 'Rebound ×10', ticks: { stepSize: 25 } }),
                ...(hasPulse ? { y1: ax(T, 'y', { position: 'right', grid: { display: false }, title: 'bpm',
                  suggestedMin: Math.floor(Math.min(...pulse.filter(v => v != null)) - 15), suggestedMax: Math.ceil(Math.max(...pulse.filter(v => v != null)) + 5),
                  ticks: { color: hexA(T.fg, .6) } }) } : {}) } })
  });
}

// Tageweise: Puls vor Einnahme vs. Zeitfenster danach
function intakePerDayChart(el, intake) {
  const T = theme(el);
  // erste Gruppe: Durchschnitt aller Tage vor dem Medikament (gleicher Abstand zum Aufwachen)
  const bpre = intake.pre_base ? intake.pre_base.mean : null;
  const base = bpre == null ? [] : [{ date: 'vorher', pre: bpre,
    post: intake.rise_base.map(r => r ? bpre + r.mean : null) }];
  const d = [...base, ...intake.per_day];
  return new Chart(el, {
    type: 'bar',
    data: { labels: d.map(x => x.date === 'vorher' ? 'Ø vorher' : fmtDay(x.date)), datasets: [
      { label: 'vor Einnahme', data: d.map(x => x.pre), backgroundColor: karo(T.base), legendColor: T.base },
      ...intake.windows.map((w, i) => ({ label: w + ' danach', data: d.map(x => x.post[i]), backgroundColor: T.ramp[i % 3] })),
    ] },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T) },
      scales: { x: ax(T, 'x'), y: ax(T, 'y', { suggestedMin: 50, title: 'Ø bpm (ohne Sport)' }) } })
  });
}

const SPORT_ORDER = ['Kraft', 'Cardio', 'Abenteuer'];
const sportCol = T => Object.fromEntries(SPORT_ORDER.map((c, i) => [c, T.sport3[i]]));

function sportMinutesChart(el, { S, meds }) {
  const T = theme(el), col = sportCol(T);
  return new Chart(el, { type: 'bar',
    data: { labels: S.dates.map(fmtDay), datasets: Object.entries(S.sport_minutes).map(([cat, v]) =>
      ({ label: cat, data: v, backgroundColor: col[cat] || T.neutral, stack: 's' })) },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T), annotation: { annotations: medAnnotations(T, meds, S.dates) } },
      scales: { x: ax(T, 'x', { stacked: true, ticks: { maxTicksLimit: 8, maxRotation: 0 } }),
                y: ax(T, 'y', { stacked: true, title: 'Minuten' }) } }) });
}

// Arbeitsstunden pro Tag: Projekt + sonstige (gestapelt), Linie = 7-Tage-Mittel aller Stunden
// Mit Zyklus-Tracking: Hormone als Schema dahinter (eigene, unsichtbare Achse 0–10), Tooltip zeigt den Zyklustag
function workHoursChart(el, { S, meds, project = 'Projekt', cycle = null }) {
  const T = theme(el);
  const tot = S.d_focus_hours, ma = S.d_project_hours;
  const maV = ma.map((m, i) => m ?? (tot[i] != null ? 0 : null));
  const rest = tot.map((t, i) => t == null ? null : Math.max(0, t - (ma[i] || 0)));
  const cday = cycle && cycle.day_by_date ? S.diary_dates.map(d => cycle.day_by_date[d] ?? null) : null;
  const hasCyc = !!(cday && cday.some(v => v != null));
  const schema = (label, f, color) => ({ type: 'line', label, data: cday.map(d => d == null ? null : f(d, cycle.O)),
    borderWidth: 0, borderColor: color, backgroundColor: color, fill: 'origin', pointRadius: 0, tension: .4,
    spanGaps: false, yAxisID: 'yc', order: 3, legendKind: 'box', _schema: true });
  const ds = [
    { label: project, data: maV, backgroundColor: T.main, stack: 'h', order: 2 },
    { label: 'Sonstiges', data: rest, backgroundColor: T.alt, stack: 'h', order: 2 },
    { type: 'line', label: 'Ø 7 Tage (gesamt)', data: rolling(tot), borderColor: T.fg, borderWidth: 2.5,
      pointRadius: 0, spanGaps: true, order: 1 }];
  // Kachel ist gelb: Progesteron daher grau statt gelb, Östrogen kräftiger als im Zyklus-Graph
  if (hasCyc) ds.push(schema('Östrogen (Schema)', oestSchema, hexA(PAL.cyan, .5)),
                      schema('Progesteron (Schema)', progSchema, hexA(T.fg, .13)));
  // Zyklusphasen oben beschriften: zusammenhängende Tage gleicher Phase als Bereich (Periode leicht rosa)
  const phAnn = {}, yTop = hasCyc ? Math.ceil(Math.max(0, ...tot.filter(v => v != null)) * 1.12) + 1 : null;
  if (hasCyc) {
    const short = { 'Follikelphase': 'Follikel', 'Lutealphase': 'Luteal', 'vor der Periode': 'vor Per.' };
    const phOf = d => d == null ? null : ((cycle.phases || []).find(p => p.from <= d && d <= p.to) || {}).name || null;
    const ph = cday.map(phOf);
    let a = 0;
    for (let i = 1; i <= ph.length; i++) {
      if (i < ph.length && ph[i] === ph[a]) continue;
      if (ph[a]) phAnn['cph' + a] = { type: 'box', xMin: a - .5, xMax: i - 1 + .5, yScaleID: 'y', yMin: yTop * .92, yMax: yTop,
        backgroundColor: ph[a] === 'Periode' ? hexA(PAL.pink, .55) : hexA(T.fg, .07), borderWidth: 0, drawTime: 'beforeDatasetsDraw',
        label: { display: (i - a) / ph.length > .07, content: short[ph[a]] || ph[a],
                 color: T.fg, font: { size: 9, family: MONO }, position: 'center' } };
      a = i;
    }
  }
  return new Chart(el, { type: 'bar',
    data: { labels: S.diary_dates.map(fmtDay), datasets: ds },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: { ...phAnn, ...medAnnotations(T, meds, S.diary_dates) } },
                 tooltip: tip(T, { filter: c => !c.dataset._schema,
                   callbacks: { label: c => `${c.dataset.label}: ${c.parsed.y} h`,
                     ...(hasCyc ? { footer: c => { const d = c.length ? cday[c[0].dataIndex] : null, p = d && (cycle.phases || []).find(p => p.from <= d && d <= p.to);
                       return d ? `Zyklustag ${d}` + (p ? ` · ${p.name}` : '') : ''; } } : {}) } }) },
      scales: { x: ax(T, 'x', { stacked: true, ticks: { maxTicksLimit: 8, maxRotation: 0 } }),
                y: ax(T, 'y', { stacked: true, beginAtZero: true, title: 'Stunden', ...(hasCyc ? { max: yTop } : {}) }),
                ...(hasCyc ? { yc: { display: false, min: 0, max: 11.5, stacked: false } } : {}) } }) });
}

// Puls eines Tages nach Uhrzeit + Ø vorher zur gleichen Uhrzeit + Einnahme + Sport  (Stil „Line“)
// Schlaf gefühlt (Tagebuch, Schlafprobleme 0–10) und Schlafdauer laut Uhr übereinander. Die Achse der
// Schlafprobleme ist umgedreht: bei beiden Linien heißt oben = gut geschlafen.
function sleepFeltChart(el, { S, meds }) {
  const T = theme(el), labels = S.diary_dates, felt = S.d_sleep_problems || [];
  const watch = Object.fromEntries((S.dates || []).map((d, i) => [d, S.sleep_h ? S.sleep_h[i] : null]));
  const hrs = labels.map(d => watch[d] ?? null), hasW = hrs.some(v => v != null);
  const ds = [
    { label: 'Schlafprobleme (Tagebuch)', data: felt, showLine: false, pointRadius: 2.5, pointBackgroundColor: hexA(T.main, .45), pointBorderWidth: 0, yAxisID: 'y', _u: '/10' },
    { label: 'gefühlt, Ø 7 Tage', data: rolling(felt), borderColor: T.main, borderWidth: 3, pointRadius: 0, spanGaps: true, yAxisID: 'y', _u: '/10' },
  ];
  if (hasW) ds.push({ label: 'Schlaf laut Uhr, Ø 7 Tage', data: rolling(hrs), borderColor: T.fg, borderWidth: 2, borderDash: [5, 4],
    pointRadius: 0, spanGaps: true, yAxisID: 'y1', _u: 'h' });
  const f = v => String(v).replace('.', ',');
  return new Chart(el, { type: 'line',
    data: { labels: labels.map(fmtDay), datasets: ds },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { ...HL, annotation: { annotations: medAnnotations(T, meds, labels) },
        tooltip: tip(T, { filter: c => c.datasetIndex > 0 && c.parsed.y != null,
          callbacks: { label: c => `${c.dataset.label}: ${f(c.parsed.y)} ${c.dataset._u}` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }),
                y: ax(T, 'y', { reverse: true, min: 0, max: 10, title: 'Probleme (oben = keine)' }),
                ...(hasW ? { y1: ax(T, 'y', { position: 'right', suggestedMin: 5, suggestedMax: 9, grid: { display: false }, title: 'Stunden laut Uhr' }) } : {}) } }) });
}

function dayPulseChart(el, P) {
  const T = theme(el);
  const labels = [...Array(144).keys()].map(i => `${String(Math.floor(i / 6)).padStart(2, '0')}:${String((i % 6) * 10).padStart(2, '0')}`);
  const ann = {};
  if (P.intake != null) ann.intake = { type: 'line', xMin: P.intake, xMax: P.intake, borderColor: T.fg, borderWidth: 1.5,
    label: lbl(T, 'Einnahme ' + labels[Math.round(P.intake)], 'start', T.fg, T.bg) };
  P.sport.forEach((s, i) => ann['s' + i] = { type: 'box', xMin: s.from, xMax: s.to, backgroundColor: T.sport,
    borderWidth: 0, drawTime: 'beforeDatasetsDraw',
    label: { display: true, content: s.label, position: { x: 'center', y: 'start' }, font: { size: 10, family: MONO }, color: T.fg } });
  return new Chart(el, {
    type: 'line',
    data: { labels, datasets: [
      { label: 'Ø vorher', data: P.base, borderColor: 'transparent', borderWidth: 0, pointRadius: 0, spanGaps: true,
        fill: 'start', backgroundColor: karo(hexA(PAL.violet, .45), hexA(T.fg, .3), 8), legendColor: PAL.violet },
      { label: 'Ø seit Start', data: P.med, borderColor: PAL.cyan, borderWidth: 2, borderDash: [4, 3], pointRadius: 0, spanGaps: true },
      { label: 'Puls an diesem Tag', data: P.points, borderColor: PAL.pink, borderWidth: 2, pointRadius: 0, spanGaps: false },
    ] },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { ...HL, annotation: { annotations: ann },
                 tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${c.parsed.y} bpm` } }) },
      scales: { x: ax(T, 'xl', { afterBuildTicks: a => { a.ticks = [...Array(12).keys()].map(k => ({ value: k * 12 })); },
                                 ticks: { autoSkip: false, maxRotation: 0, callback: (v, i) => i % 2 === 0 ? labels[i * 12].slice(0, 2) + ' Uhr' : '' } }),
                y: ax(T, 'y', { title: 'bpm' }) } })
  });
}

// Sport: Ø Puls pro Einheit über die Zeit, Farbe = Sportart, Größe = Dauer
function sportTimelineChart(el, { sessions, catBase, labels, start }) {
  const T = theme(el), col = sportCol(T);
  const day = d => new Date(d + 'T12:00:00').getTime();
  const cats = [...new Set(sessions.map(s => s.cat))];
  const xs = sessions.map(s => day(s.date));
  const xmin = Math.min(...xs), xmax = Math.max(...xs, Date.now());
  const ann = {};
  if (start) ann.start = { type: 'line', xMin: day(start), xMax: day(start), borderColor: T.mark, borderWidth: 2,
    label: lbl(T, 'Start', 'start') };
  cats.forEach(c => { if (catBase[c]) ann['b' + c] = { type: 'line', yMin: catBase[c], yMax: catBase[c], xMin: xmin, xMax: xmax,
    borderColor: col[c] || T.neutral, borderWidth: 1, borderDash: [5, 4] }; });
  const flag = s => (s.palpitations || 0) > 0 || (s.dizziness || 0) > 0;
  return new Chart(el, {
    type: 'bubble',
    data: { datasets: cats.map(c => ({
      label: labels[c] || c,
      data: sessions.filter(s => s.cat === c && s.avg_hr).map(s => ({ x: day(s.date), y: s.avg_hr,
        r: Math.max(3, Math.min(14, Math.sqrt(s.minutes) * 0.9)), s })),
      backgroundColor: (col[c] || T.neutral) + 'cc',
      borderColor: ctx => ctx.raw && flag(ctx.raw.s) ? T.ring : (col[c] || T.neutral),
      borderWidth: ctx => ctx.raw && flag(ctx.raw.s) ? 3 : 1,
    })) },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { callbacks: { label: c => { const s = c.raw.s;
          const lv = v => ['nein', 'leicht', 'deutlich'][v] ?? '–';
          return [`${s.date.split('-').reverse().join('.')} ${s.time} · ${s.name || ''}`,
                  `${s.minutes} Min. · Ø ${s.avg_hr} · Max ${s.max_hr ?? '–'} bpm` + (s.rpe ? ` · RPE ${s.rpe}` : ''),
                  `Herzklopfen: ${lv(s.palpitations)} · Schwindel: ${lv(s.dizziness)}`]; } } }) },
      scales: { x: ax(T, 'xl', { type: 'linear', min: xmin - 86400000, max: xmax + 86400000,
                     ticks: { maxTicksLimit: 8, callback: v => { const d = new Date(v); return `${d.getDate()}.${d.getMonth() + 1}.`; } } }),
                y: ax(T, 'y', { title: 'Ø Puls (bpm)' }) } })
  });
}

// Schlaf vereinfacht: Phasen der letzten N Nächte + Ø Schlafdauer vorher
function sleepSimpleChart(el, { S, days, baseSleep, meds }) {
  const T = theme(el);
  const n = S.dates.length, from = Math.max(0, n - days);
  const cut = k => S[k].slice(from);
  const labels = S.dates.slice(from);
  const ann = medAnnotations(T, meds, labels);
  if (baseSleep) ann.base = { type: 'line', yMin: baseSleep, yMax: baseSleep, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4],
    label: lbl(T, `Ø vorher ${baseSleep.toFixed(1).replace('.', ',')} h`, 'end', T.fg, T.bg) };
  return new Chart(el, { type: 'bar',
    data: { labels: labels.map(fmtDay), datasets: [
      { label: 'Tiefschlaf', data: cut('deep_h'), backgroundColor: T.seq[0], stack: 's' },
      { label: 'REM', data: cut('rem_h'), backgroundColor: T.seq[1], stack: 's' },
      { label: 'Leichtschlaf', data: cut('light_h'), backgroundColor: T.seq[2], stack: 's' },
      { label: 'Wach', data: cut('awake_h'), backgroundColor: T.seq[3], stack: 's' },
    ] },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: ann },
                 tooltip: tip(T, { mode: 'index', intersect: false, callbacks: { label: c => `${c.dataset.label}: ${(c.parsed.y || 0).toFixed(1).replace('.', ',')} h` } }) },
      scales: { x: ax(T, 'x', { stacked: true, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10 } }),
                y: ax(T, 'y', { stacked: true, title: 'Stunden' }) } }) });
}


// Sport: Punkte je Einheit, pro Sportart „vorher“ (blass) und „seit Start“ (farbig), Querstrich = Mittelwert
const SPORT_METRICS = {
  avg_hr: { label: 'Ø Puls (bpm)', axis: 'Ø Puls (bpm)', key: 'avg_hr' },
  recovery: { label: 'Puls 30–60 Min. danach über Ruhepuls (bpm)', axis: 'bpm über Ruhepuls', key: 'recovery' },
  bb_per_h: { label: 'Body-Battery-Verbrauch pro Stunde', axis: 'Punkte pro Stunde', key: 'bb_per_h' },
  hr_vs_rpe: { label: 'Puls über Erwartung bei gleicher Anstrengung (bpm)', axis: 'bpm über Erwartung', key: 'hr_vs_rpe' },
};
function sportStripChart(el, { sessions, labels, metric }) {
  const T = theme(el), col = sportCol(T);
  const M = SPORT_METRICS[metric];
  const cats = SPORT_ORDER.filter(c => sessions.some(s => s.cat === c));
  const flag = s => (s.palpitations || 0) > 0 || (s.dizziness || 0) > 0;
  const jit = id => ((parseInt(String(id).replace(/\D/g, '').slice(-4)) || 0) % 100) / 100 * 0.5 - 0.25;
  const ann = {}, ds = [];
  cats.forEach((c, i) => ['base', 'med'].forEach((p, j) => {
    const x0 = i * 3 + j;
    const pts = sessions.filter(s => s.cat === c && s.period === p && s[M.key] != null)
      .map(s => ({ x: x0 + jit(s.id), y: s[M.key], s }));
    if (pts.length) {
      const m = pts.reduce((a, b) => a + b.y, 0) / pts.length;
      ann[c + p] = { type: 'line', xMin: x0 - .35, xMax: x0 + .35, yMin: m, yMax: m, borderColor: p === 'base' ? T.fg : col[c], borderWidth: 3 };
    }
    ds.push({ label: (labels[c] || c) + (p === 'base' ? ' vorher' : ' seit Start'), data: pts,
      backgroundColor: p === 'base' ? hexA(T.fg, .4) : col[c],
      pointRadius: p === 'base' ? 3.5 : 5.5,
      pointBorderColor: ctx => ctx.raw && flag(ctx.raw.s) ? T.ring : 'transparent',
      pointBorderWidth: ctx => ctx.raw && flag(ctx.raw.s) ? 3 : 0 });
  }));
  if (metric === 'hr_vs_rpe' || metric === 'recovery') ann.zero = { type: 'line', yMin: 0, yMax: 0, borderColor: T.fg, borderWidth: 1 };
  return new Chart(el, { type: 'scatter', data: { datasets: ds },
    options: opts(T, {
      plugins: { legend: { display: false }, annotation: { annotations: ann },
        tooltip: tip(T, { callbacks: { label: c => { const s = c.raw.s, lv = v => ['nein', 'leicht', 'deutlich'][v] ?? '–';
          return [`${s.date.split('-').reverse().join('.')} · ${s.name || ''} · ${s.minutes} Min.`,
                  `${M.label}: ${c.parsed.y}`, `Ø ${s.avg_hr ?? '–'} · Max ${s.max_hr ?? '–'} bpm` + (s.rpe ? ` · RPE ${s.rpe}` : ''),
                  `Herzklopfen: ${lv(s.palpitations)} · Schwindel: ${lv(s.dizziness)}`]; } } }) },
      scales: { x: ax(T, 'x', { type: 'linear', min: -.7, max: cats.length * 3 - 1.3,
                     afterBuildTicks: a => { a.ticks = cats.flatMap((c, i) => [{ value: i * 3 }, { value: i * 3 + 1 }]); },
                     ticks: { autoSkip: false, maxRotation: 0, callback: v => { const i = Math.round(v); const c = cats[Math.floor(i / 3)];
                       return i % 3 === 0 ? ['vorher', labels[c].split(' ')[0]] : ['seit Start', '']; } } }),
                y: ax(T, 'y', { title: M.axis }) } }) });
}

// Stress & Erholung: Ø Stunden pro Tag, vorher vs. Wochen seit Start (gestapelte Balken).
// Rechts daneben eigene Spalte „Haut schlechter“: Anteil der Tagebuchtage mit schlechterer Haut (kleiner Balken + „2 von 7“).
function stressChart(el, st, A) {
  const T = theme(el);
  const rows = [{ label: 'vorher', d: st.base }, ...st.weeks.map((w, i) => ({ label: 'Woche ' + (i + 1), d: w, k: i + 1 }))].filter(r => r.d && r.d.n);
  if (A && A.start && A.series && A.series.d_skin) {
    const S = A.series;
    const share = (from, to) => { let n = 0, b = 0;
      S.diary_dates.forEach((d, i) => { if (d >= from && d < to && S.d_skin[i] != null) { n++; if (S.d_skin[i] >= 1) b++; } });
      return n ? { b, n } : null; };
    rows.forEach(r => { r.h = r.k ? share(addDays(A.start, 7 * (r.k - 1)), addDays(A.start, 7 * r.k)) : share('0000', A.start); });
  }
  const hasSkin = rows.some(r => r.h);
  const narrow = (el.parentElement.clientWidth || 600) < 500, CW = narrow ? 40 : 64;
  const col = { id: 'skin', afterDatasetsDraw(ch) {
    if (!hasSkin) return;
    const ctx = ch.ctx, meta = ch.getDatasetMeta(0), x0 = ch.chartArea.right + 28;
    ctx.save(); ctx.font = `500 10.5px ${MONO}`; ctx.fillStyle = T.fg; ctx.textBaseline = 'bottom';
    ctx.fillText(narrow ? 'Haut' : 'Haut schlechter', x0, ch.chartArea.top - 6);
    ctx.font = `10.5px ${MONO}`; ctx.textBaseline = 'middle';
    rows.forEach((r, i) => { const bar = meta.data[i]; if (!bar) return;
      const hh = Math.min(14, bar.height * .6);
      ctx.strokeStyle = T.fg; ctx.lineWidth = 1; ctx.strokeRect(x0 + .5, bar.y - hh / 2 + .5, CW, hh);
      if (r.h) { ctx.fillStyle = T.alert; ctx.fillRect(x0 + 1, bar.y - hh / 2 + 1, (CW - 1) * r.h.b / r.h.n, hh - 1); }
      ctx.fillStyle = T.fg; ctx.fillText(r.h ? (narrow ? `${r.h.b}/${r.h.n}` : `${r.h.b} von ${r.h.n} Tagen`) : '–', x0 + CW + 8, bar.y); });
    ctx.restore(); } };
  return new Chart(el, { type: 'bar', plugins: [col],
    data: { labels: rows.map(r => r.label), datasets: st.keys.map((k, i) => ({
      label: st.labels[i], data: rows.map(r => r.d[k]), backgroundColor: T.stress[i % T.stress.length], stack: 's' })) },
    options: opts(T, { indexAxis: 'y', layout: { padding: { right: hasSkin ? (narrow ? 104 : 200) : 0, top: hasSkin ? 18 : 0 } },
      plugins: { ...HL,
        tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${(c.parsed.x || 0).toFixed(1).replace('.', ',')} h/Tag`,
          footer: items => { const r = rows[items[0].dataIndex]; return r.h ? `Haut schlechter: ${r.h.b} von ${r.h.n} Tagen` : ''; } } }) },
      scales: { x: ax(T, 'y', { stacked: true, title: 'Ø Stunden pro Tag (wach)' }),
                y: { stacked: true, grid: { display: false }, border: { color: T.fg, width: 3 }, ticks: { color: T.fg } } } }) });
}

// Schlaf pro Woche: Balkenhöhe = Ø Schlafdauer pro Nacht (Schlafphasen gestapelt), Strichlinie = Ø vorher
function sleepWeeksChart(el, weeks, baseSleep) {
  const T = theme(el);
  const w = weeks.filter(x => x.n);
  const ph = [['deep_h', 'Tiefschlaf'], ['rem_h', 'REM'], ['light_h', 'Leichtschlaf'], ['awake_h', 'Wach']];
  const tot = w.map(x => ph.reduce((a, [k]) => a + (x[k] || 0), 0));
  const fmtH = v => v.toFixed(1).replace('.', ',');
  const ann = {};
  if (baseSleep) ann.base = { type: 'line', yMin: baseSleep, yMax: baseSleep, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4], drawTime: 'beforeDatasetsDraw' };
  return new Chart(el, { type: 'bar',
    data: { labels: w.map(x => x.label), datasets: ph.map(([k, name], j) =>
      ({ label: name, data: w.map(x => x[k]), backgroundColor: T.seq[j], stack: 's', maxBarThickness: 64 })) },
    plugins: [{ id: 'tot', afterDatasetsDraw(ch) {
      const ctx = ch.ctx, last = ch.getDatasetMeta(ph.length - 1).data;
      ctx.save(); ctx.fillStyle = T.fg; ctx.strokeStyle = T.bg; ctx.lineWidth = 5; ctx.lineJoin = 'round';
      ctx.font = `500 11px ${MONO}`; ctx.textAlign = 'center';
      last.forEach((bar, i) => { const t = fmtH(tot[i]) + ' h'; ctx.strokeText(t, bar.x, bar.y - 7); ctx.fillText(t, bar.x, bar.y - 7); });
      ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 20 } },
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { mode: 'index', intersect: false, callbacks: {
          label: c => `${c.dataset.label}: ${(c.parsed.y || 0).toFixed(1).replace('.', ',')} h`,
          footer: items => { const x = w[items[0].dataIndex]; return `gesamt ${fmtH(tot[items[0].dataIndex])} h · Schlafwert ${x.score ? Math.round(x.score) : '–'} · ${x.n} Nächte`; } } }) },
      scales: { x: ax(T, 'x', { stacked: true }), y: ax(T, 'y', { stacked: true, beginAtZero: true, title: 'Ø Stunden pro Nacht' }) } }) });
}

// Schlaf als Marimekko: Spaltenbreite = Ø Schlafdauer der Woche, Höhe = Anteil der Schlafphasen (100 %).
// Als SVG gezeichnet (Chart.js kann keine unterschiedlich breiten Balken); zeichnet bei Größenänderung neu.
function sleepMekkoChart(el, weeks) {
  const T = theme(el);
  const W = weeks.filter(x => x.n);
  const ph = [['deep_h', 'Tiefschlaf'], ['rem_h', 'REM'], ['light_h', 'Leichtschlaf'], ['awake_h', 'Wach']];
  const fmtH = v => v.toFixed(1).replace('.', ',');
  const lum = h => { const n = parseInt(h.slice(1), 16); return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255; };
  const textOn = c => lum(c) > .55 ? PAL.ink : PAL.cream;
  el.classList.add('mekko');
  const draw = () => {
    const w = el.clientWidth || 600, H = el.clientHeight || 260;
    const padL = 42, padB = 40, top = 6, gap = 4;
    const tot = W.map(x => ph.reduce((a, [k]) => a + (x[k] || 0), 0));
    const sum = tot.reduce((a, b) => a + b, 0) || 1;
    const iw = w - padL - gap * (W.length - 1), ih = H - padB - top;
    let out = '', x = padL;
    [0, 25, 50, 75, 100].forEach(p => { const y = top + ih * (1 - p / 100);
      out += `<line x1="${padL}" x2="${w}" y1="${y}" y2="${y}" stroke="${hexA(T.fg, .28)}" stroke-width="1"/>`
           + `<text x="${padL - 8}" y="${y + 3.5}" text-anchor="end">${p} %</text>`; });
    W.forEach((wk, i) => {
      const cw = iw * tot[i] / sum; let y = top + ih;
      ph.forEach(([k, name], j) => {
        const v = wk[k] || 0, hh = tot[i] ? ih * v / tot[i] : 0, pct = tot[i] ? Math.round(v / tot[i] * 100) : 0; y -= hh;
        out += `<rect x="${x}" y="${y}" width="${cw}" height="${hh}" fill="${T.seq[j]}" stroke="${T.ln}" stroke-width="1"><title>${wk.label} · ${name}: ${fmtH(v)} h (${pct} %)</title></rect>`;
        if (wk.label === 'vorher') out += `<rect x="${x}" y="${y}" width="${cw}" height="${hh}" fill="url(#karo-${el.id || 'm'})" pointer-events="none"/>`;
        if (hh > 16 && cw > 44) out += `<text x="${x + 6}" y="${y + 13}" style="fill:${textOn(T.seq[j])}; paint-order:stroke; stroke:${hexA(T.seq[j], .85)}; stroke-width:3px">${pct} %</text>`;
      });
      out += `<text x="${x + cw / 2}" y="${top + ih + 17}" text-anchor="middle">${wk.label}</text>`
           + `<text x="${x + cw / 2}" y="${top + ih + 31}" text-anchor="middle">${fmtH(tot[i])} h</text>`;
      x += cw + gap;
    });
    out += `<line x1="${padL}" x2="${w}" y1="${top + ih}" y2="${top + ih}" stroke="${T.fg}" stroke-width="1.5"/>`;
    const defs = `<defs><pattern id="karo-${el.id || 'm'}" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M6.6 0V7M0 6.6H7" stroke="rgba(247,247,245,.55)" stroke-width=".8"/></pattern></defs>`;
    el.innerHTML = `<svg viewBox="0 0 ${w} ${H}" height="${H}" style="color:${T.fg}" role="img" aria-label="Schlafphasen pro Woche">${defs}${out}</svg>`;
  };
  draw();
  let lastW = el.clientWidth;
  if (window.ResizeObserver) new ResizeObserver(() => { if (el.clientWidth !== lastW) { lastW = el.clientWidth; draw(); } }).observe(el);
  putLegend(el, ph.map(([, n], j) => ({ label: n, color: T.seq[j] })), el.id || 'mekko');
}

// Ø pro Woche als Balken, verglichen mit dem Normalbereich vorher (Ø ± 1 SD).
// vorher = nur Umriss; normal / auffällig (> 1 SD ungünstig) / deutlich (> 2 SD) / besser – Farben je nach Abschnitt.
function weekBarsChart(el, row, { higherBad, dec = 0 }) {
  if (!row || !row.base) return null;
  const T = theme(el);
  const b = row.base, sd = b.sd || 1;
  const items = [{ label: 'vorher', mean: b.mean, n: b.n, base: true },
                 ...row.weeks.map((w, i) => w ? { label: 'Wo. ' + (i + 1), mean: w.mean, n: w.n } : null).filter(Boolean)];
  const colorOf = it => {
    if (it.base) return karo(hexA(T.fg, .06), hexA(T.fg, .45));
    const z = (it.mean - b.mean) / sd * (higherBad ? 1 : -1);
    const c = z >= 2 ? T.alert : z >= 1 ? T.warn : z <= -1 ? T.good : T.neutral;
    return it.n < 4 ? c + '99' : c;
  };
  const fmt = v => v.toFixed(dec).replace('.', ',');
  const vals = items.map(i => i.mean);
  const lo = Math.min(...vals, b.mean - sd), hi = Math.max(...vals, b.mean + sd);
  const pad = (hi - lo) * 0.6 + 1;
  return new Chart(el, { type: 'bar',
    data: { labels: items.map(i => [i.label, `${fmt(i.mean)} ${row.unit}`]),
            datasets: [{ data: vals, backgroundColor: items.map(colorOf), maxBarThickness: 56,
                         borderColor: items.map(i => i.base ? T.fg : 'transparent'), borderWidth: items.map(i => i.base ? 1.5 : 0) }] },
    options: opts(T, {
      plugins: { legend: { display: false },
        annotation: { annotations: { band: { type: 'box', yMin: b.mean - sd, yMax: b.mean + sd, backgroundColor: karo(T.band, hexA(T.fg, .18), 8),
          borderWidth: 0, drawTime: 'beforeDatasetsDraw' } } },
        tooltip: tip(T, { callbacks: { title: c => items[c[0].dataIndex].label,
          label: c => { const it = items[c.dataIndex];
            return [`Ø ${fmt(it.mean)} ${row.unit}`, `${it.n} ${it.n === 1 ? 'Nacht/Tag' : 'Nächte/Tage'}`,
                    it.base ? `Normalbereich: ${fmt(b.mean - sd)}–${fmt(b.mean + sd)} ${row.unit}` : `vorher Ø ${fmt(b.mean)} ${row.unit}`]; } } }) },
      scales: { x: ax(T, 'x', { ticks: { font: { size: 9.5 }, maxRotation: 0, autoSkip: false } }),
                y: ax(T, 'y', { min: Math.floor(lo - pad), max: Math.ceil(hi + pad), title: row.unit }) } }) });
}

// Gewicht: Ø pro Kalenderwoche als Balken (Wert darüber), Strichlinie = Vergleich (Ø vorher mit Karo-Band ± 1 SD,
// sonst erste Woche). Darunter schmale Spur Appetitlosigkeit (Ø 0–10). Grau hinterlegt = Woche mit Periode.
// Balken orange, wenn ≥ 5 % vom Vergleich abweichen.
function weightWeeksChart(el, W, meds) {
  if (!W) return null;
  const T = theme(el), wk = W.weeks, f1 = v => v.toFixed(1).replace('.', ',');
  const kg = wk.map(w => w.mean), vals = kg.filter(v => v != null);
  const lo = Math.min(...vals, W.ref - (W.base ? W.base.sd : 0)), hi = Math.max(...vals, W.ref + (W.base ? W.base.sd : 0));
  const yMin = Math.floor(lo - 1.5), yMax = Math.ceil(hi + 1);
  const off = v => v != null && Math.abs(v - W.ref) / W.ref >= .05;
  const showApp = W.has_appetite && wk.some(w => w.appetite != null);
  const ann = medAnnotations(T, meds, wk.map(w => w.to));
  wk.forEach((w, i) => { if (w.period) ann['per' + i] = { type: 'box', xMin: i - .5, xMax: i + .5, yScaleID: 'y', yMin, yMax,
    backgroundColor: hexA(T.fg, .09), borderWidth: 0, drawTime: 'beforeDatasetsDraw' }; });
  if (W.base && W.base.sd) ann.band = { type: 'box', yScaleID: 'y', yMin: W.ref - W.base.sd, yMax: W.ref + W.base.sd,
    backgroundColor: karo(T.band, hexA(T.fg, .18), 8), borderWidth: 0, drawTime: 'beforeDatasetsDraw' };
  ann.ref = { type: 'line', yScaleID: 'y', yMin: W.ref, yMax: W.ref, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4],
    drawTime: 'beforeDatasetsDraw' };
  const ds = [{ label: 'Ø Gewicht', data: kg, yAxisID: 'y', maxBarThickness: 48,
                backgroundColor: kg.map(v => off(v) ? T.warn : T.main), _u: 'kg' },
              { type: 'line', label: W.ref_label, data: [], borderColor: T.fg, borderDash: [5, 4] }];
  if (W.base && W.base.sd) ds.push({ label: 'üblich vorher (± 1 SD)', data: [], legendColor: karo(T.band, hexA(T.fg, .45)), backgroundColor: T.band });
  if (vals.some(off)) ds.push({ label: '≥ 5 % Abweichung', data: [], backgroundColor: T.warn });
  if (showApp) ds.push({ label: 'Appetitlosigkeit (0–10)', data: wk.map(w => w.appetite), yAxisID: 'ya', backgroundColor: T.alt,
                         maxBarThickness: 48, _u: '/10' });
  if (W.has_period) ds.push({ label: 'Woche mit Periode', data: [], backgroundColor: hexA(T.fg, .12) });
  return new Chart(el, { type: 'bar',
    data: { labels: wk.map(w => w.label), datasets: ds },
    plugins: [{ id: 'kgval', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save(); ctx.fillStyle = T.fg; ctx.strokeStyle = T.bg; ctx.lineWidth = 4; ctx.lineJoin = 'round';
      ctx.font = `500 10.5px ${MONO}`; ctx.textAlign = 'center';
      ch.getDatasetMeta(0).data.forEach((bar, i) => { if (kg[i] == null) return; const t = f1(kg[i]);
        ctx.strokeText(t, bar.x, bar.y - 6); ctx.fillText(t, bar.x, bar.y - 6); });
      ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 16 } }, interaction: { mode: 'index', intersect: false }, datasets: { bar: { grouped: false } },
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { filter: c => c.parsed.y != null && c.dataset._u, callbacks: {
          title: c => 'Woche ab ' + wk[c[0].dataIndex].label,
          label: c => { const w = wk[c.dataIndex];
            return c.dataset._u === 'kg' ? `Ø ${f1(w.mean)} kg · ${w.n} ${w.n === 1 ? 'Messung' : 'Messungen'}${w.n > 1 ? ` (${f1(w.min)}–${f1(w.max)})` : ''}`
                                         : `Appetitlosigkeit Ø ${f1(w.appetite)}/10`; },
          footer: c => c.length && wk[c[0].dataIndex].period ? 'Periode in dieser Woche' : '' } }) },
      // gestapelte Achsen: die zuerst genannte liegt unten → Appetit-Spur unter dem Gewicht
      scales: { x: ax(T, 'x', { ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10 } }),
                ...(showApp ? { ya: ax(T, 'y', { min: 0, max: 10, stack: 'w', stackWeight: 1, offset: true,
                                                  ticks: { stepSize: 10 }, title: 'Appetit' }) } : {}),
                y: ax(T, 'y', { min: yMin, max: yMax, title: 'kg', stack: 'w', stackWeight: showApp ? 4 : 1, offset: true }) } }) });
}

// Gridplot-Kalender: ein Kästchen pro Tag seit Start, Zeile = Woche seit Start.
// Farbe = stärkste Nebenwirkung des Tages (gleiche Stufen wie die 14-Tage-Tabelle: 0 · 1–3 · 4–6 · 7–10).
// Markierungen: nur Umriss = kein Eintrag, Schrägstrich = nicht eingenommen, Punkt = auffälliger Tag,
// Strich links = neue Dosis, Rahmen = heute. Klick öffnet das Tagebuch des Tages.
function gridCalendar(el, A) {
  if (!A.start) { el.textContent = 'Kein Startdatum hinterlegt.'; return; }
  const S = A.series, pad = n => String(n).padStart(2, '0');
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const side = (A.symptom_table || []).filter(s => s.kind === 'side' && S['d_' + s.key]);
  const di = Object.fromEntries((S.diary_dates || []).map((d, i) => [d, i]));
  // wie im Arztbericht: „Wirkung ließ nach“ / ADHS-Symptome sind keine Auffälligkeit im Sinne von Nebenwirkung
  const reasons = Object.fromEntries((A.flagged || []).map(f => [f.date, f.reasons.filter(r => !/Wirkung|ADHS/.test(r))])
    .filter(([, r]) => r.length));
  const doses = Object.fromEntries((A.meds || []).slice(1).map(m => [m.date, m.dose]));
  const now = new Date(), today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  const day0 = new Date(A.start + 'T00:00:00Z');
  const dayAt = k => { const d = new Date(day0); d.setUTCDate(d.getUTCDate() + k); return d; };
  const iso = d => d.toISOString().slice(0, 10);
  const WD = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
  const nWeeks = Math.max(1, Math.floor(Math.round((new Date(today + 'T00:00:00Z') - day0) / 864e5) / 7) + 1);
  const lvOf = v => v == null ? 'none' : v === 0 ? 0 : v <= 3 ? 1 : v <= 6 ? 2 : 3;

  let h = '<div class="gcal"><span></span>' + [...Array(7).keys()].map(k => `<span class="gc-h">${WD[dayAt(k).getUTCDay()]}</span>`).join('');
  for (let w = 0; w < nWeeks; w++) {
    h += `<span class="gc-w">Wo. ${w + 1}</span>`;
    for (let k = 0; k < 7; k++) {
      const dt = dayAt(w * 7 + k), d = iso(dt);
      if (d > today) { h += '<span class="gc-cell gc-future"></span>'; continue; }
      const i = di[d];
      let max = null, top = '';
      if (i != null) side.forEach(s => { const v = S['d_' + s.key][i]; if (v != null && (max == null || v > max)) { max = v; top = s.label; } });
      const skipped = i != null && S.d_med_taken && S.d_med_taken[i] === 0;
      const menses = i != null && S.d_menses && S.d_menses[i] === 1;
      const tip = [`${WD[dt.getUTCDay()]} ${dt.getUTCDate()}.${dt.getUTCMonth() + 1}.`,
        i == null ? 'kein Tagebucheintrag' : max == null ? 'keine Nebenwirkungen eingetragen' : max === 0 ? 'keine Nebenwirkungen' : `stärkste: ${top} ${max}/10`,
        skipped ? 'Medikament nicht eingenommen' : '', menses ? 'Periode' : '', doses[d] ? 'neue Dosis: ' + doses[d] : '',
        ...(reasons[d] || [])].filter(Boolean).join('\n');
      const cls = ['gc-cell', 'heat-' + lvOf(i == null ? null : max),
        i != null && max == null ? 'gc-empty' : '', d === today ? 'gc-today' : '', skipped ? 'gc-skip' : '', menses ? 'gc-menses' : '', doses[d] ? 'gc-dose' : ''].filter(Boolean).join(' ');
      h += `<a class="${cls}" href="/tagebuch?date=${d}" title="${esc(tip)}">${dt.getUTCDate()}${reasons[d] ? '<i class="gc-dot"></i>' : ''}</a>`;
    }
  }
  el.innerHTML = h + '</div>';
}

// ---------- kleine Helfer für SVG-Diagramme ----------
const cssVar = (el, n) => getComputedStyle(el).getPropertyValue(n).trim();
const escX = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const dm = iso => `${+iso.slice(8)}.${+iso.slice(5, 7)}.`;
function svgChart(el, draw) {   // zeichnet bei Breitenänderung neu (auch wenn ein verstecktes Feld sichtbar wird)
  draw();
  let lastW = el.clientWidth;
  if (el._ro) el._ro.disconnect();
  if (window.ResizeObserver) (el._ro = new ResizeObserver(() => { if (el.clientWidth !== lastW) { lastW = el.clientWidth; draw(); } })).observe(el);
}

// Squarified-Treemap-Layout: items [{v}] absteigend sortiert → Rechtecke
function squarify(items, x, y, w, h) {
  const total = items.reduce((a, b) => a + b.v, 0), out = [];
  let rest = items.map(it => ({ ...it, a: it.v * w * h / total }));
  while (rest.length) {
    const side = Math.min(w, h);
    const worst = r => { const s = r.reduce((a, b) => a + b.a, 0), mx = Math.max(...r.map(q => q.a)), mn = Math.min(...r.map(q => q.a));
      return Math.max(side * side * mx / (s * s), s * s / (side * side * mn)); };
    let row = [rest[0]], i = 1;
    while (i < rest.length && worst([...row, rest[i]]) <= worst(row)) row.push(rest[i++]);
    const s = row.reduce((a, b) => a + b.a, 0);
    if (w >= h) { const cw = s / h; let yy = y; row.forEach(r => { const rh = r.a / cw; out.push({ ...r, x, y: yy, w: cw, h: rh }); yy += rh; }); x += cw; w -= cw; }
    else { const rh = s / w; let xx = x; row.forEach(r => { const rw = r.a / rh; out.push({ ...r, x: xx, y, w: rw, h: rh }); xx += rw; }); y += rh; h -= rh; }
    rest = rest.slice(i);
  }
  return out;
}

// Nebenwirkungen als Treemap: Fläche = Stärke (Tag: Wert 0–10, Zeitraum: Ø der Tage mit Eintrag),
// Farbe = Stufe wie im Kalender (1–3 · 4–6 · 7–10). range: 1 (ein Tag), 7, 30 oder 'all' (seit Start).
function sideTreemap(el, A, { day, range }) {
  const S = A.series, side = (A.symptom_table || []).filter(s => s.kind === 'side' && S['d_' + s.key]);
  const from = range === 'all' ? (A.start || S.diary_dates[0]) : addDays(day, -(range - 1));
  const idx = S.diary_dates.map((d, i) => [d, i]).filter(([d]) => d >= from && d <= day).map(([, i]) => i);
  const items = side.map(s => {
    const vals = idx.map(i => S['d_' + s.key][i]).filter(v => v != null);
    return { label: s.label, v: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0, n: vals.length };
  }).filter(it => it.v > 0).sort((a, b) => b.v - a.v);
  const info = (el.closest('.cr') || el.parentElement).querySelector('.tm-info');
  if (info) info.textContent = (range === 1 ? `Tag ${dm(day)}` : `${dm(from)}–${dm(day)}`) + ` · ${idx.length} ${idx.length === 1 ? 'Eintrag' : 'Einträge'}`;
  const fmt = v => range === 1 ? `${Math.round(v)}/10` : 'Ø ' + v.toFixed(1).replace('.', ',');
  svgChart(el, () => {
    const w = el.clientWidth || 600, H = el.clientHeight || 260, g = 3;
    if (!items.length) { el.innerHTML = `<p class="muted" style="margin:0">${idx.length ? 'Keine Nebenwirkungen eingetragen.' : 'Kein Tagebucheintrag in diesem Zeitraum.'}</p>`; return; }
    const col = v => cssVar(el, v < 3.5 ? '--h1' : v < 6.5 ? '--h2' : '--h3');
    const txt = v => { const c = col(v); return c.startsWith('#') && parseInt(c.slice(1, 3), 16) < 120 ? PAL.white : PAL.ink; };
    const rects = squarify(items, 0, 0, w, H);
    el.innerHTML = `<svg viewBox="0 0 ${w} ${H}" height="${H}" role="img" aria-label="Nebenwirkungen als Treemap">` + rects.map(r => {
      const rw = Math.max(0, r.w - g), rh = Math.max(0, r.h - g), maxCh = Math.floor((rw - 14) / 6.6);
      const name = r.label.length > maxCh ? r.label.slice(0, Math.max(0, maxCh - 1)) + '…' : r.label;
      const t = rw > 40 && rh > 34 ? `<text x="${r.x + 8}" y="${r.y + 18}" style="fill:${txt(r.v)}; font-weight:500">${escX(name)}</text>`
                                   + `<text x="${r.x + 8}" y="${r.y + 34}" style="fill:${txt(r.v)}">${fmt(r.v)}</text>`
            : rw > 30 && rh > 16 ? `<text x="${r.x + 5}" y="${r.y + 14}" style="fill:${txt(r.v)}">${fmt(r.v).replace('Ø ', '')}</text>` : '';
      return `<g><title>${escX(r.label)}: ${fmt(r.v)}${range === 1 ? '' : ` (${r.n} Tage)`}</title><rect x="${r.x}" y="${r.y}" width="${rw}" height="${rh}" fill="${col(r.v)}" stroke="${PAL.black}" stroke-width="1"/>${t}</g>`;
    }).join('') + '</svg>';
  });
}

// Sankey: Einnahmezeit → Schlafwert der Nacht danach (Garmin-Schlaf trägt das Datum des Aufwachens, also Tag + 1)
function intakeSleepSankey(el, A) {
  const T = theme(el), S = A.series;
  const sleep = Object.fromEntries(S.dates.map((d, i) => [d, S.sleep_score[i]]));
  const SRC = ['vor 8 Uhr', '8–10 Uhr', 'ab 10 Uhr', 'nicht eingenommen'];
  const TGT = [['gut', '≥ 80', T.good], ['mittel', '60–79', T.neutral], ['schlecht', '< 60', T.alert]];
  const flows = {}, cnt = { s: {}, t: {} };
  let n = 0;
  S.diary_dates.forEach((d, i) => {
    if (A.start && d < A.start) return;
    const sc = sleep[addDays(d, 1)];
    if (sc == null) return;
    let src;
    if (S.d_med_taken && S.d_med_taken[i] === 0) src = SRC[3];
    else { const t = (S.d_med_time || [])[i]; if (!t) return;
      const m = +t.slice(0, 2) * 60 + +t.slice(3, 5); src = m < 480 ? SRC[0] : m < 600 ? SRC[1] : SRC[2]; }
    const tgt = sc >= 80 ? 0 : sc >= 60 ? 1 : 2;
    flows[src + '|' + tgt] = (flows[src + '|' + tgt] || 0) + 1;
    cnt.s[src] = (cnt.s[src] || 0) + 1; cnt.t[tgt] = (cnt.t[tgt] || 0) + 1; n++;
  });
  const srcs = SRC.filter(s => cnt.s[s]), tgts = [0, 1, 2].filter(t => cnt.t[t]);
  putLegend(el, TGT.map(([l, r, c]) => ({ label: `Schlaf ${l} (${r})`, color: c })), el.id || 'sankey');
  svgChart(el, () => {
    if (n < 3) { el.innerHTML = '<p class="muted" style="margin:0">Noch zu wenige Tage mit Einnahmezeit und Schlafwert der Nacht danach.</p>'; return; }
    const w = el.clientWidth || 600, H = el.clientHeight || 260, nw = 10, pad = 12;
    const L = w < 500 ? 92 : 128, R = w < 500 ? 96 : 128, x0 = L, x1 = w - R;
    const k = Math.min((H - pad * (srcs.length - 1)) / n, (H - pad * (tgts.length - 1)) / n);
    const pos = (keys, c) => { let y = 0; const o = {}; keys.forEach(key => { o[key] = { y, h: c[key] * k, off: 0 }; y += c[key] * k + pad; }); return o; };
    const ps = pos(srcs, cnt.s), pt = pos(tgts, cnt.t);
    let out = '';
    srcs.forEach(s => tgts.forEach(t => {
      const f = flows[s + '|' + t]; if (!f) return;
      const h = f * k, a = ps[s], b = pt[t], ya = a.y + a.off, yb = b.y + b.off, xm = (x0 + nw + x1) / 2;
      a.off += h; b.off += h;
      out += `<path d="M${x0 + nw},${ya} C${xm},${ya} ${xm},${yb} ${x1},${yb} L${x1},${yb + h} C${xm},${yb + h} ${xm},${ya + h} ${x0 + nw},${ya + h} Z"
        fill="${hexA(TGT[t][2], .55)}" stroke="${T.ln}" stroke-width=".6"><title>${s} → Schlaf ${TGT[t][0]}: ${f} ${f === 1 ? 'Nacht' : 'Nächte'}</title></path>`;
    }));
    srcs.forEach(s => { const a = ps[s];
      out += `<rect x="${x0}" y="${a.y}" width="${nw}" height="${a.h}" fill="${T.fg}" stroke="${T.ln}"/>`
           + `<text x="${x0 - 8}" y="${a.y + a.h / 2 - 2}" text-anchor="end">${s}</text>`
           + `<text x="${x0 - 8}" y="${a.y + a.h / 2 + 11}" text-anchor="end" opacity=".75">${cnt.s[s]} ${cnt.s[s] === 1 ? 'Tag' : 'Tage'}</text>`; });
    tgts.forEach(t => { const b = pt[t];
      out += `<rect x="${x1}" y="${b.y}" width="${nw}" height="${b.h}" fill="${TGT[t][2]}" stroke="${T.ln}"/>`
           + `<text x="${x1 + nw + 8}" y="${b.y + b.h / 2 - 2}">${TGT[t][0]}</text>`
           + `<text x="${x1 + nw + 8}" y="${b.y + b.h / 2 + 11}" opacity=".75">${cnt.t[t]} · ${Math.round(cnt.t[t] / n * 100)} %</text>`; });
    el.innerHTML = `<svg viewBox="0 0 ${w} ${H}" height="${H}" style="color:${T.fg}" role="img" aria-label="Einnahmezeit und Schlaf">${out}</svg>`;
  });
}

// Sport als gepaarte Säulen: je Sportart vorher vs. seit Start, Wert über der Säule
const SPORT_PAIR = {
  avg_hr: { label: 'Ø Puls (bpm)', dec: 0 }, max_hr: { label: 'Max. Puls (bpm)', dec: 0 },
  per_week: { label: 'Einheiten pro Woche', dec: 1 }, recovery: { label: 'Erholung: bpm über Ruhepuls', dec: 0, signed: true },
  bb_per_h: { label: 'Body Battery pro Stunde', dec: 1 }, hr_vs_rpe: { label: 'Puls über Erwartung (bpm)', dec: 0, signed: true },
};
function sportPairedChart(el, A, metric) {
  const T = theme(el), M = SPORT_PAIR[metric], cats = A.sport_cats || [];
  const fmt = v => v == null ? '' : ((M.signed && v > 0 ? '+' : '') + v.toFixed(M.dec)).replace('.', ',');
  const val = (c, p) => { const v = c[p][metric]; return v == null ? null : +v; };
  return new Chart(el, { type: 'bar',
    data: { labels: cats.map(c => (A.sport_labels[c.cat] || c.cat).split(' ')[0]), datasets: [
      { label: 'vorher', data: cats.map(c => val(c, 'base')), backgroundColor: karo(T.base), legendColor: T.base, maxBarThickness: 48 },
      { label: 'seit Start', data: cats.map(c => val(c, 'med')), backgroundColor: T.main, maxBarThickness: 48 } ] },
    plugins: [{ id: 'vals', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save(); ctx.fillStyle = T.fg; ctx.font = `10.5px ${MONO}`; ctx.textAlign = 'center';
      ch.data.datasets.forEach((ds, i) => ch.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = ds.data[j]; if (v == null) return; ctx.fillText(fmt(v), bar.x, v < 0 ? bar.y + 13 : bar.y - 6); }));
      ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 18 } },
      plugins: { ...HL, tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${fmt(c.parsed.y)}` } }) },
      scales: { x: ax(T, 'x'), y: ax(T, 'y', { beginAtZero: true, title: M.label }) } }) });
}

// Ruhepuls und HRV in einem Graphen (Stil „Deviation“): gepaarte Säulen je Woche = Abweichung vom Ø vorher in %.
// Kräftig = außerhalb des Normalbereichs vorher (± 1 SD), blass = innerhalb. Ruhepuls höher bzw. HRV niedriger = ungünstig.
function heartDeviationChart(el, rows) {
  const T = theme(el);
  const sets = rows.filter(r => r && r.base && r.base.mean);
  const nW = Math.max(0, ...sets.map(r => r.weeks.length));
  const labels = [...Array(nW).keys()].map(i => 'Wo. ' + (i + 1));
  const cols = [T.main, T.fg];
  const ds = sets.map((r, k) => {
    const b = r.base, sd = b.sd || 1;
    const pts = r.weeks.map(w => w ? { pct: (w.mean - b.mean) / b.mean * 100, z: (w.mean - b.mean) / sd, w } : null);
    return { label: r.label, data: pts.map(p => p ? +p.pct.toFixed(1) : null), _pts: pts, _row: r,
      backgroundColor: pts.map(p => p && Math.abs(p.z) >= 1 ? cols[k] : hexA(cols[k], .35)), maxBarThickness: 34 };
  });
  const fmt = v => (v > 0 ? '+' : '') + Math.round(v) + ' %';
  const ch = new Chart(el, { type: 'bar',
    data: { labels, datasets: ds.map(d => ({ label: d.label, data: d.data, backgroundColor: d.backgroundColor, maxBarThickness: 34 })) },
    plugins: [{ id: 'vals', afterDatasetsDraw(c) {
      const ctx = c.ctx; ctx.save(); ctx.fillStyle = T.fg; ctx.font = `10.5px ${MONO}`; ctx.textAlign = 'center';
      c.data.datasets.forEach((d, i) => c.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = d.data[j]; if (v == null) return; ctx.fillText(fmt(v), bar.x, v < 0 ? bar.y + 14 : bar.y - 6); }));
      ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 18, bottom: 4 } },
      plugins: { legend: { display: false },
        annotation: { annotations: { zero: { type: 'line', yMin: 0, yMax: 0, borderColor: T.fg, borderWidth: 3 } } },
        tooltip: tip(T, { callbacks: { label: c => { const d = ds[c.datasetIndex], p = d._pts[c.dataIndex], r = d._row;
          const f = v => v.toFixed(r.dec || 0).replace('.', ',');
          return `${r.label}: ${f(p.w.mean)} ${r.unit} (vorher ${f(r.base.mean)}) · ${fmt(p.pct)}`; } } }) },
      scales: { x: { grid: { display: false }, border: { display: false }, ticks: { color: T.fg } },
                y: ax(T, 'y', { title: 'Abweichung vom Ø vorher', ticks: { callback: v => (v > 0 ? '+' : '') + v + ' %' } }) } }) });
  // Legende: Farbe je Messwert + Erklärung kräftig/blass
  putLegend(el, ds.map((d, k) => ({ label: d.label, color: cols[k] })), el.id || 'dev');
  return ch;
}

// „Diese Woche vs. vorher“ als Radar: jede Achse = Messwert in % von vorher (Karo-Ring 100 % = wie vorher).
// Ausgerichtet: weiter außen = ungünstiger (HRV und Schlafdauer werden dafür umgedreht: vorher / jetzt).
const RADAR_KEYS = [['resting_hr', 'Ruhepuls'], ['sleep_avg_hr', 'Puls im Schlaf'], ['hrv_night', 'HRV'], ['sleep_h', 'Schlafdauer'], ['avg_stress', 'Stress']];
const LOWER_BAD = new Set(['hrv_night', 'sleep_h']);
// Beschriftung der zwei verglichenen Phasen: ['vor <Medikament>', 'seit <Medikament>'] oder eigene Phasennamen
function cmpNames(x, A) {
  if (Array.isArray(x)) return x;
  if (A && A.cmp) return [A.cmp.base_label, A.cmp.med_label];
  const mn = x || 'Medikament'; return ['vor ' + mn, 'seit ' + mn];
}

function weekRadarChart(el, A, medName = 'Medikament') {
  const T = theme(el), [BL, ML] = cmpNames(medName, A);
  const rows = RADAR_KEYS.map(([k, short]) => {
    if (k === 'hrv_night' && A.hrv_kind === 'sdnn') short = 'HRV-SDNN';
    const r = (A.table || []).find(t => t.key === k), cur = r && r.weeks && r.weeks[r.weeks.length - 1];
    if (!r || !r.base || !cur || !cur.mean) return null;
    const ratio = LOWER_BAD.has(k) ? r.base.mean / cur.mean : cur.mean / r.base.mean;
    const sm = r.since && r.since.mean;
    const sv = sm ? Math.round((LOWER_BAD.has(k) ? r.base.mean / sm : sm / r.base.mean) * 100) : null;
    return { k, short, r, cur, v: Math.round(ratio * 100), sv };
  }).filter(Boolean);
  if (rows.length < 3) { el.parentElement.innerHTML = '<p class="muted">Noch zu wenige Werte für diese Woche.</p>'; return null; }
  const f = (x, v) => v.toFixed(x.r.dec || 0).replace('.', ',');
  const all = rows.flatMap(x => x.sv == null ? [x.v] : [x.v, x.sv]);
  const lo = Math.min(80, ...all), hi = Math.max(120, ...all);
  const narrow = (el.parentElement.clientWidth || 600) < 520;
  const ptCol = rows.map(x => x.cur.flag === 'worse' ? PAL.pink : x.cur.flag === 'better' ? PAL.white : PAL.cyan);
  return new Chart(el, { type: 'radar',
    data: { labels: rows.map(x => narrow ? [x.short, `${f(x, x.cur.mean)} (${f(x, x.r.base.mean)})`]
                                     : [x.short, `${f(x, x.cur.mean)} ${x.r.unit}  (vorher ${f(x, x.r.base.mean)}${x.sv != null ? ' · seit ' + f(x, x.r.since.mean) : ''})`]), datasets: [
      { label: 'diese Woche', data: rows.map(x => x.v), backgroundColor: hexA(T.main, .85), borderColor: PAL.black, borderWidth: 1.5,
        pointBackgroundColor: ptCol, pointBorderColor: PAL.black, pointBorderWidth: 1, pointRadius: 6, pointHoverRadius: 7, order: 2 },
      { label: `${BL.startsWith('vor ') ? 'üblich' : 'Ø'} ${BL} (Ring)`, data: rows.map(() => 100), backgroundColor: karo('rgba(0,0,0,0)', hexA(T.fg, .55)),
        legendColor: 'transparent', borderColor: T.fg, borderWidth: 1.5, pointRadius: 0, order: 1 },
      ...(rows.some(x => x.sv != null) ? [{ label: `Ø ${ML}`, data: rows.map(x => x.sv), backgroundColor: 'transparent',
        legendKind: 'dash', borderColor: PAL.black, borderWidth: 2, borderDash: [6, 4], pointRadius: 3, pointBackgroundColor: PAL.black, order: 0 }] : []) ] },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T, { callbacks: {
        title: c => rows[c[0].dataIndex].r.label,
        label: c => { const x = rows[c.dataIndex];
          if (c.datasetIndex === 2) return `${ML}: ${f(x, x.r.since.mean)} ${x.r.unit}`;
          return c.datasetIndex === 1 ? `vorher: ${f(x, x.r.base.mean)} ${x.r.unit}`
            : `diese Woche: ${f(x, x.cur.mean)} ${x.r.unit} · ${x.v === 100 ? 'wie üblich' : (x.v > 100 ? (x.v - 100) + ' % ungünstiger' : (100 - x.v) + ' % günstiger')}`; } } }) },
      scales: { r: { min: Math.floor(lo / 10) * 10, max: Math.ceil(hi / 10) * 10,
        angleLines: { color: hexA(T.fg, .35) }, grid: { color: hexA(T.fg, .25) },
        pointLabels: { color: T.fg, font: { family: MONO, size: narrow ? 9.5 : 11 }, padding: narrow ? 4 : 10 },
        ticks: { color: T.fg, backdropColor: 'transparent', stepSize: 10, font: { family: MONO, size: 9 },
                 callback: v => v === 100 ? 'wie üblich' : (v % 20 === 0 ? (v > 100 ? '+' : '−') + Math.abs(v - 100) + ' %' : '') } } } }) });
}

// Nebenwirkungen je Woche als Radar: eine Achse je Nebenwirkung (Ø Stärke 0–10, außen = stärker),
// diese Woche als schwarze Umrisslinie, ältere Wochen als durchsichtige Flächen in verschiedenen Farben, Karo = vor dem Medikament.
// Höchstens 4 Wochen: bei mehr Wochen gleichmäßig verteilt von Woche 1 bis jetzt (Abstände werden größer).
const SIDE_RADAR_WEEKS = 4;
function sideWeekRadar(el, A, baseLabel = 'vorher') {
  const T = theme(el), S = A.series || {};
  const rows = (A.symptom_table || []).filter(r => r.kind === 'side');
  if (rows.length < 3) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Braucht mindestens 3 Nebenwirkungs-Fragen.</p>'; return null; }
  const n = Math.max(...rows.map(r => r.weeks.length));
  const all = [];   // Wochen mit mindestens einem Eintrag, neueste zuerst
  for (let w = n - 1; w >= 0; w--) if (rows.some(r => r.weeks[w])) all.push(w);
  const K = SIDE_RADAR_WEEKS, wk = all.length <= K ? all
    : [...new Set(Array.from({ length: K }, (_, k) => all[Math.round(k * (all.length - 1) / (K - 1))]))];
  if (!wk.length) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Seit Start noch keine Nebenwirkungen eingetragen.</p>'; return null; }
  const range = w => { const a = addDays(A.start, w * 7); let b = addDays(a, 6); const t = new Date().toISOString().slice(0, 10);
    if (b > t) b = t; return `${+a.slice(8)}.${a.slice(5, 7) === b.slice(5, 7) ? '' : +a.slice(5, 7) + '.'}–${dm(b)}`; };
  const wname = (w, i) => i === 0 && w === n - 1 ? `diese Woche (${range(w)})` : `Woche ${w + 1} (${range(w)})`;
  // vorher: Ø aller Tagebuch-Tage vor Start
  const dd = S.diary_dates || [], pre = dd.map((d, i) => i).filter(i => A.start && dd[i] < A.start);
  const base = rows.map(r => { const v = pre.map(i => (S['d_' + r.key] || [])[i]).filter(x => x != null);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; });
  const hasBase = base.filter(v => v != null).length >= 3;
  const val = (r, w) => r.weeks[w] ? Math.round(r.weeks[w].mean * 10) / 10 : null;
  const cols = T.cat.filter(c => c !== PAL.black && c !== PAL.white && c !== T.bg);
  const ds = wk.map((w, i) => i === 0
    ? { label: wname(w, i), data: rows.map(r => val(r, w)), backgroundColor: 'transparent', borderColor: PAL.black, borderWidth: 2.5,
        legendKind: 'line', pointBackgroundColor: PAL.black, pointRadius: 3.5, pointHoverRadius: 6, spanGaps: true, order: 0, _w: w }
    : { label: wname(w, i), data: rows.map(r => val(r, w)), backgroundColor: hexA(cols[(i - 1) % cols.length], .4),
        borderColor: hexA(cols[(i - 1) % cols.length], .9), borderWidth: 1, pointRadius: 0, pointHoverRadius: 5,
        pointBackgroundColor: cols[(i - 1) % cols.length], spanGaps: true, order: i, _w: w });
  if (hasBase) ds.push({ label: baseLabel, data: base.map(v => v == null ? null : Math.round(v * 10) / 10),
    backgroundColor: karo('rgba(0,0,0,0)', hexA(T.fg, .55)), legendColor: 'transparent', borderColor: T.fg, borderWidth: 1,
    pointRadius: 0, spanGaps: true, order: 9 });
  const narrow = (el.parentElement.clientWidth || 600) < 520;
  const wrap = l => { if (l.length <= 16) return [l];   // lange Namen auf zwei Zeilen statt abschneiden
    const cut = [...l.matchAll(/[ \/-]/g)].map(m => m.index).sort((a, b) => Math.abs(a - l.length / 2) - Math.abs(b - l.length / 2))[0];
    return cut == null ? [l] : [l.slice(0, cut + (l[cut] === ' ' ? 0 : 1)).trim(), l.slice(cut + 1).trim()]; };
  const cur = ds[0].data;
  const hi = Math.max(4, ...ds.flatMap(d => d.data).filter(v => v != null));
  const f = v => v == null ? '–' : v.toFixed(1).replace('.', ',');
  return new Chart(el, { type: 'radar',
    data: { labels: rows.map((r, i) => [...wrap(r.label), narrow ? f(cur[i]) : `Ø ${f(cur[i])}`]), datasets: ds },
    options: opts(T, {
      plugins: { ...HL, tooltip: tip(T, { callbacks: {
        title: c => rows[c[0].dataIndex].label,
        label: c => `${c.dataset.label}: ${f(c.raw)}${c.dataset._w != null && rows[c.dataIndex].weeks[c.dataset._w] ? ` (${rows[c.dataIndex].weeks[c.dataset._w].n} Tage)` : ''}` } }) },
      scales: { r: { min: 0, max: Math.min(10, Math.ceil(hi / 2) * 2),
        angleLines: { color: hexA(T.fg, .35) }, grid: { color: hexA(T.fg, .25) },
        pointLabels: { color: T.fg, font: { family: MONO, size: narrow ? 9.5 : 11 }, padding: narrow ? 4 : 10 },
        ticks: { color: T.fg, backdropColor: 'transparent', stepSize: 2, font: { family: MONO, size: 9 } } } } }) });
}

// Einnahmezeit → Schlafwert der Nacht danach als Punktwolke (Garmin-Schlaf trägt das Datum des Aufwachens, also Tag + 1)
function intakeSleepScatter(el, A, baseScore) {
  const T = theme(el), S = A.series;
  const sleep = Object.fromEntries(S.dates.map((d, i) => [d, S.sleep_score[i]]));
  const pts = [], skip = [];
  S.diary_dates.forEach((d, i) => {
    if (A.start && d < A.start) return;
    const sc = sleep[addDays(d, 1)]; if (sc == null) return;
    if (S.d_med_taken && S.d_med_taken[i] === 0) { skip.push(sc); return; }
    const t = (S.d_med_time || [])[i]; if (!t) return;
    pts.push({ x: +t.slice(0, 2) + +t.slice(3, 5) / 60, y: sc, d, t });
  });
  const note = document.getElementById('intake-sleep-note');
  if (note) note.textContent = skip.length ? `Nicht eingenommen: ${skip.length} ${skip.length === 1 ? 'Tag' : 'Tage'}, Ø Schlafwert ${Math.round(skip.reduce((a, b) => a + b, 0) / skip.length)}.` : '';
  if (pts.length < 3) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Noch zu wenige Tage mit Einnahmezeit und Schlafwert der Nacht danach.</p>'; return null; }
  const xs = pts.map(p => p.x), lo = Math.floor(Math.min(...xs) - .5), hi = Math.ceil(Math.max(...xs) + .5);
  // gleiche Uhrzeit → Punkte leicht nebeneinander, damit man sie zählen kann
  const seen = {}; pts.forEach(p => { const k = p.x + '|' + p.y; p.x += (seen[k] = (seen[k] || 0) + 1) > 1 ? (seen[k] - 1) * .08 : 0; });
  const ann = {};
  if (baseScore) ann.base = { type: 'line', yMin: baseScore, yMax: baseScore, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4],
    label: lbl(T, `Ø vorher ${Math.round(baseScore)}`, 'end', T.fg, T.bg) };
  return new Chart(el, { type: 'scatter',
    data: { datasets: [
      { label: 'eine Nacht', data: pts, backgroundColor: T.main, borderColor: T.ln, borderWidth: 1, pointRadius: 6, pointHoverRadius: 7 },
      ...(baseScore ? [{ label: 'Ø Schlafwert vorher', data: [], type: 'line', borderColor: T.fg, borderDash: [5, 4], borderWidth: 1.5 }] : []) ] },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { callbacks: { label: c => `${dm(c.raw.d)} · Einnahme ${c.raw.t} → Schlafwert ${c.raw.y}` } }) },
      scales: { x: ax(T, 'xl', { type: 'linear', min: lo, max: hi, title: 'Einnahme (Uhrzeit)',
                     ticks: { stepSize: 1, callback: v => Number.isInteger(v) ? v + ' Uhr' : '' } }),
                y: ax(T, 'y', { suggestedMin: 40, suggestedMax: 100, title: 'Schlafwert der Nacht danach' }) } }) });
}

// Small Multiples (Stil „Line“ aus dem Katalog): ein kleiner Liniengraph pro Wert, alle gleich skaliert.
// Dicke Linie = Ø 3 Tage, blasse Punkte = Tageswerte, dicke Grundlinie, gepunktetes Raster, Strich = Start/Dosis.
function smallMultiples(el, { labels, sets, meds, max = 10, unit = '' }) {
  const T = theme(el);
  el.classList.add('sm-grid');
  el.innerHTML = sets.map((s, i) => {
    const last = s.values.slice(-7).filter(v => v != null);
    const avg = last.length ? (last.reduce((a, b) => a + b, 0) / last.length).toFixed(1).replace('.', ',') : '–';
    return `<div class="sm"><p class="sm-t"><span>${escX(s.label)}</span><b>${avg}</b></p><div class="chart-box" style="height:120px"><canvas id="${el.id}-${i}"></canvas></div></div>`;
  }).join('');
  putLegend(el, [{ label: 'Ø 3 Tage', color: T.main, kind: 'line' }, { label: 'Tageswert', color: hexA(T.main, .45), kind: 'dot' }], el.id);
  const ann = () => { const m = medAnnotations(T, meds, labels); Object.values(m).forEach(a => { a.label = { display: false }; a.borderWidth = 1.5; }); return m; };
  return sets.map((s, i) => new Chart(document.getElementById(`${el.id}-${i}`), { type: 'line',
    data: { labels: labels.map(fmtDay), datasets: [
      { data: s.values, showLine: false, pointRadius: 2, pointBackgroundColor: hexA(T.main, .45), pointBorderWidth: 0 },
      { data: rolling(s.values, 3), borderColor: T.main, borderWidth: 3, pointRadius: 0, spanGaps: true } ] },
    options: opts(T, {
      plugins: { legend: { display: false }, annotation: { annotations: ann() },
                 tooltip: tip(T, { callbacks: { label: c => `${c.parsed.y}${unit}` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 3, maxRotation: 0 } }),
                y: ax(T, 'y', { min: 0, max, ticks: { stepSize: max / 2 } }) } }) }));
}


// ---------- Einnahmezeit und Schlaf: Balken je Einnahme-Uhrzeit (Ø der Nacht danach) + Punkte = einzelne Nächte ----------
// Garmin-Schlaf trägt das Datum des Aufwachens, also Tag + 1. Ganz links: Ø vor dem Medikament (Karo).
function intakeSleepBars(el, A, metric, baseMean, { note = null } = {}) {
  const T = theme(el), S = A.series;
  const val = Object.fromEntries(S.dates.map((d, i) => [d, S[metric] ? S[metric][i] : null]));
  // Gruppen = volle Stunden der tatsächlichen Einnahmezeiten (z. B. 7–8 Uhr, 8–9 Uhr …)
  const byH = {}, skip = { label: 'nicht genommen', v: [], skip: true };
  S.diary_dates.forEach((d, i) => {
    if (A.start && d < A.start) return;
    const v = val[addDays(d, 1)]; if (v == null) return;
    if (S.d_med_taken && S.d_med_taken[i] === 0) { skip.v.push(v); return; }
    const t = (S.d_med_time || [])[i]; if (!t) return;
    const h = +t.slice(0, 2); (byH[h] = byH[h] || { label: `${h}–${h + 1} Uhr`, v: [] }).v.push(v);
  });
  const grp = Object.keys(byH).map(Number).sort((a, b) => a - b).map(h => byH[h]);
  const cols = [...(baseMean != null ? [{ label: 'vorher', mean: baseMean, v: [], base: true }] : []),
                ...grp.filter(g => g.v.length), ...(skip.v.length ? [skip] : [])];
  cols.forEach(c => { if (!c.base) c.mean = c.v.reduce((a, b) => a + b, 0) / c.v.length; });
  if (cols.filter(c => !c.base).length < 1) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Noch zu wenige Tage mit Einnahmezeit und Schlaf der Nacht danach.</p>'; return null; }
  const hrs = metric === 'sleep_h';
  const fmt = v => hrs ? v.toFixed(1).replace('.', ',') + ' h' : String(Math.round(v));
  // Klarer Unterschied? Beste Uhrzeit (mind. 5 Nächte) gegen alle anderen Einnahmezeiten (mind. 5 Nächte):
  // mind. ½ h (bzw. 5 Punkte) mehr und Welch-t ≥ 2. Sonst keine Aussage.
  const vr = v => { const m = v.reduce((a, b) => a + b, 0) / v.length; return v.reduce((a, b) => a + (b - m) ** 2, 0) / (v.length - 1); };
  const big = grp.filter(g => g.v.length >= 5);
  let best = null;
  if (big.length >= 2) {
    const b = big.reduce((x, y) => (y.v.reduce((p, q) => p + q, 0) / y.v.length > x.v.reduce((p, q) => p + q, 0) / x.v.length ? y : x));
    const rest = grp.filter(g => g !== b).flatMap(g => g.v);
    const mb = b.v.reduce((p, q) => p + q, 0) / b.v.length, mr = rest.reduce((p, q) => p + q, 0) / rest.length;
    const t = (mb - mr) / Math.sqrt(vr(b.v) / b.v.length + vr(rest) / rest.length || 1e-9);
    if (mb - mr >= (hrs ? .5 : 5) && t >= 2) { best = b; b.best = true;
      if (note) note.textContent = `Bei Einnahme ${b.label} schläfst du klar ${hrs ? 'länger' : 'besser'}: Ø ${fmt(mb)} statt ${fmt(mr)} (${b.v.length} Nächte).`; }
  }
  const jit = k => ((k * 37) % 11) / 10 - .5;   // fest, damit die Punkte nicht springen
  const dots = { id: 'nights', afterDatasetsDraw(ch) {
    const ctx = ch.ctx, meta = ch.getDatasetMeta(0), y = ch.scales.y;
    ctx.save();
    cols.forEach((c, i) => { const bar = meta.data[i]; if (!bar) return;
      c.v.forEach((v, k) => { ctx.beginPath(); ctx.arc(bar.x + jit(k) * bar.width * .6, y.getPixelForValue(v), 3.2, 0, Math.PI * 2);
        ctx.fillStyle = T.fg; ctx.fill(); ctx.lineWidth = 1; ctx.strokeStyle = T.bg; ctx.stroke(); });
      ctx.fillStyle = T.fg; ctx.font = `500 11px ${MONO}`; ctx.textAlign = 'center';
      ctx.fillText(fmt(c.mean), bar.x, Math.min(bar.y, ...c.v.map(v => y.getPixelForValue(v))) - 8); });
    ctx.restore(); } };
  const baseName = 'Ø ' + cmpNames(null, A)[0];
  putLegend(el, [{ label: baseName, color: T.base, kind: 'karo' }, { label: 'Ø der Nächte danach', color: T.main },
                 { label: 'eine Nacht', color: T.fg, kind: 'dot' }, ...(best ? [{ label: 'klar länger geschlafen', color: T.main, kind: 'best' }] : [])], el.id || 'isb');
  return new Chart(el, { type: 'bar', plugins: [dots],
    data: { labels: cols.map(c => [c.label + (c.best ? ' ★' : ''), c.base ? 'Ø' : `${c.v.length} ${c.v.length === 1 ? 'Nacht' : 'Nächte'}`]),
            datasets: [{ data: cols.map(c => +c.mean.toFixed(2)), maxBarThickness: 70,
              backgroundColor: cols.map(c => c.base ? karo(T.base) : c.skip ? hexA(T.main, .45) : T.main),
              borderWidth: cols.map(c => c.best ? 3.5 : 1), borderColor: T.fg }] },
    options: opts(T, { layout: { padding: { top: 22 } },
      plugins: { legend: { display: false },
        tooltip: tip(T, { callbacks: { label: c => { const x = cols[c.dataIndex];
          return x.base ? `${baseName}: ${fmt(x.mean)}` : `Ø ${fmt(x.mean)} · ${x.v.length} ${x.v.length === 1 ? 'Nacht' : 'Nächte'}`; } } }) },
      scales: { x: ax(T, 'x', { ticks: { maxRotation: 0, autoSkip: false } }),
                y: ax(T, 'y', { beginAtZero: true, ...(hrs ? { suggestedMax: 9 } : { max: 100 }),
                                title: hrs ? 'Schlaf danach (h)' : 'Schlafwert danach' }) } }) });
}

// ---------- Fächer (Fan Chart): je Gruppe Linie = Ø der Einzelwerte eines Tages, Fächer innen = mittlere Hälfte,
// außen = ganze Spanne (Unterkante schwächster, Oberkante stärkster Wert). Geglättet über 3 Tage. ----------
function quant(a, q) { const s = [...a].sort((x, y) => x - y), p = (s.length - 1) * q, i = Math.floor(p);
  return s[i] + (s[Math.min(i + 1, s.length - 1)] - s[i]) * (p - i); }
function fanChart(el, { labels, from, meds, groups, unit = '' }) {
  const T = theme(el);
  const idx = labels.map((d, i) => i).filter(i => !from || labels[i] >= from);
  const L = idx.map(i => labels[i]);
  const cols = groups.length > 1 ? [T.alt, T.main, T.fg] : [T.main, T.alt, T.fg];  // mehrere Gruppen: Nebenwirkungen (2.) rosa
  const ds = [];
  groups.forEach((g, k) => {
    const day = idx.map(i => g.sets.map(s => s.values[i]).filter(v => v != null));
    const st = f => rolling(day.map(v => v.length ? f(v) : null), 3);
    const c = cols[k % cols.length], b = ds.length;
    if (groups.length > 1) {  // mehrere Gruppen: nur die Ø-Linien, ohne Fächer
      ds.push({ data: st(v => v.reduce((x, y) => x + y, 0) / v.length), borderColor: c, borderWidth: 3, borderDash: k === 1 ? [7, 4] : [],
                pointRadius: 0, spanGaps: true, fill: false, _r: 'mean', _g: g.label });
      return;
    }
    ds.push({ data: st(v => Math.max(...v)), fill: groups.length > 1 ? false : b + 3, backgroundColor: hexA(c, .16), borderWidth: 0, pointRadius: 0, spanGaps: true, _r: 'max', _g: g.label },
            { data: st(v => quant(v, .75)), fill: b + 2, backgroundColor: hexA(c, groups.length > 1 ? .3 : .38), borderWidth: 0, pointRadius: 0, spanGaps: true, _r: 'q75', _g: g.label },
            { data: st(v => quant(v, .25)), borderWidth: 0, pointRadius: 0, spanGaps: true, fill: false, _r: 'q25', _g: g.label },
            { data: st(v => Math.min(...v)), borderWidth: 0, pointRadius: 0, spanGaps: true, fill: false, _r: 'min', _g: g.label },
            { data: st(v => v.reduce((x, y) => x + y, 0) / v.length), borderColor: c, borderWidth: 3, pointRadius: 0, spanGaps: true, fill: false, _r: 'mean', _g: g.label });
  });
  const one = groups.length === 1, c0 = cols[0];
  putLegend(el, one ? [{ label: 'Ø ' + groups[0].label, color: c0, kind: 'line' }, { label: 'mittlere Hälfte', color: hexA(c0, .5) },
                       { label: 'ganze Spanne', color: hexA(c0, .2) }]
                    : groups.map((g, k) => ({ label: 'Ø ' + g.label, color: cols[k % cols.length], kind: k === 1 ? 'dash' : 'line' })), el.id || 'fan');
  const R = { max: 'stärkster', q75: '75 %', q25: '25 %', min: 'schwächster', mean: 'Ø' };
  return new Chart(el, { type: 'line',
    data: { labels: L.map(fmtDay), datasets: ds },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: false }, annotation: { annotations: medAnnotations(T, meds, L) },
        tooltip: tip(T, { filter: c => c.dataset._r === 'mean' || (one && (c.dataset._r === 'max' || c.dataset._r === 'min')),
          callbacks: { label: c => `${one ? '' : c.dataset._g + ' '}${R[c.dataset._r]}: ${(c.parsed.y ?? 0).toFixed(1).replace('.', ',')}${unit}` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }), y: ax(T, 'y', { min: 0, max: 10, ticks: { stepSize: 2 } }) } }) });
}

// ---------- Stress und Haut: Zeitleiste – Linie = Ø Stress pro Tag, darüber Streifen „Haut“ und „Periode“ ----------
function skinTimeline(el, A, base) {
  const T = theme(el), S = A.series;
  const stress = Object.fromEntries(S.dates.map((d, i) => [d, S.avg_stress[i]]));
  const days = S.diary_dates.map((d, i) => ({ d, h: (S.d_skin || [])[i], m: (S.d_menses || [])[i], s: stress[d] })).filter(x => x.s != null);
  if (days.length < 3) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Noch zu wenige Tage.</p>'; return null; }
  const hasM = days.some(x => x.m === 1);
  const hc = h => h == null ? null : h >= 2 ? T.alert : h === 1 ? T.warn : hexA(T.fg, .1);
  const strip = { id: 'strip', afterDraw(ch) {
    const ctx = ch.ctx, x = ch.scales.x, a = ch.chartArea, step = (a.right - a.left) / days.length;
    const yH = a.top - (hasM ? 40 : 24), yM = a.top - 18;
    ctx.save(); ctx.font = `10.5px ${MONO}`; ctx.fillStyle = T.fg; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
    ctx.fillText('Haut', a.left - 8, yH + 7);
    if (hasM) ctx.fillText('Periode', a.left - 8, yM + 3);
    days.forEach((dd, i) => { const cx = x.getPixelForValue(i), w = Math.max(3, step - 2);
      const c = hc(dd.h); if (c) { ctx.fillStyle = c; ctx.fillRect(cx - w / 2, yH, w, 14); ctx.strokeStyle = T.ln; ctx.lineWidth = .8; ctx.strokeRect(cx - w / 2, yH, w, 14); }
      if (hasM && dd.m === 1) { ctx.fillStyle = T.fg; ctx.fillRect(cx - w / 2, yM, w, 5); } });
    ctx.restore(); } };
  const ann = medAnnotations(T, A.meds, days.map(x => x.d));
  Object.values(ann).forEach(o => { o.label = { display: false }; });
  if (base != null) ann.base = { type: 'line', yMin: base, yMax: base, borderColor: T.fg, borderWidth: 1.5, borderDash: [5, 4] };
  putLegend(el, [{ label: 'Ø Stress (3 Tage)', color: T.main, kind: 'line' }, { label: 'Stress des Tages', color: hexA(T.main, .5), kind: 'dot' },
    { label: 'Haut leicht schlechter', color: T.warn }, { label: 'Haut deutlich schlechter', color: T.alert }, { label: 'Haut normal', color: hexA(T.fg, .1) },
    ...(hasM ? [{ label: 'Periode', color: T.fg, kind: 'line' }] : []), ...(base != null ? [{ label: 'Ø Stress ' + cmpNames(null, A)[0], color: T.fg, kind: 'dash' }] : [])], el.id);
  const vals = days.map(x => x.s);
  return new Chart(el, { type: 'line', plugins: [strip],
    data: { labels: days.map(x => fmtDay(x.d)), datasets: [
      { data: vals, showLine: false, pointRadius: 3, pointBackgroundColor: hexA(T.main, .5), pointBorderWidth: 0 },
      { data: rolling(vals, 3), borderColor: T.main, borderWidth: 3, pointRadius: 0, spanGaps: true } ] },
    options: opts(T, { layout: { padding: { top: hasM ? 46 : 30 } }, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: false }, annotation: { annotations: ann },
        tooltip: tip(T, { filter: c => c.datasetIndex === 0, callbacks: { label: c => { const x = days[c.dataIndex];
          return [`Stress ${x.s}`, `Haut: ${x.h == null ? '–' : ['normal', 'leicht schlechter', 'deutlich schlechter'][Math.min(2, x.h)]}`, ...(x.m === 1 ? ['Periode'] : [])]; } } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }), y: ax(T, 'y', { beginAtZero: true, suggestedMax: 60, title: 'Ø Stress (0–100)', afterFit: sc => { sc.width = Math.max(sc.width, 70); } }) } }) });
}

// ---------- Puls nach der Einnahme, jeder Tag: Anstieg ggü. „vor Einnahme“ je Zeitfenster als Linie (Ø 5 Tage) + Tagespunkte ----------
function intakeRiseChart(el, intake, meds) {
  const T = theme(el), D = intake.per_day.filter(x => x.pre != null);
  if (D.length < 3) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Noch zu wenige Tage.</p>'; return null; }
  const ds = [];
  intake.windows.forEach((w, k) => {
    const v = D.map(x => x.post[k] != null ? +(x.post[k] - x.pre).toFixed(1) : null), c = T.ramp[k % 3];
    ds.push({ label: w + ' danach', data: rolling(v, 5), borderColor: c, borderWidth: 3, pointRadius: 0, spanGaps: true, _w: w },
            { data: v, showLine: false, pointRadius: 2.2, pointBackgroundColor: hexA(c, .55), pointBorderWidth: 0, _w: w });
  });
  const ann = { zero: { type: 'line', yMin: 0, yMax: 0, borderColor: T.fg, borderWidth: 1.5, label: lbl(T, 'wie vor Einnahme', 'start', T.fg, T.bg) } };
  Object.assign(ann, medAnnotations(T, meds, D.map(x => x.date)));
  return new Chart(el, { type: 'line',
    data: { labels: D.map(x => fmtDay(x.date)), datasets: ds },
    options: opts(T, { interaction: { mode: 'index', intersect: false },
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { filter: c => !c.dataset.label, callbacks: { label: c => `${c.dataset._w} danach: ${c.parsed.y > 0 ? '+' : ''}${c.parsed.y} bpm` } }) },
      scales: { x: ax(T, 'xl', { ticks: { maxTicksLimit: 8, maxRotation: 0 } }),
                y: ax(T, 'y', { title: 'bpm ggü. vorher', ticks: { callback: v => (v > 0 ? '+' : '') + v } }) } }) });
}

// Ø 24 Stunden als Sunburst: vor | seit Medikament. Innen Schlaf / wach, außen Schlafphasen bzw. Stressstufen
// (gleiche Farben wie „Stressstufen pro Woche“). Karo = vorher. Legende mit „vorher → seit“ in der Spalte rechts.
function daySunburst(el, d24, medName = 'Medikament') {
  const T = theme(el), B = PAL.black, W = PAL.white;
  const groups = [
    { label: 'Schlaf', color: B, kids: [['deep', 'Tiefschlaf', B], ['rem', 'REM', hexA(B, .7)], ['light', 'Leichtschlaf', hexA(B, .42)], ['bed_awake', 'wach im Bett', hexA(B, .18)]] },
    { label: 'wach', color: W, kids: [['rest', 'Erholung', T.stress[0]], ['low', 'Stress niedrig', T.stress[1]], ['med', 'Stress mittel', T.stress[2]],
      ['high', 'Stress hoch', T.stress[3]], ['act', 'Aktivität', T.stress[4]], ['none', 'ohne Messung', 'none']] },
  ];
  const fmtH = v => (v || 0).toFixed(1).replace('.', ',');
  const dark = c => c === B || c === hexA(B, .7) || (c.startsWith('#') && (n => .299 * (n >> 16) + .587 * ((n >> 8) & 255) + .114 * (n & 255))(parseInt(c.slice(1), 16)) < 140);
  const [BL, ML] = cmpNames(medName);
  const sides = [[BL, d24.base, true], [ML, d24.med, false]].filter(([, d]) => d && d.n);
  if (!sides.length) { el.innerHTML = '<p class="muted" style="margin:0">Noch keine vollständigen Tage.</p>'; return; }
  const pt = (cx, cy, r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  const arc = (cx, cy, r0, r1, a0, a1) => {
    const big = a1 - a0 > Math.PI ? 1 : 0, [x0, y0] = pt(cx, cy, r1, a0), [x1, y1] = pt(cx, cy, r1, a1),
          [x2, y2] = pt(cx, cy, r0, a1), [x3, y3] = pt(cx, cy, r0, a0);
    return `M${x0},${y0}A${r1},${r1} 0 ${big} 1 ${x1},${y1}L${x2},${y2}A${r0},${r0} 0 ${big} 0 ${x3},${y3}Z`;
  };
  const kid = el.id || 'sb';
  el.classList.add('sunburst');
  svgChart(el, () => {
    const w = el.clientWidth || 600, stack = w < 520 && sides.length > 1;
    const R = Math.min(stack ? w / 2 - 8 : (w / sides.length) / 2 - 16, 150);
    const cellH = 2 * R + 36, H = stack ? cellH * sides.length : cellH;
    el.style.height = H + 'px';
    let out = `<defs><pattern id="karo-${kid}" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M6.6 0V7M0 6.6H7" stroke="rgba(24,24,24,.45)" stroke-width=".8"/></pattern></defs>`;
    sides.forEach(([name, d, isBase], si) => {
      const cx = stack ? w / 2 : w / sides.length * (si + .5), cy = (stack ? si * cellH : 0) + R + 4;
      const rIn0 = R * .44, rIn1 = R * .56, rOut0 = R * .6, rOut1 = R;
      const other = sides.find(s => s[0] !== name);
      const seg = (r0, r1, a0, a1, fill, tip) => fill === 'none'
        ? `<path d="${arc(cx, cy, r0, r1, a0, a1)}" fill="none" stroke="${T.fg}" stroke-width="1" stroke-dasharray="1.5 3"><title>${tip}</title></path>`
        : `<path d="${arc(cx, cy, r0, r1, a0, a1)}" fill="${fill}" stroke="${T.ln}" stroke-width="1"><title>${tip}</title></path>`
          + (isBase ? `<path d="${arc(cx, cy, r0, r1, a0, a1)}" fill="url(#karo-${kid})" pointer-events="none"/>` : '');
      let a = 0;
      groups.forEach(g => {
        const tot = g.kids.reduce((s, [k]) => s + (d[k] || 0), 0), a0 = a;
        g.kids.forEach(([k, lab, fill]) => {
          const v = d[k] || 0, da = v / 24 * 2 * Math.PI;
          if (da <= 0) return;
          out += seg(rOut0, rOut1, a, a + da, fill, `${name} · ${lab}: ${fmtH(v)} h` + (other ? ` (${other[0]}: ${fmtH(other[1][k])} h)` : ''));
          if (da > .3) {
            const [tx, ty] = pt(cx, cy, (rOut0 + rOut1) / 2, a + da / 2), tc = fill !== 'none' && dark(fill) ? W : B;
            out += `<text x="${tx}" y="${ty + 3.5}" text-anchor="middle" style="fill:${tc}; font-weight:500">${fmtH(v)}</text>`;
          }
          a += da;
        });
        out += seg(rIn0, rIn1, a0, a, g.color, `${name} · ${g.label}: ${fmtH(tot)} h`);
      });
      out += groups.map((g, gi) => `<text x="${cx}" y="${cy - 9 + gi * 15}" text-anchor="middle">${g.label} ${fmtH(g.kids.reduce((s, [k]) => s + (d[k] || 0), 0))} h</text>`).join('')
           + `<text x="${cx}" y="${cy + 24}" text-anchor="middle" class="muted">${d.n} Tage</text>`
           + `<text x="${cx}" y="${cy + R + 24}" text-anchor="middle" style="font-weight:500">${name}</text>`;
    });
    el.innerHTML = `<svg viewBox="0 0 ${w} ${H}" height="${H}" style="color:${T.fg}" role="img" aria-label="Ø 24 Stunden vorher und seither">${out}</svg>`;
  });
  // Legende: je Eintrag vorher → seit (Ø h pro Tag); Änderung ≥ 0,5 h fett
  const col = el.closest('.cr') && el.closest('.cr').querySelector(':scope > .cr-leg');
  if (!col) return;
  const b = d24.base && d24.base.n ? d24.base : null, m = d24.med && d24.med.n ? d24.med : null;
  const val = k => b && m ? `${fmtH(b[k])} → ${fmtH(m[k])} h` : fmtH((b || m)[k]) + ' h';
  const big = k => b && m && Math.abs((m[k] || 0) - (b[k] || 0)) >= .5;
  col.innerHTML = groups.map(g => `<div class="sb-lg"><div class="lg-title">${g.label}</div>` + g.kids.map(([k, lab, fill]) =>
    `<div class="lg-item"><i class="${fill === 'none' ? 'ring' : ''}" style="--k:${fill === 'none' ? 'transparent' : fill}"></i>
     <span>${lab} ${big(k) ? `<b>${val(k)}</b>` : `<span class="muted">${val(k)}</span>`}</span></div>`).join('') + '</div>').join('')
    + (b ? `<div class="sb-lg"><div class="lg-item"><i class="karo" style="--k:transparent"></i>${BL}</div></div>` : '');
}

// ---------- Ruhepuls und HRV pro Woche in einem Graphen: gepaarte Säulen, Ruhepuls links (bpm), HRV rechts (ms).
// Karo = Ø vorher, Punkt über der Säule = auffällig ungünstig (außerhalb der üblichen Schwankung vorher). ----------
function heartWeeksChart(el, rhr, hrv) {
  const T = theme(el);
  const rows = [[rhr, T.main, 'y'], [hrv, T.alt, 'y1']].filter(r => r[0] && r[0].base);
  if (!rows.length) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Noch keine Werte.</p>'; return null; }
  const n = Math.max(...rows.map(r => r[0].weeks.length));
  const labels = ['vorher', ...Array.from({ length: n }, (_, i) => 'Wo. ' + (i + 1))];
  const fmt = (v, d) => v == null ? '' : v.toFixed(d).replace('.', ',');
  const scales = { x: ax(T, 'x', { ticks: { maxRotation: 0, autoSkip: false } }) };
  const ds = rows.map(([row, col, id], k) => {
    const vals = [row.base.mean, ...Array.from({ length: n }, (_, i) => row.weeks[i] ? row.weeks[i].mean : null)];
    const lo = Math.min(...vals.filter(v => v != null), row.base.mean - row.base.sd);
    const hi = Math.max(...vals.filter(v => v != null), row.base.mean + row.base.sd);
    const pad = (hi - lo) * .7 + 2;
    scales[id] = ax(T, 'y', { position: k ? 'right' : 'left', min: Math.floor(lo - pad), max: Math.ceil(hi + pad * .6),
      title: `${row.label.split(' ')[0]} (${row.unit})`, ...(k ? { grid: { display: false } } : {}) });
    return { label: row.label, data: vals, yAxisID: id, maxBarThickness: 30, _row: row,
             backgroundColor: vals.map((_, i) => i ? col : karo(col)), borderColor: T.fg, borderWidth: 1 };
  });
  putLegend(el, [...rows.map(([row, col], k) => ({ label: `${row.label.split(' ')[0]} (${row.unit}, ${k ? 'rechts' : 'links'})`, color: col })),
                 { label: 'Verlauf', color: T.fg, kind: 'line' },
                 { label: 'Ø vorher (auch als Strich im Balken)', color: hexA(T.fg, .55), kind: 'karo' }, { label: 'auffällig ungünstig', color: T.fg, kind: 'dot' }], el.id || 'heart');
  return new Chart(el, { type: 'bar', data: { labels, datasets: ds },
    plugins: [{ id: 'flow', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save();
      ds.forEach((d, i) => {
        const m = ch.getDatasetMeta(i), y = ch.scales[d.yAxisID], base = y.getPixelForValue(d._row.base.mean);
        // Ø vorher in jedem Wochenbalken leicht angedeutet
        m.data.forEach((bar, j) => { if (!j || d.data[j] == null) return;
          ctx.beginPath(); ctx.setLineDash([3, 2]); ctx.moveTo(bar.x - bar.width / 2, base); ctx.lineTo(bar.x + bar.width / 2, base);
          ctx.lineWidth = 1.5; ctx.strokeStyle = hexA(PAL.black, .55); ctx.stroke(); });
        // Verlauf von „vorher“ durch alle Wochen (weich, mit Rand, damit er auf den Balken lesbar bleibt)
        const pts = m.data.map((bar, j) => d.data[j] == null ? null : [bar.x, y.getPixelForValue(d.data[j]) - 0]).filter(Boolean);
        if (pts.length < 2) return;
        const path = () => { ctx.beginPath(); ctx.moveTo(...pts[0]);
          for (let k = 1; k < pts.length; k++) { const [x0, y0] = pts[k - 1], [x1, y1] = pts[k], mx = (x0 + x1) / 2;
            ctx.bezierCurveTo(mx, y0, mx, y1, x1, y1); } };
        ctx.setLineDash([]);
        path(); ctx.lineWidth = 5; ctx.strokeStyle = T.bg; ctx.stroke();
        path(); ctx.lineWidth = 2.5; ctx.strokeStyle = rows[i][1]; ctx.stroke();
        pts.forEach(([x, yy]) => { ctx.beginPath(); ctx.arc(x, yy, 3, 0, Math.PI * 2); ctx.fillStyle = rows[i][1]; ctx.fill();
          ctx.lineWidth = 1.5; ctx.strokeStyle = T.bg; ctx.stroke(); });
      }); ctx.restore(); } },
    { id: 'vals', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save(); ctx.textAlign = 'center';
      ch.data.datasets.forEach((d, i) => ch.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = d.data[j]; if (v == null) return;
        ctx.fillStyle = T.fg; ctx.font = `10px ${MONO}`; ctx.fillText(fmt(v, d._row.dec), bar.x, bar.y - 5);
        const w = j ? d._row.weeks[j - 1] : null;
        if (w && w.flag === 'worse') { ctx.beginPath(); ctx.arc(bar.x, bar.y - 20, 4, 0, Math.PI * 2); ctx.fillStyle = T.fg; ctx.fill(); }
      })); ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 26 } },
      plugins: { legend: { display: false },
        tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${fmt(c.parsed.y, c.dataset._row.dec)} ${c.dataset._row.unit}` } }) },
      scales }) });
}

// ---------- Vorher (Karo) vs. seit Start (voll) als gepaarte Säulen, z. B. Pulsanstieg je Zeitfenster ----------
function pairedBarsChart(el, { labels, base, med, unit = '', title = '', dec = 0, signed = false, medLabel = 'seit Start' }) {
  const T = theme(el);
  const fmt = v => v == null ? '' : ((signed && v > 0 ? '+' : '') + v.toFixed(dec)).replace('.', ',');
  return new Chart(el, { type: 'bar',
    data: { labels, datasets: [
      { label: 'vorher', data: base, backgroundColor: karo(T.base), legendColor: T.base, maxBarThickness: 48 },
      { label: medLabel, data: med, backgroundColor: T.main, maxBarThickness: 48 } ] },
    plugins: [{ id: 'vals', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save(); ctx.fillStyle = T.fg; ctx.font = `10.5px ${MONO}`; ctx.textAlign = 'center';
      ch.data.datasets.forEach((ds, i) => ch.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = ds.data[j]; if (v == null) return; ctx.fillText(fmt(v), bar.x, v < 0 ? bar.y + 13 : bar.y - 6); }));
      ctx.restore(); } }],
    options: opts(T, { layout: { padding: { top: 18 } },
      plugins: { ...HL, tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${fmt(c.parsed.y)} ${unit}` } }) },
      scales: { x: ax(T, 'x'), y: ax(T, 'y', { beginAtZero: true, title }) } }) });
}

// Stress nach Uhrzeit als Windrose: 24 Sektoren (0 Uhr oben), gestapelt Stress niedrig / mittel / hoch.
// Länge = Ø Minuten pro Stunde (Wurzel-Skala, damit die Fläche dem Wert entspricht). Vorher | seit, gleiche Skala; Karo = vorher.
function stressRose(el, sh, medName = 'Medikament') {
  const T = theme(el), B = PAL.black, W = PAL.white;
  const lv = [['Stress niedrig', T.stress[1]], ['Stress mittel', T.stress[2]], ['Stress hoch', T.stress[3]]];
  const [BL, ML] = cmpNames(medName);
  const sides = [[BL, sh.base, true], [ML, sh.med, false]].filter(([, d]) => d && d.n);
  if (!sides.length) { el.innerHTML = '<p class="muted" style="margin:0">Noch kein Stressverlauf – beim nächsten Garmin-Abruf wird er geladen.</p>'; return; }
  const fmt = v => Math.round(v || 0);
  const tot = h => h[0] + h[1] + h[2];
  const vmax = Math.max(...sides.flatMap(([, d]) => d.hours.map(tot)), 1);
  const rings = [15, 30, 45, 60].filter((r, i, a) => r <= vmax + 7.5 || i === 0);
  const top = Math.max(vmax, rings[rings.length - 1]);
  const pt = (cx, cy, r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  const wedge = (cx, cy, r0, r1, a0, a1) => {
    const [x0, y0] = pt(cx, cy, r1, a0), [x1, y1] = pt(cx, cy, r1, a1), [x2, y2] = pt(cx, cy, r0, a1), [x3, y3] = pt(cx, cy, r0, a0);
    return `M${x0},${y0}A${r1},${r1} 0 0 1 ${x1},${y1}L${x2},${y2}` + (r0 > 0 ? `A${r0},${r0} 0 0 0 ${x3},${y3}` : `L${x3},${y3}`) + 'Z';
  };
  const kid = el.id || 'sr';
  el.classList.add('sunburst');
  svgChart(el, () => {
    const w = el.clientWidth || 600, stack = w < 300 && sides.length > 1;
    const R = Math.min(stack ? w / 2 - 24 : (w / sides.length) / 2 - 28, 150);
    const cellH = 2 * R + 58, H = stack ? cellH * sides.length : cellH;
    const rad = v => R * Math.sqrt(Math.min(v, top) / top);
    el.style.height = H + 'px';
    let out = `<defs><pattern id="karo-${kid}" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M6.6 0V7M0 6.6H7" stroke="rgba(24,24,24,.45)" stroke-width=".8"/></pattern></defs>`;
    sides.forEach(([name, d, isBase], si) => {
      const cx = stack ? w / 2 : w / sides.length * (si + .5), cy = (stack ? si * cellH : 0) + R + 18;
      const other = sides.find(s => s[0] !== name);
      out += rings.map(r => `<circle cx="${cx}" cy="${cy}" r="${rad(r)}" fill="none" stroke="currentColor" stroke-opacity=".28" stroke-dasharray="1.5 3"/>`
        + `<text x="${cx + 5}" y="${cy - rad(r) + 9}" class="muted" style="font-size:9px">${r}</text>`).join('');
      d.hours.forEach((h, hr) => {
        const a0 = hr / 24 * 2 * Math.PI + .02, a1 = (hr + 1) / 24 * 2 * Math.PI - .02;
        const tip = `${name} · ${hr}–${hr + 1} Uhr: ${fmt(tot(h))} min Stress (niedrig ${fmt(h[0])}, mittel ${fmt(h[1])}, hoch ${fmt(h[2])})`
          + (other ? `\n${other[0]}: ${fmt(tot(other[1].hours[hr]))} min` : '');
        let c = 0;
        h.forEach((v, k) => {
          if (v <= 0) return;
          const p = wedge(cx, cy, rad(c), rad(c + v), a0, a1);
          out += `<path d="${p}" fill="${lv[k][1]}" stroke="${T.ln}" stroke-width=".8"><title>${tip}</title></path>`
               + (isBase ? `<path d="${p}" fill="url(#karo-${kid})" pointer-events="none"/>` : '');
          c += v;
        });
      });
      [[0, '0'], [6, '6'], [12, '12'], [18, '18']].forEach(([hr, lab]) => {
        const [tx, ty] = pt(cx, cy, R + 13, hr / 24 * 2 * Math.PI);
        out += `<text x="${tx}" y="${ty + 3.5}" text-anchor="middle">${lab}</text>`;
      });
      const day = d.hours.reduce((s, h) => s + tot(h), 0);
      out += `<text x="${cx}" y="${cy + R + 34}" text-anchor="middle" style="font-weight:500">${name}</text>`
           + `<text x="${cx}" y="${cy + R + 48}" text-anchor="middle" class="muted">${(day / 60).toFixed(1).replace('.', ',')} h Stress/Tag · ${d.n} Tage</text>`;
    });
    el.innerHTML = `<svg viewBox="0 0 ${w} ${H}" height="${H}" style="color:${T.fg}" role="img" aria-label="Stress nach Uhrzeit vorher und seither">${out}</svg>`;
  });
  // Legende: Stufen mit Ø Minuten pro Tag vorher → seit, dazu die stressigste Stunde
  const col = el.closest('.cr') && el.closest('.cr').querySelector(':scope > .cr-leg');
  if (!col) return;
  const b = sh.base && sh.base.n ? sh.base : null, m = sh.med && sh.med.n ? sh.med : null;
  const sum = (d, k) => d.hours.reduce((s, h) => s + h[k], 0);
  const fh = v => (v / 60).toFixed(1).replace('.', ',');
  const val = k => b && m ? `${fh(sum(b, k))} → ${fh(sum(m, k))} h` : fh(sum(b || m, k)) + ' h';
  const big = k => b && m && Math.abs(sum(m, k) - sum(b, k)) >= 30;
  const peak = d => { const i = d.hours.map(tot).reduce((bi, v, j, a) => v > a[bi] ? j : bi, 0); return `${i}–${i + 1} Uhr`; };
  col.innerHTML = `<div class="sb-lg"><div class="lg-title">Ø h pro Tag</div>` + lv.map(([lab, fill], k) =>
    `<div class="lg-item"><i style="--k:${fill}"></i><span>${lab} ${big(k) ? `<b>${val(k)}</b>` : `<span class="muted">${val(k)}</span>`}</span></div>`).join('') + '</div>'
    + `<div class="sb-lg"><div class="lg-title">Stressigste Stunde</div><div class="lg-item"><span>${b && m ? `${peak(b)} → ${peak(m)}` : peak(b || m)}</span></div></div>`
    + (b ? `<div class="sb-lg"><div class="lg-item"><i class="karo" style="--k:transparent"></i>${BL}</div></div>` : '');
}

// ---------- Zyklus ----------
// Phasen als Flächen + Beschriftung oben; gemeinsam für „Zyklus und Medikament“ und „Sport im Zyklus“
function cyclePhaseAnn(T, C, { labels = true, today = true, extra = {} } = {}) {
  const fill = { 'Periode': hexA(PAL.pink, .22), 'Eisprung': hexA(T.fg, .14), 'vor der Periode': hexA(T.fg, .07) };
  const short = { 'Follikelphase': 'Follikel', 'Lutealphase': 'Luteal', 'vor der Periode': 'vor Periode' };
  const ann = {};
  C.phases.forEach((p, i) => {
    const now = today && p.name === C.today_phase, name = (short[p.name] || p.name) + (now ? ' · jetzt' : '');
    ann['ph' + i] = { type: 'box', xMin: p.from - .5, xMax: p.to + .5, backgroundColor: fill[p.name] || 'rgba(0,0,0,0)',
      borderWidth: now ? 2.5 : 0, borderColor: T.fg, drawTime: 'beforeDatasetsDraw',
      label: labels ? { display: c => c.chart.width > 430, content: extra[p.name] ? [name, extra[p.name]] : name, position: { x: 'center', y: 'start' },
                        color: T.fg, font: { size: 10, family: MONO } } : undefined };
  });
  if (today && C.today) ann.today = { type: 'line', xMin: C.today, xMax: C.today, borderColor: T.fg, borderWidth: 1.5, borderDash: [2, 3],
    label: lbl(T, 'heute', 'start', T.fg, T.bg) };
  return ann;
}
const cycleX = (T, C) => ({ type: 'linear', min: .5, max: C.L + .5, ...ax(T, 'x', { ticks: { autoSkip: false, maxRotation: 0,
  callback: v => v === C.L ? `Ø ${C.L} Tage` : `Tag ${v}` } }),
  afterBuildTicks: s => { s.ticks = [1, 8, 15, 22].filter(v => v < C.L - 3).concat(C.L).map(value => ({ value })); } });

// Hormone als Schema (0–10) an Zyklustag d; Eisprung an Tag O
const _gauss = (x, m, s) => Math.exp(-((x - m) ** 2) / (2 * s * s));
const oestSchema = (d, O) => +(10 * (.12 + .8 * _gauss(d, O - 1, 2.6) + .3 * _gauss(d, O + 7, 3.2))).toFixed(1);
const progSchema = (d, O) => +(10 * (.04 + .8 * _gauss(d, O + 7, 3.3))).toFixed(1);

function cycleMedChart(el, C) {
  const T = theme(el), days = [...Array(C.L).keys()].map(i => i + 1);
  const O = C.O, oest = days.map(d => oestSchema(d, O)), prog = days.map(d => progSchema(d, O));
  const S = C.series, pt = a => a.map((v, i) => ({ x: i + 1, y: v }));
  const line = (label, data, color, w, dash) => ({ label, data: pt(data), borderColor: color, borderWidth: w, borderDash: dash || [],
    pointRadius: 0, tension: .35, spanGaps: false });
  // Tage ohne Tagebucheintrag: gerade, gestrichelte Verbindung über die Lücke (eigene Linie ohne Legende)
  const gapLine = (data, color) => {
    const out = data.map(() => null), idx = data.map((v, i) => v != null ? i : -1).filter(i => i >= 0);
    idx.slice(1).forEach((b, k) => { const a = idx[k]; if (b - a < 2) return;
      for (let i = a; i <= b; i++) out[i] = +(data[a] + (data[b] - data[a]) * (i - a) / (b - a)).toFixed(2); });
    return { data: pt(out), borderColor: color, borderWidth: 1.5, borderDash: [2, 4], pointRadius: 0, tension: 0, spanGaps: false, _gap: true };
  };
  // Tage nach schlechter Nacht: Wert als leerer Punkt, zählt aber nicht in die Kurve
  const BP = C.bad_points || {}, names = { eff: 'Wirkung', side: 'Nebenwirkungen', mood: 'Stimmung', irr: 'Reizbarkeit' };
  const cols = { eff: T.main, side: PAL.pink, mood: T.fg, irr: PAL.cyan };
  const badSets = Object.keys(names).filter(k => (BP[k] || []).length).map(k => ({
    data: BP[k].map(([x, y, d]) => ({ x, y, d })), showLine: false, pointRadius: 4, pointHoverRadius: 5, pointBorderWidth: 1.5,
    borderColor: cols[k], pointBackgroundColor: T.bg, _bad: names[k] }));
  if (badSets.length) badSets.push({ label: 'nach schlechter Nacht (nicht gewertet)', data: [], legendKind: 'dot', borderColor: T.fg, showLine: false });
  return new Chart(el, {
    type: 'line',
    data: { datasets: [
      line('Wirkung', S.eff, T.main, 3),
      line('Nebenwirkungen', S.side, PAL.pink, 3),
      line('Stimmung', S.mood, T.fg, 1.5, [6, 4]),
      line('Reizbarkeit', S.irr, PAL.cyan, 2, [2, 3]),
      gapLine(S.eff, T.main), gapLine(S.side, PAL.pink), gapLine(S.mood, T.fg), gapLine(S.irr, PAL.cyan),
      { label: 'Östrogen (Schema)', data: pt(oest), borderWidth: 0, backgroundColor: hexA(PAL.cyan, .2), fill: 'origin', pointRadius: 0, tension: .4 },
      { label: 'Progesteron (Schema)', data: pt(prog), borderWidth: 0, backgroundColor: hexA(PAL.yellow, .35), fill: 'origin', pointRadius: 0, tension: .4 },
    ].map(d => d.label && d.label.includes('Schema') ? { ...d, borderColor: d.backgroundColor, legendKind: 'box' } : d).concat(badSets) },
    options: opts(T, { interaction: { mode: 'x', intersect: false }, layout: { padding: { left: 6, right: 22 } },
      plugins: { ...HL, annotation: { annotations: cyclePhaseAnn(T, C) },
        tooltip: tip(T, { filter: c => (c.datasetIndex < 4 || c.dataset._bad) && c.parsed.y != null,
          callbacks: { title: c => `Zyklustag ${c[0].parsed.x}` + (C.n[c[0].parsed.x - 1] ? ` · ${C.n[c[0].parsed.x - 1]} Tag(e)` : ''),
                       label: c => c.dataset._bad
                         ? `${c.dataset._bad} ${+c.raw.d.slice(8)}.${+c.raw.d.slice(5, 7)}.: ${c.parsed.y.toFixed(1).replace('.', ',')} (schlechte Nacht, nicht gewertet)`
                         : `${c.dataset.label}: ${c.parsed.y.toFixed(1).replace('.', ',')}` } }) },
      scales: { x: cycleX(T, C), y: ax(T, 'y', { min: 0, max: 10, ticks: { stepSize: 2 } }) } })
  });
}

const SPORT_VIVID = { Kraft: PAL.pink, Cardio: PAL.yellow, Abenteuer: PAL.cyan };
// Sport im Zyklus: je Phase ein Balken pro Sportart = Ø Form aller Einheiten in dieser Phase
function sportCycleChart(el, C, SC, labels = {}) {
  const T = theme(el), P = SC.by_phase || [];
  const sg = v => (v > 0 ? '+' : v < 0 ? '−' : '±') + Math.abs(v).toFixed(0);
  const short = { 'Follikelphase': 'Follikel', 'Lutealphase': 'Luteal', 'vor der Periode': 'vor Periode' };
  const cats = SPORT_ORDER.filter(c => P.some(p => p.cats && p.cats[c] && p.cats[c].mean != null));
  const vals = P.flatMap(p => cats.map(c => p.cats[c].mean)).filter(v => v != null);
  const lim = Math.max(10, Math.ceil((Math.max(...vals.map(Math.abs), 0) + 2) / 5) * 5);
  const i = P.findIndex(p => p.name === C.today_phase), ann = {};
  if (i >= 0) ann.now = { type: 'box', xMin: i - .48, xMax: i + .48, backgroundColor: 'rgba(0,0,0,0)', borderColor: T.fg, borderWidth: 2, drawTime: 'beforeDatasetsDraw' };
  ann.zero = { type: 'line', yMin: 0, yMax: 0, borderColor: T.fg, borderWidth: 2,
    label: { display: true, content: '0 = wie sonst', position: 'start', backgroundColor: T.fg, color: T.bg,
             font: { size: 10, family: MONO }, padding: 3, borderRadius: 0, yAdjust: -10 } };
  return new Chart(el, {
    type: 'bar',
    data: { labels: P.map(p => (short[p.name] || p.name) + (p.name === C.today_phase ? ' · jetzt' : '')),
      datasets: cats.map(c => ({ label: labels[c] || c, data: P.map(p => p.cats[c].mean), backgroundColor: SPORT_VIVID[c],
        borderColor: PAL.black, borderWidth: 1 })) },
    options: opts(T, {
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { filter: c => c.parsed.y != null,
          callbacks: { label: c => `${c.dataset.label}: Ø ${sg(c.parsed.y)}`,
                       afterLabel: c => { const p = P[c.dataIndex].cats[cats[c.datasetIndex]]; return `${p.n} Einheit(en)`; } } }) },
      scales: { x: ax(T, 'x', { ticks: { font: c => ({ family: MONO, size: 10.5, weight: P[c.index] && P[c.index].name === C.today_phase ? '700' : '400' }) } }),
                y: ax(T, 'y', { min: -lim, max: lim, ticks: { stepSize: lim > 20 ? 10 : 5, callback: sg } }) } })
  });
}

// Rebound je Zyklusphase: Anteil der Tage mit leichtem / deutlichem Rebound
function reboundCycleChart(el, C) {
  const T = theme(el), R = C.rebound, short = { 'Follikelphase': 'Follikel', 'Lutealphase': 'Luteal', 'vor der Periode': 'vor Periode' };
  const pct = (k, r) => r.n ? Math.round(100 * r[k] / r.n) : 0;
  const labels = R.map(r => (short[r.name] || r.name) + (r.name === C.today_phase ? ' · jetzt' : ''));
  const ann = {};
  const i = R.findIndex(r => r.name === C.today_phase);
  if (i >= 0) ann.now = { type: 'box', yMin: i - .48, yMax: i + .48, backgroundColor: T.band, borderColor: T.fg, borderWidth: 2, drawTime: 'beforeDatasetsDraw' };
  if (!R.some(r => r.n)) ann.empty = { type: 'label', xValue: 50, yValue: 2, content: ['noch keine', 'Rebound-Einträge'],
    color: T.fg, font: { size: 11, family: MONO } };
  return new Chart(el, {
    type: 'bar',
    data: { labels, datasets: [
      { label: 'leicht (1–4)', data: R.map(r => pct('light', r)), backgroundColor: T.main, borderColor: PAL.black, borderWidth: 1 },
      { label: 'deutlich (5–10)', data: R.map(r => pct('strong', r)), backgroundColor: PAL.pink, borderColor: PAL.black, borderWidth: 1 },
    ] },
    options: opts(T, { indexAxis: 'y',
      plugins: { ...HL, annotation: { annotations: ann },
        tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${c.parsed.x} % der Tage`,
                                       footer: c => `${R[c[0].dataIndex].n} Tag(e) mit Eintrag` } }) },
      scales: { x: ax(T, 'y', { stacked: true, min: 0, max: 100, ticks: { stepSize: 25, callback: v => v + ' %' } }),
                y: ax(T, 'x', { stacked: true, ticks: { font: c => ({ family: MONO, size: 10.5, weight: R[c.index] && R[c.index].name === C.today_phase ? '700' : '400' }) } }) } })
  });
}

// ---------- Arztbericht: Tagebuch als liegende Balken, Ø seit Start (voll) und Ø letzte Woche (Karo) ----------
function diaryBarsChart(el, rows, { max = 10 } = {}) {
  const T = theme(el);
  if (!rows.length) { el.parentElement.innerHTML = '<p class="muted" style="margin:0">Keine Einträge.</p>'; return null; }
  el.parentElement.style.height = Math.max(110, 34 + rows.reduce((h, r) => h + (r.label.length > 22 ? 40 : 30), 0)) + 'px';
  const fmt = v => v == null ? '' : v.toFixed(1).replace('.', ',');
  putLegend(el, [{ label: 'Ø seit Start', color: T.main }, { label: 'Ø letzte Woche', color: T.base, kind: 'karo' }], el.id);
  return new Chart(el, { type: 'bar',
    data: { labels: rows.map(r => r.label), datasets: [
      { label: 'Ø seit Start', data: rows.map(r => r.mean), backgroundColor: T.main, maxBarThickness: 12 },
      { label: 'Ø letzte Woche', data: rows.map(r => r.last), backgroundColor: karo(T.base), legendColor: T.base, maxBarThickness: 12 } ] },
    plugins: [{ id: 'vals', afterDatasetsDraw(ch) {
      const ctx = ch.ctx; ctx.save(); ctx.fillStyle = T.fg; ctx.font = `10px ${MONO}`; ctx.textBaseline = 'middle';
      ch.data.datasets.forEach((ds, i) => ch.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = ds.data[j]; if (v != null) ctx.fillText(fmt(v), bar.x + 4, bar.y); }));
      ctx.restore(); } }],
    options: opts(T, { indexAxis: 'y', layout: { padding: { right: 28 } },
      plugins: { legend: { display: false }, tooltip: tip(T, { callbacks: { label: c => `${c.dataset.label}: ${fmt(c.parsed.x)}` } }) },
      scales: { x: ax(T, 'y', { min: 0, max, ticks: { stepSize: 2 } }), y: ax(T, 'x', { ticks: { autoSkip: false, callback: (v, i) => wrapLabel(rows[i].label, 22) } }) } }) });
}
// Lange Beschriftungen auf mehrere Zeilen verteilen (Chart.js zeichnet Arrays als Zeilen)
function wrapLabel(text, n) {
  const out = ['']; String(text).split(' ').forEach(w => {
    if (out[out.length - 1] && (out[out.length - 1] + ' ' + w).length > n) out.push(w);
    else out[out.length - 1] = (out[out.length - 1] + ' ' + w).trim(); });
  return out;
}
