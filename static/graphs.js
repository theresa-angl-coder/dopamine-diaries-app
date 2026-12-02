// Kacheln auf Übersicht und Seite „Graphen“: zeichnet jeden vorhandenen Graphen, Antippen = groß mit Legende.
// Kacheln, die nicht auf der Seite stehen (ausgeblendet oder ausgegraut), werden einfach übersprungen.
function initGraphs(A, P, MN) {
  const S = A.series;
  const $ = id => document.getElementById(id);
  const has = id => !!$(id);
  const baseOf = k => { const r = A.table.find(t => t.key === k); return r && r.base ? r.base.mean : null; };
  const rowOf = k => A.table.find(t => t.key === k);
  const txt = (id, sel) => document.querySelector(`[data-for="${id}"] ${sel}`);
  // Erklärtexte in die (versteckten) Textspalten der Kacheln
  const TX = $('gt-texts').content;
  document.querySelectorAll('.gt [data-for]').forEach(e => { const t = TX.querySelector(`[data-t="${e.dataset.for}"]`); if (t) e.innerHTML = t.innerHTML; });
  const safe = (id, f) => { if (has(id)) try { f($(id)); } catch (e) { console.error(id, e); } };
  const I = A.intake;

  safe('g_day', el => { if (P.has_data) dayPulseChart(el, P); });
  safe('g_heart', el => heartWeeksChart(el, rowOf('resting_hr'), rowOf('hrv_night')));
  safe('g_curve', el => intakeCurveChart(el, I.curve, { med: A.med_info, curves: A.med_curves, note: txt('curve', '#g-pk-note'),
    wearOffH: I.wear_off_median != null && I.median != null ? (I.wear_off_median - I.median) / 60 : null }));
  safe('g_rebound', el => reboundDayChart(el, I, { med: A.med_info, curves: A.med_curves, note: txt('rebound', '#g-reb-note') }));
  safe('g_cycle', el => {
    const C = A.cycle, de = s => `${+s.slice(8)}.${+s.slice(5, 7)}.`;
    cycleMedChart(el, C);
    const e = txt('cycle', '#g-cyc-note');
    if (e) e.innerHTML = [`Ø Zyklus ${C.L} Tage (${C.n_cycles} Zyklen)`, `Eisprung ≈ Tag ${C.O}`,
      `Nächste Periode ≈ ${de(C.next)} (${de(C.next_from)}–${de(C.next_to)})`,
      C.n_diary_cycles ? `Tagebuch aus ${C.n_diary_cycles} ${C.n_diary_cycles === 1 ? 'Zyklus' : 'Zyklen'}` : 'Noch keine Tagebuchwerte im Zyklus',
      C.skipped_nights ? `${C.skipped_nights} Tag(e) nach schlechter Nacht als Punkt eingezeichnet, aber nicht in der Kurve` : '',
      C.last_estimated ? `Letzte Periode (${de(C.last_start)}) ist geschätzt` : '']
      .filter(Boolean).map(escX).join('<br>');
  });
  safe('g_rcycle', el => reboundCycleChart(el, A.cycle));
  if (A.cycle && A.cycle.today_phase) document.querySelectorAll(`.ph-cards [data-ph="${A.cycle.today_phase}"]`).forEach(e => e.classList.add('now'));
  safe('g_scycle', el => sportCycleChart(el, A.cycle, A.sport_cycle, { Kraft: 'Kraft', Cardio: 'Rad / Cardio', Abenteuer: 'Draußen' }));
  safe('g_rise', el => intakeRiseChart(el, I, A.meds));
  safe('g_radar', el => weekRadarChart(el, A, MN));
  safe('g_sleepw', el => sleepWeeksChart(el, A.sleep_weeks, baseOf('sleep_h')));
  safe('g_sleep', el => sleepSimpleChart(el, { S, days: 28, baseSleep: baseOf('sleep_h'), meds: A.meds }));
  safe('g_isleep', el => intakeSleepBars(el, A, 'sleep_h', baseOf('sleep_h'), { note: txt('isleep', '#g-isl-note') }));
  safe('g_sleepq', el => sleepFeltChart(el, { S, meds: A.meds }));
  safe('g_skin', el => skinTimeline(el, A, baseOf('avg_stress')));
  safe('g_stress', el => stressChart(el, A.stress, A));
  safe('g_sun', el => daySunburst(el, A.day24, MN));
  safe('g_srose', el => stressRose(el, A.stress_hours, MN));
  safe('g_cal', el => gridCalendar(el, A));
  safe('g_sidefan', el => fanChart(el, { labels: S.diary_dates, from: A.start, meds: A.meds,
    groups: [{ label: 'Nebenwirkungen', sets: A.symptom_table.filter(s => s.kind === 'side').map(s => ({ label: s.label, values: S['d_' + s.key] })) }] }));
  safe('g_siderad', el => sideWeekRadar(el, A, MN[0]));
  const grpSets = kind => A.symptom_table.filter(s => s.kind === kind && !['focus_hours', 'adhd_symptoms'].includes(s.key)).map(s => ({ label: s.label, values: S['d_' + s.key] }));
  safe('g_dfan', el => fanChart(el, { labels: S.diary_dates, meds: A.meds, from: A.start,
    groups: [{ label: 'Wirkung', sets: grpSets('effect') }, { label: 'Nebenwirkungen', sets: grpSets('side') }, { label: 'Befinden', sets: grpSets('well') }] }));
  safe('g_pair', el => sportPairedChart(el, A, 'avg_hr'));
  safe('g_work', el => {
    workHoursChart(el, { S, meds: A.meds, project: A.project_name, cycle: A.cycle });
    const since = new Date(Date.now() - 6 * 864e5).toISOString().slice(0, 10);   // Summen der letzten 7 Tage
    let t = 0, m = 0;
    S.diary_dates.forEach((d, i) => { if (d >= since) { t += S.d_focus_hours[i] || 0; m += S.d_project_hours[i] || 0; } });
    const e = txt('work', '#g-work-sum');
    if (e) e.textContent = `Letzte 7 Tage: ${t} h konzentriert drangeblieben, davon ${m} h ${A.project_name}.`;
  });

  safe('g_weight', el => {
    weightWeeksChart(el, A.weight, A.meds);
    const W = A.weight, e = txt('weight', '#g-weight-sum'), f = v => String(v).replace('.', ',').replace('-', '−');
    if (e && W) e.textContent = `Jetzt Ø ${f(W.now)} kg (Woche ab ${W.now_label}) · ggü. ${W.ref_label}: ${W.change > 0 ? '+' : ''}${f(W.change)} kg (${W.pct > 0 ? '+' : ''}${f(W.pct)} %)`;
  });

  // 14-Tage-Raster: älteste Tage ausblenden, bis die Tabelle ohne Scrollen passt (heute bleibt rechts)
  function fitHeat() {
    document.querySelectorAll('.heat-wrap').forEach(wrap => {
      if (!wrap.clientWidth) return;   // zugeklappt
      const rows = [...wrap.querySelectorAll('tr')], n = rows[0].children.length - 1, tbl = wrap.querySelector('table');
      rows.forEach(r => [...r.children].forEach(c => c.style.display = ''));
      for (let k = 1; k < n - 2 && tbl.scrollWidth > wrap.clientWidth + 1; k++) rows.forEach(r => { r.children[k].style.display = 'none'; });
    });
  }
  fitHeat(); window.addEventListener('resize', fitHeat);
  document.querySelectorAll('details').forEach(d => d.addEventListener('toggle', fitHeat));

  // Antippen: Graph groß im Fenster, mit Legende und Erklärung; beim Schließen zurück in die Kachel
  const dlg = $('gt-dlg'), slot = $('gt-slot');
  let open = null;
  function restore() {
    if (!open) return;
    const t = open, main = t.querySelector('.cr-main'); open = null;
    [...slot.childNodes].forEach(n => main.appendChild(n));
    t.querySelector(':scope > .cr-leg').innerHTML = $('gt-leg').innerHTML;
    fitHeat(); return t;
  }
  function show(t) {
    restore();
    open = t;
    dlg.dataset.theme = t.dataset.theme;
    $('gt-title').textContent = t.querySelector('h3').textContent.replace(/\s+/g, ' ').replace(/^[←\s]+|[→\s]+$/g, '');
    $('gt-leg').innerHTML = t.querySelector(':scope > .cr-leg').innerHTML;
    $('gt-txt').innerHTML = t.querySelector(':scope > .cr-txt').innerHTML;
    [...t.querySelector('.cr-main').childNodes].forEach(n => slot.appendChild(n));
    land(); dlg.showModal(); fitHeat();
  }
  // Handy hochkant: groß angezeigten Graphen quer legen (dreht man das Handy, liegt er wieder normal)
  const portrait = window.matchMedia('(max-width: 600px) and (orientation: portrait)');
  const land = () => dlg.classList.toggle('land', portrait.matches);
  portrait.addEventListener('change', land);
  dlg.addEventListener('close', () => { const t = restore(); if (t) t.focus(); });
  dlg.querySelector('.gt-x').onclick = () => dlg.close();
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
  document.querySelectorAll('.gt.cr').forEach(t => { if (t.closest('.report')) { t.removeAttribute('role'); t.removeAttribute('tabindex'); return; }
    t.addEventListener('click', e => { if (!e.target.closest('a, button')) show(t); });
    t.addEventListener('keydown', e => { if (e.target === t && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); show(t); } });
  });
}
