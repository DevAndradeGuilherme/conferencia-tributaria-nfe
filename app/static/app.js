let currentPayload = null;
let taxTable = null;

const $ = (id) => document.getElementById(id);
const fmt = (v) => (v === null || v === undefined || v === '') ? '-' : v;

async function jsonFetch(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = j.detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}

function employee() {
  return ($('employeeNameProcess')?.value || $('employeeNameTable')?.value || $('employeeName')?.value || '').trim() || 'Não informado';
}

function syncEmployee(value) {
  const v = (value || '').trim();
  ['employeeName', 'employeeNameProcess', 'employeeNameTable'].forEach(id => {
    if ($(id) && $(id).value !== v) $(id).value = v;
  });
  localStorage.setItem('ct_employee_name', v);
}

function setupEmployeeFields() {
  const saved = localStorage.getItem('ct_employee_name') || '';
  syncEmployee(saved);
  ['employeeName', 'employeeNameProcess', 'employeeNameTable'].forEach(id => {
    const el = $(id);
    if (el) el.addEventListener('input', () => syncEmployee(el.value));
  });
}

function screenInfo(screen) {
  const map = {
    dashboard: ['Dashboard', 'Resumo operacional da conferência tributária.'],
    processar: ['Processar nota', 'Compare a NF-e com a exportação do ERP.'],
    tabela: ['Tabela tributária', 'Base interna usada nas sugestões automáticas.'],
    historico: ['Histórico', 'Consulte notas processadas e o funcionário responsável.']
  };
  return map[screen] || map.dashboard;
}

function openScreen(screen) {
  document.querySelectorAll('.nav').forEach(b => b.classList.toggle('active', b.dataset.screen === screen));
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  $('screen-' + screen).classList.add('active');
  const [title, subtitle] = screenInfo(screen);
  $('screenTitle').textContent = title;
  $('screenSubtitle').textContent = subtitle;
  if (screen === 'historico') loadHistory();
}

document.querySelectorAll('.nav').forEach(btn => btn.addEventListener('click', () => openScreen(btn.dataset.screen)));
document.querySelectorAll('[data-go]').forEach(btn => btn.addEventListener('click', () => openScreen(btn.dataset.go)));

function renderTableStatus() {
  if (taxTable) {
    $('tableStatus').textContent = 'Tabela: ' + taxTable.filename;
    $('tableStatus').classList.remove('muted');
    $('internalTableText').textContent = `Tabela cadastrada: ${taxTable.filename}. Todos os processamentos usarão essa base.`;
    $('tableInfo').textContent = `Tabela atual: ${taxTable.filename} • enviada por ${taxTable.uploaded_by || '-'}`;
  } else {
    $('tableStatus').textContent = 'Tabela não configurada';
    $('tableStatus').classList.add('muted');
    $('internalTableText').textContent = 'Cadastre a tabela tributária uma única vez para usar nas próximas conferências.';
    $('tableInfo').textContent = 'Nenhuma tabela cadastrada.';
  }
}

$('tableForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const file = $('taxTableFile').files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('tabelas', file);
  fd.append('employee_name', employee());
  $('tableInfo').textContent = 'Salvando tabela...';
  try {
    const data = await jsonFetch('/api/tabela-tributaria', {method: 'POST', body: fd});
    taxTable = data.tax_table;
    renderTableStatus();
    alert('Tabela tributária salva com sucesso.');
  } catch (err) {
    $('tableInfo').textContent = 'Erro: ' + err.message;
  }
});

$('processForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!taxTable) {
    alert('Cadastre a tabela tributária interna antes de processar notas.');
    openScreen('tabela');
    return;
  }
  const fd = new FormData();
  fd.append('xml', $('xml').files[0]);
  fd.append('erp', $('erp').files[0]);
  fd.append('classificacao', $('classificacao').value);
  fd.append('employee_name', employee());
  $('loading').classList.remove('hidden');
  $('resultBody').innerHTML = '<tr><td colspan="8" class="empty">Processando...</td></tr>';
  try {
    const payload = await jsonFetch('/api/processar', {method: 'POST', body: fd});
    currentPayload = payload;
    renderSummary(payload);
    renderResults(payload.divergences || []);
    loadHistory(false);
  } catch (err) {
    $('resultBody').innerHTML = `<tr><td colspan="8" class="empty">Erro: ${err.message}</td></tr>`;
  } finally {
    $('loading').classList.add('hidden');
  }
});

function renderSummary(p) {
  const s = p.summary || {};
  $('mTotal').textContent = s.total_produtos || 0;
  $('mOk').textContent = s.sem_divergencia || 0;
  $('mDiv').textContent = s.com_divergencia || 0;
  $('mNaoLoc').textContent = s.nao_localizados || 0;
  $('dashTotal').textContent = s.total_produtos || 0;
  $('dashOk').textContent = s.sem_divergencia || 0;
  $('dashDiv').textContent = s.com_divergencia || 0;
  $('dashNaoLoc').textContent = s.nao_localizados || 0;
  $('jobInfo').textContent = p.files ? `${p.files.xml} • ${p.files.erp}` : 'Processado';
  $('lastAnalysis').textContent = p.files ? `${p.files.xml} processada por ${p.user?.name || '-'}` : 'Processado';
  $('resultCount').textContent = `${(p.divergences || []).length} divergência(s) exibidas`;
}

function badge(status) {
  if (status === 'OK') return '<span class="badge ok">OK</span>';
  if (status === 'Não aplicável') return '<span class="badge warn">N/A</span>';
  if (status === 'Produto não localizado') return '<span class="badge warn">Não localizado</span>';
  return `<span class="badge bad">${fmt(status)}</span>`;
}

function rowHtml(r) {
  return `<tr>
    <td><b>${fmt(r.item)}</b></td>
    <td><div>${fmt(r.produto_xml)}</div><div class="mini">ERP: ${fmt(r.produto_erp)}</div></td>
    <td>${fmt(r.campo)}</td>
    <td>${fmt(r.xml)}</td>
    <td>${fmt(r.erp)}</td>
    <td>${badge(r.status)}</td>
    <td><b>${fmt(r.tabela_codigo)}</b><div class="mini">${fmt(r.tabela_descricao)}</div></td>
    <td class="confidence">${fmt(r.confianca)}%</td>
  </tr>`;
}

function renderResults(rows) {
  const q = ($('filterInput').value || '').toLowerCase();
  const filtered = rows.filter(r => JSON.stringify(r).toLowerCase().includes(q));
  if (!filtered.length) {
    $('resultBody').innerHTML = '<tr><td colspan="8" class="empty">Nenhuma divergência encontrada.</td></tr>';
    return;
  }
  $('resultBody').innerHTML = filtered.map(rowHtml).join('');
}

$('filterInput').addEventListener('input', () => renderResults(currentPayload?.divergences || []));

async function loadHistory(showErrors = true) {
  try {
    const data = await jsonFetch('/api/historico');
    const rows = data.history || [];
    $('historyList').innerHTML = rows.length ? rows.map(h => `
      <button class="history-card" onclick="openHistory(${h.id})">
        <div><strong>${fmt(h.xml_name)}</strong><span>${fmt(h.created_at)} • ${fmt(h.user_name)}</span></div>
        <div class="history-numbers"><b>${h.summary?.total_produtos || 0}</b><small>itens</small></div>
        <div class="history-numbers danger"><b>${h.summary?.com_divergencia || 0}</b><small>div.</small></div>
      </button>`).join('') : '<div class="empty">Sem histórico.</div>';
  } catch (err) {
    if (showErrors) $('historyList').innerHTML = `<div class="empty">Erro: ${err.message}</div>`;
  }
}

async function openHistory(id) {
  try {
    const data = await jsonFetch('/api/historico/' + id);
    const result = data.result || {};
    $('historyTitle').textContent = data.xml_name || 'Histórico';
    $('historyMeta').textContent = `${fmt(data.created_at)} • ${fmt(data.user_name)} • ${result.files?.erp || ''}`;
    const rows = result.divergences || [];
    $('historyBody').innerHTML = rows.length ? rows.map(rowHtml).join('') : '<tr><td colspan="8" class="empty">Nenhuma divergência encontrada.</td></tr>';
    $('historyModal').showModal();
  } catch (err) {
    alert(err.message);
  }
}

window.openHistory = openHistory;
$('closeHistory').addEventListener('click', () => $('historyModal').close());
$('refreshHistory').addEventListener('click', () => loadHistory(true));

async function boot() {
  setupEmployeeFields();
  try {
    const data = await jsonFetch('/api/me');
    taxTable = data.tax_table;
    renderTableStatus();
    openScreen(data.needs_setup ? 'tabela' : 'dashboard');
    loadHistory(false);
  } catch (err) {
    renderTableStatus();
  }
}

boot();
