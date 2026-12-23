const byId = id => document.getElementById(id);
let currentToolId = '';

/* ── Timezone helpers ──────────────────────────────────────────────── */
function getTimezone() {
  return localStorage.getItem('ttx-tz') || 'America/Phoenix';
}
function formatTime(iso) {
  if (!iso) return '\u2014';
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-US', {
      timeZone: getTimezone(),
      month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
    });
  } catch(_) { return iso; }
}

/* ── Clipboard helper (works on plain HTTP via legacy fallback) ──── */
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch(_){}
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.cssText = 'position:fixed;top:-9999px;left:-9999px;opacity:0';
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch(_){ return false; }
}

function flashBtn(btn, ok, origText) {
  btn.textContent = ok ? 'Copied!' : 'Copy failed';
  btn.style.color = ok ? 'var(--green)' : 'var(--red)';
  setTimeout(() => { btn.textContent = origText; btn.style.color = ''; }, 1500);
}

const SVG_COPY = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>';
const SVG_CHECK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>';
const SVG_X = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>';

function flashIcon(btn, ok) {
  btn.innerHTML = ok ? SVG_CHECK : SVG_X;
  btn.style.color = ok ? 'var(--green)' : 'var(--red)';
  setTimeout(() => { btn.innerHTML = SVG_COPY; btn.style.color = ''; }, 1500);
}

/* ── Tab switching ───────────────────────────────────────────────── */
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-page').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    byId('tab' + btn.dataset.tab.charAt(0).toUpperCase() + btn.dataset.tab.slice(1)).classList.add('active');
  });
});

/* ── RMM tool switcher ────────────────────────────────────────── */
async function loadTools(){
  try {
    const res = await fetch('/api/tools');
    if (!res.ok) return;
    const tools = await res.json();
    const sel = byId('rmmSelect');
    sel.replaceChildren();
    for (const t of tools) {
      const label = t.name + (t.payload_present ? '' : '  \u26a0 no payload');
      sel.append(new Option(label, t.id));
    }
    if (currentToolId) sel.value = currentToolId;
  } catch(_){}
}

byId('rmmSwitch').addEventListener('click', async () => {
  const sel = byId('rmmSelect');
  const toolId = sel.value;
  const msg = byId('rmmMsg');
  if (!toolId) return;
  if (toolId === currentToolId) {
    msg.className = 'switch-msg';
    msg.textContent = 'Already active.';
    return;
  }
  msg.className = 'switch-msg';
  msg.textContent = 'Switching\u2026';
  byId('rmmSwitch').disabled = true;
  try {
    const res = await fetch('/api/switch-rmm', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({tool: toolId}),
    });
    const data = await res.json();
    if (data.ok) {
      msg.className = 'switch-msg ok';
      msg.textContent = '\u2713 ' + data.message;
      currentToolId = toolId;
      updateTermfixLocks();
      refresh();
      loadCredentials();
      loadConfig();
    } else {
      msg.className = 'switch-msg err';
      msg.textContent = data.error;
    }
  } catch(e) {
    msg.className = 'switch-msg err';
    msg.textContent = e.message;
  }
  byId('rmmSwitch').disabled = false;
});

loadTools();

/* ── Lure template switcher ──────────────────────────────────── */
const lureCards = byId('lureCards');
const lureMsg = byId('lureMsg');
let currentLure = 'captcha';

async function loadLure() {
  try {
    const res = await fetch('/api/lure');
    if (!res.ok) return;
    const data = await res.json();
    currentLure = data.active;
    renderLureCards(data.templates);
  } catch(_){}
}

function renderLureCards(templates) {
  lureCards.replaceChildren();
  for (const t of templates) {
    const card = document.createElement('div');
    card.className = 'lure-card' + (t.id === currentLure ? ' active' : '');
    card.dataset.id = t.id;
    card.innerHTML =
      '<div class="lure-card-name"><span class="lure-dot"></span>' + t.name + '</div>' +
      '<div class="lure-card-desc">' + t.description + '</div>';
    card.addEventListener('click', () => switchLure(t.id));
    lureCards.append(card);
  }
}

async function switchLure(id) {
  if (id === currentLure) return;
  lureMsg.className = 'switch-msg';
  lureMsg.textContent = 'Switching\u2026';
  lureCards.querySelectorAll('.lure-card').forEach(c => {
    c.style.pointerEvents = 'none';
    c.style.opacity = c.dataset.id === id ? '1' : '.5';
  });
  try {
    const res = await fetch('/api/lure', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({template: id}),
    });
    const data = await res.json();
    if (data.ok) {
      currentLure = data.active;
      lureMsg.className = 'switch-msg ok';
      lureMsg.textContent = '\u2713 ' + data.message;
    } else {
      lureMsg.className = 'switch-msg err';
      lureMsg.textContent = data.error;
    }
  } catch(e) {
    lureMsg.className = 'switch-msg err';
    lureMsg.textContent = e.message;
  }
  lureCards.querySelectorAll('.lure-card').forEach(c => {
    c.style.pointerEvents = '';
    c.style.opacity = '';
    c.classList.toggle('active', c.dataset.id === currentLure);
  });
}

loadLure();

/* ── Difficulty selector ──────────────────────────────────────── */
const diffSelect = byId('difficulty');
let currentDifficulty = 'normal';

async function loadDifficulty() {
  try {
    const res = await fetch('/api/difficulty');
    if (!res.ok) return;
    const data = await res.json();
    currentDifficulty = data.mode;
    diffSelect.value = data.mode;
  } catch(_){}
}

diffSelect.addEventListener('change', async () => {
  const want = diffSelect.value;
  const prev = currentDifficulty;
  diffSelect.disabled = true;
  try {
    const res = await fetch('/api/difficulty', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({mode: want}),
    });
    const data = await res.json();
    if (data.ok) { currentDifficulty = data.mode; diffSelect.value = data.mode; }
    else diffSelect.value = prev;
  } catch(_) {
    diffSelect.value = prev;
  }
  diffSelect.disabled = false;
});

loadDifficulty();

/* ── Delivery method selector ───────────────────────────────── */
const deliveryRadios = document.querySelectorAll('input[name="delivery"]');
const deliveryStatus = byId('deliveryStatus');
let currentDelivery = 'clickfix';

function showLaunchStatus(element, launch, successText) {
  if (!launch) {
    element.className = 'toggle-status ok';
    element.textContent = '\u2713 ' + successText;
    return;
  }
  element.className = launch.within_budget ? 'toggle-status ok' : 'toggle-status err';
  element.textContent = (launch.within_budget ? '\u2713 ' + successText + ' \u00b7 ' : '\u26a0 ') + launch.message;
}

async function sendDelivery(method) {
  deliveryStatus.className = 'toggle-status';
  deliveryStatus.textContent = 'Applying\u2026';
  try {
    const res = await fetch('/api/delivery', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({method}),
    });
    const data = await res.json();
    if (data.ok) {
      currentDelivery = data.method;
      deliveryRadios.forEach(r => r.checked = r.value === currentDelivery);
      showLaunchStatus(deliveryStatus, data.launch, currentDelivery);
      if (data.flags) syncPayloadCheckboxes(data.flags);
      updateTermfixLocks();
    } else {
      deliveryStatus.className = 'toggle-status err';
      deliveryStatus.textContent = data.error;
    }
  } catch(e) {
    deliveryStatus.className = 'toggle-status err';
    deliveryStatus.textContent = e.message;
  }
}

async function loadDelivery() {
  try {
    const res = await fetch('/api/delivery');
    if (!res.ok) return;
    const data = await res.json();
    currentDelivery = data.method;
    deliveryRadios.forEach(r => r.checked = r.value === currentDelivery);
    showLaunchStatus(deliveryStatus, data.launch, currentDelivery);
    updateTermfixLocks();
  } catch(_){}
}

deliveryRadios.forEach(radio => {
  radio.addEventListener('change', () => {
    if (radio.checked) sendDelivery(radio.value);
  });
});

loadDelivery();

/* ── Staging toggles ────────────────────────────────────────── */
const stCheckboxes = {
  cradle: byId('stCradle'),
  jitter: byId('stJitter'),
};
const stagingStatus = byId('stagingStatus');
let currentStagingFlags = {cradle:false, jitter:false};

function syncStagingCheckboxes(flags) {
  for (const [k, cb] of Object.entries(stCheckboxes)) cb.checked = flags[k];
  currentStagingFlags = {...flags};
}

async function sendStagingFlags(flags) {
  stagingStatus.className = 'toggle-status';
  stagingStatus.textContent = 'Applying\u2026';
  try {
    const res = await fetch('/api/staging', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({flags}),
    });
    const data = await res.json();
    if (data.ok) {
      syncStagingCheckboxes(data.flags);
      showLaunchStatus(stagingStatus, data.launch, 'Applied');
    } else {
      stagingStatus.className = 'toggle-status err';
      stagingStatus.textContent = data.error;
    }
  } catch(e) {
    stagingStatus.className = 'toggle-status err';
    stagingStatus.textContent = e.message;
  }
}

async function loadStaging() {
  try {
    const res = await fetch('/api/staging');
    if (!res.ok) return;
    const data = await res.json();
    syncStagingCheckboxes(data.flags);
    showLaunchStatus(stagingStatus, data.launch, 'Current configuration');
  } catch(_){}
}

for (const [key, cb] of Object.entries(stCheckboxes)) {
  cb.addEventListener('change', () => {
    const flags = {};
    for (const [k, c] of Object.entries(stCheckboxes)) flags[k] = c.checked;
    sendStagingFlags(flags);
  });
}

loadStaging();

/* ── Payload technique toggles ──────────────────────────────── */
const plCheckboxes = {
  amsi: byId('plAmsi'),
  etw: byId('plEtw'),
  strings: byId('plStrings'),
  unhook: byId('plUnhook'),
  mitigation: byId('plMitigation'),
  fileless: byId('plFileless'),
};
const payloadStatus = byId('payloadStatus');
let currentPayloadFlags = {amsi:false, etw:false, strings:false, unhook:false, mitigation:false, fileless:false};

function syncPayloadCheckboxes(flags) {
  for (const [k, cb] of Object.entries(plCheckboxes)) cb.checked = flags[k];
  currentPayloadFlags = {...flags};
  updatePayloadPresetButtons();
  updateTermfixLocks();
}

function updateTermfixLocks() {
  const termLocked = currentDelivery === 'termfix';
  const isCloudflared = currentToolId.startsWith('cloudflared');
  document.querySelectorAll('[data-lockable]').forEach(row => {
    const key = row.dataset.lockable;
    const isLocked =
      (termLocked && (key === 'amsi' || key === 'etw')) ||
      (key === 'fileless' && !isCloudflared);
    row.classList.toggle('locked', isLocked);
    const cb = row.querySelector('input[type=checkbox]');
    if (cb) cb.disabled = isLocked;
  });
}

function updatePayloadPresetButtons() {
  document.querySelectorAll('[data-payload-preset]').forEach(btn => {
    const preset = btn.dataset.payloadPreset;
    if (preset === 'off') {
      const allOff = Object.values(currentPayloadFlags).every(v => !v);
      btn.classList.toggle('active', allOff);
    }
  });
}

async function sendPayloadFlags(flags) {
  payloadStatus.className = 'toggle-status';
  payloadStatus.textContent = 'Applying\u2026';
  try {
    const res = await fetch('/api/payload', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({flags}),
    });
    const data = await res.json();
    if (data.ok) {
      syncPayloadCheckboxes(data.flags);
      showLaunchStatus(payloadStatus, null, 'Applied');
    } else {
      payloadStatus.className = 'toggle-status err';
      payloadStatus.textContent = data.error;
    }
  } catch(e) {
    payloadStatus.className = 'toggle-status err';
    payloadStatus.textContent = e.message;
  }
}

async function loadPayload() {
  try {
    const res = await fetch('/api/payload');
    if (!res.ok) return;
    const data = await res.json();
    syncPayloadCheckboxes(data.flags);
  } catch(_){}
}

for (const [key, cb] of Object.entries(plCheckboxes)) {
  cb.addEventListener('change', () => {
    const flags = {};
    for (const [k, c] of Object.entries(plCheckboxes)) flags[k] = c.checked;
    sendPayloadFlags(flags);
  });
}

document.querySelectorAll('[data-payload-preset]').forEach(btn => {
  btn.addEventListener('click', () => {
    if (btn.dataset.payloadPreset === 'off') {
      const flags = {};
      for (const k of Object.keys(plCheckboxes)) flags[k] = false;
      sendPayloadFlags(flags);
    }
  });
});

loadPayload();

/* ── URL copy button ─────────────────────────────────────────── */
byId('urlCopy').addEventListener('click', async () => {
  const url = byId('url').textContent;
  if (!url || url === 'Loading\u2026' || url === 'Starting\u2026') return;
  const ok = await copyText(url);
  flashBtn(byId('urlCopy'), ok, 'Copy link');
});

/* ── Credentials (masked values with reveal toggle) ───────────── */
const credContainer = byId('credentialsContainer');
let credentialsCache = null;

async function loadCredentials() {
  try {
    const res = await fetch('/api/credentials');
    if (!res.ok) return;
    credentialsCache = await res.json();
    renderCredentials();
  } catch(_){}
}

function renderCredentials() {
  if (!credentialsCache || !credentialsCache.fields.length) {
    credContainer.innerHTML = '';
    return;
  }
  credContainer.innerHTML = '';
  for (const field of credentialsCache.fields) {
    if (!field.value) {
      const empty = document.createElement('div');
      empty.className = 'cred-empty';
      empty.textContent = field.label + ': not configured';
      credContainer.append(empty);
      continue;
    }
    const row = document.createElement('div');
    row.className = 'cred-row';

    const label = document.createElement('span');
    label.className = 'cred-label';
    label.textContent = field.label;

    const value = document.createElement('span');
    value.className = 'cred-value masked';
    value.textContent = '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022';
    value.dataset.real = field.value;
    value.dataset.visible = 'false';

    const toggle = document.createElement('button');
    toggle.className = 'cred-toggle';
    toggle.title = 'Show / hide';
    toggle.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    toggle.addEventListener('click', () => {
      const show = value.dataset.visible === 'false';
      value.textContent = show ? value.dataset.real : '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022';
      value.className = show ? 'cred-value' : 'cred-value masked';
      value.dataset.visible = show ? 'true' : 'false';
      toggle.innerHTML = show
        ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>'
        : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    });

    const copy = document.createElement('button');
    copy.className = 'cred-copy';
    copy.title = 'Copy to clipboard';
    copy.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>';
    copy.addEventListener('click', async () => {
      const ok = await copyText(field.value);
      flashIcon(copy, ok);
    });

    row.append(label, value, toggle, copy);
    credContainer.append(row);
  }
}

loadCredentials();

/* ── Environment config editor ──────────────────────────────────── */
const configGrid = byId('configGrid');
const configMsg = byId('configMsg');
let configVars = [];

async function loadConfig() {
  try {
    const res = await fetch('/api/config');
    if (!res.ok) return;
    configVars = await res.json();
    renderConfig();
  } catch(_){}
}

function renderConfig() {
  configGrid.replaceChildren();
  const groups = new Map();
  const groupNames = {
    rustdesk: 'RustDesk',
    splashtop: 'Splashtop',
    simplebeacon: 'Beaconator',
  };
  for (const v of configVars) {
    if (!groups.has(v.tool)) {
      const group = document.createElement('div');
      group.className = 'config-group';
      group.dataset.tool = v.tool;
      const heading = document.createElement('h3');
      heading.textContent = groupNames[v.tool] || v.tool;
      group.append(heading);
      groups.set(v.tool, group);
      configGrid.append(group);
    }
    const field = document.createElement('div');
    field.className = 'config-field';
    field.dataset.tool = v.tool;
    const label = document.createElement('label');
    label.textContent = v.label;
    label.setAttribute('for', 'cfg-' + v.env);
    const input = document.createElement('input');
    input.type = 'text';
    input.id = 'cfg-' + v.env;
    input.dataset.env = v.env;
    input.value = v.value;
    input.placeholder = 'not set';
    field.append(label, input);
    groups.get(v.tool).append(field);
  }
}

byId('configSave').addEventListener('click', async () => {
  const changes = {};
  for (const input of configGrid.querySelectorAll('input[data-env]')) {
    changes[input.dataset.env] = input.value;
  }
  configMsg.className = 'config-msg';
  configMsg.textContent = 'Saving\u2026';
  byId('configSave').disabled = true;
  try {
    const res = await fetch('/api/config', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(changes),
    });
    const data = await res.json();
    if (data.ok) {
      configMsg.className = 'config-msg ok';
      configMsg.textContent = '\u2713 ' + data.message;
      loadCredentials();
    } else {
      configMsg.className = 'config-msg err';
      configMsg.textContent = data.error;
    }
  } catch(e) {
    configMsg.className = 'config-msg err';
    configMsg.textContent = e.message;
  }
  byId('configSave').disabled = false;
});

loadConfig();

/* ── Chip helper ──────────────────────────────────────────────── */
function chip(text, type) {
  const span = document.createElement('span');
  span.className = 'chip chip-' + type;
  span.textContent = text;
  return span;
}

/* ── Main refresh loop ────────────────────────────────────────── */
async function refresh(){
  try {
    const [statusResponse, eventsResponse] = await Promise.all([
      fetch('/api/status'), fetch('/api/events')
    ]);
    if (!statusResponse.ok || !eventsResponse.ok) throw new Error('Dashboard API unavailable');
    const status = await statusResponse.json();
    const events = await eventsResponse.json();

    byId('tool').textContent = status.tool;
    currentToolId = status.tool_id;
    byId('rmmSelect').value = currentToolId;
    updateTermfixLocks();
    byId('payload').textContent = status.payload_ready ? 'Present' : 'Missing';
    byId('url').textContent = status.url || 'Starting\u2026';

    /* ── Machine progress ──────────────────────────────────────── */
    const machines = new Map();
    for (const event of events) {
      if (!event.host) continue;
      if (!machines.has(event.host))
        machines.set(event.host, { stage:false, module:'Waiting', password:'\u2014', id:'', toolHint:'' });
      const progress = machines.get(event.host);
      const stage = event.stage;
      if (stage === 'stage1-start') progress.stage = true;
      if (stage.endsWith('-installed') || stage.endsWith('-already-running')) progress.module = 'Installed';
      if (stage.endsWith('-notready') || stage.endsWith('-download-failed')) progress.module = 'Check log';
      if (stage === 'rustdesk-password-set') progress.password = 'Confirmed';
      if (stage === 'rustdesk-password-unverified') progress.password = 'Needs check';
      if (stage === 'rustdesk-password-failed') progress.password = 'Failed';
      if (stage.startsWith('rustdesk-id-') && stage !== 'rustdesk-id-unknown')
        progress.id = stage.replace('rustdesk-id-', '');
      if (stage.startsWith('rmm-start-')) progress.toolHint = stage.replace('rmm-start-', '');
    }

    byId('machines').textContent = machines.size;
    const progressRows = byId('progressRows');
    progressRows.replaceChildren();

    for (const [host, p] of [...machines].sort((a,b) => a[0].localeCompare(b[0]))) {
      const tr = document.createElement('tr');

      const tdHost = document.createElement('td');
      tdHost.textContent = host;
      tr.append(tdHost);

      const tdStage = document.createElement('td');
      tdStage.append(p.stage ? chip('Reached', 'ok') : chip('\u2014', 'wait'));
      tr.append(tdStage);

      const tdMod = document.createElement('td');
      if (p.module === 'Installed') tdMod.append(chip('Installed', 'ok'));
      else if (p.module === 'Check log') tdMod.append(chip('Check log', 'warn'));
      else tdMod.append(chip('Waiting', 'wait'));
      tr.append(tdMod);

      const tdPw = document.createElement('td');
      if (p.password === 'Confirmed') tdPw.append(chip('Confirmed', 'ok'));
      else if (p.password === 'Needs check') tdPw.append(chip('Needs check', 'warn'));
      else if (p.password === 'Failed') tdPw.append(chip('Failed', 'bad'));
      else tdPw.append(chip('\u2014', 'wait'));
      tr.append(tdPw);

      const tdId = document.createElement('td');
      tdId.append(p.id ? chip('Reported', 'ok') : chip('\u2014', 'wait'));
      tr.append(tdId);

      progressRows.append(tr);
    }
    byId('progressEmpty').hidden = machines.size > 0;

    /* ── Available hosts ───────────────────────────────────────── */
    const hostRows = byId('hostRows');
    hostRows.replaceChildren();
    let readyCount = 0;

    for (const [host, p] of [...machines].sort((a,b) => a[0].localeCompare(b[0]))) {
      if (!p.stage) continue;

      const tr = document.createElement('tr');

      const tdHost = document.createElement('td');
      tdHost.textContent = host;
      tr.append(tdHost);

      const tdTool = document.createElement('td');
      tdTool.textContent = p.toolHint || '\u2014';
      tr.append(tdTool);

      const tdConnId = document.createElement('td');
      if (p.id) {
        const idCell = document.createElement('div');
        idCell.className = 'id-cell';
        const idText = document.createElement('span');
        idText.textContent = p.id;
        const copyBtn = document.createElement('button');
        copyBtn.className = 'copy-id';
        copyBtn.title = 'Copy ID';
        copyBtn.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>';
        copyBtn.addEventListener('click', async () => {
          const ok = await copyText(p.id);
          flashIcon(copyBtn, ok);
        });
        idCell.append(idText, copyBtn);
        tdConnId.append(idCell);
      } else {
        tdConnId.append(chip('\u2014', 'wait'));
      }
      tr.append(tdConnId);

      const tdPw = document.createElement('td');
      if (p.password === 'Confirmed') tdPw.append(chip('Confirmed', 'ok'));
      else if (p.password === 'Needs check') tdPw.append(chip('Needs check', 'warn'));
      else if (p.password === 'Failed') tdPw.append(chip('Failed', 'bad'));
      else tdPw.append(chip('\u2014', 'wait'));
      tr.append(tdPw);

      const tdStatus = document.createElement('td');
      const isReady = p.module === 'Installed' && (p.id || p.toolHint !== 'rustdesk');
      if (isReady) { tdStatus.append(chip('Ready', 'ok')); readyCount++; }
      else if (p.module === 'Installed') tdStatus.append(chip('Partial', 'warn'));
      else if (p.module === 'Check log') tdStatus.append(chip('Error', 'bad'));
      else tdStatus.append(chip('In progress', 'wait'));
      tr.append(tdStatus);

      hostRows.append(tr);
    }

    const hasHosts = hostRows.children.length > 0;
    byId('hostEmpty').hidden = hasHosts;
    byId('hostCount').textContent = readyCount + ' ready';

    /* ── Event timeline ────────────────────────────────────────── */
    const filter = byId('machineFilter'), selected = filter.value;
    const hosts = [...new Set(events.map(e => e.host).filter(Boolean))].sort();
    filter.replaceChildren(
      new Option('All machines', ''),
      ...hosts.map(h => new Option(h, h))
    );
    filter.value = hosts.includes(selected) ? selected : '';

    const visible = events.filter(e => !filter.value || e.host === filter.value);
    const rows = byId('rows');
    rows.replaceChildren();

    for (const event of visible.slice(-250).reverse()) {
      const tr = document.createElement('tr');
      for (const value of [formatTime(event.time), event.host, event.user]) {
        const td = document.createElement('td');
        td.textContent = value || '\u2014';
        tr.append(td);
      }
      const stageTd = document.createElement('td');
      const stage = event.stage || '\u2014';
      const urlPrefix = 'cloudflared-url-';
      if (stage.startsWith(urlPrefix)) {
        const tunnelUrl = stage.slice(urlPrefix.length);
        const wrap = document.createElement('span');
        wrap.className = 'stage-url';
        const link = document.createElement('a');
        link.href = tunnelUrl;
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = tunnelUrl;
        const copyBtn = document.createElement('button');
        copyBtn.className = 'copy-url';
        copyBtn.title = 'Copy URL';
        copyBtn.innerHTML = SVG_COPY;
        copyBtn.addEventListener('click', async (e) => {
          e.stopPropagation();
          const ok = await copyText(tunnelUrl);
          flashIcon(copyBtn, ok);
        });
        wrap.append(link, copyBtn);
        stageTd.append(wrap);
      } else {
        stageTd.textContent = stage;
      }
      tr.append(stageTd);
      rows.append(tr);
    }
    byId('empty').hidden = visible.length > 0;
    byId('error').textContent = '';
  } catch(error) {
    byId('error').textContent = error.message;
  }
}

byId('machineFilter').addEventListener('change', refresh);

/* ── Clear events ──────────────────────────────────────────────────── */
byId('clearEvents').addEventListener('click', async () => {
  if (!confirm('Clear all events? This cannot be undone.')) return;
  try {
    const res = await fetch('/api/events/clear', {method:'POST'});
    const data = await res.json();
    if (data.ok) refresh();
    else alert('Clear failed: ' + data.error);
  } catch(e) { alert('Clear failed: ' + e.message); }
});

/* ── Timezone selector ─────────────────────────────────────────────── */
const tzSelect = byId('timezone');
tzSelect.value = getTimezone();
tzSelect.addEventListener('change', () => {
  localStorage.setItem('ttx-tz', tzSelect.value);
  refresh();
});

refresh();
setInterval(refresh, 3000);

