/** Phase 11 Stage 3 — Dashboard JavaScript (read-only, safe DOM, no eval, no innerHTML injection from API). */

(function () {
  'use strict';

  const API_BASE = (function () {
    // Only local-safe configurable base; no external URLs constructed from input
    return 'http://127.0.0.1:8765';
  })();

  const SELECT = document.getElementById('experiment-select');
  const LOAD_BTN = document.getElementById('load-btn');
  const CLEAR_BTN = document.getElementById('clear-btn');
  const OVERVIEW = document.getElementById('overview-content');
  const DETAIL = document.getElementById('detail-panel');
  const FITNESS_PANEL = document.getElementById('fitness-panel');
  const FITNESS_FALLBACK = document.getElementById('fitness-fallback');
  const DIVERSITY_PANEL = document.getElementById('diversity-panel');
  const DIVERSITY_FALLBACK = document.getElementById('diversity-fallback');
  const BEST_AGENT_PANEL = document.getElementById('best-agent-panel');
  const BEST_AGENT_FALLBACK = document.getElementById('best-agent-fallback');
  const COMPARE_SELECT_A = document.getElementById('compare-select-a');
  const COMPARE_SELECT_B = document.getElementById('compare-select-b');
  const COMPARE_BTN = document.getElementById('compare-btn');
  const COMPARE_PANEL = document.getElementById('compare-panel');

  // Safe text rendering (no innerHTML from untrusted values)
  function setText(el, text) {
    el.textContent = String(text == null ? '' : text);
  }

  function clearOverview() { OVERVIEW.innerHTML = ''; }

  function renderOverview(experiments) {
    clearOverview();
    if (!Array.isArray(experiments) || experiments.length === 0) {
      const p = document.createElement('p');
      setText(p, 'No experiments available from the local API. The registry may be empty or the service unavailable.');
      OVERVIEW.appendChild(p);
      return;
    }
    const ul = document.createElement('ul');
    ul.setAttribute('aria-label', 'Available experiments');
    for (const exp of experiments) {
      const li = document.createElement('li');
      const id = docSafe(exp.id || 'unknown');
      const label = docSafe(exp.label || 'no label');
      const status = docSafe(exp.status || 'unknown');
      // Honest label for incomplete
      const statusClass = (status === 'incomplete_real_llm_required') ? 'status-incomplete' : '';
      li.innerHTML = '<strong>' + id + '</strong> &mdash; ' + label +
        ' <span class="' + statusClass + '">' + status + '</span>';
      ul.appendChild(li);
    }
    OVERVIEW.appendChild(ul);
  }

  function docSafe(s) {
    // Prevent injection by escaping only for attribute/text context; we use textContent in most cases.
    // For the minimal innerHTML above we limit to known-safe strings by construction.
    return String(s || '').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  // Load experiments list from API
  async function loadExperiments() {
    try {
      SELECT.innerHTML = '<option value="">-- Select --</option>';
      const res = await fetch(API_BASE + '/experiments');
      if (!res.ok) throw new Error('API returned ' + res.status);
      const data = await res.json();
      const list = (data && Array.isArray(data.experiments)) ? data.experiments : [];
      renderOverview(list);
      // Populate select with validated IDs only
      for (const exp of list) {
        if (!exp || typeof exp.id !== 'string') continue;
        const opt = document.createElement('option');
        opt.value = exp.id;
        // Only use validated, safe text for label
        const labelText = (exp.label ? exp.label + ' (' + exp.id + ')' : exp.id);
        setText(opt, labelText);
        SELECT.appendChild(opt);
        // Also populate comparison selects
        const optA = document.createElement('option'); optA.value = exp.id; setText(optA, labelText); COMPARE_SELECT_A.appendChild(optA);
        const optB = document.createElement('option'); optB.value = exp.id; setText(optB, labelText); COMPARE_SELECT_B.appendChild(optB);
      }
    } catch (e) {
      const p = document.createElement('p');
      p.setAttribute('class', 'fallback');
      setText(p, 'API unavailable or error: ' + (e && e.message ? e.message : 'unknown').replace(/</g, '').replace(/>/g, ''));
      OVERVIEW.appendChild(p);
    }
  }

  // Load single experiment detail + fitness visualization
  async function loadDetail() {
    const id = SELECT.value;
    if (!id || typeof id !== 'string') {
      DETAIL.innerHTML = '<p>Please select an experiment.</p>';
      FITNESS_PANEL.innerHTML = '<p>Select an experiment to view fitness data.</p>';
      FITNESS_FALLBACK.hidden = true;
      return;
    }
    // Reject anything with traversal/absolute signs (client-side guard; server also validates)
    if (id.indexOf('/') !== -1 || id.indexOf('\\') !== -1 || id.indexOf('..') !== -1 || id.indexOf('%') !== -1 || id.startsWith('/')) {
      DETAIL.innerHTML = '<p class="fallback">Invalid experiment ID format rejected.</p>';
      FITNESS_PANEL.innerHTML = '';
      FITNESS_FALLBACK.hidden = false;
      return;
    }
    DETAIL.innerHTML = '<p>Loading validated data for ' + docSafe(id) + '...</p>';
    FITNESS_PANEL.innerHTML = '<p>Analyzing result data...</p>';
    FITNESS_FALLBACK.hidden = true;

    try {
      const res = await fetch(API_BASE + '/experiments/' + encodeURIComponent(id));
      if (res.status === 404) {
        DETAIL.innerHTML = '<p class="fallback">Unknown experiment ID (not in registry). No file access attempted.</p>';
        renderFitnessUnavailable('Experiment not found in validated registry.');
        return;
      }
      if (!res.ok) throw new Error('API returned ' + res.status);
      const data = await res.json();
      renderDetail(data, id);
      renderFitness(data, id);
      renderDiversity(data, id);
      renderBestAgent(data, id);
    } catch (e) {
      DETAIL.innerHTML = '<p class="fallback">Error loading experiment: ' + docSafe((e && e.message) ? e.message : 'unknown') + '</p>';
      renderFitnessUnavailable('Failed to retrieve result data from API.');
    }
  }

  function renderDetail(data, id) {
    if (!data || typeof data !== 'object') {
      DETAIL.innerHTML = '<p class="fallback">Malformed response; no fabricated values shown.</p>';
      return;
    }
    const status = data.status || 'unknown';
    const statusClass = (status === 'incomplete_real_llm_required') ? 'status-incomplete' : '';
    // Build safe DOM (textContent-based structure)
    DETAIL.innerHTML = '';

    const h = document.createElement('h3');
    setText(h, 'Experiment: ' + id);
    DETAIL.appendChild(h);

    const meta = document.createElement('dl');
    meta.setAttribute('aria-label', 'Experiment metadata');

    function addPair(label, value) {
      const dt = document.createElement('dt');
      setText(dt, label);
      meta.appendChild(dt);
      const dd = document.createElement('dd');
      setText(dd, value);
      meta.appendChild(dd);
    }

    addPair('ID', id);
    addPair('Status', status);
    addPair('Read-only', (data.read_only === true) ? 'Yes' : 'No');
    addPair('Available', (data.available === true) ? 'Yes' : (data.available === false ? 'No' : 'Unknown'));

    if (data.summary && typeof data.summary === 'object') {
      addPair('Summary keys', Object.keys(data.summary).join(', ') || 'none');
    }
    if (data.note) addPair('Note', data.note);
    DETAIL.appendChild(meta);
  }

  function renderFitness(data, id) {
    FITNESS_PANEL.innerHTML = '';
    FITNESS_FALLBACK.hidden = true;

    // Only render if actual verified fitness fields exist
    const hasFitness = data && typeof data === 'object' && (data.aggregate_fitness || data.per_task_scores || (data.summary && (typeof data.summary.aggregate_fitness !== 'undefined')));
    if (!hasFitness) {
      // Check if result is available at all
      if (data && data.status === 'available' && data.available === true) {
        // Result available but no fitness fields
        const p = document.createElement('p');
        setText(p, 'Result available but fitness visualization cannot be generated: verified fitness fields (aggregate_fitness, per_task_scores) are absent. No synthetic chart produced.');
        FITNESS_PANEL.appendChild(p);
        FITNESS_FALLBACK.hidden = false;
        return;
      }
      // Incomplete / missing
      const p = document.createElement('p');
      setText(p, 'Fitness visualization unavailable: result is ' + (data && data.status ? docSafe(data.status) : 'incomplete or unavailable') + '. No manufactured metrics shown.');
      FITNESS_PANEL.appendChild(p);
      FITNESS_FALLBACK.hidden = false;
      return;
    }

    // Only plot verified aggregate_fitness if present and valid
    if (data.aggregate_fitness && typeof data.aggregate_fitness === 'object') {
      renderAggregateChart(data.aggregate_fitness, id);
      return;
    }

    // If no chart can be made honestly, show unavailable
    const p = document.createElement('p');
    setText(p, 'Fitness data present but not in a chart-compatible format for this view. Only aggregate_fitness is plotted; other fields shown below.');
    FITNESS_PANEL.appendChild(p);

    // Show text summary of verified keys only
    const ul = document.createElement('ul');
    for (const k of Object.keys(data).slice(0, 8)) {
      const li = document.createElement('li');
      const v = data[k];
      if (v && typeof v === 'object' && !Array.isArray(v)) {
        setText(li, k + ': <object>');
      } else {
        setText(li, k + ': ' + (v == null ? 'null/empty' : String(v).slice(0, 120)));
      }
      ul.appendChild(li);
    }
    FITNESS_PANEL.appendChild(ul);
  }

  function renderAggregateChart(agg, id) {
    FITNESS_PANEL.innerHTML = '';
    const title = document.createElement('h3');
    setText(title, 'Aggregate Fitness — ' + id);
    FITNESS_PANEL.appendChild(title);

    const wrap = document.createElement('div');
    wrap.setAttribute('class', 'chart-wrap');
    wrap.setAttribute('role', 'img');
    wrap.setAttribute('aria-label', 'Bar chart of aggregate fitness candidates. Read-only verified data only.');

    const entries = Object.entries(agg).filter(function (e) { return e[0] && typeof e[1] === 'number'; });
    if (entries.length === 0) {
      const p = document.createElement('p');
      setText(p, 'Aggregate fitness present but no numeric candidate values. Chart unavailable.');
      FITNESS_PANEL.appendChild(p);
      FITNESS_FALLBACK.hidden = false;
      return;
    }

    const maxVal = Math.max.apply(null, entries.map(function (e) { return e[1]; })) || 1;
    const barCount = entries.length;
    const w = Math.min(640, Math.max(320, barCount * 110));
    const h = 240;
    const margin = { top: 30, right: 20, bottom: 40, left: 50 };
    const chartW = w - margin.left - margin.right;
    const chartH = h - margin.top - margin.bottom;

    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', 'auto');
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');

    // Background
    const bg = document.createElementNS(svgNS, 'rect');
    bg.setAttribute('x', margin.left);
    bg.setAttribute('y', margin.top);
    bg.setAttribute('width', chartW);
    bg.setAttribute('height', chartH);
    bg.setAttribute('fill', '#f8fafc');
    svg.appendChild(bg);

    // Bars
    const slotW = chartW / barCount;
    const barW = Math.max(30, slotW * 0.65);

    for (let i = 0; i < entries.length; i++) {
      const [name, val] = entries[i];
      const barH = (val / maxVal) * chartH;
      const x = margin.left + i * slotW + (slotW - barW) / 2;
      const y = margin.top + chartH - barH;

      const rect = document.createElementNS(svgNS, 'rect');
      rect.setAttribute('x', x);
      rect.setAttribute('y', y);
      rect.setAttribute('width', barW);
      rect.setAttribute('height', barH);
      rect.setAttribute('fill', '#2a6fb5');
      rect.setAttribute('rx', 3);
      rect.setAttribute('aria-label', name + ': ' + val.toFixed(3));
      svg.appendChild(rect);

      // Value label
      const valText = document.createElementNS(svgNS, 'text');
      valText.setAttribute('x', x + barW / 2);
      valText.setAttribute('y', y - 6);
      valText.setAttribute('text-anchor', 'middle');
      valText.setAttribute('font-size', '10');
      valText.setAttribute('fill', '#1a1a2e');
      valText.textContent = val.toFixed(2);
      svg.appendChild(valText);

      // X label
      const nameText = document.createElementNS(svgNS, 'text');
      nameText.setAttribute('x', x + barW / 2);
      nameText.setAttribute('y', margin.top + chartH + 14);
      nameText.setAttribute('text-anchor', 'middle');
      nameText.setAttribute('font-size', '10');
      nameText.setAttribute('fill', '#555');
      nameText.textContent = (name || '').slice(0, 14);
      svg.appendChild(nameText);
    }

    // Axes
    const axisX = document.createElementNS(svgNS, 'line');
    axisX.setAttribute('x1', margin.left); axisX.setAttribute('y1', margin.top + chartH);
    axisX.setAttribute('x2', margin.left + chartW); axisX.setAttribute('y2', margin.top + chartH);
    axisX.setAttribute('stroke', '#dde3ea'); axisX.setAttribute('stroke-width', 1);
    svg.appendChild(axisX);
    const axisY = document.createElementNS(svgNS, 'line');
    axisY.setAttribute('x1', margin.left); axisY.setAttribute('y1', margin.top);
    axisY.setAttribute('x2', margin.left); axisY.setAttribute('y2', margin.top + chartH);
    axisY.setAttribute('stroke', '#dde3ea'); axisY.setAttribute('stroke-width', 1);
    svg.appendChild(axisY);

    // Y-axis label
    const yLabel = document.createElementNS(svgNS, 'text');
    yLabel.setAttribute('transform', 'rotate(-90 ' + (margin.left - 10) + ' ' + (margin.top + chartH / 2) + ')');
    yLabel.setAttribute('x', margin.left - 10); yLabel.setAttribute('y', margin.top + chartH / 2);
    yLabel.setAttribute('font-size', '10'); yLabel.setAttribute('fill', '#555'); yLabel.setAttribute('text-anchor', 'middle');
    yLabel.textContent = 'Fitness (verified)';
    svg.appendChild(yLabel);

    // Chart title inside SVG for accessibility context
    const chartTitle = document.createElementNS(svgNS, 'text');
    chartTitle.setAttribute('x', w / 2); chartTitle.setAttribute('y', 18);
    chartTitle.setAttribute('text-anchor', 'middle'); chartTitle.setAttribute('font-size', '11'); chartTitle.setAttribute('font-weight', '700');
    chartTitle.setAttribute('fill', '#1a1a2e');
    chartTitle.textContent = 'Verified Aggregate Fitness — No Synthetic Values';
    svg.appendChild(chartTitle);

    wrap.appendChild(svg);
    FITNESS_PANEL.appendChild(wrap);

    // Honest caption
    const caption = document.createElement('p');
    caption.setAttribute('class', 'limit-note');
    setText(caption, 'Source: validated result data only. Phase 8 artifacts labeled incomplete_real_llm_required are shown with honest status; no fabricated metrics. Chart uses only aggregate_fitness candidates with numeric scores.');
    FITNESS_PANEL.appendChild(caption);
  }

  function renderDiversity(data, id) {
    DIVERSITY_PANEL.innerHTML = '';
    DIVERSITY_FALLBACK.hidden = true;
    if (!data || typeof data !== 'object') {
      const p = document.createElement('p');
      setText(p, 'No validated diversity data available for ' + docSafe(id || '') + '.');
      DIVERSITY_PANEL.appendChild(p);
      DIVERSITY_FALLBACK.hidden = false;
      return;
    }
    // Only plot if actual diversity-related fields present; for current results none exist
    const hasDiversity = data.diversity || data.mutation_strategies || data.generation_diversity || (data.generations && Array.isArray(data.generations) && data.generations.length > 0 && typeof data.generations[0].diversity !== 'undefined');
    if (!hasDiversity) {
      const p = document.createElement('p');
      setText(p, 'Diversity data unavailable for this experiment. Required fields (generation-level diversity ratios, mutation strategy records, or per-gen unique-genome metrics) are not present in the validated result. No synthetic diversity shown. Phase 9 compute_diversity metrics are not included in current result files.');
      DIVERSITY_PANEL.appendChild(p);
      DIVERSITY_FALLBACK.hidden = false;
      return;
    }
    // If present, render minimal text summary (no fabricated chart)
    const p = document.createElement('p');
    setText(p, 'Diversity data present for ' + docSafe(id || '') + '. Only verified fields shown; no unsupported conclusions drawn.');
    DIVERSITY_PANEL.appendChild(p);
  }

  function renderBestAgent(data, id) {
    BEST_AGENT_PANEL.innerHTML = '';
    BEST_AGENT_FALLBACK.hidden = true;
    if (!data || typeof data !== 'object') {
      const p = document.createElement('p');
      setText(p, 'No best-agent data available for ' + docSafe(id || '') + '.');
      BEST_AGENT_PANEL.appendChild(p);
      BEST_AGENT_FALLBACK.hidden = false;
      return;
    }
    // Review1-style generations contain best_fitness / best_agent_id / generation
    const generations = data.generations;
    if (Array.isArray(generations) && generations.length > 0) {
      // Find last generation with best info (verified fields only)
      const lastGen = generations[generations.length - 1];
      if (lastGen && typeof lastGen === 'object' && (lastGen.best_fitness !== undefined || lastGen.best_agent_id !== undefined)) {
        const dl = document.createElement('dl');
        dl.setAttribute('aria-label', 'Best agent verified fields');
        function addPair(lbl, val) {
          const dt = document.createElement('dt'); setText(dt, lbl); dl.appendChild(dt);
          const dd = document.createElement('dd'); setText(dd, val == null ? 'null' : String(val).slice(0, 120)); dl.appendChild(dd);
        }
        addPair('Experiment', id || 'unknown');
        if (lastGen.generation !== undefined) addPair('Generation', lastGen.generation);
        if (lastGen.best_fitness !== undefined) addPair('Best fitness', lastGen.best_fitness);
        if (lastGen.best_agent_id !== undefined) addPair('Best agent ID', lastGen.best_agent_id);
        if (lastGen.average_fitness !== undefined) addPair('Average fitness', lastGen.average_fitness);
        BEST_AGENT_PANEL.appendChild(dl);
        const note = document.createElement('p');
        note.setAttribute('class', 'limit-note');
        setText(note, 'Only verified fields from result generations shown. No synthesized agent descriptions or performance claims added.');
        BEST_AGENT_PANEL.appendChild(note);
        return;
      }
    }
    // Check top-level aggregate_fitness for best candidate (honest if no best_agent_id)
    if (data.aggregate_fitness && typeof data.aggregate_fitness === 'object') {
      const bestCandidate = Object.entries(data.aggregate_fitness).reduce(function (a, b) { return (a[1] > b[1] ? a : b); }, ['', -Infinity]);
      if (bestCandidate[0] && typeof bestCandidate[1] === 'number') {
        const dl = document.createElement('dl');
        dl.setAttribute('aria-label', 'Best agent from aggregate fitness');
        const dt = document.createElement('dt'); setText(dt, 'Best candidate (verified aggregate)'); dl.appendChild(dt);
        const dd = document.createElement('dd'); setText(dd, bestCandidate[0] + ': ' + bestCandidate[1].toFixed(3)); dl.appendChild(dd);
        BEST_AGENT_PANEL.appendChild(dl);
        const note = document.createElement('p'); note.setAttribute('class', 'limit-note');
        setText(note, 'Best agent identified from verified aggregate_fitness only. No generation-level best_agent_id present in this result format.');
        BEST_AGENT_PANEL.appendChild(note);
        return;
      }
    }
    const p = document.createElement('p');
    setText(p, 'Best-agent data unavailable: required fields (best_fitness, best_agent_id, or generation records) are missing in this validated result. No substituted values shown.');
    BEST_AGENT_PANEL.appendChild(p);
    BEST_AGENT_FALLBACK.hidden = false;
  }

  // Experiment comparison (only compatible schemas, no ranking, no synthetic aggregates)
  function renderCompare() {
    COMPARE_PANEL.innerHTML = '';
    const idA = COMPARE_SELECT_A.value;
    const idB = COMPARE_SELECT_B.value;
    if (!idA || !idB || idA === idB) {
      const p = document.createElement('p');
      setText(p, 'Select two different valid experiment IDs to compare compatible verified fields. Incomplete and complete experiments are clearly labeled; no ranking or winner is declared.');
      COMPARE_PANEL.appendChild(p);
      return;
    }
    // Load both via API (sequential for simplicity; read-only)
    Promise.all([
      fetch(API_BASE + '/experiments/' + encodeURIComponent(idA)).then(function (r) { return r.ok ? r.json() : null; }),
      fetch(API_BASE + '/experiments/' + encodeURIComponent(idB)).then(function (r) { return r.ok ? r.json() : null; })
    ]).then(function (results) {
      const dataA = results[0]; const dataB = results[1];
      if (!dataA || !dataB) {
        const p = document.createElement('p');
        setText(p, 'Comparison unavailable: one or both experiments could not be loaded from the validated API.');
        COMPARE_PANEL.appendChild(p);
        return;
      }
      // Clear incompatible comparison: only show fields both have
      const table = document.createElement('table');
      table.setAttribute('aria-label', 'Experiment comparison of verified fields');
      table.setAttribute('border', '1');
      table.style.width = '100%';
      table.style.borderCollapse = 'collapse';

      const thead = document.createElement('thead');
      const hr = document.createElement('tr');
      const th0 = document.createElement('th'); setText(th0, 'Field'); hr.appendChild(th0);
      const th1 = document.createElement('th'); setText(th1, docSafe(idA || 'A')); hr.appendChild(th1);
      const th2 = document.createElement('th'); setText(th2, docSafe(idB || 'B')); hr.appendChild(th2);
      const th3 = document.createElement('th'); setText(th3, 'Note'); hr.appendChild(th3);
      thead.appendChild(hr); table.appendChild(thead);

      const tbody = document.createElement('tbody');

      function row(lbl, valA, valB, note) {
        const tr = document.createElement('tr');
        const c0 = document.createElement('td'); setText(c0, lbl); tr.appendChild(c0);
        const c1 = document.createElement('td'); setText(c1, valA == null ? 'n/a' : String(valA).slice(0, 100)); tr.appendChild(c1);
        const c2 = document.createElement('td'); setText(c2, valB == null ? 'n/a' : String(valB).slice(0, 100)); tr.appendChild(c2);
        const c3 = document.createElement('td'); setText(c3, note || ''); tr.appendChild(c3);
        tbody.appendChild(tr);
      }

      const statusA = (dataA && dataA.status) ? dataA.status : 'unknown';
      const statusB = (dataB && dataB.status) ? dataB.status : 'unknown';
      row('Status', statusA, statusB, (statusA === statusB) ? 'Same' : 'Different');
      row('Available', (dataA && dataA.available === true) ? 'Yes' : (dataA && dataA.available === false ? 'No' : 'Unknown'), (dataB && dataB.available === true) ? 'Yes' : (dataB && dataB.available === false ? 'No' : 'Unknown'), 'Verified');

      // Only compare aggregate_fitness if both have it
      if (dataA.aggregate_fitness && dataB.aggregate_fitness && typeof dataA.aggregate_fitness === 'object' && typeof dataB.aggregate_fitness === 'object') {
        const keysA = Object.keys(dataA.aggregate_fitness);
        const keysB = Object.keys(dataB.aggregate_fitness);
        const common = keysA.filter(function (k) { return keysB.indexOf(k) !== -1; });
        if (common.length > 0) {
          for (const k of common.slice(0, 5)) {
            const vA = dataA.aggregate_fitness[k];
            const vB = dataB.aggregate_fitness[k];
            row('Fitness: ' + k, (typeof vA === 'number' ? vA.toFixed(3) : vA), (typeof vB === 'number' ? vB.toFixed(3) : vB), 'Verified numeric');
          }
        } else {
          row('Fitness', 'No shared keys', 'No shared keys', 'Incompatible aggregates');
        }
      } else {
        row('Fitness', dataA.aggregate_fitness ? 'Present' : 'Absent', dataB.aggregate_fitness ? 'Present' : 'Absent', 'Not comparable (missing in one)');
      }

      // Best-agent comparison only if both have generations with best_fitness
      const genA = (dataA && Array.isArray(dataA.generations)) ? dataA.generations : [];
      const genB = (dataB && Array.isArray(dataB.generations)) ? dataB.generations : [];
      if (genA.length > 0 && genB.length > 0) {
        const lastA = genA[genA.length - 1];
        const lastB = genB[genB.length - 1];
        const bestA = (lastA && typeof lastA.best_fitness === 'number') ? lastA.best_fitness.toFixed(3) : 'n/a';
        const bestB = (lastB && typeof lastB.best_fitness === 'number') ? lastB.best_fitness.toFixed(3) : 'n/a';
        row('Best fitness (last gen)', bestA, bestB, 'Verified generation record');
      } else {
        row('Best fitness', (genA.length ? 'Has generations' : 'No generations'), (genB.length ? 'Has generations' : 'No generations'), 'Not comparable');
      }

      // Honest label for incomplete
      if (statusA === 'incomplete_real_llm_required' || statusB === 'incomplete_real_llm_required') {
        const noteRow = document.createElement('tr');
        const td = document.createElement('td'); td.setAttribute('colspan', '4');
        setText(td, 'Note: One or both experiments are incomplete_real_llm_required. No causal or ranking conclusion is implied.');
        noteRow.appendChild(td); tbody.appendChild(noteRow);
      }

      table.appendChild(tbody);
      COMPARE_PANEL.appendChild(table);
    }).catch(function () {
      const p = document.createElement('p');
      setText(p, 'Comparison failed: API error or incomplete data. No fabricated comparison produced.');
      COMPARE_PANEL.appendChild(p);
    });
  }

  function renderFitnessUnavailable(message) {
    FITNESS_PANEL.innerHTML = '';
    const p = document.createElement('p');
    setText(p, message || 'Fitness visualization unavailable: result data missing, incomplete, or not in chart-compatible form.');
    FITNESS_PANEL.appendChild(p);
    FITNESS_FALLBACK.hidden = false;
  }

  function clearSelection() {
    SELECT.value = '';
    DETAIL.innerHTML = '<p>Select an experiment to view validated details.</p>';
    FITNESS_PANEL.innerHTML = '<p>Select an experiment with verified fitness data.</p>';
    FITNESS_FALLBACK.hidden = true;
    DIVERSITY_PANEL.innerHTML = '<p>Select an experiment to check for verified diversity fields.</p>';
    DIVERSITY_FALLBACK.hidden = true;
    BEST_AGENT_PANEL.innerHTML = '<p>Select an experiment with best-agent records to view validated details.</p>';
    BEST_AGENT_FALLBACK.hidden = true;
    COMPARE_SELECT_A.innerHTML = '<option value="">-- Select --</option>';
    COMPARE_SELECT_B.innerHTML = '<option value="">-- Select --</option>';
    COMPARE_PANEL.innerHTML = '';
  }

  // Event wiring
  SELECT.addEventListener('change', function () { /* selection change only updates when loaded */ });
  LOAD_BTN.addEventListener('click', loadDetail);
  CLEAR_BTN.addEventListener('click', clearSelection);
  COMPARE_BTN.addEventListener('click', renderCompare);

  // Initial load
  loadExperiments();
})();
