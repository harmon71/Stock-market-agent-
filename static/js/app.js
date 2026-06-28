/* ── State ──────────────────────────────────────────────────────────────────── */
const state = {
  uploadedFile: null,
  processedFile: null,
  musicFile: null,
  accessToken: localStorage.getItem('tiktok_access_token') || '',
  pubVideoFile: null,
};

/* ── Pro gate ──────────────────────────────────────────────────────────────── */
function showProGate(title, msg) {
  document.getElementById('proGateTitle').textContent = title || 'Pro Feature';
  document.getElementById('proGateMsg').textContent = msg || 'Upgrade to Pro to unlock this feature.';
  document.getElementById('proGate').classList.add('visible');
}

function handleApiError(data) {
  if (data.code === 'upgrade') {
    showProGate('Pro Plan Required', data.error);
    return true;
  }
  if (data.code === 'limit') {
    showProGate('Export Limit Reached', data.error + ' Upgrade to Pro for unlimited exports.');
    return true;
  }
  if (data.code === 'auth') {
    window.location.href = '/login';
    return true;
  }
  return false;
}

/* ── Utility ─────────────────────────────────────────────────────────────────── */
function toast(msg, duration = 3000) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.style.display = 'none'), duration);
}

function setScore(score, verdict) {
  const badge = document.getElementById('viralBadge');
  const arc = document.getElementById('scoreArc');
  const text = document.getElementById('scoreText');
  const verd = document.getElementById('scoreVerdict');
  badge.style.display = 'flex';
  const circ = 2 * Math.PI * 16;
  const fill = (score / 100) * 100;
  arc.setAttribute('stroke-dasharray', `${fill} ${100 - fill}`);
  const color = score >= 80 ? '#00e676' : score >= 60 ? '#ffd600' : '#ff2d55';
  arc.setAttribute('stroke', color);
  text.textContent = score;
  verd.textContent = verdict;
  verd.style.color = color;
}

function showTips(tips) {
  const list = document.getElementById('tipsList');
  list.innerHTML = tips.map(t => `<li class="tip tip-${t.type}">${t.msg}</li>`).join('');
}

function showVideoInfo(info) {
  const panel = document.getElementById('videoInfoPanel');
  const grid = document.getElementById('infoGrid');
  const dur = info.duration ? info.duration.toFixed(1) + 's' : '—';
  const fps = info.fps ? Math.round(info.fps) + ' fps' : '—';
  const res = info.width ? `${info.width}×${info.height}` : '—';
  grid.innerHTML = `
    <div class="info-item"><div class="info-key">Duration</div><div class="info-val">${dur}</div></div>
    <div class="info-item"><div class="info-key">Resolution</div><div class="info-val">${res}</div></div>
    <div class="info-item"><div class="info-key">FPS</div><div class="info-val">${fps}</div></div>
    <div class="info-item"><div class="info-key">Format</div><div class="info-val">MP4</div></div>
  `;
  panel.style.display = 'block';
  document.getElementById('previewDuration').textContent = dur;
  document.getElementById('previewRes').textContent = res;
}

/* ── Tab navigation ──────────────────────────────────────────────────────────── */
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add('active');
    if (btn.dataset.tab === 'scheduler') loadScheduledPosts();
  });
});

/* ── Upload ──────────────────────────────────────────────────────────────────── */
const uploadZone = document.getElementById('uploadZone');
const videoInput = document.getElementById('videoInput');
const videoPreview = document.getElementById('videoPreview');

uploadZone.addEventListener('click', () => videoInput.click());
uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
uploadZone.addEventListener('drop', e => {
  e.preventDefault();
  uploadZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleVideoUpload(file);
});
videoInput.addEventListener('change', e => {
  if (e.target.files[0]) handleVideoUpload(e.target.files[0]);
});

async function handleVideoUpload(file) {
  const placeholder = document.getElementById('uploadPlaceholder');
  placeholder.innerHTML = '<span class="upload-icon">⏳</span><p>Uploading...</p>';

  const fd = new FormData();
  fd.append('video', file);
  try {
    const resp = await fetch('/api/upload', { method: 'POST', body: fd });
    const data = await resp.json();
    if (data.error) { toast('Upload failed: ' + data.error); return; }

    state.uploadedFile = data.filename;
    placeholder.innerHTML = `<span class="upload-icon">✅</span><p>${file.name}</p>`;

    // Show preview
    videoPreview.src = data.url;
    videoPreview.style.display = 'block';
    document.getElementById('videoPlaceholder').style.display = 'none';

    // Show all control sections
    ['trimSection','speedSection','filterSection','textSection',
     'introSection','musicSection','exportSection'].forEach(id => {
      document.getElementById(id).style.display = 'block';
    });
    document.getElementById('processBtn').style.display = 'block';

    // Set trim sliders max to duration
    if (data.info && data.info.duration) {
      const d = data.info.duration;
      ['trimStart','trimEnd'].forEach(id => {
        const sl = document.getElementById(id);
        sl.max = d;
        sl.step = 0.1;
      });
      document.getElementById('trimEnd').value = d;
      document.getElementById('endVal').textContent = d.toFixed(1) + 's';
      showVideoInfo(data.info);
    }

    if (data.thumbnail) {
      uploadZone.style.backgroundImage = `url(${data.thumbnail})`;
      uploadZone.style.backgroundSize = 'cover';
    }

    toast('Video uploaded!');
  } catch (err) {
    toast('Upload error: ' + err.message);
    placeholder.innerHTML = '<span class="upload-icon">❌</span><p>Upload failed</p>';
  }
}

/* ── Range listeners ─────────────────────────────────────────────────────────── */
document.getElementById('trimStart').addEventListener('input', e => {
  document.getElementById('startVal').textContent = parseFloat(e.target.value).toFixed(1) + 's';
});
document.getElementById('trimEnd').addEventListener('input', e => {
  document.getElementById('endVal').textContent = parseFloat(e.target.value).toFixed(1) + 's';
});
document.getElementById('speedRange').addEventListener('input', e => {
  document.getElementById('speedVal').textContent = parseFloat(e.target.value).toFixed(2) + 'x';
});
document.getElementById('fontSize').addEventListener('input', e => {
  document.getElementById('fontSizeVal').textContent = e.target.value + 'px';
});
document.getElementById('musicVol').addEventListener('input', e => {
  document.getElementById('musicVolVal').textContent = e.target.value + '%';
});

/* ── Speed preset chips ──────────────────────────────────────────────────────── */
document.querySelectorAll('.chip[data-speed]').forEach(chip => {
  chip.addEventListener('click', () => {
    document.querySelectorAll('.chip[data-speed]').forEach(c => c.classList.remove('active'));
    chip.classList.add('active');
    document.getElementById('speedRange').value = chip.dataset.speed;
    document.getElementById('speedVal').textContent = chip.dataset.speed + 'x';
  });
});

/* ── Filter buttons ──────────────────────────────────────────────────────────── */
document.querySelectorAll('.filter-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
  });
});

/* ── Music upload ────────────────────────────────────────────────────────────── */
document.getElementById('musicInput').addEventListener('change', async e => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('music', file);
  const resp = await fetch('/api/upload-music', { method: 'POST', body: fd });
  const data = await resp.json();
  if (data.filename) {
    state.musicFile = data.filename;
    document.getElementById('musicFileName').textContent = file.name;
    toast('Music uploaded!');
  } else {
    toast('Music upload failed');
  }
});

/* ── Process video ───────────────────────────────────────────────────────────── */
document.getElementById('processBtn').addEventListener('click', async () => {
  if (!state.uploadedFile) { toast('Please upload a video first'); return; }

  document.getElementById('processingMsg').style.display = 'flex';
  document.getElementById('outputSection').style.display = 'none';

  const trimStart = parseFloat(document.getElementById('trimStart').value);
  const trimEnd = parseFloat(document.getElementById('trimEnd').value);
  const speed = parseFloat(document.getElementById('speedRange').value);
  const filter = document.querySelector('.filter-btn.active')?.dataset.filter || 'none';
  const text = document.getElementById('textInput').value.trim();
  const textPosition = document.getElementById('textPosition').value;
  const fontSize = document.getElementById('fontSize').value;
  const textColor = document.getElementById('textColor').value;
  const introText = document.getElementById('introText').value.trim();
  const outroText = document.getElementById('outroText').value.trim();
  const musicVol = parseInt(document.getElementById('musicVol').value) / 100;
  const resizeForTiktok = document.getElementById('resizeForTiktok').checked;

  const payload = {
    filename: state.uploadedFile,
    trim: { start: trimStart, end: trimEnd },
    speed,
    filter,
    text,
    textPosition,
    fontSize: parseInt(fontSize),
    textColor,
    introText,
    outroText,
    musicFile: state.musicFile,
    musicVolume: musicVol,
    resizeForTiktok,
  };

  try {
    const resp = await fetch('/api/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    document.getElementById('processingMsg').style.display = 'none';

    if (data.error) { if (!handleApiError(data)) toast('Error: ' + data.error); return; }

    state.processedFile = data.filename;
    const outputVideo = document.getElementById('outputVideo');
    outputVideo.src = data.url + '?t=' + Date.now();
    document.getElementById('downloadBtn').href = data.url;
    document.getElementById('downloadBtn').download = 'tiktok_video.mp4';
    document.getElementById('outputSection').style.display = 'block';

    if (data.viral_score) {
      setScore(data.viral_score.score, data.viral_score.verdict);
      showTips(data.viral_score.tips);
    }
    if (data.info) showVideoInfo(data.info);

    toast('Video processed successfully!');
  } catch (err) {
    document.getElementById('processingMsg').style.display = 'none';
    toast('Processing error: ' + err.message);
  }
});

/* ── Send to publisher ───────────────────────────────────────────────────────── */
document.getElementById('sendToPublishBtn').addEventListener('click', () => {
  if (!state.processedFile) return;
  document.getElementById('pubSelectedFile').textContent = '✅ ' + state.processedFile;
  state.pubVideoFile = state.processedFile;
  // Switch tab
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelector('[data-tab="publisher"]').classList.add('active');
  document.getElementById('tab-publisher').classList.add('active');
});

/* ── Optimizer Tab ───────────────────────────────────────────────────────────── */

// Hashtags
document.getElementById('genHashBtn').addEventListener('click', async () => {
  const category = document.getElementById('hashCategory').value;
  const count = parseInt(document.getElementById('hashCount').value);
  const rawKw = document.getElementById('hashKeywords').value.trim();
  const keywords = rawKw ? rawKw.split(',').map(k => k.trim()).filter(Boolean) : [];

  const resp = await fetch('/api/viral/hashtags', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category, keywords, count }),
  });
  const data = await resp.json();
  const out = document.getElementById('hashtagOutput');
  out.innerHTML = data.hashtags.map(h => `<span class="hashtag-chip" title="Click to copy" onclick="copyText('${h}')">${h}</span>`).join('');
  document.getElementById('copyHashBtn').style.display = 'inline-flex';
});

document.getElementById('copyHashBtn').addEventListener('click', () => {
  const tags = [...document.querySelectorAll('.hashtag-chip')].map(el => el.textContent).join(' ');
  copyText(tags);
  toast('Hashtags copied!');
});

// Caption
document.getElementById('genCaptionBtn').addEventListener('click', async () => {
  const topic = document.getElementById('captionTopic').value.trim();
  const include_cta = document.getElementById('captionCTA').checked;
  const resp = await fetch('/api/viral/caption', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ topic, include_cta }),
  });
  const data = await resp.json();
  const out = document.getElementById('captionOutput');
  out.value = data.caption;
  document.getElementById('copyCaptionBtn').style.display = 'inline-flex';
});

document.getElementById('copyCaptionBtn').addEventListener('click', () => {
  copyText(document.getElementById('captionOutput').value);
  toast('Caption copied!');
});

// Schedule
document.getElementById('scheduleBtn').addEventListener('click', async () => {
  const tz = document.getElementById('tzSelect').value;
  const resp = await fetch(`/api/viral/schedule?tz=${tz}`);
  const data = await resp.json();
  const out = document.getElementById('scheduleOutput');
  out.innerHTML = data.schedule.map(s => `
    <div class="sched-item">
      <span>${s.day}</span>
      <span class="sched-time">${s.time}</span>
    </div>
  `).join('');
});

// Trending sounds
document.getElementById('soundsBtn').addEventListener('click', async () => {
  const resp = await fetch('/api/viral/sounds');
  const data = await resp.json();
  const out = document.getElementById('soundsOutput');
  out.innerHTML = data.sounds.map(s => `
    <div class="sound-item">
      <div>
        <div class="sound-name">${s.name}</div>
        <div class="sound-meta">${s.genre}</div>
      </div>
      <div class="sound-meta">${s.uses} uses</div>
    </div>
  `).join('');
});

/* ── Publisher Tab ───────────────────────────────────────────────────────────── */

// Save access token
document.getElementById('saveTokenBtn').addEventListener('click', () => {
  const token = document.getElementById('accessTokenInput').value.trim();
  if (token) {
    state.accessToken = token;
    localStorage.setItem('tiktok_access_token', token);
    toast('Token saved!');
  }
});
if (state.accessToken) document.getElementById('accessTokenInput').value = state.accessToken;

// Publisher upload zone
const pubUploadZone = document.getElementById('pubUploadZone');
const pubVideoInput = document.getElementById('pubVideoInput');
pubUploadZone.addEventListener('click', () => pubVideoInput.click());
pubVideoInput.addEventListener('change', async e => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('video', file);
  toast('Uploading video...');
  const resp = await fetch('/api/upload', { method: 'POST', body: fd });
  const data = await resp.json();
  if (data.filename) {
    state.pubVideoFile = data.filename;
    document.getElementById('pubSelectedFile').textContent = '✅ ' + file.name;
    toast('Video ready to post!');
  }
});

// OAuth
document.getElementById('oauthBtn').addEventListener('click', async () => {
  const redirect = window.location.origin + '/auth/callback';
  const resp = await fetch('/api/tiktok/auth-url?redirect_uri=' + encodeURIComponent(redirect));
  const data = await resp.json();
  if (data.auth_url) window.open(data.auth_url, '_blank');
  else toast('Set TIKTOK_CLIENT_KEY in .env first');
});

// Post now
document.getElementById('postNowBtn').addEventListener('click', async () => {
  if (!state.pubVideoFile) { toast('Please select or upload a video'); return; }
  const title = document.getElementById('pubTitle').value.trim() || 'My TikTok Video';
  const caption = document.getElementById('pubCaption').value.trim();
  const hashRaw = document.getElementById('pubHashtags').value.trim();
  const hashtags = hashRaw ? hashRaw.split(/\s+/) : [];
  const privacy = document.getElementById('pubPrivacy').value;

  const result = document.getElementById('postResult');
  result.style.display = 'none';

  const resp = await fetch('/api/post/now', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      filename: state.pubVideoFile,
      title, caption, hashtags, privacy,
      access_token: state.accessToken,
    }),
  });
  const data = await resp.json();
  result.style.display = 'block';
  if (data.success) {
    result.className = 'post-result success';
    result.innerHTML = `Posted! Publish ID: <strong>${data.publish_id}</strong>`;
    toast('Video posted to TikTok!');
  } else if (data.code) {
    result.style.display = 'none';
    handleApiError(data);
  } else {
    result.className = 'post-result error';
    result.innerHTML = `Error: ${JSON.stringify(data.error || data)}`;
  }
});

// Schedule for later
document.getElementById('scheduleNowBtn').addEventListener('click', () => {
  const picker = document.getElementById('schedulePicker');
  picker.style.display = picker.style.display === 'none' ? 'block' : 'none';
});

document.getElementById('confirmScheduleBtn').addEventListener('click', async () => {
  if (!state.pubVideoFile) { toast('Select a video first'); return; }
  const dt = document.getElementById('scheduleDateTime').value;
  if (!dt) { toast('Pick a date/time'); return; }
  const title = document.getElementById('pubTitle').value.trim() || 'My TikTok Video';
  const caption = document.getElementById('pubCaption').value.trim();
  const hashRaw = document.getElementById('pubHashtags').value.trim();
  const hashtags = hashRaw ? hashRaw.split(/\s+/) : [];
  const privacy = document.getElementById('pubPrivacy').value;
  const scheduledTime = new Date(dt).toISOString().slice(0, 16);

  const resp = await fetch('/api/post/schedule', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      filename: state.pubVideoFile,
      title, caption, hashtags, privacy,
      scheduled_time: scheduledTime,
    }),
  });
  const data = await resp.json();
  if (data.success) {
    toast('Post scheduled!');
    document.getElementById('schedulePicker').style.display = 'none';
  } else {
    toast('Scheduling failed: ' + JSON.stringify(data.error));
  }
});

/* ── Scheduler Tab ───────────────────────────────────────────────────────────── */
document.getElementById('refreshScheduleBtn').addEventListener('click', loadScheduledPosts);

async function loadScheduledPosts() {
  const resp = await fetch('/api/post/scheduled');
  const data = await resp.json();
  const list = document.getElementById('scheduledList');
  if (!data.posts || data.posts.length === 0) {
    list.innerHTML = '<p class="empty-state">No scheduled posts yet.</p>';
    return;
  }
  list.innerHTML = data.posts.map(p => `
    <div class="scheduled-card" id="scard-${p.id}">
      <div class="sched-info">
        <h4>${p.title}</h4>
        <p>Scheduled: ${p.scheduled_time} UTC</p>
        <p>${p.hashtags ? p.hashtags.join(' ') : ''}</p>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;align-items:flex-end">
        <span class="sched-status status-${p.status}">${p.status}</span>
        ${p.status === 'pending' ? `<button class="btn btn-sm btn-outline" onclick="deleteScheduled('${p.id}')">Delete</button>` : ''}
      </div>
    </div>
  `).join('');
}

async function deleteScheduled(id) {
  await fetch(`/api/post/scheduled/${id}`, { method: 'DELETE' });
  toast('Scheduled post removed');
  loadScheduledPosts();
}

/* ── Connect TikTok button ───────────────────────────────────────────────────── */
document.getElementById('connectTikTokBtn').addEventListener('click', () => {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelector('[data-tab="publisher"]').classList.add('active');
  document.getElementById('tab-publisher').classList.add('active');
});

/* ── Helpers ─────────────────────────────────────────────────────────────────── */
function copyText(text) {
  navigator.clipboard.writeText(text).then(() => toast('Copied!')).catch(() => {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    toast('Copied!');
  });
}
