const studentView = document.querySelector('#studentView');
const adminView = document.querySelector('#adminView');
const messages = document.querySelector('#messages');
const questionInput = document.querySelector('#question');
const dialog = document.querySelector('#adminDialog');
const topicsDialog = document.querySelector('#topicsDialog');
const sendButton = document.querySelector('#sendButton');
const initialMessagesMarkup = messages.innerHTML;
let adminKey = sessionStorage.getItem('onKampusAdminKey') || '';

function escapeHtml(value = '') {
  return value.replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
}

function showToast(message) {
  const toast = document.querySelector('#toast');
  toast.textContent = message;
  toast.classList.remove('hidden');
  setTimeout(() => toast.classList.add('hidden'), 2800);
}

async function api(path, options = {}, useAdmin = false) {
  const headers = {...(options.headers || {})};
  if (useAdmin) headers['X-Admin-Key'] = adminKey;
  const response = await fetch(path, {...options, headers});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || 'İşlem tamamlanamadı.');
  return data;
}

function addMessage(role, text, sources = []) {
  const article = document.createElement('article');
  article.className = `message ${role === 'user' ? 'user-message' : 'assistant-message'}`;
  const sourceMarkup = sources.length ? `<div class="citations"><b>Resmî bağlantılar</b>${sources.map(source => `
    <a ${source.source_url ? `href="${escapeHtml(source.source_url)}" target="_blank" rel="noreferrer"` : ''}>
      <span aria-hidden="true">↗</span><span><b>${escapeHtml(source.title)}</b><small>${escapeHtml(source.category)}${source.effective_date ? ` · ${escapeHtml(source.effective_date)}` : ''}</small></span>
    </a>`).join('')}</div>` : '';
  article.innerHTML = role === 'user'
    ? `<div class="bubble"><p>${escapeHtml(text)}</p></div>`
    : `<div class="avatar">ON</div><div class="bubble"><span class="message-label">On Kampüs</span><p>${escapeHtml(text).replace(/\n/g, '<br>')}</p>${sourceMarkup}</div>`;
  messages.appendChild(article);
  messages.scrollTop = messages.scrollHeight;
  return article;
}

document.addEventListener('click', event => {
  const questionButton = event.target.closest('[data-question]');
  if (questionButton) {
    if (topicsDialog.open) topicsDialog.close();
    questionInput.value = questionButton.dataset.question;
    document.querySelector('#chatForm').requestSubmit();
    return;
  }

  const topicButton = event.target.closest('[data-topic]');
  if (!topicButton) return;
  topicsDialog.showModal();
  const topic = topicButton.dataset.topic;
  if (topic !== 'all') {
    requestAnimationFrame(() => {
      topicsDialog.querySelector(`[data-topic-section="${topic}"]`)?.scrollIntoView({block: 'start'});
    });
  }
});

document.querySelector('#newChatButton').addEventListener('click', () => {
  messages.innerHTML = initialMessagesMarkup;
  questionInput.value = '';
  questionInput.style.height = 'auto';
  questionInput.focus();
});

document.querySelector('#chatForm').addEventListener('submit', async event => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;
  addMessage('user', question);
  questionInput.value = '';
  questionInput.style.height = 'auto';
  sendButton.disabled = true;
  const loading = addMessage('assistant', 'Kaynaklarda arıyorum…');
  loading.classList.add('loading-message');
  try {
    const data = await api('/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question})
    });
    loading.remove();
    addMessage('assistant', data.answer, data.sources);
  } catch (error) {
    loading.remove();
    addMessage('assistant', `Şu anda yanıt oluşturamadım: ${error.message}`);
  } finally {
    sendButton.disabled = false;
    questionInput.focus();
  }
});

questionInput.addEventListener('input', () => {
  questionInput.style.height = 'auto';
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 120)}px`;
});

questionInput.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    document.querySelector('#chatForm').requestSubmit();
  }
});

document.querySelector('#adminButton').addEventListener('click', async () => {
  if (adminKey) {
    try { await openAdmin(); return; } catch (_) { adminKey = ''; sessionStorage.removeItem('onKampusAdminKey'); }
  }
  dialog.showModal();
});

document.querySelector('#adminLoginForm').addEventListener('submit', async event => {
  event.preventDefault();
  adminKey = document.querySelector('#adminKey').value;
  try {
    await openAdmin();
    sessionStorage.setItem('onKampusAdminKey', adminKey);
    document.querySelector('#loginError').classList.add('hidden');
    dialog.close();
  } catch (_) {
    document.querySelector('#loginError').classList.remove('hidden');
  }
});

document.querySelector('#backButton').addEventListener('click', () => {
  adminView.classList.add('hidden');
  studentView.classList.remove('hidden');
});

async function openAdmin() {
  const data = await api('/api/admin/overview', {}, true);
  renderAdmin(data);
  studentView.classList.add('hidden');
  adminView.classList.remove('hidden');
}

function renderAdmin(data) {
  document.querySelector('#stats').innerHTML = `
    <article><span>Aktif kaynak</span><b>${data.stats.active_sources}</b></article>
    <article><span>Toplam kaynak</span><b>${data.stats.sources}</b></article>
    <article><span>Resmî web kaynağı</span><b>${data.stats.official_sources || 0}</b></article>
    <article><span>Vektör indeksli</span><b>${data.stats.indexed_sources || 0}</b></article>
    <article><span>Yanıtlanan soru</span><b>${data.stats.questions}</b></article>`;
  document.querySelector('#sourceCount').textContent = data.stats.sources > data.sources.length
    ? `${data.stats.sources} kaynak · son ${data.sources.length} kayıt gösteriliyor`
    : `${data.sources.length} kaynak`;
  const lastSync = data.stats.last_official_sync;
  document.querySelector('#syncStatus').textContent = lastSync
    ? `Son eşitleme: ${new Date(lastSync).toLocaleString('tr-TR')}`
    : 'İKÜ’nün herkese açık resmî sayfaları ve belgeleri yerel bilgi tabanına alınır.';
  document.querySelector('#sourceList').innerHTML = data.sources.map(source => `
    <article class="source-item ${source.is_active ? '' : 'inactive'}">
      <div class="file-badge">${escapeHtml(source.title.split('.').pop().slice(0, 3).toUpperCase())}</div>
      <div class="source-info"><b>${escapeHtml(source.title)}</b><span>${escapeHtml(source.category)}${source.effective_date ? ` · ${escapeHtml(source.effective_date)}` : ''}${source.source_type === 'official_web' ? ' · Resmî web' : ''}</span></div>
      <button class="mini-button" data-toggle="${source.id}">${source.is_active ? 'Aktif' : 'Pasif'}</button>
      <button class="icon-button" data-delete="${source.id}" aria-label="Sil">×</button>
    </article>`).join('') || '<p class="empty">Henüz kaynak eklenmedi.</p>';
  document.querySelectorAll('[data-toggle]').forEach(button => button.addEventListener('click', () => mutateSource(button.dataset.toggle, 'toggle')));
  document.querySelectorAll('[data-delete]').forEach(button => button.addEventListener('click', () => mutateSource(button.dataset.delete, 'delete')));
}

document.querySelector('#syncSourcesButton').addEventListener('click', async event => {
  const button = event.currentTarget;
  const original = button.innerHTML;
  button.disabled = true;
  button.innerHTML = '<span>↻</span> Eşitleniyor…';
  document.querySelector('#syncStatus').textContent = 'Resmî İKÜ sayfaları taranıyor; bu işlem birkaç dakika sürebilir.';
  try {
    const result = await api('/api/admin/sync-official', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({max_pages: 2500, include_english: false})
    }, true);
    showToast(`${result.added} yeni, ${result.updated} güncellenen resmî kaynak.`);
    await openAdmin();
  } catch (error) {
    document.querySelector('#syncStatus').textContent = `Eşitleme tamamlanamadı: ${error.message}`;
    showToast(error.message);
  } finally {
    button.disabled = false;
    button.innerHTML = original;
  }
});

document.querySelector('#indexEmbeddingsButton').addEventListener('click', async event => {
  const button = event.currentTarget;
  const original = button.innerHTML;
  button.disabled = true;
  button.innerHTML = '<span>◇</span> İndeksleniyor…';
  document.querySelector('#syncStatus').textContent = 'Belge parçaları Foundry Local ile vektörleştirilip SQLite içine yazılıyor.';
  try {
    const result = await api('/api/admin/reindex-embeddings', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({max_sources: 24, force_all_active: false})
    }, true);
    showToast(`${result.indexed_sources} kaynak, ${result.indexed_chunks} parça indekslendi.`);
    await openAdmin();
  } catch (error) {
    document.querySelector('#syncStatus').textContent = `Vektör indeksi oluşturulamadı: ${error.message}`;
    showToast(error.message);
  } finally {
    button.disabled = false;
    button.innerHTML = original;
  }
});

async function mutateSource(id, action) {
  if (action === 'delete' && !confirm('Bu kaynağı kalıcı olarak silmek istiyor musun?')) return;
  await api(`/api/admin/sources/${id}${action === 'toggle' ? '/toggle' : ''}`, {method: action === 'toggle' ? 'PATCH' : 'DELETE'}, true);
  showToast(action === 'toggle' ? 'Kaynak durumu güncellendi.' : 'Kaynak silindi.');
  await openAdmin();
}

document.querySelector('#uploadForm').addEventListener('submit', async event => {
  event.preventDefault();
  const form = new FormData();
  form.append('file', document.querySelector('#file').files[0]);
  form.append('category', document.querySelector('#category').value);
  form.append('effective_date', document.querySelector('#effectiveDate').value);
  form.append('source_url', document.querySelector('#sourceUrl').value);
  const button = event.target.querySelector('button[type="submit"]');
  button.disabled = true; button.textContent = 'Ekleniyor…';
  try {
    await api('/api/admin/upload', {method: 'POST', body: form}, true);
    event.target.reset();
    showToast('Belge bilgi tabanına eklendi.');
    await openAdmin();
  } catch (error) { showToast(error.message); }
  finally { button.disabled = false; button.textContent = 'Kaynağı ekle'; }
});

api('/api/health').then(data => {
  const label = data.foundry?.ready
    ? 'Foundry Local hazır'
    : (data.foundry?.enabled ? 'Foundry Local ayarlı' : 'Demo modu hazır');
  document.querySelector('#modeBadge').innerHTML = `<i></i> ${label}`;
}).catch(() => {});
