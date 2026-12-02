// Tagebuch. Die Fragen kommen aus den Einstellungen (Tabelle questions).
// Einträge landen zuerst im Speicher des Fensters (localStorage) und werden dann an die App übergeben –
// so geht nichts verloren, falls die App gerade neu startet.
(() => {
  const LS_DATA = 'dd_data', LS_OUT = 'dd_outbox';
  const $ = id => document.getElementById(id);
  const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } };
  const store = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const today = () => iso(new Date());
  const shift = (day, n) => { const d = new Date(day + 'T12:00:00'); d.setDate(d.getDate() + n); return iso(d); };
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const WD = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
  const fmtDay = day => { const d = new Date(day + 'T12:00:00'); return `${WD[d.getDay()]} ${day.slice(8)}.${day.slice(5, 7)}.${day.slice(0, 4)}`; };
  const LV = [[0, 'nein'], [1, 'leicht'], [2, 'deutlich']];

  let data = load(LS_DATA, null);
  let outbox = load(LS_OUT, []);
  let day = new URLSearchParams(location.search).get('date') || today();
  let dirty = false, online = null;

  // ---------- Daten zusammenführen: gespeicherter Stand + noch nicht übergebene Änderungen ----------
  const pendingDiary = d => [...outbox].reverse().find(o => o.kind === 'diary' && o.data.date === d);
  function entryFor(d) {
    const p = pendingDiary(d);
    if (p) return p.data;
    return (data && data.entries[d]) || null;
  }
  function activitiesFor(d) {
    let list = ((data && data.activities[d]) || []).map(a => ({ ...a }));
    const deleted = new Set(outbox.filter(o => o.kind === 'activity_delete').map(o => o.data.id));
    outbox.filter(o => o.kind === 'activity_add' && o.data.date === d && !list.some(a => a.id === o.data.id))
      .forEach(o => list.push({ ...o.data, source: 'manual', cat_label: (data && data.sport_labels[o.data.cat]) || o.data.cat,
                                rpe: o.data.rpe, palpitations: o.data.palp, dizziness: o.data.dizzy, pending: true }));
    list = list.filter(a => !deleted.has(a.id));
    const fb = (entryFor(d) || {}).feedback || {};
    return list.map(a => fb[a.id] ? { ...a, rpe: fb[a.id].rpe, palpitations: fb[a.id].palp, dizziness: fb[a.id].dizzy, feel: fb[a.id].feel, fb_notes: fb[a.id].notes } : a);
  }
  // Präparate an einem Tag (wie db.active_meds): je Name die neueste Zeile bis zu diesem Tag, ohne abgesetzte.
  // Hauptmedikament zuerst: Stimulans vor anderen, dann das am längsten laufende.
  function medsFor(d) {
    const first = {}, latest = {};
    ((data && data.meds) || []).forEach(m => { if (m.date <= d) { first[m.name] = first[m.name] || m.date; latest[m.name] = m; } });
    return Object.values(latest).filter(m => !m.end || m.end >= d)
      .sort((a, b) => (b.stim - a.stim) || first[a.name].localeCompare(first[b.name]) || a.id - b.id);
  }
  const pastEntries = d => {
    const days = new Set([...Object.keys((data && data.entries) || {}), ...outbox.filter(o => o.kind === 'diary').map(o => o.data.date)]);
    return [...days].filter(x => x < d).sort().reverse().map(entryFor).filter(Boolean);
  };
  const lastMedTime = d => pastEntries(d).find(e => e.med_time)?.med_time || '';
  const lastExtraTime = (d, name) => pastEntries(d).map(e => (e.extra_meds || {})[name]).find(x => x && x.time)?.time || '';

  // ---------- Formular-Bausteine ----------
  const slider = (key, label, v, lo, hi, note) => `
    <div class="row ${v == null ? 'unset' : ''}" data-key="${key}">
      <label>${esc(label)}</label>
      <input type="range" min="0" max="10" step="1" value="${v ?? 0}" style="--v:${v ?? 0}" aria-label="${esc(label)}">
      <output>${v ?? '–'}</output>
      <input type="hidden" name="${key}" value="${v ?? ''}">
      <a href="#" class="clear small muted" title="Wert leeren">✕</a>
      ${lo ? `<div class="scale-hint"><span>${esc(lo)}</span><span>${esc(hi || '')}</span></div>` : ''}
    </div>${note ? `<p class="muted small" style="margin:0 0 6px">${esc(note)}</p>` : ''}`;
  const qSlider = (q, v) => slider(q.key, q.label, v(q.key), q.hint_lo, q.hint_hi, q.note);
  const chips = (name, label, opts, v) => `
    <div class="row" style="grid-template-columns: 210px 1fr">
      <label>${esc(label)}</label>
      <div class="chips">${opts.map(([val, t]) =>
        `<label><input type="radio" name="${name}" value="${val}" ${v === val ? 'checked' : ''}><span>${t}</span></label>`).join('')}</div>
    </div>`;
  const RPE = [...Array(10).keys()].map(i => [i + 1, String(i + 1)]);

  function render() {
    const e = entryFor(day);
    const isNew = !e;
    const ms = medsFor(day), med = ms[0] || null;
    const v = k => (isNew ? null : (e[k] ?? null));
    const Q = data && data.questions;
    $('title').textContent = day === today() ? 'Tagebuch heute' : 'Tagebuch ' + fmtDay(day);
    $('pick').value = day; $('pick').max = today();
    $('next').style.visibility = day < today() ? 'visible' : 'hidden';
    history.replaceState(null, '', day === today() ? location.pathname : `?date=${day}`);
    if (!Q) { $('diary-form').innerHTML = '<p class="muted">Lädt …</p>'; return; }
    const of = (kind, scale = 'scale10') => Q.filter(q => q.kind === kind && q.scale === scale);
    const qAdhd = Q.find(q => q.key === 'adhd_symptoms'), qReb = Q.find(q => q.key === 'rebound');

    const taken = isNew ? !!med : !!e.med_taken;
    const medTime = isNew ? lastMedTime(day) : (e.med_time || '');
    const unsure = !isNew && e.wear_off_time === 'unklar';
    const acts = activitiesFor(day);
    $('diary-form').innerHTML = `
      <section class="part"><h2>Medikament</h2>
      <div style="display:flex; gap:16px; flex-wrap:wrap; align-items:center; margin-bottom:12px">
        <label><input type="checkbox" name="med_taken" ${taken ? 'checked' : ''}> eingenommen</label>
        <label>Uhrzeit <input type="time" name="med_time" value="${esc(medTime)}"></label>
        <span class="muted">${med ? esc(med.name + ' ' + med.dose) : 'kein Medikament eingetragen'}</span>
      </div>
      ${ms.slice(1).map((m, i) => { const x = isNew ? null : (e.extra_meds || {})[m.name];
        return `<div class="xmed" data-name="${esc(m.name)}" style="display:flex; gap:16px; flex-wrap:wrap; align-items:center; margin-bottom:12px">
        <label><input type="checkbox" name="xm_taken_${i}" ${(x ? x.taken : true) ? 'checked' : ''}> eingenommen</label>
        <label>Uhrzeit <input type="time" name="xm_time_${i}" value="${esc(x ? (x.time || '') : lastExtraTime(day, m.name))}"></label>
        <span class="muted">${esc(m.name + ' ' + m.dose)}</span>
      </div>`; }).join('')}

      </section><section class="part"><h2>Wirkung</h2><p class="muted small" style="margin:-10px 0 16px">0 = gar nicht, 10 = sehr gut</p>
      ${of('effect').filter(q => q !== qAdhd).map(q => qSlider(q, v)).join('')}
      <div class="row" style="grid-template-columns: 210px 1fr">
        <label for="f-focus">Wie viele Stunden konzentriert drangeblieben?</label>
        <div class="pair-inputs">
          <input type="number" id="f-focus" name="focus_hours" min="0" max="16" step="0.5" style="width:90px" value="${v('focus_hours') ?? ''}">
          <label>davon für ${data.project_name === 'Projekt' ? 'das Projekt' : esc(data.project_name)} <input type="number" name="project_hours" min="0" max="16" step="0.5" style="width:90px" value="${v('project_hours') ?? ''}"></label>
        </div>
      </div>
      ${qAdhd ? qSlider(qAdhd, v) : ''}
      <div class="row" style="grid-template-columns: 210px 1fr">
        <label>Wirkung ließ spürbar nach um</label>
        <div style="display:flex; gap:14px; align-items:center; flex-wrap:wrap">
          <input type="time" name="wear_off_time" value="${unsure ? '' : esc(v('wear_off_time') || '')}" ${unsure ? 'disabled' : ''}>
          <label><input type="checkbox" name="wear_off_unsure" ${unsure ? 'checked' : ''}> kann ich nicht einschätzen</label>
        </div>
      </div>
      ${qReb ? qSlider({ ...qReb, label: 'Rebound danach' }, v) : ''}
      <div class="banner ${v('sick') ? 'warn' : 'info'}" style="margin:12px 0 4px; padding:8px 12px">
        <label><input type="checkbox" name="sick" ${v('sick') ? 'checked' : ''}> <b>Heute krank</b>
          <span class="muted small">wird bei Uhrwerten ausgenommen</span></label>
      </div>
      <div class="banner ${v('bad_night') ? 'warn' : 'info'}" style="margin:4px 0; padding:8px 12px">
        <label><input type="checkbox" name="bad_night" ${v('bad_night') ? 'checked' : ''}> <b>Schlechte Nacht</b>
          <span class="muted small">Tag nicht einberechnen</span></label>
      </div>

      </section><section class="part"><h2>Nebenwirkungen</h2><p class="muted small" style="margin:-10px 0 16px">0 = keine, 10 = sehr stark</p>
      ${of('side').filter(q => q !== qReb).map(q => qSlider(q, v)).join('')}
      ${of('side', 'level3').map(q => chips(q.key, q.label, LV, v(q.key))).join('')}

      </section><section class="part" id="sport"><h2>Sport</h2>
      ${acts.length ? acts.map(a => `
        <div class="act" data-id="${esc(a.id)}" style="margin-bottom:28px">
          <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap">
            <b>${esc(a.time || '')} · ${esc(a.name || a.cat_label)}</b>
            <span class="muted small">${esc(a.cat_label || '')}${a.source === 'manual' ? ' · manuell' : ''}${a.pending ? ' · wartet' : ''}</span>
          </div>
          <div class="small" style="margin:4px 0 8px">${a.minutes ?? '–'} Min. · Ø Puls <b>${a.avg_hr ? Math.round(a.avg_hr) : '–'}</b> ·
            Max. <b>${a.max_hr ? Math.round(a.max_hr) : '–'}</b>${a.hr_from_day ? ' <span class="muted">(Uhr-Tagesmessung)</span>' : ''}
            ${a.rpe_garmin ? ` · RPE laut Uhr <b>${Math.round(a.rpe_garmin)}</b>` : ''}</div>
          ${a.rpe_garmin ? '' : chips('rpe', 'Anstrengung (RPE 1–10)', RPE, a.rpe ?? null)}
          ${a.cat === 'Kraft' ? chips('feel', 'Kraft im Vergleich zu sonst', [[1, 'stärker'], [0, 'normal'], [-1, 'schwächer']], a.feel ?? null) : ''}
          ${chips('palp', 'Ungewöhnliches Herzklopfen', LV, a.palpitations ?? null)}
          ${chips('dizzy', 'Schwindel / Benommenheit', LV, a.dizziness ?? null)}
          <div class="row" style="grid-template-columns: 210px 1fr"><label>Notiz</label>
            <input type="text" name="notes" value="${esc(a.fb_notes || '')}" placeholder="optional"></div>
          ${a.source === 'manual' ? `<button type="button" class="btn secondary small del-act">Eintrag löschen</button>` : ''}
        </div>`).join('') : '<p class="muted small" style="margin-top:0">Keine Einheit von der Uhr.</p>'}

      </section><section class="part"><h2>Befinden</h2><p class="muted small" style="margin:-10px 0 16px">0 = sehr schlecht, 10 = sehr gut</p>
      ${of('well').map(q => qSlider(q, v)).join('')}
      ${of('well', 'level3').concat(of('effect', 'level3')).map(q => chips(q.key, q.label, LV, v(q.key))).join('')}
      ${data.track_cycle ? `<div class="row" style="grid-template-columns: 210px 1fr">
        <label>Periode</label>
        <div><label><input type="checkbox" name="menses" ${v('menses') ? 'checked' : ''}> ja</label></div>
      </div>` : ''}
      ${data.track_weight ? `<div class="row" style="grid-template-columns: 210px 1fr">
        <label>Gewicht</label>
        <div><input type="number" name="weight_kg" min="20" max="400" step="0.1" inputmode="decimal" value="${v('weight_kg') ?? ''}" placeholder="kg" style="width:100px"> kg</div>
      </div>` : ''}

      </section><section class="part"><h2>Einflüsse</h2>
      ${chips('caffeine', 'Koffein (Tassen)', [[0, '0'], [1, '1'], [2, '2'], [3, '3'], [4, '4+']], v('caffeine'))}
      ${chips('alcohol', 'Alkohol', [[0, 'keiner'], [1, 'wenig'], [2, 'mehr']], v('alcohol'))}
      ${chips('cannabis', 'Cannabis', [[0, 'nein'], [1, 'wenig'], [2, 'mehr']], v('cannabis'))}

      </section><section class="part"><h2>Notizen</h2>
      <textarea name="notes" placeholder="z. B. Herzrasen beim Treppensteigen">${esc(v('notes') || '')}</textarea>
      <p style="margin-bottom:0"><button class="btn" type="submit">Speichern</button></p></section>`;

    // Sportkarten: Radio-Namen eindeutig machen
    document.querySelectorAll('.act').forEach(card => card.querySelectorAll('[name]').forEach(el => el.name = 'act__' + card.dataset.id + '__' + el.name));
    wire();

    $('add-form').innerHTML = `
      <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:end">
        <label>Art<br><select name="cat" required>${Object.entries(data.sport_labels).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select></label>
        <label>Bezeichnung<br><input type="text" name="name" placeholder="z. B. Skitour"></label>
        <label>Start<br><input type="time" name="time" required></label>
        <label>Dauer (Min.)<br><input type="number" name="minutes" min="1" required style="width:90px"></label>
        <label>Ø Puls<br><input type="number" name="avg_hr" min="30" max="230" style="width:80px" placeholder="Uhr"></label>
        <label>Max. Puls<br><input type="number" name="max_hr" min="30" max="230" style="width:80px" placeholder="Uhr"></label>
      </div>
      ${chips('rpe', 'Anstrengung (RPE 1–10)', RPE, null)}
      ${chips('palp', 'Ungewöhnliches Herzklopfen', LV, null)}
      ${chips('dizzy', 'Schwindel / Benommenheit', LV, null)}
      <p class="muted small">Puls leer = wird aus der Uhr-Tagesmessung übernommen.</p>
      <button class="btn">Hinzufügen</button>`;

    const g = data.garmin[day];
    $('garmin').innerHTML = g ? `Uhr: Ruhepuls ${g.resting_hr ?? '–'} · ${g.hrv_label || 'HRV'} ${g.hrv ?? '–'} ms · Schlaf ${g.sleep_h ?? '–'} h ${g.stress != null ? ' · Ø Stress ' + g.stress : ''}` : '';
    dirty = false;
  }

  function wire() {
    const form = $('diary-form');
    form.querySelectorAll('.row[data-key]').forEach(row => {
      const input = row.querySelector('input[type=range]'), out = row.querySelector('output'), hidden = row.querySelector('input[type=hidden]');
      const set = () => { row.classList.remove('unset'); input.style.setProperty('--v', input.value); out.textContent = input.value; hidden.value = input.value; dirty = true; };
      input.addEventListener('input', set); input.addEventListener('pointerdown', set);
      row.querySelector('.clear').addEventListener('click', ev => { ev.preventDefault(); row.classList.add('unset'); out.textContent = '–'; hidden.value = ''; dirty = true; });
    });
    form.addEventListener('input', () => dirty = true);
    const wu = form.querySelector('[name=wear_off_unsure]'), wt = form.querySelector('[name=wear_off_time]');
    wu.addEventListener('change', () => { wt.disabled = wu.checked; if (wu.checked) wt.value = ''; });
    form.querySelectorAll('.del-act').forEach(b => b.addEventListener('click', () => {
      if (!confirm('Manuellen Eintrag löschen?')) return;
      const id = b.closest('.act').dataset.id;
      const wasPending = outbox.some(o => o.kind === 'activity_add' && o.data.id === id);
      outbox = outbox.filter(o => !(o.kind === 'activity_add' && o.data.id === id));
      if (!wasPending) queue('activity_delete', { id });
      persist(); render(); flush();
    }));
  }

  // ---------- Speichern & Übertragen ----------
  const opId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  function queue(kind, d) { outbox.push({ op_id: opId(), kind, data: d }); }
  function persist() { store(LS_OUT, outbox); }

  function collect() {
    const fd = new FormData($('diary-form'));
    const d = { date: day, med_taken: fd.get('med_taken') ? 1 : 0, med_time: fd.get('med_time') || null,
                wear_off_time: fd.get('wear_off_unsure') ? 'unklar' : (fd.get('wear_off_time') || null),
                focus_hours: fd.get('focus_hours') || null, project_hours: fd.get('project_hours') || null, sick: fd.get('sick') ? 1 : 0, bad_night: fd.get('bad_night') ? 1 : 0,
                notes: fd.get('notes') || '', feedback: {} };
    if (data.track_cycle) d.menses = fd.get('menses') ? 1 : 0;
    if (data.track_weight) d.weight_kg = fd.get('weight_kg') || null;
    const xm = document.querySelectorAll('.xmed');
    if (xm.length) d.extra_meds = Object.fromEntries([...xm].map((el, i) =>
      [el.dataset.name, { taken: fd.get('xm_taken_' + i) ? 1 : 0, time: fd.get('xm_time_' + i) || null }]));
    const ints = data.questions.map(q => q.key).concat(['caffeine', 'alcohol', 'cannabis']);
    ints.forEach(k => { const x = fd.get(k); d[k] = x === null || x === '' ? null : parseInt(x, 10); });
    document.querySelectorAll('.act').forEach(card => {
      const id = card.dataset.id, g = n => fd.get(`act__${id}__${n}`);
      const num = n => (g(n) === null || g(n) === '' ? null : parseInt(g(n), 10));
      d.feedback[id] = { rpe: num('rpe'), palp: num('palp'), dizzy: num('dizzy'), feel: num('feel'), notes: g('notes') || '' };
    });
    return d;
  }

  $('diary-form').addEventListener('submit', ev => {
    ev.preventDefault();
    const d = collect();
    outbox = outbox.filter(o => !(o.kind === 'diary' && o.data.date === day));  // nur der neueste Stand pro Tag
    queue('diary', d); persist();
    showSaved('Gespeichert.');
    dirty = false; render(); flush();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  $('add-form').addEventListener('submit', ev => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const n = k => (fd.get(k) === null || fd.get(k) === '' ? null : parseInt(fd.get(k), 10));
    queue('activity_add', { id: 'manual-' + opId(), date: day, cat: fd.get('cat'), name: fd.get('name') || '', time: fd.get('time'),
                            minutes: n('minutes'), avg_hr: n('avg_hr'), max_hr: n('max_hr'), rpe: n('rpe'), palp: n('palp'), dizzy: n('dizzy') });
    persist(); $('add-box').open = false; render(); flush();
    showSaved('Einheit hinzugefügt.');
  });

  function showSaved(msg) { const b = $('saved'); b.textContent = msg; b.style.display = ''; clearTimeout(showSaved.t); showSaved.t = setTimeout(() => b.style.display = 'none', 4000); }

  function status() {
    const n = outbox.length;
    let t;
    if (online === false) t = n ? `⏳ ${n} ${n === 1 ? 'Änderung wartet' : 'Änderungen warten'} – wird gleich gespeichert` : '';
    else if (n) t = '⏳ Speichere …';
    else t = '';
    $('sync').innerHTML = t;
  }

  async function api(url, opts) {
    // Zeitlimit, damit eine hängende Anfrage nicht ewig blockiert
    const ctl = new AbortController(); const timer = setTimeout(() => ctl.abort(), 8000);
    let r;
    try { r = await fetch(url, { credentials: 'same-origin', cache: 'no-store', signal: ctl.signal, ...opts }); }
    finally { clearTimeout(timer); }
    if (!r.ok || !(r.headers.get('content-type') || '').includes('json')) throw new Error('http ' + r.status);
    return r.json();
  }

  let flushing = false, flushAgain = false;
  async function flush() {
    // Läuft schon eine Übertragung, direkt danach noch einmal übertragen (sonst wartet eine neue Änderung bis zu 30 s)
    if (flushing) { flushAgain = true; return; }
    flushing = true;
    try {
      if (outbox.length) {
        const res = await api('/api/sync', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ops: outbox }) });
        const done = new Set(res.done);
        outbox = outbox.filter(o => !done.has(o.op_id)); persist();
      }
      const fresh = await api('/api/diary');
      data = fresh; store(LS_DATA, data); online = true;
      if (!dirty) render();
    } catch (e) {
      online = false;
    } finally {
      flushing = false; status();
      if (flushAgain) { flushAgain = false; if (online && outbox.length) setTimeout(flush, 0); }
    }
  }

  // ---------- Navigation ----------
  const go = d => { if (dirty && !confirm('Ungespeicherte Änderungen verwerfen?')) return; day = d; render(); };
  $('prev').onclick = () => go(shift(day, -1));
  $('next').onclick = () => go(shift(day, 1));
  $('pick').onchange = e => e.target.value && go(e.target.value);
  document.addEventListener('visibilitychange', () => document.visibilityState === 'visible' && flush());
  setInterval(() => (outbox.length || online === false) && flush(), 30000);

  render(); status(); flush();
})();
