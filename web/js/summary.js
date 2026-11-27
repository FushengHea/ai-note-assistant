// ═══════════════════════════════════════════════════════════
// AI 总结渲染 —— 把后端返回的结构化总结渲染为 HTML
// 笔记详情页与上传弹窗共用
//
// 模型返回的 knowledge_points 等字段形状不保证是纯文本，
// 可能是嵌套数组/对象（与 word_generator._add_outline 的处理口径一致），
// 这里同样做任意结构的递归渲染。
// ═══════════════════════════════════════════════════════════

import { renderMarkdown } from './markdown.js';
import { escapeHtml } from './ui.js';

/** 用作条目标题的字段名（对象其余字段以「键：值」列表展开） */
const NAME_KEYS = ['章节', '名称', '标题', 'section', 'chapter', 'name', 'title'];

function hasContent(value) {
  if (value == null) return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === 'object') return Object.keys(value).length > 0;
  return String(value).trim() !== '';
}

/**
 * 递归渲染任意结构：
 *   字符串 → Markdown；数组/对象 → 嵌套列表；
 *   对象若含名称类字段（章节/名称/标题…），该字段渲染为小标题。
 */
function structureToHtml(value) {
  if (value == null || value === '') return '';

  if (!Array.isArray(value) && typeof value === 'object') {
    const entries = Object.entries(value).filter(([, v]) => hasContent(v));
    if (!entries.length) return '';

    const nameEntry = entries.find(([k]) => NAME_KEYS.includes(k.toLowerCase()));
    let heading = '';
    let rest = entries;
    if (nameEntry && typeof nameEntry[1] !== 'object') {
      heading = `<div class="kp-heading">${escapeHtml(String(nameEntry[1]))}</div>`;
      rest = entries.filter(e => e !== nameEntry);
    }

    const items = rest.map(([k, v]) => {
      const body = typeof v === 'object' ? structureToHtml(v) : renderMarkdown(String(v));
      return `<li><strong>${escapeHtml(k)}</strong>：${body}</li>`;
    }).join('');
    return heading + (items ? `<ul>${items}</ul>` : '');
  }

  if (Array.isArray(value)) {
    const items = value.map(item => `<li>${structureToHtml(item)}</li>`).join('');
    return items ? `<ul>${items}</ul>` : '';
  }

  return renderMarkdown(String(value));
}

function section(icon, title, bodyHtml) {
  return `
    <div class="summary-section">
      <div class="summary-section-title">${icon} ${escapeHtml(title)}</div>
      <div class="md">${bodyHtml}</div>
    </div>`;
}

export function renderExtractionWarnings(warnings) {
  if (!Array.isArray(warnings) || !warnings.length) return '';
  const items = warnings.map(warning => `<li>${escapeHtml(String(warning))}</li>`).join('');
  return `
    <div class="error-box" style="margin:12px 0;">
      <strong>资料提取提示</strong>
      <ul>${items}</ul>
    </div>`;
}

/**
 * 解析笔记的 summary 字段（JSON 字符串）。
 * 返回 { ok: true, data } 或 { ok: false, raw }。
 */
export function parseSummary(summaryStr) {
  const s = (summaryStr || '').trim();
  if (!s) return { ok: false, raw: '' };
  try {
    const data = JSON.parse(s);
    if (data && typeof data === 'object' && !Array.isArray(data)) {
      return { ok: true, data };
    }
  } catch { /* 非 JSON，按纯文本展示 */ }
  return { ok: false, raw: s };
}

// 兼容仍以 HTTP 200 返回错误文案的旧版后端
const SUMMARY_FAILURE_PREFIXES = ['文本总结失败', 'JSON 解析失败', '未配置 AI 提供商'];

/** 判断总结结果是否实际是失败信息（成功时返回 null，失败时返回错误文案） */
export function summaryFailureText(data) {
  const text = String((data && data.summary) || '');
  const hit = SUMMARY_FAILURE_PREFIXES.find(p => text.startsWith(p));
  return hit ? text : null;
}

/**
 * 渲染结构化总结为 HTML。数据为空时返回占位提示。
 */
export function renderSummaryHtml(data) {
  const d = data || {};
  const parts = [];
  const warnings = renderExtractionWarnings(d.extraction_warnings);
  if (warnings) parts.push(warnings);

  if (hasContent(d.summary)) {
    parts.push(section('📝', '总结', renderMarkdown(String(d.summary))));
  }
  if (hasContent(d.knowledge_points)) {
    parts.push(section('📚', '知识点提炼', structureToHtml(d.knowledge_points)));
  }
  if (hasContent(d.highlights)) {
    parts.push(section('⭐', '重点', structureToHtml(d.highlights)));
  }
  if (hasContent(d.pitfalls)) {
    parts.push(section('⚠️', '易错点', structureToHtml(d.pitfalls)));
  }
  if (hasContent(d.model_supplements)) {
    parts.push(section('💡', 'AI 补充建议', structureToHtml(d.model_supplements)));
  }
  if (Array.isArray(d.tables) && d.tables.length) {
    const tables = d.tables.map(table => {
      const [header, ...rows] = table.rows;
      const headings = header.map(cell => `<th scope="col">${escapeHtml(cell)}</th>`).join('');
      const body = rows.map(row => `<tr>${row.map(cell => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`).join('');
      return `<div class="summary-table-wrap"><table class="summary-table">
        <caption>来源 [${escapeHtml(table.source_id)}]</caption>
        <thead><tr>${headings}</tr></thead><tbody>${body}</tbody>
      </table></div>`;
    }).join('');
    parts.push(section('▦', '原文表格', tables));
  }
  if (Array.isArray(d.citations) && d.citations.length) {
    const sources = d.citations.map(item => {
      const unit = item.filename.toLowerCase().endsWith('.pptx') ? '张幻灯片' : '页';
      const position = item.page_number ? `第 ${item.page_number} ${unit}` : `片段 ${item.chunk_index + 1}`;
      return `<li>[${escapeHtml(item.id)}] ${escapeHtml(item.filename)} · ${escapeHtml(position)}</li>`;
    }).join('');
    parts.push(section('📎', '引用来源', `<ul>${sources}</ul>`));
  }

  return parts.join('') || '<div class="summary-hint">（总结内容为空）</div>';
}
