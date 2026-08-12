/* ========================================================
   Import / Setup page
   ======================================================== */
'use strict';

let previewHeaders = [];
let previewRows    = [];
let totalRows      = 0;

const INTERNAL_FIELDS = [
  { key: 'name',               label: 'Name *' },
  { key: 'phone',              label: 'Phone' },
  { key: 'email',              label: 'Email' },
  { key: 'registration_id',   label: 'Registration ID' },
  { key: 'organization',      label: 'Organisation' },
  { key: 'designation',       label: 'Designation / Role' },
  { key: 'event_type',        label: 'Event Type / Category' },
  { key: 'registration_status', label: 'Registration Status' },
  { key: 'id_card_number',    label: 'ID Card Number' },
  { key: 'tag_number',        label: 'Tag Number' },
];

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

// ── Method toggle ──────────────────────────────────────
document.querySelectorAll('input[name="import-method"]').forEach(radio => {
  radio.addEventListener('change', () => {
    document.getElementById('api-notice').hidden  = radio.value !== 'api';
    document.getElementById('csv-notice').hidden  = radio.value !== 'csv';
  });
});

// ── Fetch & Preview ────────────────────────────────────
document.getElementById('fetch-btn').addEventListener('click', fetchPreview);

async function fetchPreview() {
  const url    = document.getElementById('sheet-url').value.trim();
  const method = document.querySelector('input[name="import-method"]:checked').value;
  const sheet  = document.getElementById('sheet-name').value.trim();
  const errEl  = document.getElementById('fetch-error');
  errEl.hidden = true;

  if (!url) {
    errEl.textContent = 'Please enter a Google Sheet URL.';
    errEl.hidden = false;
    return;
  }

  const btn = document.getElementById('fetch-btn');
  btn.textContent = 'Fetching…';
  btn.disabled = true;

  try {
    const res = await fetch('/api/import/preview', {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({
        source_url   : url,
        import_method: method,
        sheet_name   : sheet || undefined,
        max_rows     : 10,
      }),
    });

    if (res.status === 401) {
      window.location.href = '/login?next=/setup';
      return;
    }

    const data = await res.json();

    if (!res.ok) {
      errEl.textContent = data.detail || 'Failed to fetch sheet.';
      errEl.hidden = false;
      return;
    }

    previewHeaders = data.headers;
    previewRows    = data.rows;
    totalRows      = data.total_rows;

    renderMappingGrid(data.suggested_mapping);
    renderPreviewTable();
    document.getElementById('preview-total').textContent = totalRows;
    document.getElementById('step-mapping').hidden = false;
    document.getElementById('step-mapping').scrollIntoView({ behavior: 'smooth' });
    loadImportHistory();
  } catch (err) {
    errEl.textContent = 'Network error: ' + err.message;
    errEl.hidden = false;
  } finally {
    btn.textContent = 'Fetch & Preview';
    btn.disabled = false;
  }
}

function renderMappingGrid(suggested) {
  const grid = document.getElementById('mapping-grid');
  grid.innerHTML = '';

  INTERNAL_FIELDS.forEach(field => {
    const labelEl = document.createElement('div');
    labelEl.className = 'map-label';
    labelEl.textContent = field.label;

    const select = document.createElement('select');
    select.id = `map-${field.key}`;

    const blank = document.createElement('option');
    blank.value = '';
    blank.textContent = '— not mapped —';
    select.appendChild(blank);

    previewHeaders.forEach(h => {
      const opt = document.createElement('option');
      opt.value = h;
      opt.textContent = h;
      if (suggested[field.key] === h) opt.selected = true;
      select.appendChild(opt);
    });

    grid.appendChild(labelEl);
    grid.appendChild(select);
  });
}

function renderPreviewTable() {
  const thead = document.getElementById('preview-thead');
  const tbody = document.getElementById('preview-tbody');

  thead.innerHTML = '<tr>' + previewHeaders.map(h => `<th>${esc(h)}</th>`).join('') + '</tr>';
  tbody.innerHTML = '';

  previewRows.forEach(row => {
    const tr = document.createElement('tr');
    tr.innerHTML = previewHeaders.map(h => `<td>${esc(row[h] ?? '')}</td>`).join('');
    tbody.appendChild(tr);
  });
}

// ── Validate ───────────────────────────────────────────
document.getElementById('validate-btn').addEventListener('click', async () => {
  const mapping  = getMapping();
  const url      = document.getElementById('sheet-url').value.trim();
  const method   = document.querySelector('input[name="import-method"]:checked').value;
  const sheet    = document.getElementById('sheet-name').value.trim();
  const warnBlock = document.getElementById('warnings-block');

  const res = await fetch('/api/import/preview', {
    method : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body   : JSON.stringify({
      source_url   : url,
      import_method: method,
      sheet_name   : sheet || undefined,
      max_rows     : 99999,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    warnBlock.innerHTML = `<h4>Error</h4><p>${esc(data.detail)}</p>`;
    warnBlock.hidden = false;
    return;
  }

  // Client-side duplicate check on preview rows
  const allRows = data.rows;
  const warnings = [];
  const phones = {}, emails = {}, regs = {};

  allRows.forEach(row => {
    if (mapping.phone) {
      const ph = (row[mapping.phone] || '').trim();
      if (ph) phones[ph] = (phones[ph] || 0) + 1;
    }
    if (mapping.email) {
      const em = (row[mapping.email] || '').trim().toLowerCase();
      if (em) emails[em] = (emails[em] || 0) + 1;
    }
    if (mapping.registration_id) {
      const rid = (row[mapping.registration_id] || '').trim();
      if (rid) regs[rid] = (regs[rid] || 0) + 1;
    }
  });

  const dupPh = Object.values(phones).filter(c => c > 1).length;
  const dupEm = Object.values(emails).filter(c => c > 1).length;
  const dupReg = Object.values(regs).filter(c => c > 1).length;
  const noName = mapping.name
    ? allRows.filter(r => !(r[mapping.name] || '').trim()).length
    : 0;

  if (dupPh) warnings.push(`${dupPh} duplicate phone numbers in sheet`);
  if (dupEm) warnings.push(`${dupEm} duplicate email addresses in sheet`);
  if (dupReg) warnings.push(`${dupReg} duplicate registration IDs in sheet`);
  if (noName) warnings.push(`${noName} rows have no name`);

  warnBlock.hidden = false;
  if (warnings.length === 0) {
    warnBlock.innerHTML = '<h4 style="color:var(--color-green)">✓ No issues found</h4>';
  } else {
    warnBlock.innerHTML = `<h4>⚠ Warnings (${warnings.length})</h4>
      <ul>${warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>
      <p style="margin-top:0.5rem;font-size:0.85rem">These are warnings, not errors. You can still import.</p>`;
  }
});

// ── Import ─────────────────────────────────────────────
document.getElementById('import-btn').addEventListener('click', doImport);

async function doImport() {
  const url    = document.getElementById('sheet-url').value.trim();
  const method = document.querySelector('input[name="import-method"]:checked').value;
  const sheet  = document.getElementById('sheet-name').value.trim();
  const errEl  = document.getElementById('import-error');
  const mapping = getMapping();
  errEl.hidden = true;

  if (!mapping.name) {
    errEl.textContent = 'Please map the "Name" column before importing.';
    errEl.hidden = false;
    return;
  }

  const btn = document.getElementById('import-btn');
  btn.textContent = 'Importing…';
  btn.disabled = true;

  try {
    const res = await fetch('/api/import', {
      method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body   : JSON.stringify({
        source_url    : url,
        import_method : method,
        sheet_name    : sheet || undefined,
        column_mapping: mapping,
      }),
    });
    const data = await res.json();

    if (!res.ok) {
      errEl.textContent = data.detail || 'Import failed.';
      errEl.hidden = false;
      return;
    }

    document.getElementById('import-result').innerHTML = `
      <div>Rows read:     <strong>${data.records_read}</strong></div>
      <div>New attendees: <strong>${data.records_created}</strong></div>
      <div>Updated:       <strong>${data.records_updated}</strong></div>
      <div>Failed:        <strong>${data.records_failed}</strong></div>
      <div>Status:        <strong style="color:var(--color-green)">${data.status}</strong></div>
    `;
    document.getElementById('step-result').hidden = false;
    document.getElementById('step-result').scrollIntoView({ behavior: 'smooth' });
    loadImportHistory();
  } catch (err) {
    errEl.textContent = 'Network error: ' + err.message;
    errEl.hidden = false;
  } finally {
    btn.textContent = '▶ Start Import';
    btn.disabled = false;
  }
}

document.getElementById('import-again-btn').addEventListener('click', () => {
  document.getElementById('step-result').hidden = true;
  document.getElementById('step-mapping').hidden = true;
  document.getElementById('sheet-url').value = '';
  document.getElementById('sheet-url').focus();
});

// ── History ────────────────────────────────────────────
async function loadImportHistory() {
  try {
    const res  = await fetch('/api/imports');
    if (!res.ok) return;
    const data = await res.json();
    const tbody = document.getElementById('history-tbody');
    tbody.innerHTML = '';
    data.forEach(i => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${formatDt(i.imported_at)}</td>
        <td style="max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(i.source)}">${esc(i.source)}</td>
        <td>${i.records_read}</td>
        <td>${i.records_created}</td>
        <td>${i.records_updated}</td>
        <td>${i.records_failed}</td>
        <td>${i.status}</td>
      `;
      tbody.appendChild(tr);
    });
  } catch (_) {}
}

document.getElementById('logout-btn').addEventListener('click', async () => {
  await fetch('/api/auth/logout', { method: 'POST' });
  window.location.href = '/login';
});

// ── Helpers ────────────────────────────────────────────
function getMapping() {
  const mapping = {};
  INTERNAL_FIELDS.forEach(f => {
    const sel = document.getElementById(`map-${f.key}`);
    if (sel && sel.value) mapping[f.key] = sel.value;
  });
  return mapping;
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
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' });
  } catch (_) { return iso; }
}

// ── Init ───────────────────────────────────────────────
(async () => {
  const ok = await checkAuth();
  if (!ok) return;
  loadImportHistory();
})();
