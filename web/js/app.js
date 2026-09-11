// ═══════════════════════════════════════════════════════════
// 应用入口 —— 初始化、顶栏交互、全局事件
// ═══════════════════════════════════════════════════════════

import { api } from './api.js';
import { store } from './store.js';
import { initNotes, reloadNotes, createNewNote } from './notes.js';
import { openUploadModal } from './upload.js';
import { openSettingsModal } from './settings.js';
import { toast, debounce, escapeHtml } from './ui.js';

// ── 全局动作按钮（data-action 委托）─────────────────────

document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  switch (btn.dataset.action) {
    case 'new-note': createNewNote(); break;
    case 'upload': openUploadModal(); break;
    case 'settings': openSettingsModal(); break;
  }
});

// ── 搜索框 ───────────────────────────────────────────────

const searchInput = document.getElementById('search-input');
searchInput.addEventListener('input', debounce(() => {
  store.set({ filter: searchInput.value });
  store.emit('filter:changed');
}, 200));

// ── 顶栏：AI 提供商下拉框 ────────────────────────────────

const providerSelect = document.getElementById('provider-select');

function renderProviderSelect() {
  const { providers, activeProviderId } = store.state;
  if (!providers.length) {
    providerSelect.innerHTML = '<option value="">未配置 AI 模型</option>';
    providerSelect.disabled = true;
    return;
  }
  providerSelect.disabled = false;
  providerSelect.innerHTML = providers.map(p =>
    `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}（${escapeHtml(p.model)}）</option>`
  ).join('');
  providerSelect.value = activeProviderId && providers.some(p => p.id === activeProviderId)
    ? activeProviderId
    : providers[0].id;
}

providerSelect.addEventListener('change', async () => {
  const id = providerSelect.value;
  if (!id) return;
  try {
    await api.activateProvider(id);
    store.set({ activeProviderId: id });
    const p = store.state.providers.find(x => x.id === id);
    toast(`已切换 AI 模型：${p ? p.name : id}`, 'success');
  } catch (err) {
    toast(`切换失败：${err.message}`, 'error');
    renderProviderSelect(); // 恢复选中项
  }
});

async function loadProviders() {
  const [providers, status] = await Promise.all([api.listProviders(), api.configStatus()]);
  store.set({
    providers,
    activeProviderId: status.active_provider_id ?? (providers[0] ? providers[0].id : null),
  });
  renderProviderSelect();
}

store.on('providers:changed', renderProviderSelect);

// ── 后端状态指示 ─────────────────────────────────────────

const statusDot = document.getElementById('backend-status');

function setStatus(ok, tip) {
  statusDot.className = `status-dot ${ok ? 'ok' : 'err'}`;
  statusDot.title = tip;
}

async function checkBackend() {
  try {
    await api.health();
    setStatus(true, '后端连接正常');
  } catch (err) {
    setStatus(false, `后端连接失败：${err.message}`);
  }
}

// ── 启动 ─────────────────────────────────────────────────

async function boot() {
  await checkBackend();
  await initNotes();     // 加载笔记列表
  try {
    await loadProviders(); // 加载 AI 提供商
  } catch (err) {
    renderProviderSelect();
    toast(`加载 AI 配置失败：${err.message}`, 'error');
  }
}

boot();

// 每 30 秒静默探测一次后端状态
setInterval(checkBackend, 30000);

// 供调试使用
window.__noteApp = { store, reloadNotes };
