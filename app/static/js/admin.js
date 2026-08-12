/* ========================================================
   Admin dashboard
   ======================================================== */
'use strict';

let currentPage = 1;
const PAGE_SIZE = 50;
let assignModalAttendeeId = null;
let resetModalAttendeeId  = null;

// ── Auth guard ─────────────────────────────────────────
async function checkAuth() {
  const res  = await fetch('/api/auth/status');
  const data = await res.json();
  if (!data.authenticated) {
    document.getElementById('auth-guard').hidden = false;
    return false;
  }
  document.getElementById('main-content').hidden = false;
  return true;
}

// ── Stats ──────────────────────────────────────────────
async function loadStats() {
  try {
    const res = await fetch('/api/stats');
    if (res.status === 401) { window.location.href = '/login?next=/admin'; return; }
    const d = await res.json();

    setText('stat-total',     d.total_registered.toLocaleString());
    setText('stat-checkedin', d.checked_in.toLocaleString());
    setText('stat-remaining', d.remaining.toLocaleString());
    setText('stat-rate',      d.checkin_rate_per_hour.toLocaleString());
    setText('stat-dup',       d.duplicate_checkin_attempts.toLocaleString());
    setText('stat-failed',    d.failed_lookups_last_hour.toLocaleString());

    // Progress bar
    const pct  = d.total_registered
      ? Math.round(d.checked_in / d.total_registered * 100)
      : 0;
    const fill = document.getElementById('progress-fill');
    fill.style.width = `${pct}%`;
    fill.setAttribute('aria-valuenow', pct);
    setText('progress-pct', `${pct}%`);
    setText('progress-counts',
      `${d.checked_in.toLocaleString()} of ${d.total_registered.toLocaleString()}`);

    // Last updated time
    setText('last-updated', `Updated ${new Date().toLocaleTimeString()}`);

    // Recent check-ins
    const tbody = document.getElementById('recent-tbody');
    const rows  = d.last_10_checkins || [];
    if (rows.length === 0) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty-state">No check-ins yet</td></tr>';
    } else {
      tbody.innerHTML = '';
      rows.forEach(row => {
        const tr = document.createElement('tr');
        tr.innerHTML =
          `<td class="col-time">${formatDt(row.checked_in_at)}</td>` +
          `<td class="col-name">${esc(row.name || '—')}</td>` +
          `<td class="col-card">${esc(row.id_card_number || '—')}</td>` +
          `<td class="col-tag">${esc(row.tag_number || '—')}</td>` +
          `<td class="col-result">${badge(row.result)}</td>`;
        tbody.appendChild(tr);
      });
    }
    setText('recent-count', `Last ${rows.length} entries`);

    // Last import block
    if (d.last_import) {
      const i = d.last_import;
      document.getElementById('import-status-block').innerHTML =
        `<div><strong>Source:</strong> <span style="word-break:break-all">${esc(i.source)}</span></div>` +
        `<div><strong>Date:</strong> ${formatDt(i.imported_at)}</div>` +
        `<div>` +
          `Read: <strong>${i.records_read}</strong> &nbsp;·&nbsp; ` +
          `Created: <strong>${i.records_created}</strong> &nbsp;·&nbsp; ` +
          `Updated: <strong>${i.records_updated}</strong> &nbsp;·&nbsp; ` +
          `Failed: <strong style="color:${i.records_failed > 0 ? 'var(--color-red)' : 'inherit'}">${i.records_failed}</strong>` +
        `</div>` +
        `<div><strong>Status:</strong> <span class="badge ${i.status === 'SUCCESS' ? 'badge-success' : 'badge-not-registered'}">${i.status}</span></div>`;
    } else {
      document.getElementById('import-status-block').innerHTML =
        '<span style="color:var(--color-text-muted)">No imports yet. <a href="/setup">Import registrations →</a></span>';
    }
  } catch (err) {
    console.error('Stats error:', err);
  }
}

// ── Attendee table ─────────────────────────────────────
async function loadAttendees(page = 1) {
  currentPage = page;
  const search    = document.getElementById('attendee-search').value.trim();
  const checkedIn = document.getElementById('filter-checkedin').checked;

  const params = new URLSearchParams({ page, page_size: PAGE_SIZE });
  if (search)    params.set('search', search);
  if (checkedIn) params.set('checked_in', 'true');

  try {
    const res = await fetch(`/api/attendees?${params}`);
    if (res.status === 401) return;
    const data = await res.json();

    setText('attendee-count', `${data.total.toLocaleString()} attendees`);

    const tbody = document.getElementById('attendee-tbody');
    if (data.attendees.length === 0) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state">No attendees found</td></tr>';
    } else {
      tbody.innerHTML = '';
      data.attendees.forEach(a => {
        const checkedInCell = a.checked_in
          ? `<span class="ci-yes" title="${esc(a.checked_in_at || '')}">✓</span>`
          : `<span class="ci-no">—</span>`;

        const assignBtn =
          `<button class="action-btn" data-action="assign" data-id="${a.id}" ` +
          `data-name="${esc(a.name)}" title="Assign ID card / tag">ID&nbsp;/&nbsp;Tag</button>`;

        const resetBtn = a.checked_in
          ? `<button class="action-btn action-btn-danger" data-action="reset" ` +
            `data-id="${a.id}" data-name="${esc(a.name)}" title="Reset check-in">Reset</button>`
          : '';

        const tr = document.createElement('tr');
        tr.innerHTML =
          `<td class="col-id">${a.id}</td>` +
          `<td class="col-name">${esc(a.name)}</td>` +
          `<td class="col-reg">${esc(a.registration_id || '—')}</td>` +
          `<td class="col-org">${esc(a.organization || '—')}</td>` +
          `<td class="col-card">${esc(a.id_card_number || '—')}</td>` +
          `<td class="col-tag">${esc(a.tag_number || '—')}</td>` +
          `<td class="col-ci">${checkedInCell}</td>` +
          `<td class="col-actions">${assignBtn}${resetBtn}</td>`;
        tbody.appendChild(tr);
      });
    }

    renderPagination(page, Math.ceil(data.total / PAGE_SIZE));
  } catch (err) {
    console.error('Attendee load error:', err);
  }
}

function renderPagination(current, total) {
  const el = document.getElementById('attendee-pagination');
  el.innerHTML = '';
  if (total <= 1) return;

  const makeBtn = (label, page, active = false) => {
    const btn = document.createElement('button');
    btn.textContent = label;
    if (active) btn.classList.add('active');
    btn.addEventListener('click', () => loadAttendees(page));
    el.appendChild(btn);
  };

  // Always show: first, prev, window around current, next, last
  makeBtn('‹', Math.max(1, current - 1));

  const range = 4;
  const start = Math.max(1, current - range);
  const end   = Math.min(total, current + range);

  if (start > 1) { makeBtn('1', 1); if (start > 2) el.appendChild(ellipsis()); }
  for (let i = start; i <= end; i++) makeBtn(i, i, i === current);
  if (end < total) { if (end < total - 1) el.appendChild(ellipsis()); makeBtn(total, total); }

  makeBtn('›', Math.min(total, current + 1));

  const info = document.createElement('span');
  info.textContent = ` Page ${current} of ${total}`;
  info.style.cssText = 'font-size:0.78rem;color:var(--color-text-muted);align-self:center';
  el.appendChild(info);
}

function ellipsis() {
  const s = document.createElement('span');
  s.textContent = '…';
  s.style.cssText = 'align-self:center;color:var(--color-text-muted);padding:0 0.2rem';
  return s;
}

// ── Table action delegation ────────────────────────────
document.getElementById('attendee-tbody').addEventListener('click', (e) => {
  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  const { action, id, name } = btn.dataset;
  if (action === 'assign') openAssignModal(parseInt(id), name);
  if (action === 'reset')  openResetModal(parseInt(id), name);
});

// ── Assign Modal ───────────────────────────────────────
function openAssignModal(id, name) {
  assignModalAttendeeId = id;
  document.getElementById('modal-attendee-name').textContent = name;
  document.getElementById('modal-id-card').value = '';
  document.getElementById('modal-tag').value = '';
  document.getElementById('modal-error').hidden = true;
  document.getElementById('assign-modal').hidden = false;
  document.getElementById('modal-id-card').focus();
}

function closeAssignModal() {
  document.getElementById('assign-modal').hidden = true;
  assignModalAttendeeId = null;
}

document.getElementById('modal-cancel').addEventListener('click', closeAssignModal);

document.getElementById('modal-save').addEventListener('click', async () => {
  const id    = assignModalAttendeeId;
  const card  = document.getElementById('modal-id-card').value.trim();
  const tag   = document.getElementById('modal-tag').value.trim();
  const errEl = document.getElementById('modal-error');
  errEl.hidden = true;

  const btn = document.getElementById('modal-save');
  btn.disabled = true;
  btn.textContent = 'Saving…';

  try {
    // Assign ID card (explicit value or auto if blank)
    const cardRes = await fetch(`/api/attendees/${id}/assign-id`, {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({ id_card_number: card }),
    });
    if (!cardRes.ok) {
      const e = await cardRes.json();
      errEl.textContent = e.detail || 'Error assigning ID card';
      errEl.hidden = false;
      return;
    }

    // Assign tag only if a value was provided
    if (tag) {
      const tagRes = await fetch(`/api/attendees/${id}/assign-tag`, {
        method : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body   : JSON.stringify({ tag_number: tag }),
      });
      if (!tagRes.ok) {
        const e = await tagRes.json();
        errEl.textContent = e.detail || 'Error assigning tag';
        errEl.hidden = false;
        return;
      }
    }

    closeAssignModal();
    loadAttendees(currentPage);
  } catch (err) {
    errEl.textContent = 'Network error. Try again.';
    errEl.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = 'Assign';
  }
});

// ── Reset Modal ────────────────────────────────────────
function openResetModal(id, name) {
  resetModalAttendeeId = id;
  document.getElementById('reset-attendee-name').textContent = name;
  document.getElementById('reset-reason').value = '';
  document.getElementById('reset-error').hidden = true;
  document.getElementById('reset-modal').hidden = false;
  document.getElementById('reset-reason').focus();
}

function closeResetModal() {
  document.getElementById('reset-modal').hidden = true;
  resetModalAttendeeId = null;
}

document.getElementById('reset-cancel').addEventListener('click', closeResetModal);

document.getElementById('reset-confirm').addEventListener('click', async () => {
  const id     = resetModalAttendeeId;
  const reason = document.getElementById('reset-reason').value.trim();
  const errEl  = document.getElementById('reset-error');
  errEl.hidden = true;

  if (!reason) {
    errEl.textContent = 'Please enter a reason for the audit log.';
    errEl.hidden = false;
    document.getElementById('reset-reason').focus();
    return;
  }

  const btn = document.getElementById('reset-confirm');
  btn.disabled = true;
  btn.textContent = 'Resetting…';

  try {
    const res = await fetch(`/api/checkin/${id}/reset`, {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({ reason, operator: 'admin' }),
    });
    if (!res.ok) {
      const e = await res.json();
      errEl.textContent = e.detail || 'Error resetting check-in';
      errEl.hidden = false;
      return;
    }
    closeResetModal();
    loadAttendees(currentPage);
    loadStats();
  } catch (err) {
    errEl.textContent = 'Network error. Try again.';
    errEl.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = 'Reset Check-In';
  }
});

// ── Controls ───────────────────────────────────────────
document.getElementById('refresh-btn').addEventListener('click', () => {
  loadStats();
  loadAttendees(currentPage);
});

document.getElementById('sync-btn').addEventListener('click', async () => {
  const btn = document.getElementById('sync-btn');
  btn.textContent = 'Syncing…';
  btn.disabled = true;
  try {
    const res = await fetch('/api/admin/sync', { method: 'POST' });
    const d   = await res.json();
    showToast(d.message || 'Sync started in background');
  } catch (_) {
    showToast('Sync failed — check server logs', true);
  } finally {
    btn.textContent = '☁ Sync Now';
    btn.disabled = false;
  }
});

document.getElementById('backup-btn').addEventListener('click', async () => {
  const btn = document.getElementById('backup-btn');
  btn.textContent = 'Backing up…';
  btn.disabled = true;
  try {
    const res = await fetch('/api/admin/backup', { method: 'POST' });
    const d   = await res.json();
    showToast(`Backup saved: ${d.backup_file}`);
  } catch (_) {
    showToast('Backup failed', true);
  } finally {
    btn.textContent = '💾 Backup DB';
    btn.disabled = false;
  }
});

document.getElementById('logout-btn').addEventListener('click', async () => {
  await fetch('/api/auth/logout', { method: 'POST' });
  window.location.href = '/login';
});

document.getElementById('search-btn').addEventListener('click', () => loadAttendees(1));
document.getElementById('clear-search-btn').addEventListener('click', () => {
  document.getElementById('attendee-search').value = '';
  document.getElementById('filter-checkedin').checked = false;
  loadAttendees(1);
});
document.getElementById('attendee-search').addEventListener('keydown', e => {
  if (e.key === 'Enter') loadAttendees(1);
});
document.getElementById('filter-checkedin').addEventListener('change', () => loadAttendees(1));

// Close modals on backdrop click
document.getElementById('assign-modal').addEventListener('click', e => {
  if (e.target === e.currentTarget) closeAssignModal();
});
document.getElementById('reset-modal').addEventListener('click', e => {
  if (e.target === e.currentTarget) closeResetModal();
});

// Close modals on Escape key
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    closeAssignModal();
    closeResetModal();
  }
});

// ── Toast notification ─────────────────────────────────
function showToast(msg, isError = false) {
  const existing = document.getElementById('toast');
  if (existing) existing.remove();

  const t = document.createElement('div');
  t.id = 'toast';
  t.textContent = msg;
  t.style.cssText = `
    position:fixed; bottom:1.5rem; right:1.5rem; z-index:999;
    background:${isError ? '#450a0a' : '#052e16'};
    border:1px solid ${isError ? '#b91c1c' : '#16a34a'};
    color:${isError ? '#fca5a5' : '#4ade80'};
    padding:0.75rem 1.25rem; border-radius:0.6rem;
    font-size:0.88rem; max-width:360px;
    box-shadow:0 4px 20px rgba(0,0,0,0.4);
    animation:fadeIn 0.2s ease;
  `;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 4000);
}

// ── Helpers ────────────────────────────────────────────
function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatDt(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit',
    });
  } catch (_) { return iso; }
}

function badge(result) {
  const map = {
    SUCCESS            : ['badge-success',        'SUCCESS'],
    ALREADY_CHECKED_IN : ['badge-already',         'DUPLICATE'],
    NOT_REGISTERED     : ['badge-not-registered',  'NOT FOUND'],
    OVERRIDE           : ['badge-override',         'OVERRIDE'],
  };
  const [cls, label] = map[result] || ['badge-override', result];
  return `<span class="badge ${cls}">${label}</span>`;
}

// ── Init ───────────────────────────────────────────────
(async () => {
  const ok = await checkAuth();
  if (!ok) return;
  loadStats();
  loadAttendees(1);
  // Auto-refresh stats every 15 s
  setInterval(loadStats, 15_000);
})();
