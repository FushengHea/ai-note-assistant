// ═══════════════════════════════════════════════════════════
// API 封装 —— 统一错误处理与端点定义
// ═══════════════════════════════════════════════════════════

// 默认同源；如需连接其他地址的后端，可在 localStorage 设置 ai_note_api_base
const BASE = (localStorage.getItem('ai_note_api_base') || '').replace(/\/+$/, '');

async function request(path, { method = 'GET', body, formData, signal, timeout = 300000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  // 允许调用方传入自己的 signal，一并监听
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', () => controller.abort(), { once: true });
  }

  const options = { method, signal: controller.signal };
  if (formData) options.body = formData;
  else if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }

  try {
    const resp = await fetch(BASE + path, options);
    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`;
      try {
        const data = await resp.json();
        detail = data.detail || data.message || detail;
      } catch { /* 非 JSON 响应，保留默认信息 */ }
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return resp;
  } catch (err) {
    if (err.name === 'AbortError') {
      const e = new Error('请求已取消');
      e.aborted = true;
      throw e;
    }
    if (err instanceof TypeError) {
      throw new Error('无法连接后端服务，请确认服务已启动');
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function json(path, options) {
  const resp = await request(path, options);
  return resp.json();
}

export const api = {
  // 系统
  health: () => json('/api/health', { timeout: 5000 }),

  // 笔记
  listNotes: (skip = 0, limit = 200) => json(`/api/notes?skip=${skip}&limit=${limit}`, { timeout: 10000 }),
  getNote: (id) => json(`/api/notes/${id}`, { timeout: 10000 }),
  createNote: (note) => json('/api/notes', { method: 'POST', body: note }),
  updateNote: (id, patch) => json(`/api/notes/${id}`, { method: 'PUT', body: patch }),
  deleteNote: (id) => json(`/api/notes/${id}`, { method: 'DELETE' }),

  // 上传 / 总结 / 导出
  upload: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return json('/api/upload', { method: 'POST', formData: fd });
  },
  summarize: (text, providerId = null, signal = null) =>
    json('/api/summarize', { method: 'POST', body: { text, provider_id: providerId }, signal }),
  summarizeDocument: (material, providerId, signal) =>
    json('/api/summarize-document', { method: 'POST', body: { ...material, provider_id: providerId }, signal }),
  generateDocx: (summaryData, filename) =>
    request('/api/generate-docx', { method: 'POST', body: { summary_data: summaryData, filename } }),
  exportNoteText: (noteText, filename) =>
    request('/api/generate-docx', { method: 'POST', body: { note_text: noteText, filename } }),

  // AI 提供商
  listProviders: () => json('/api/providers', { timeout: 5000 }),
  createProvider: (p) => json('/api/providers', { method: 'POST', body: p }),
  updateProvider: (id, patch) => json(`/api/providers/${id}`, { method: 'PUT', body: patch }),
  deleteProvider: (id) => json(`/api/providers/${id}`, { method: 'DELETE' }),
  activateProvider: (id) => json(`/api/providers/${id}/activate`, { method: 'PUT' }),
  configStatus: () => json('/api/config/status', { timeout: 5000 }),
};
