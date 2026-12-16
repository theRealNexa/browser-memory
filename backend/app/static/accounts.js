// Account management page. All IDs come from the backend; this page never creates one.

const PROVIDER_LABEL = { chatgpt: 'ChatGPT', claude: 'Claude', gemini: 'Gemini' };
const API = '/api/accounts';

const addForm = document.getElementById('add-form');
const providerEl = document.getElementById('provider');
const emailEl = document.getElementById('email');
const nameEl = document.getElementById('name');
const messageEl = document.getElementById('message');
const rowsEl = document.getElementById('rows');
const tableEl = document.getElementById('accounts');
const emptyEl = document.getElementById('empty');

const editDialog = document.getElementById('edit-dialog');
const editForm = document.getElementById('edit-form');
const editNameEl = document.getElementById('edit-name');
const editEmailEl = document.getElementById('edit-email');
const editErrorEl = document.getElementById('edit-error');
let editingId = null;

function formatError(data, status) {
  if (!data) return `Request failed (${status}).`;
  if (typeof data.detail === 'string') return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((d) => `${(d.loc || []).slice(1).join('.') || 'input'}: ${d.msg}`)
      .join('; ');
  }
  return `Request failed (${status}).`;
}

async function request(method, url, body) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const res = await fetch(url, options);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(formatError(data, res.status));
  return data;
}

function showMessage(text, isError = false) {
  messageEl.textContent = text;
  messageEl.className = isError ? 'error' : '';
  messageEl.hidden = false;
}

function cell(child) {
  const td = document.createElement('td');
  if (typeof child === 'string') td.textContent = child;
  else td.append(child);
  return td;
}

function button(label, className, onClick) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = `small ${className}`.trim();
  b.textContent = label;
  b.addEventListener('click', onClick);
  return b;
}

function renderRow(account) {
  const tr = document.createElement('tr');
  tr.append(cell(account.display_name));
  tr.append(cell(PROVIDER_LABEL[account.provider] ?? account.provider));
  tr.append(cell(account.email));

  const idWrap = document.createElement('div');
  idWrap.className = 'id-cell';
  const code = document.createElement('code');
  code.textContent = account.id;
  idWrap.append(code);
  idWrap.append(
    button('Copy', 'secondary', async (event) => {
      try {
        await navigator.clipboard.writeText(account.id);
        event.target.textContent = 'Copied';
        setTimeout(() => (event.target.textContent = 'Copy'), 1200);
      } catch {
        showMessage('Could not copy to the clipboard.', true);
      }
    }),
  );
  tr.append(cell(idWrap));

  const actions = document.createElement('div');
  actions.className = 'row-actions';
  actions.append(button('Edit', 'secondary', () => openEdit(account)));
  actions.append(button('Delete', 'danger', () => removeAccount(account)));
  tr.append(cell(actions));
  return tr;
}

async function load() {
  try {
    const accounts = await request('GET', API);
    rowsEl.replaceChildren(...accounts.map(renderRow));
    tableEl.hidden = accounts.length === 0;
    emptyEl.hidden = accounts.length !== 0;
  } catch (err) {
    showMessage(`Could not load accounts: ${err.message}`, true);
  }
}

addForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    const created = await request('POST', API, {
      provider: providerEl.value,
      email: emailEl.value,
      display_name: nameEl.value,
    });
    showMessage(`Added "${created.display_name}". Browser Memory ID: ${created.id}`);
    addForm.reset();
    await load();
  } catch (err) {
    showMessage(err.message, true);
  }
});

function openEdit(account) {
  editingId = account.id;
  editNameEl.value = account.display_name;
  editEmailEl.value = account.email;
  editErrorEl.hidden = true;
  editDialog.showModal();
}

document.getElementById('edit-cancel').addEventListener('click', () => editDialog.close());

editForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    await request('PATCH', `${API}/${encodeURIComponent(editingId)}`, {
      display_name: editNameEl.value,
      email: editEmailEl.value,
    });
    editDialog.close();
    showMessage('Account updated.');
    await load();
  } catch (err) {
    editErrorEl.textContent = err.message;
    editErrorEl.hidden = false;
  }
});

async function removeAccount(account) {
  const ok = window.confirm(
    `Delete "${account.display_name}" (${account.email})? This cannot be undone.`,
  );
  if (!ok) return;
  try {
    await request('DELETE', `${API}/${encodeURIComponent(account.id)}`);
    showMessage(`Deleted "${account.display_name}".`);
    await load();
  } catch (err) {
    showMessage(err.message, true);
  }
}

load();