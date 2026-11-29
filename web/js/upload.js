// ═══════════════════════════════════════════════════════════
// 上传弹窗 —— 上传文件 → 提取文本 →（可选）AI 总结 → 保存为笔记
// ═══════════════════════════════════════════════════════════

import { api } from './api.js';
import { store } from './store.js';
import { renderExtractionWarnings, renderSummaryHtml, summaryFailureText } from './summary.js';
import { openModal, toast, escapeHtml, fmtSize } from './ui.js';

const ALLOWED_EXTENSIONS = [
  'pptx', 'pdf', 'doc', 'docx', 'txt',
  'png', 'jpg', 'jpeg', 'bmp', 'tiff', 'tif', 'webp',
];
const MAX_FILE_SIZE = 50 * 1024 * 1024; // 与后端限制保持一致

let abortCtrl = null; // 关闭弹窗时中止进行中的请求

export function openUploadModal() {
  const { el, close } = openModal({
    title: '上传文档总结',
    width: 'wide',
    onClose: () => { if (abortCtrl) abortCtrl.abort(); },
  });

  const ctx = { el, close, file: null, text: '', extractionWarnings: [], summaryData: null };
  renderStepSelect(ctx);
}

// ── 步骤 1：选择文件 ─────────────────────────────────────

function renderStepSelect(ctx) {
  ctx.el.innerHTML = `
    <div class="step-hint">
      支持 PPTX / PDF / DOCX / DOC / TXT / 图片，单个文件不超过 50 MB；
      图片将尝试使用 OCR 识别文字。
    </div>
    <div class="dropzone" data-role="dropzone">
      <div class="dz-emoji">📂</div>
      <div class="dz-main">点击选择文件，或将文件拖拽到此处</div>
      <div class="dz-sub">${ALLOWED_EXTENSIONS.map(e => '.' + e).join(' / ')}</div>
    </div>
    <div data-role="file-area"></div>
    <div class="modal-foot" style="border:none;padding:14px 0 0;">
      <span class="spacer"></span>
      <button type="button" class="btn accent" data-role="btn-extract" disabled>提取文本 →</button>
    </div>`;

  const dropzone = ctx.el.querySelector('[data-role="dropzone"]');
  const fileArea = ctx.el.querySelector('[data-role="file-area"]');
  const btnExtract = ctx.el.querySelector('[data-role="btn-extract"]');
  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = ALLOWED_EXTENSIONS.map(e => '.' + e).join(',');
  fileInput.hidden = true;

  const setFile = (file) => {
    if (!file) return;
    const ext = file.name.includes('.') ? file.name.split('.').pop().toLowerCase() : '';
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      toast(`不支持的文件类型：.${ext || '(无扩展名)'}`, 'error');
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      toast(`文件过大（${fmtSize(file.size)}），最大支持 50 MB`, 'error');
      return;
    }
    ctx.file = file;
    fileArea.innerHTML = `
      <div class="file-chip" style="margin-top:12px;">
        <span class="fc-icon">📄</span>
        <span>
          <div class="fc-name">${escapeHtml(file.name)}</div>
          <div class="fc-size">${fmtSize(file.size)}</div>
        </span>
        <button type="button" class="fc-remove" title="移除">✕</button>
      </div>`;
    fileArea.querySelector('.fc-remove').addEventListener('click', () => {
      ctx.file = null;
      fileArea.innerHTML = '';
      btnExtract.disabled = true;
    });
    btnExtract.disabled = false;
  };

  dropzone.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', () => setFile(fileInput.files[0]));

  ['dragover', 'dragenter'].forEach(evt =>
    dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.add('dragover'); }));
  ['dragleave', 'drop'].forEach(evt =>
    dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.remove('dragover'); }));
  dropzone.addEventListener('drop', (e) => setFile(e.dataTransfer.files[0]));

  ctx.el.appendChild(fileInput);

  btnExtract.addEventListener('click', () => renderStepExtracting(ctx));
}

// ── 步骤 2：上传提取中 ───────────────────────────────────

function renderStepExtracting(ctx) {
  ctx.el.innerHTML = `
    <div class="loading-box">
      <div class="spinner"></div>
      <div class="loading-text">正在上传并提取文本，请稍候…</div>
    </div>`;

  api.upload(ctx.file)
    .then((data) => {
      ctx.text = data.text || '';
      ctx.parser = data.parser;
      ctx.extractionWarnings = data.extraction_warnings || [];
      const { filename, sections, tables, extraction_warnings } = data;
      ctx.material = { filename, sections, tables, extraction_warnings };
      renderStepExtracted(ctx);
    })
    .catch((err) => renderStepError(ctx, `文本提取失败：${err.message}`, () => renderStepSelect(ctx)));
}

// ── 步骤 3：提取结果，选择下一步 ─────────────────────────

function renderStepExtracted(ctx) {
  const provider = store.state.providers.find(p => p.id === store.state.activeProviderId);
  const providerLabel = provider ? `${provider.name}（${provider.model}）` : null;

  ctx.el.innerHTML = `
    <div class="file-chip">
      <span class="fc-icon">📄</span>
      <span><div class="fc-name">${escapeHtml(ctx.file.name)}</div>
      <div class="fc-size">${ctx.parser === 'oxr' ? 'SoMark OXR · ' : ''}共提取 ${ctx.text.length} 个字符</div></span>
    </div>
    ${renderExtractionWarnings(ctx.extractionWarnings)}
    <div class="extract-preview" style="margin-top:12px;">${escapeHtml(ctx.text)}</div>
    ${providerLabel ? '' : `
      <div class="error-box" style="margin-top:12px;">
        尚未配置 AI 提供商，无法生成 AI 总结。可先保存为普通笔记，或前往「管理 AI 配置」添加。
      </div>`}
    <div class="modal-foot" style="border:none;padding:14px 0 0;">
      <button type="button" class="btn ghost" data-role="btn-back">← 重新选择</button>
      <span class="spacer"></span>
      <button type="button" class="btn ghost" data-role="btn-save-text">仅保存文本</button>
      ${providerLabel
        ? `<button type="button" class="btn accent" data-role="btn-summarize">🤖 用 ${escapeHtml(providerLabel)} 总结</button>`
        : ''}
    </div>`;

  ctx.el.querySelector('[data-role="btn-back"]').addEventListener('click', () => renderStepSelect(ctx));
  ctx.el.querySelector('[data-role="btn-save-text"]').addEventListener('click', () => saveNote(ctx, null));
  const btnSummarize = ctx.el.querySelector('[data-role="btn-summarize"]');
  if (btnSummarize) btnSummarize.addEventListener('click', () => renderStepSummarizing(ctx));
}

// ── 步骤 4：AI 总结中 ────────────────────────────────────

function renderStepSummarizing(ctx) {
  ctx.el.innerHTML = `
    <div class="loading-box">
      <div class="spinner"></div>
      <div class="loading-text">
        正在生成 AI 总结，请勿关闭窗口…<br>
        <span data-role="elapsed">已用时 0 秒</span> · 长文档分块总结可能需要 1-2 分钟
      </div>
      <button type="button" class="btn ghost small" data-role="btn-cancel">取消总结</button>
    </div>`;

  ctx.el.querySelector('[data-role="btn-cancel"]').addEventListener('click', () => {
    if (abortCtrl) abortCtrl.abort();
  });

  abortCtrl = new AbortController();
  const startedAt = Date.now();
  const timer = setInterval(() => {
    const el = ctx.el.querySelector('[data-role="elapsed"]');
    if (el) el.textContent = `已用时 ${Math.floor((Date.now() - startedAt) / 1000)} 秒`;
  }, 1000);

  api.summarizeDocument(ctx.material, store.state.activeProviderId, abortCtrl.signal)
    .then((summaryData) => {
      ctx.summaryData = { ...summaryData, extraction_warnings: ctx.extractionWarnings };
      renderStepSummaryDone(ctx);
    })
    .catch((err) => {
      if (err.aborted) renderStepExtracted(ctx);
      else renderStepError(ctx, `AI 总结失败：${err.message}`, () => renderStepSummarizing(ctx));
    })
    .finally(() => {
      clearInterval(timer);
      abortCtrl = null;
    });
}

// ── 步骤 5：总结结果预览 ─────────────────────────────────

function renderStepSummaryDone(ctx) {
  const failure = summaryFailureText(ctx.summaryData);
  if (failure) {
    renderStepError(ctx, failure, () => renderStepSummarizing(ctx));
    return;
  }

  ctx.el.innerHTML = `
    <div class="step-hint">AI 总结完成，预览无误后保存为笔记：</div>
    <div class="extract-preview" style="max-height:380px;">
      <div class="summary-body">${renderSummaryHtml(ctx.summaryData)}</div>
    </div>
    <div class="modal-foot" style="border:none;padding:14px 0 0;">
      <button type="button" class="btn ghost" data-role="btn-back">← 返回</button>
      <span class="spacer"></span>
      <button type="button" class="btn accent" data-role="btn-save">💾 保存为笔记</button>
    </div>`;

  ctx.el.querySelector('[data-role="btn-back"]').addEventListener('click', () => renderStepExtracted(ctx));
  ctx.el.querySelector('[data-role="btn-save"]').addEventListener('click', () => saveNote(ctx, ctx.summaryData));
}

// ── 错误步骤 ─────────────────────────────────────────────

function renderStepError(ctx, message, onRetry) {
  ctx.el.innerHTML = `
    <div class="error-box">${escapeHtml(message)}</div>
    <div class="modal-foot" style="border:none;padding:14px 0 0;">
      <span class="spacer"></span>
      <button type="button" class="btn ghost" data-role="btn-retry">重试</button>
      <button type="button" class="btn ghost" data-role="btn-close">关闭</button>
    </div>`;
  ctx.el.querySelector('[data-role="btn-retry"]').addEventListener('click', onRetry);
  ctx.el.querySelector('[data-role="btn-close"]').addEventListener('click', ctx.close);
}

// ── 保存为笔记 ───────────────────────────────────────────

async function saveNote(ctx, summaryData) {
  const title = ctx.file.name.replace(/\.[^.]+$/, '') || '未命名笔记';
  try {
    const note = await api.createNote({
      title,
      content: ctx.text,
      summary: summaryData ? JSON.stringify(summaryData) : null,
    });
    toast('笔记已保存', 'success');
    ctx.close();
    store.emit('notes:changed', { selectId: note.id });
  } catch (err) {
    toast(`保存失败：${err.message}`, 'error');
  }
}
