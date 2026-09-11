// ═══════════════════════════════════════════════════════════
// 设置弹窗 —— AI 提供商管理（列表 / 添加 / 编辑 / 删除 / 启用）
// ═══════════════════════════════════════════════════════════

import { api } from './api.js';
import { store } from './store.js';
import { openModal, confirmDialog, toast, escapeHtml } from './ui.js';

export function openSettingsModal() {
  const { el, close } = openModal({ title: 'AI 提供商设置', width: 'wide' });
  const ctx = { el, close, editingId: null };

  renderList(ctx);
}

// ── 列表视图 ─────────────────────────────────────────────

async function renderList(ctx) {
  ctx.el.innerHTML = '<div class="loading-box"><div class="spinner"></div><div class="loading-text">加载配置中…</div></div>';

  let providers = [];
  try {
    providers = await api.listProviders();
    store.set({ providers });
  } catch (err) {
    ctx.el.innerHTML = `
      <div class="error-box">加载 AI 提供商失败：${escapeHtml(err.message)}</div>
      <div class="modal-foot" style="border:none;padding:14px 0 0;">
        <span class="spacer"></span>
        <button type="button" class="btn ghost" data-role="btn-reload">重试</button>
      </div>`;
    ctx.el.querySelector('[data-role="btn-reload"]').addEventListener('click', () => renderList(ctx));
    return;
  }

  const activeId = store.state.activeProviderId;
  const rows = providers.map(p => `
    <tr>
      <td>
        <div class="provider-name">${escapeHtml(p.name)} ${p.id === activeId ? '<span class="badge-active">使用中</span>' : ''}</div>
        <div class="provider-url">${escapeHtml(p.base_url)}</div>
      </td>
      <td>${escapeHtml(p.model)}</td>
      <td class="actions">
        ${p.id === activeId ? '' : `<button type="button" class="btn ghost small" data-act="activate" data-id="${p.id}">设为使用</button>`}
        <button type="button" class="btn ghost small" data-act="edit" data-id="${p.id}">编辑</button>
        <button type="button" class="btn danger-ghost small" data-act="delete" data-id="${p.id}">删除</button>
      </td>
    </tr>`).join('');

  ctx.el.innerHTML = `
    ${providers.length ? `
      <table class="provider-table">
        <thead>
          <tr><th>名称 / 地址</th><th>模型</th><th style="text-align:right;">操作</th></tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>` : `
      <div class="summary-hint">
        还没有配置 AI 提供商。<br>添加一个后即可使用 AI 总结功能。
      </div>`}
    <div class="modal-foot" style="border:none;padding:16px 0 0;">
      <span class="muted" style="margin-right:auto;font-size:12px;color:var(--muted);">
        兼容所有 OpenAI 接口格式的服务（DeepSeek、通义、Kimi、OpenAI 等）
      </span>
      <button type="button" class="btn accent" data-role="btn-add">＋ 添加提供商</button>
    </div>`;

  // 用 onclick 属性赋值（而非 addEventListener），重复渲染不会叠加处理器
  ctx.el.onclick = async (e) => {
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const id = btn.dataset.id;
    const provider = providers.find(p => p.id === id);
    if (!provider) return;

    if (btn.dataset.act === 'edit') {
      renderForm(ctx, provider);
    } else if (btn.dataset.act === 'delete') {
      const ok = await confirmDialog({
        title: '删除 AI 提供商',
        message: `确定要删除「${provider.name}（${provider.model}）」吗？`,
        danger: true,
        okText: '删除',
      });
      if (!ok) return;
      try {
        await api.deleteProvider(id);
        toast('提供商已删除', 'success');
        await refreshProviders();
        renderList(ctx);
      } catch (err) {
        toast(`删除失败：${err.message}`, 'error');
      }
    } else if (btn.dataset.act === 'activate') {
      try {
        await api.activateProvider(id);
        toast(`已切换到 ${provider.name}`, 'success');
        await refreshProviders();
        renderList(ctx);
      } catch (err) {
        toast(`切换失败：${err.message}`, 'error');
      }
    }
  };

  ctx.el.querySelector('[data-role="btn-add"]').addEventListener('click', () => renderForm(ctx, null));
}

// ── 表单视图（添加 / 编辑）───────────────────────────────

function renderForm(ctx, provider) {
  const isEdit = !!provider;
  ctx.el.innerHTML = `
    <div class="step-hint">
      ${isEdit
        ? `编辑提供商「${escapeHtml(provider.name)}」。API Key 留空表示保持不变。`
        : '添加一个新的 AI 提供商。API Key 仅保存在本地服务器，不会泄露。'}
    </div>
    <form data-role="provider-form">
      <div class="form-field">
        <label>名称</label>
        <input name="name" required maxlength="50" placeholder="例如：DeepSeek"
               value="${isEdit ? escapeHtml(provider.name) : ''}">
      </div>
      <div class="form-field">
        <label>API Key ${isEdit ? '<span style="color:var(--muted);font-weight:400;">（留空则保持不变）</span>' : ''}</label>
        <input name="api_key" type="password" ${isEdit ? '' : 'required'}
               placeholder="${isEdit ? '••••••••' : 'sk-...'}" autocomplete="new-password">
      </div>
      <div class="form-field">
        <label>Base URL</label>
        <input name="base_url" placeholder="https://api.deepseek.com"
               value="${isEdit ? escapeHtml(provider.base_url) : 'https://api.deepseek.com'}">
      </div>
      <div class="form-field">
        <label>模型</label>
        <input name="model" placeholder="deepseek-chat"
               value="${isEdit ? escapeHtml(provider.model) : 'deepseek-chat'}">
      </div>
      <div class="modal-foot" style="border:none;padding:10px 0 0;">
        <button type="button" class="btn ghost" data-role="btn-cancel">← 返回列表</button>
        <span class="spacer"></span>
        <button type="submit" class="btn accent">${isEdit ? '保存修改' : '添加'}</button>
      </div>
    </form>`;

  ctx.el.querySelector('[data-role="btn-cancel"]').addEventListener('click', () => renderList(ctx));

  const form = ctx.el.querySelector('[data-role="provider-form"]');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const body = {
      name: (fd.get('name') || '').trim(),
      base_url: (fd.get('base_url') || '').trim(),
      model: (fd.get('model') || '').trim(),
    };
    const apiKey = (fd.get('api_key') || '').trim();
    if (!body.name) { toast('名称不能为空', 'warn'); return; }
    if (!isEdit && !apiKey) { toast('API Key 不能为空', 'warn'); return; }
    if (apiKey) body.api_key = apiKey;

    try {
      if (isEdit) await api.updateProvider(provider.id, body);
      else await api.createProvider(body);
      toast(isEdit ? '修改已保存' : '提供商已添加', 'success');
      await refreshProviders();
      renderList(ctx);
    } catch (err) {
      toast(`保存失败：${err.message}`, 'error');
    }
  });
}

// ── 同步顶栏下拉框 ───────────────────────────────────────

async function refreshProviders() {
  try {
    const [providers, status] = await Promise.all([api.listProviders(), api.configStatus()]);
    store.set({
      providers,
      activeProviderId: status.active_provider_id ?? (providers[0] ? providers[0].id : null),
    });
    store.emit('providers:changed');
  } catch (err) {
    toast(`刷新 AI 配置失败：${err.message}`, 'error');
  }
}
