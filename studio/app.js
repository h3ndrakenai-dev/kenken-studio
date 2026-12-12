/* Kenken Studio v6 — logika layar utama (tanpa API key, tanpa library) */
'use strict';
var OWNER = 'h3ndrakenai-dev';
var REPO = 'kenken-studio';
var WF = 'judul-ke-mp4';

function $(s) { return document.querySelector(s); }
function el(tag, cls, txt) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (txt !== undefined) n.textContent = txt;
  return n;
}

var GROUPS = [
  { sel: '#chMenit', key: 'menit', def: '22', vals: ['10', '15', '22', '26', '30', '40'] },
  { sel: '#chVoice', key: 'voice', def: 'Riko', vals: ['Riko', 'Charon', 'Kore', 'Fenrir', 'Orus', 'Aoede'] },
  { sel: '#chOverlay', key: 'overlay', def: 'cinematic', vals: ['cinematic', 'modern_box', 'modern_bottom', 'clean'] },
  { sel: '#chMore', key: 'endcard', def: 'bounce', vals: ['bounce', 'blur_focus', 'wipe', 'none'] },
  { sel: '#chMore', key: 'regen', def: 'tidak', vals: ['tidak', 'ya'] },
  { sel: '#chMore', key: 'ke_youtube', def: 'tidak, artifact aja', vals: ['tidak, artifact aja', 'ya, privat/unlisted'] }
];
var state = {};

function renderChips() {
  GROUPS.forEach(function (g) {
    var box = $(g.sel);
    if (!box) return;
    state[g.key] = state[g.key] || g.def;
    if (g.key !== 'menit' && g.key !== 'voice' && g.key !== 'overlay') {
      var lab = el('span', 'lbl', g.key === 'regen' ? 'naskah baru?' : (g.key === 'ke_youtube' ? 'upload?' : 'end-card'));
      box.parentNode.insertBefore(lab, box.nextSibling);
    }
    g.vals.forEach(function (v) {
      var b = el('button', 'chip' + (v === state[g.key] ? ' on' : ''), v);
      b.type = 'button';
      b.onclick = function () {
        state[g.key] = v;
        Array.prototype.forEach.call(box.querySelectorAll('.chip'), function (c) {
          c.classList.toggle('on', c === b);
        });
      };
      box.appendChild(b);
    });
  });
}

function buildCmd()

{
  var judul = $('#judul').value.trim();
  var lines = [
    'Workflow   : ' + WF + '   (Actions > Run workflow)',
    'judul      : ' + judul,
    'episode    : ' + (state.episode || 'EP'),
    'menit      : ' + state.menit,
    'voice      : ' + state.voice,
    'overlay    : ' + state.overlay,
    'endcard    : ' + state.endcard,
    'regen      : ' + state.regen,
    'ke_youtube : ' + state.ke_youtube
  ];
  return lines.join('\n');
}

function copy(text, btn) {
  function done() {
    if (!btn) return;
    var old = btn.textContent;
    btn.textContent = 'tersalin ✓';
    setTimeout(function () { btn.textContent = old; }, 1400);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done, function () { fallback(); });
  } else { fallback(); }
  function fallback() {
    var t = el('textarea');
    t.value = text;
    t.style.position = 'fixed';
    t.style.opacity = '0';
    document.body.appendChild(t);
    t.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(t);
    done();
  }
}

function onRakit() {
  var judul = $('#judul').value.trim();
  var warn = $('#warn');
  if (!judul) {
    warn.hidden = false;
    warn.textContent = 'Tulis judul dulu satu baris. Itu aja yang dibutuhkan mesin.';
    $('#judul').focus();
    return;
  }
  if (judul.split(/\s+/).length < 3) {
    warn.hidden = false;
    warn.textContent = 'Judulnya pendek banget — mesin masih bisa kerja, tapi hasil lebih bagus kalau ada 3-6 kata (contoh: "Desa yang Hilang dari Peta 1983").';
  } else { warn.hidden = true; }
  $('#out').textContent = buildCmd();
  $('#outCard').hidden = false;
  $('#outCard').scrollIntoView({ behavior: 'smooth', block: 'start' });
  try { localStorage.setItem('kk.judul', judul); } catch (e) {}
}

function onDl() {
  var blob = new Blob([buildCmd()], { type: 'text/plain;charset=utf-8' });
  var a = el('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'judul.txt';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

/* ---------- status run ---------- */
function ago(s) {
  var d = (Date.now() - new Date(s).getTime()) / 1000;
  if (d < 60) return 'baru saja';
  if (d < 3600) return Math.floor(d / 60) + ' menit lalu';
  if (d < 86400) return Math.floor(d / 3600) + ' jam lalu';
  return Math.floor(d / 86400) + ' hari lalu';
}

function badge(run) {
  var b = el('span', 'badge');
  if (run.status !== 'completed') {
    b.className = 'badge rn';
    b.textContent = run.status === 'in_progress' ? '⏳ jalan' : '⏸ antre';
  } else if (run.conclusion === 'success') {
    b.className = 'badge ok';
    b.textContent = '✓ selesai';
  } else if (run.conclusion === 'cancelled') {
    b.textContent = '✖ batal';
  } else {
    b.className = 'badge no';
    b.textContent = '✖ ' + (run.conclusion || 'gagal');
  }
  return b;
}

function gh(u) {
  return fetch(u, { headers: { Accept: 'application/vnd.github+json' } }).then(function (r) {
    if (r.status === 403 || r.status === 429) throw new Error('rate-limit GitHub API — coba lagi nanti');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.json();
  });
}

function showSteps(box, run) {
  box.innerHTML = '';
  var ul = el('ul', 'steps');
  box.appendChild(ul);
  gh(run.jobs_url).then(function (j) {
    var job = (j.jobs || [])[0];
    if (!job) { ul.appendChild(el('li', '', 'belum ada job')); return; }
    (job.steps || []).forEach(function (s) {
      var li = el('li');
      var ic = s.status !== 'completed' ? (s.status === 'in_progress' ? '⏳' : '○')
        : (s.conclusion === 'success' ? '✓' : (s.conclusion === 'skipped' ? '–' : '✖'));
      li.appendChild(el('span', ic === '✓' ? 'ok' : (ic === '✖' ? 'no' : ''), ic));
      li.appendChild(el('b', '', s.name || ''));
      ul.appendChild(li);
    });
    var li2 = el('li');
    var a = el('a', '', 'buka log lengkap ↗');
    a.href = run.html_url;
    a.target = '_blank';
    a.rel = 'noopener';
    a.style.color = '#ff8f8f';
    li2.appendChild(a);
    var art = el('a', '', '  ·  unduh artifact mp4 ↗');
    art.href = run.html_url + '#artifacts';
    art.target = '_blank';
    art.rel = 'noopener';
    art.style.color = '#ff8f8f';
    li2.appendChild(art);
    ul.appendChild(li2);
  }).catch(function (e) {
    ul.appendChild(el('li', 'no', 'gagal ambil step: ' + e.message));
  });
}

function loadRuns() {
  var box = $('#runs');
  box.innerHTML = '';
  box.appendChild(el('small', '', 'memuat…'));
  gh('https://api.github.com/repos/' + OWNER + '/' + REPO +
     '/actions/workflows/' + WF + '.yml/runs?per_page=6').then(function (d) {
    box.innerHTML = '';
    $('#last').textContent = 'dimuat ' + new Date().toLocaleTimeString('id-ID');
    if (!d.total_count) {
      box.appendChild(el('small', '', 'belum ada job. Jalankan workflow ' + WF + ' dulu.'));
      return;
    }
    (d.workflow_runs || []).forEach(function (run) {
      var w = el('div', 'run');
      var t = el('div', 'rt');
      t.appendChild(badge(run));
      t.appendChild(el('span', '', (run.display_title || run.name || 'run').slice(0, 60)));
      w.appendChild(t);
      w.appendChild(el('div', 'tm', '#' + run.run_number + ' · ' + ago(run.created_at) +
        ' · klik untuk lihat etape'));
      var st = el('div');
      w.appendChild(st);
      var open = false;
      w.onclick = function () {
        if (!open) { showSteps(st, run); open = true; }
        else { st.innerHTML = ''; open = false; }
      };
      box.appendChild(w);
    });
  }).catch(function (e) {
    box.innerHTML = '';
    box.appendChild(el('small', 'no', 'gagal muat: ' + e.message));
  });
}

/* ---------- metadata -> bahan salin ---------- */
function field(box, label, value) {
  var f = el('div', 'field');
  f.appendChild(el('div', 'lbl', label));
  var p = el('pre', '', String(value === undefined || value === null || value === '' ? '-' : value));
  f.appendChild(p);
  var b = el('button', 'ghost', 'salin');
  b.style.marginTop = '6px';
  b.onclick = function () { copy(p.textContent, b); };
  f.appendChild(b);
  box.appendChild(f);
}

function onMeta() {
  var box = $('#metaOut');
  var raw = $('#metaJson').value.trim();
  box.innerHTML = '';
  if (!raw) { box.appendChild(el('small', 'no', 'tempel dulu JSON-nya')); return; }
  var m;
  try { m = JSON.parse(raw); } catch (e) {
    box.appendChild(el('small', 'no', 'JSON rusak: ' + e.message));
    return;
  }
  if (m.pipeline) m = m.pipeline;
  field(box, 'judul', m.title || m.title_judul_youtube);
  field(box, 'deskripsi (+chapter)', m.description || m.deskripsi);
  field(box, 'tag', Array.isArray(m.tags) ? m.tags.join(', ') : m.tags);
  var dur = m.duration_s || m.durasi_detik;
  box.appendChild(el('small', '', 'durasi video: ' + (dur ? Math.floor(dur / 60) + 'm' + (dur % 60) + 's' : '?')));
}

/* ---------- mulai ---------- */
function boot() {
  renderChips();
  try {
    var j = localStorage.getItem('kk.judul');
    if (j && !$('#judul').value) $('#judul').value = j;
  } catch (e) {}
  $('#rakit').onclick = onRakit;
  $('#copyCmd').onclick = function () { copy($('#out').textContent, this); };
  $('#dlTxt').onclick = onDl;
  $('#refresh').onclick = loadRuns;
  $('#parseMeta').onclick = onMeta;
  $('#linkRun').href = 'https://github.com/' + OWNER + '/' + REPO +
    '/actions/workflows/' + WF + '.yml';
  loadRuns();
  setInterval(loadRuns, 90000);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else { boot() }
