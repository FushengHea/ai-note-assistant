// ═══════════════════════════════════════════════════════════
// UI 工具 —— 弹窗、确认框、Toast、时间格式化、防抖
// ═══════════════════════════════════════════════════════════

export function escapeHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// ── Toast ────────────────────────────────────────────────

export function toast(message, type = 'info', duration = 3000) {
  const root = document.getElementById('toast-root');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), duration);
}

// ── 弹窗 ─────────────────────────────────────────────────

/**
 * 打开弹窗，返回 { el, close }。
 * @param {Object} opts
 * @param {string} opts.title     标题
 * @param {string} [opts.width]   'wide' 使用更宽的弹窗
 * @param {Function} [opts.onClose] 关闭时回调（用于中止进行中的请求）
 */
export function openModal({ title, width, onClose } = {}) {
  const root = document.getElementById('modal-root');
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal ${width === 'wide' ? 'wide' : ''}" role="dialog" aria-modal="true">
      <div class="modal-head">
        <div class="modal-title">${escapeHtml(title || '')}</div>
        <button type="button" class="modal-close" title="关闭">✕</button>
      </div>
      <div class="modal-body"></div>
    </div>`;

  const modal = overlay.querySelector('.modal');
  const body = overlay.querySelector('.modal-body');
  root.appendChild(overlay);

  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    document.removeEventListener('keydown', onKey);
    overlay.remove();
    if (onClose) onClose();
  };

  const onKey = (e) => {
    if (e.key === 'Escape') close();
  };
  document.addEventListener('keydown', onKey);

  // 点击遮罩关闭；点击弹窗本身不关闭
  overlay.addEventListener('mousedown', (e) => {
    if (!modal.contains(e.target)) close();
  });
  overlay.querySelector('.modal-close').addEventListener('click', close);

  return { el: body, modal, close };
}

/**
 * 确认对话框，返回 Promise<boolean>。
 * 通过 ESC / 遮罩 / 关闭按钮关闭视为取消。
 */
export function confirmDialog({ title = '确认操作', message, danger = false, okText = '确定' }) {
  return new Promise((resolve) => {
    let settled = false;
    const settle = (v) => {
      if (!settled) { settled = true; resolve(v); }
    };

    const { el, close } = openModal({ title, onClose: () => settle(false) });

    el.innerHTML = `
      <p style="margin:0 0 4px;line-height:1.8;">${escapeHtml(message)}</p>
      <div class="modal-foot" style="border:none;padding:14px 0 0;">
        <button type="button" class="btn ghost" data-act="cancel">取消</button>
        <button type="button" class="btn ${danger ? 'danger' : 'accent'}" data-act="ok">${escapeHtml(okText)}</button>
      </div>`;
    if (danger) {
      const okBtn = el.querySelector('[data-act="ok"]');
      okBtn.style.background = 'var(--danger)';
      okBtn.style.setProperty('--hover-bg', '#b8403c');
      okBtn.addEventListener('mouseenter', () => { okBtn.style.background = '#b8403c'; });
      okBtn.addEventListener('mouseleave', () => { okBtn.style.background = 'var(--danger)'; });
    }

    el.querySelector('[data-act="cancel"]').addEventListener('click', () => { settle(false); close(); });
    el.querySelector('[data-act="ok"]').addEventListener('click', () => { settle(true); close(); });
  });
}

// ── 加载态 ───────────────────────────────────────────────

export function loadingBox(text, extra = '') {
  return `
    <div class="loading-box">
      <div class="spinner"></div>
      <div class="loading-text">${text}${extra}</div>
    </div>`;
}

// ── 时间格式化 ───────────────────────────────────────────

export function fmtTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  const diff = Date.now() - d.getTime();
  const min = 60 * 1000, hour = 60 * min, day = 24 * hour;

  if (diff < min) return '刚刚';
  if (diff < hour) return `${Math.floor(diff / min)} 分钟前`;
  if (diff < day) return `${Math.floor(diff / hour)} 小时前`;
  if (diff < 7 * day) return `${Math.floor(diff / day)} 天前`;

  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${dd}`;
}

export function fmtFullTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fmtSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

// ── 其他 ─────────────────────────────────────────────────

export function debounce(fn, ms) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
