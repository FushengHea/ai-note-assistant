// ═══════════════════════════════════════════════════════════
// 笔记模块 —— 侧栏列表、笔记详情（编辑 / AI 总结 / 导出 / 删除）
// ═══════════════════════════════════════════════════════════

import { api } from './api.js';
import { store } from './store.js';
import { parseSummary, renderSummaryHtml, summaryFailureText } from './summary.js';
import { renderMarkdown } from './markdown.js';
import {
  toast, confirmDialog, debounce, escapeHtml,
  fmtTime, fmtFullTime, downloadBlob,
} from './ui.js';

let els = {};
let dirty = false;            // 当前笔记是否有未保存修改
let summarizeAbort = null;    // 「AI 重新总结」的中止控制器
let activeTab = 'summary';    // 当前标签页

// ── 初始化 ───────────────────────────────────────────────

export function initNotes() {
  els.list = document.getElementById('note-list');
  els.count = document.getElementById('note-count');
  els.main = document.getElementById('main');

  store.on('notes:changed', async (payload) => {
    await reloadNotes(payload && payload.selectId);
  });
  store.on('filter:changed', () => renderList());

  els.list.addEventListener('click', (e) => {
    const item = e.target.closest('.note-item');
    if (item) selectNote(Number(item.dataset.id));
  });
  return reloadNotes();
}

/** 从后端重新加载笔记列表 */
export async function reloadNotes(selectId = null) {
  let notes;
  try {
    notes = await api.listNotes(0, 200);
  } catch (err) {
    toast(`加载笔记失败：${err.message}`, 'error');
    return;
  }
  store.set({ notes });

  const current = selectId ?? store.state.activeNoteId;
  const exists = notes.some(n => n.id === current);
  store.set({ activeNoteId: exists ? current : (notes[0] ? notes[0].id : null) });

  renderList();
  renderMain();
}

// ── 侧栏列表 ─────────────────────────────────────────────

function filteredNotes() {
  const kw = store.state.filter.trim().toLowerCase();
  if (!kw) return store.state.notes;
  return store.state.notes.filter(n =>
    (n.title || '').toLowerCase().includes(kw) ||
    (n.content || '').toLowerCase().includes(kw)
  );
}

function snippetOf(note) {
  const parsed = parseSummary(note.summary);
  const s = parsed.ok ? parsed.data.summary : '';
  return (s || note.content || '（空笔记）').slice(0, 90);
}

function renderList() {
  const notes = filteredNotes();
  els.list.innerHTML = '';

  if (!notes.length) {
    els.list.innerHTML = `
      <div class="note-list-empty">
        ${store.state.filter ? '没有匹配的笔记' : '还没有笔记<br>点击上方「新建笔记」或「上传文档总结」开始'}
      </div>`;
  } else {
    const frag = document.createDocumentFragment();
    for (const n of notes) {
      const item = document.createElement('div');
      item.className = 'note-item' + (n.id === store.state.activeNoteId ? ' active' : '');
      item.dataset.id = n.id;
      const hasSummary = !!parseSummary(n.summary).ok;
      item.innerHTML = `
        <div class="note-item-title">${escapeHtml(n.title || '无标题')}</div>
        <div class="note-item-meta">
          <span>${escapeHtml(fmtTime(n.updated_at))}</span>
          ${hasSummary ? '<span class="badge-ai">AI</span>' : ''}
        </div>
        <div class="note-item-snippet">${escapeHtml(snippetOf(n))}</div>`;
      frag.appendChild(item);
    }
    els.list.appendChild(frag);
  }

  const total = store.state.notes.length;
  els.count.textContent = store.state.filter
    ? `${notes.length} / ${total} 条笔记`
    : `共 ${total} 条笔记`;
}

async function selectNote(id) {
  if (id === store.state.activeNoteId) return;
  // 切换前先保存未落盘的修改，避免丢失
  if (dirty) await saveCurrentNote();
  store.set({ activeNoteId: id });
  renderList();
  renderMain();
}

// ── 主区域 ───────────────────────────────────────────────

function currentNote() {
  return store.state.notes.find(n => n.id === store.state.activeNoteId) || null;
}

function renderMain() {
  const note = currentNote();
  if (!note) {
    els.main.innerHTML = `
      <div class="empty-state">
        <div class="empty-emoji">📝</div>
        <div class="empty-title">开始记录你的第一篇笔记</div>
        <div class="empty-desc">
          上传 PPT、PDF、Word 等文档，AI 自动提取文本并生成结构化总结；
          也可以直接新建空白笔记手动记录。
        </div>
        <div class="empty-actions">
          <button type="button" class="btn accent" data-action="upload">📄 上传文档总结</button>
          <button type="button" class="btn ghost" data-action="new-note">＋ 新建笔记</button>
        </div>
      </div>`;
    return;
  }
  renderNoteView(note);
}

function renderNoteView(note) {
  dirty = false;
  // 有总结默认展示总结页，否则展示正文页
  const hasSummary = parseSummary(note.summary).ok;
  activeTab = hasSummary ? 'summary' : 'content';

  els.main.innerHTML = `
    <article class="note-view">
      <div class="note-head">
        <input class="note-title-input" data-field="title" value="${escapeHtml(note.title || '')}"
               placeholder="无标题" maxlength="250">
        <div class="note-meta">
          <span title="创建于 ${escapeHtml(fmtFullTime(note.created_at))}">创建：${escapeHtml(fmtTime(note.created_at))}</span>
          <span title="${escapeHtml(fmtFullTime(note.updated_at))}">更新：${escapeHtml(fmtTime(note.updated_at))}</span>
          <div class="note-toolbar">
            <button type="button" class="btn ghost small" data-note-action="resummarize">🤖 AI 重新总结</button>
            <button type="button" class="btn ghost small" data-note-action="export" title="导出当前显示的总结或正文">📥 导出 Word</button>
            <button type="button" class="btn danger-ghost small" data-note-action="delete">🗑 删除</button>
          </div>
        </div>
      </div>

      <div class="tabs">
        <button type="button" class="tab" data-tab="summary">AI 总结</button>
        <button type="button" class="tab" data-tab="content">笔记正文</button>
      </div>

      <div class="tab-panel" data-panel="summary"></div>
      <div class="tab-panel" data-panel="content">
        <textarea class="content-editor" data-field="content"
                  placeholder="在这里记录笔记内容…">${escapeHtml(note.content || '')}</textarea>
        <div class="content-footer">
          <span class="save-state" data-role="save-state">已保存</span>
          <span data-role="word-count"></span>
        </div>
      </div>
    </article>`;

  // 缓存引用
  els.titleInput = els.main.querySelector('[data-field="title"]');
  els.contentEditor = els.main.querySelector('[data-field="content"]');
  els.saveState = els.main.querySelector('[data-role="save-state"]');
  els.wordCount = els.main.querySelector('[data-role="word-count"]');
  els.panelSummary = els.main.querySelector('[data-panel="summary"]');
  els.panelContent = els.main.querySelector('[data-panel="content"]');

  // 标签页切换
  els.main.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', () => switchTab(tab.dataset.tab));
  });

  // 编辑 → 自动保存（防抖 800ms）
  const debouncedSave = debounce(() => saveCurrentNote(), 800);
  els.titleInput.addEventListener('input', () => markDirty());
  els.titleInput.addEventListener('input', debouncedSave);
  els.contentEditor.addEventListener('input', () => { markDirty(); updateWordCount(); });
  els.contentEditor.addEventListener('input', debouncedSave);

  // 工具按钮
  els.main.querySelectorAll('[data-note-action]').forEach(btn => {
    btn.addEventListener('click', () => {
      const action = btn.dataset.noteAction;
      if (action === 'export') exportWord();
      else if (action === 'delete') deleteCurrentNote();
      else if (action === 'resummarize') resummarizeCurrentNote();
    });
  });

  switchTab(activeTab);
  updateWordCount();
  renderSummaryPanel(note);
}

function switchTab(name) {
  activeTab = name;
  els.main.querySelectorAll('.tab').forEach(t =>
    t.classList.toggle('active', t.dataset.tab === name));
  els.panelSummary.classList.toggle('active', name === 'summary');
  els.panelContent.classList.toggle('active', name === 'content');
}

function renderSummaryPanel(note) {
  const parsed = parseSummary(note.summary);
  if (parsed.ok) {
    els.panelSummary.innerHTML = `<div class="summary-body">${renderSummaryHtml(parsed.data)}</div>`;
    if (parsed.data.note_text) {
      const download = document.createElement('button');
      download.type = 'button';
      download.className = 'btn ghost small';
      download.textContent = '下载 Markdown 笔记';
      download.addEventListener('click', () => {
        const title = els.titleInput.value.trim() || '学习笔记';
        downloadBlob(new Blob([parsed.data.note_text], { type: 'text/markdown;charset=utf-8' }), `${title}.md`);
      });
      els.panelSummary.prepend(download);
    }
  } else if (parsed.raw) {
    els.panelSummary.innerHTML = `<div class="summary-body md">${renderMarkdown(parsed.raw)}</div>`;
  } else {
    els.panelSummary.innerHTML = `
      <div class="summary-hint">
        这篇笔记还没有 AI 总结。<br>
        在正文写入内容后，点击上方「🤖 AI 重新总结」即可生成结构化总结。
      </div>`;
  }
}

// ── 编辑与保存 ───────────────────────────────────────────

function markDirty() {
  dirty = true;
  els.saveState.textContent = '编辑中…';
  els.saveState.className = 'save-state dirty';
}

function updateWordCount() {
  const len = els.contentEditor.value.replace(/\s/g, '').length;
  els.wordCount.textContent = `共 ${len} 字`;
}

async function saveCurrentNote({ silent = false } = {}) {
  const note = currentNote();
  if (!note) return;
  const patch = {
    title: els.titleInput.value.trim() || '无标题',
    content: els.contentEditor.value,
  };
  if (!dirty) return;
  try {
    const updated = await api.updateNote(note.id, patch);
    // 就地更新列表数据（保持列表滚动位置，不做整页刷新）
    const idx = store.state.notes.findIndex(n => n.id === note.id);
    if (idx >= 0) store.state.notes[idx] = updated;
    dirty = false;
    els.saveState.textContent = '已保存 ✓';
    els.saveState.className = 'save-state saved';
    els.main.querySelector('.note-meta span:nth-child(2)').textContent = `更新：${fmtTime(updated.updated_at)}`;
    renderList();
  } catch (err) {
    if (!silent) toast(`保存失败：${err.message}`, 'error');
    els.saveState.textContent = '保存失败';
    els.saveState.className = 'save-state dirty';
  }
}

// ── 新建 / 删除 ──────────────────────────────────────────

export async function createNewNote() {
  try {
    const note = await api.createNote({ title: '无标题笔记', content: '' });
    await reloadNotes(note.id);
    els.titleInput.focus();
    els.titleInput.select();
  } catch (err) {
    toast(`新建笔记失败：${err.message}`, 'error');
  }
}

async function deleteCurrentNote() {
  const note = currentNote();
  if (!note) return;
  const ok = await confirmDialog({
    title: '删除笔记',
    message: `确定要删除笔记「${note.title || '无标题'}」吗？此操作不可恢复。`,
    danger: true,
    okText: '删除',
  });
  if (!ok) return;
  try {
    await api.deleteNote(note.id);
    toast('笔记已删除', 'success');
    await reloadNotes();
  } catch (err) {
    toast(`删除失败：${err.message}`, 'error');
  }
}

// ── AI 重新总结 ──────────────────────────────────────────

async function resummarizeCurrentNote() {
  const note = currentNote();
  if (!note || !els.contentEditor) return;

  // 先保存未提交的编辑，确保总结用的是最新内容
  if (dirty) await saveCurrentNote();
  const content = els.contentEditor.value.trim();
  if (content.length < 20) {
    toast('正文内容太短（至少 20 字），无法生成总结', 'warn');
    return;
  }

  const providerId = store.state.activeProviderId;
  if (!providerId) {
    toast('尚未配置 AI 提供商，请点击「管理 AI 配置」添加', 'warn');
    return;
  }

  // 总结页展示加载态，可取消
  switchTab('summary');
  summarizeAbort = new AbortController();
  els.panelSummary.innerHTML = `
    <div class="loading-box">
      <div class="spinner"></div>
      <div class="loading-text">
        正在用 AI 总结这篇笔记…<br>
        <span data-role="elapsed">已用时 0 秒</span> · 长文档可能需要 1-2 分钟
      </div>
      <button type="button" class="btn ghost small" data-role="cancel-summarize">取消</button>
    </div>`;
  const cancelBtn = els.panelSummary.querySelector('[data-role="cancel-summarize"]');
  cancelBtn.addEventListener('click', () => summarizeAbort && summarizeAbort.abort());

  const startedAt = Date.now();
  const timer = setInterval(() => {
    const el = els.panelSummary.querySelector('[data-role="elapsed"]');
    if (el) el.textContent = `已用时 ${Math.floor((Date.now() - startedAt) / 1000)} 秒`;
  }, 1000);

  try {
    const summaryData = await api.summarize(content, providerId, summarizeAbort.signal);

    // 兼容旧版后端的错误文案
    const failure = summaryFailureText(summaryData);
    if (failure) throw new Error(failure);

    const previous = parseSummary(note.summary);
    const extractionWarnings = previous.ok ? previous.data.extraction_warnings : null;
    const summaryStr = JSON.stringify(extractionWarnings?.length
      ? { ...summaryData, extraction_warnings: extractionWarnings }
      : summaryData);
    const updated = await api.updateNote(note.id, { summary: summaryStr });

    const idx = store.state.notes.findIndex(n => n.id === note.id);
    if (idx >= 0) store.state.notes[idx] = updated;
    renderSummaryPanel(updated);
    renderList();
    toast('AI 总结完成', 'success');
  } catch (err) {
    if (err.aborted) {
      renderSummaryPanel(currentNote());
      toast('已取消总结', 'info');
    } else {
      els.panelSummary.innerHTML = `
        <div class="error-box">总结失败：${escapeHtml(err.message)}</div>
        <div style="margin-top:12px;">
          <button type="button" class="btn ghost small" data-role="retry-summarize">重试</button>
        </div>`;
      els.panelSummary.querySelector('[data-role="retry-summarize"]')
        .addEventListener('click', resummarizeCurrentNote);
    }
  } finally {
    clearInterval(timer);
    summarizeAbort = null;
  }
}

// ── 导出 Word ────────────────────────────────────────────

async function exportWord() {
  const note = currentNote();
  if (!note) return;
  const parsed = parseSummary(note.summary);
  const exportSummary = activeTab === 'summary' && parsed.ok;
  const title = els.titleInput?.value.trim() || note.title || '学习笔记';
  const content = els.contentEditor?.value.trim() || '';
  if (!exportSummary && !content) {
    toast('笔记正文为空，无法导出 Word', 'warn');
    return;
  }
  try {
    const filename = `${title}.docx`;
    const resp = exportSummary
      ? await api.generateDocx({ title, ...parsed.data }, filename)
      : await api.exportNoteText(content.startsWith('# ') ? content : `# ${title}\n\n${content}`, filename);
    const blob = await resp.blob();
    downloadBlob(blob, filename);
    toast('Word 文档已生成', 'success');
  } catch (err) {
    toast(`导出失败：${err.message}`, 'error');
  }
}

// ── 全局快捷键（Ctrl/Cmd+S 立即保存）────────────────────

document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    if (currentNote() && dirty) {
      e.preventDefault();
      saveCurrentNote();
    }
  }
});

// 离开页面前提示未保存修改
window.addEventListener('beforeunload', (e) => {
  if (dirty) { e.preventDefault(); e.returnValue = ''; }
});
