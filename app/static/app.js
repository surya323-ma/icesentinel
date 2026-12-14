(() => {
  const $ = (id) => document.getElementById(id);
  const state = { file: null, selected: null, timer: null };
  const num = (id) => parseFloat($(id).value);

  fetch('/api/config').then(r => r.json()).then(c => {
    $('ver').textContent = 'v' + c.version;
    $('dropSub').textContent += ` · up to ${c.max_upload_mb} MB, ${c.max_video_seconds}s`;
  });

  function setMsg(text, err = false) { const m = $('msg'); m.textContent = text; m.className = 'msg' + (err ? ' err' : ''); }

  function params() {
    return {
      lake_width_km: num('lakeWidth'), sample_every: Math.round(num('sampleEvery')), smoothing_alpha: num('alpha'),
      ignore_top_frac: num('ignoreTop') / 100,
      hsv_lower: [num('hL'), num('sL'), num('vL')], hsv_upper: [num('hU'), num('sU'), num('vU')],
    };
  }
  const formats = () => ['mp4', ...[...document.querySelectorAll('.formats input:checked')].map(i => i.value)].join(',');

  function setFile(f) {
    if (!f) return;
    state.file = f;
    $('dropTitle').textContent = f.name;
    $('btnPreview').disabled = false;
    $('btnRun').disabled = !f.type.startsWith('video');
  }
  $('file').addEventListener('change', e => setFile(e.target.files[0]));
  const drop = $('drop');
  ['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => setFile(e.dataTransfer.files[0]));

  async function api(url, opts) {
    const r = await fetch(url, opts);
    if (!r.ok) { let d = r.statusText; try { d = (await r.json()).detail || d; } catch (_) {} throw new Error(typeof d === 'string' ? d : JSON.stringify(d)); }
    return r.status === 204 ? null : r.json();
  }

  function kpi(label, value) { return `<div class="kpi"><b>${value}</b><span>${label}</span></div>`; }

  $('btnPreview').onclick = async () => {
    if (!state.file) return;
    setMsg('Analysing frame…');
    const fd = new FormData();
    fd.append('file', state.file); fd.append('params', JSON.stringify(params())); fd.append('time_s', $('previewTime').value || 0);
    try {
      const r = await api('/api/preview', { method: 'POST', body: fd });
      $('previewCard').hidden = false; $('previewImg').src = r.image;
      const m = r.metrics;
      $('previewKpis').innerHTML = m.detected
        ? kpi('Extent', m.extent_km.toFixed(1) + ' km') + kpi('Mean width', m.mean_width_km.toFixed(1) + ' km') + kpi('Open water', m.water_pct.toFixed(0) + ' %') + kpi('Confidence', Math.round(m.confidence * 100) + ' %')
        : kpi('Result', 'No break detected');
      setMsg('Preview ready. Adjust thresholds and preview again if needed.');
    } catch (e) { setMsg(e.message, true); }
  };

  $('btnRun').onclick = async () => {
    if (!state.file) return;
    setMsg('Uploading…'); $('btnRun').disabled = true;
    const fd = new FormData();
    fd.append('file', state.file); fd.append('params', JSON.stringify(params())); fd.append('formats', formats());
    try {
      const job = await api('/api/jobs', { method: 'POST', body: fd });
      setMsg('Job started.'); select(job.id); refreshJobs();
    } catch (e) { setMsg(e.message, true); }
    $('btnRun').disabled = false;
  };

  async function refreshJobs() {
    try {
      const jobs = await api('/api/jobs');
      const ul = $('jobs');
      ul.innerHTML = jobs.length ? '' : '<li class="muted">No jobs yet.</li>';
      jobs.forEach(j => {
        const li = document.createElement('li');
        if (j.id === state.selected) li.className = 'sel';
        li.innerHTML = `<span class="name"></span><span class="chip ${j.status}">${j.status === 'running' ? Math.round(j.progress * 100) + '%' : j.status}</span>`;
        li.querySelector('.name').textContent = j.filename;
        li.onclick = () => select(j.id);
        ul.appendChild(li);
      });
    } catch (_) {}
  }

  function select(id) { state.selected = id; $('emptyCard').hidden = true; $('detail').hidden = false; $('results').hidden = true; poll(); }

  async function poll() {
    clearTimeout(state.timer);
    if (!state.selected) return;
    try {
      const j = await api('/api/jobs/' + state.selected);
      renderJob(j); refreshJobs();
      if (j.status === 'queued' || j.status === 'running') state.timer = setTimeout(poll, 1200);
    } catch (e) { $('dMsg').textContent = e.message; }
  }

  async function renderJob(j) {
    $('dTitle').textContent = j.filename;
    $('bar').style.width = Math.round(j.progress * 100) + '%';
    $('progressWrap').hidden = j.status === 'done';
    $('dMsg').textContent = j.status === 'failed' ? 'Failed: ' + j.error : j.message;
    $('btnCancel').hidden = !(j.status === 'queued' || j.status === 'running');
    if (j.status !== 'done') { $('results').hidden = true; return; }
    const base = `/api/jobs/${j.id}/files/`;
    $('results').hidden = false;
    const v = $('video'); if (!v.src.endsWith(base + j.files.video_mp4)) { v.src = base + j.files.video_mp4; if (j.files.poster) v.poster = base + j.files.poster; }
    const s = j.summary;
    if (s.status === 'ok') {
      $('kpis').innerHTML =
        kpi('Peak extent', s.extent_km.max.toFixed(1) + ' km') + kpi('Mean width', s.mean_width_km.mean.toFixed(1) + ' km') +
        kpi('Peak open water', s.area_km2.max.toFixed(0) + ' km²') + kpi('Ice cover (end)', s.ice_pct.last.toFixed(0) + ' %') +
        kpi('Open-water trend', s.water_trend.label) + kpi('Rapid-change frames', s.alert_frames) + kpi('Detection rate', Math.round(s.detection_rate * 100) + ' %') + kpi('Processing time', s.processing_seconds + ' s');
    } else $('kpis').innerHTML = kpi('Result', 'No ice break detected — try the preview to tune thresholds');
    const names = { video_mp4: 'MP4 video', video_avi: 'AVI video', video_mov: 'MOV video', video_webm: 'WebM video', metrics_csv: 'metrics.csv', summary_json: 'summary.json', trend_png: 'trend.png' };
    $('downloads').innerHTML = Object.entries(j.files).filter(([k]) => names[k]).map(([k, f]) => `<a href="${base}${f}?download=true">${names[k]}</a>`).join('');
    try { drawChart(await api(`/api/jobs/${j.id}/metrics?every=2`)); } catch (_) {}
  }

  function drawChart(d) {
    const c = $('chart'), g = c.getContext('2d'), W = c.width, H = c.height, pad = 36;
    g.clearRect(0, 0, W, H);
    if (!d.time_s.length) return;
    const tMax = d.time_s[d.time_s.length - 1] || 1;
    const x = t => pad + (t / tMax) * (W - pad * 2);
    g.strokeStyle = '#25364a'; g.fillStyle = '#8fa3b8'; g.font = '12px system-ui'; g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) { const y = pad + i * (H - pad * 2) / 4; g.beginPath(); g.moveTo(pad, y); g.lineTo(W - pad, y); g.stroke(); }
    for (let i = 0; i <= 5; i++) g.fillText((tMax * i / 5).toFixed(0) + 's', x(tMax * i / 5) - 8, H - 12);
    const line = (vals, color, max) => {
      const y = v => H - pad - (v / max) * (H - pad * 2);
      g.strokeStyle = color; g.lineWidth = 2; g.beginPath();
      vals.forEach((v, i) => i ? g.lineTo(x(d.time_s[i]), y(v)) : g.moveTo(x(d.time_s[i]), y(v))); g.stroke();
      return y;
    };
    const eMax = Math.max(...d.smoothed_extent_km, 1) * 1.1;
    const ye = line(d.smoothed_extent_km, '#4fb3ff', eMax);
    line(d.water_pct, '#2ecc71', 100);
    g.fillStyle = '#ff5d6c';
    d.alert.forEach((a, i) => { if (a) { g.beginPath(); g.arc(x(d.time_s[i]), ye(d.smoothed_extent_km[i]), 3.5, 0, 7); g.fill(); } });
    g.fillStyle = '#8fa3b8'; g.fillText(eMax.toFixed(0) + ' km', 4, pad + 4); g.fillText('0', 14, H - pad + 4);
  }

  $('btnCancel').onclick = async () => { await api(`/api/jobs/${state.selected}/cancel`, { method: 'POST' }); poll(); };
  $('btnDelete').onclick = async () => {
    if (!state.selected || !confirm('Delete this job and its files?')) return;
    await api('/api/jobs/' + state.selected, { method: 'DELETE' });
    state.selected = null; $('detail').hidden = true; $('emptyCard').hidden = false; refreshJobs();
  };

  refreshJobs(); setInterval(refreshJobs, 5000);
})();
