/* ========================================================
   Check-in page — fast attendee verification
   ======================================================== */
'use strict';

const input       = document.getElementById('identifier-input');
const verifyBtn   = document.getElementById('verify-btn');
const panels      = {
  input    : document.getElementById('input-panel'),
  verified : document.getElementById('result-verified'),
  duplicate: document.getElementById('result-duplicate'),
  notfound : document.getElementById('result-notfound'),
};
const connStatus  = document.getElementById('connection-status');
const statsEl     = document.getElementById('stats-display');

// Config (can be injected via meta tag if needed)
const RESULT_DISPLAY_MS = 4000;
let countdownTimer = null;
let returnTimer    = null;

// ── Audio feedback ─────────────────────────────────────
const AudioCtx = window.AudioContext || window.webkitAudioContext;
let audioCtx = null;

function getAudioCtx() {
  if (!audioCtx) {
    try { audioCtx = new AudioCtx(); } catch (_) {}
  }
  return audioCtx;
}

function playTone(freq, duration, type = 'sine', gainVal = 0.3) {
  const ctx = getAudioCtx();
  if (!ctx) return;
  try {
    const osc  = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, ctx.currentTime);
    gain.gain.setValueAtTime(gainVal, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(ctx.currentTime);
    osc.stop(ctx.currentTime + duration);
  } catch (_) {}
}

function playSuccess() {
  playTone(880, 0.15);
  setTimeout(() => playTone(1320, 0.2), 120);
}

function playError() {
  playTone(220, 0.3, 'sawtooth', 0.2);
}

function playWarning() {
  playTone(440, 0.2, 'triangle', 0.25);
  setTimeout(() => playTone(330, 0.2, 'triangle', 0.25), 200);
}

// ── Panel management ───────────────────────────────────
function showPanel(name) {
  Object.entries(panels).forEach(([key, el]) => {
    el.hidden = key !== name;
  });
}

function resetToInput() {
  clearTimeout(returnTimer);
  clearTimeout(countdownTimer);
  input.value = '';
  showPanel('input');
  input.focus();
  loadStats();
}

function startCountdown(countdownEl, ms, onDone) {
  let remaining = Math.ceil(ms / 1000);
  countdownEl.textContent = `Returning in ${remaining}s…`;
  countdownTimer = setInterval(() => {
    remaining--;
    if (remaining <= 0) {
      clearInterval(countdownTimer);
      countdownEl.textContent = '';
      onDone();
    } else {
      countdownEl.textContent = `Returning in ${remaining}s…`;
    }
  }, 1000);
}

// ── Populate verified panel ────────────────────────────
function showVerified(attendee) {
  document.getElementById('res-name').textContent = attendee.name;
  setDetail('res-reg-row', 'res-reg', attendee.registration_id);
  setDetail('res-org-row', 'res-org', attendee.organization);
  setDetail('res-card-row', 'res-card', attendee.id_card_number);
  setDetail('res-tag-row', 'res-tag', attendee.tag_number);

  showPanel('verified');
  playSuccess();
  startCountdown(
    document.getElementById('countdown-verified'),
    RESULT_DISPLAY_MS,
    resetToInput
  );
  returnTimer = setTimeout(resetToInput, RESULT_DISPLAY_MS);
}

function showDuplicate(attendee) {
  document.getElementById('dup-name').textContent = attendee.name;
  document.getElementById('dup-time').textContent =
    attendee.checked_in_at ? formatDatetime(attendee.checked_in_at) : '—';
  setDetail('dup-card-row', 'dup-card', attendee.id_card_number);
  setDetail('dup-tag-row', 'dup-tag', attendee.tag_number);

  showPanel('duplicate');
  playWarning();
  startCountdown(
    document.getElementById('countdown-duplicate'),
    RESULT_DISPLAY_MS + 2000,
    resetToInput
  );
  returnTimer = setTimeout(resetToInput, RESULT_DISPLAY_MS + 2000);
}

function showNotFound() {
  showPanel('notfound');
  playError();
  startCountdown(
    document.getElementById('countdown-notfound'),
    RESULT_DISPLAY_MS,
    resetToInput
  );
  returnTimer = setTimeout(resetToInput, RESULT_DISPLAY_MS);
}

function setDetail(rowId, valueId, value) {
  const row = document.getElementById(rowId);
  const val = document.getElementById(valueId);
  if (value) {
    val.textContent = value;
    row.hidden = false;
  } else {
    row.hidden = true;
  }
}

function formatDatetime(iso) {
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
  } catch (_) {
    return iso;
  }
}

// ── Verify ─────────────────────────────────────────────
async function verify() {
  const identifier = input.value.trim();
  if (!identifier) return;

  verifyBtn.disabled = true;
  verifyBtn.textContent = '…';

  try {
    const res = await fetch('/api/checkin', {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({ identifier }),
    });

    const data = await res.json();

    if (data.status === 'VERIFIED') {
      showVerified(data.attendee);
    } else if (data.status === 'ALREADY_CHECKED_IN') {
      showDuplicate(data.attendee);
    } else {
      showNotFound();
    }
  } catch (err) {
    // Network failure — show not found with offline notice
    connStatus.textContent = '● OFFLINE';
    connStatus.className = 'status-pill status-offline';
    showNotFound();
  } finally {
    verifyBtn.disabled = false;
    verifyBtn.textContent = 'VERIFY';
  }
}

// ── Stats ──────────────────────────────────────────────
async function loadStats() {
  try {
    const res  = await fetch('/api/health');
    const data = await res.json();
    statsEl.textContent =
      `${data.checked_in.toLocaleString()} / ${data.attendees.toLocaleString()} checked in`;
    connStatus.textContent = '● ONLINE';
    connStatus.className = 'status-pill status-online';
  } catch (_) {
    connStatus.textContent = '● OFFLINE';
    connStatus.className = 'status-pill status-offline';
  }
}

// ── Event listeners ────────────────────────────────────
verifyBtn.addEventListener('click', () => {
  clearTimeout(returnTimer);
  clearInterval(countdownTimer);
  verify();
});

input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    clearTimeout(returnTimer);
    clearInterval(countdownTimer);
    // If a result is showing, go back to input
    if (!panels.input.hidden) {
      verify();
    } else {
      resetToInput();
    }
  }
  if (e.key === 'Escape') {
    e.preventDefault();
    resetToInput();
  }
});

// Click on any result panel returns to input immediately
['result-verified', 'result-duplicate', 'result-notfound'].forEach(id => {
  document.getElementById(id).addEventListener('click', resetToInput);
});

// ── Init ───────────────────────────────────────────────
showPanel('input');
input.focus();
loadStats();
// Refresh stats every 30 s
setInterval(loadStats, 30_000);
