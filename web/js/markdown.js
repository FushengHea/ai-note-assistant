// ═══════════════════════════════════════════════════════════
// 轻量 Markdown 渲染器（无第三方依赖，离线可用）
//
// 覆盖 AI 总结常用的语法子集：
//   代码块 ``` / 行内代码 ` / 标题 #~###### / 无序与有序列表
//   引用 > / 分割线 --- / 粗体 **x** / 斜体 *x* / 链接 [t](u)
//   行内公式 $...$ 与块级公式 $$...$$（以样式化文本呈现）
//
// 安全性：所有文本先做 HTML 转义，再进行语法替换。
// ═══════════════════════════════════════════════════════════

import { escapeHtml } from './ui.js';

/** 行内语法处理（输入为原文，内部先转义） */
function inline(raw) {
  let text = escapeHtml(raw);

  // 行内代码：先摘出，避免其内容被后续语法二次处理
  const codeSpans = [];
  text = text.replace(/`([^`]+)`/g, (_, code) => {
    codeSpans.push(`<code class="md-code">${code}</code>`);
    return `\u0000${codeSpans.length - 1}\u0000`;
  });

  // 公式（保持原文展示，避免引入 KaTeX 等重依赖）
  text = text.replace(/\$\$([^$]+)\$\$/g, '<span class="md-math">$1</span>');
  text = text.replace(/\$([^$\n]+)\$/g, '<span class="md-math">$1</span>');

  // 链接
  text = text.replace(
    /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
    '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
  );

  // 粗体、斜体（先粗后斜）
  text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
  text = text.replace(/__([^_]+)__/g, '<strong>$1</strong>');

  // 还原行内代码
  text = text.replace(/\u0000(\d+)\u0000/g, (_, i) => codeSpans[Number(i)]);
  return text;
}

const FENCE_RE = /^\s*```/;
const HEADING_RE = /^(#{1,6})\s+(.*)$/;
const HR_RE = /^\s*(?:[-*_]\s*){3,}$/;
const QUOTE_RE = /^\s*>\s?/;
const LIST_ITEM_RE = /^(\s*)([-*+]|\d+[.、)])\s+(.*)$/;
const INDENTED_RE = /^\s+\S/;

export function renderMarkdown(src) {
  if (src == null || src === '') return '';
  const lines = String(src).replace(/\r\n/g, '\n').split('\n');

  const out = [];
  let para = [];

  const flushPara = () => {
    if (para.length) {
      out.push(`<p>${para.map(inline).join('<br>')}</p>`);
      para = [];
    }
  };

  let i = 0;
  while (i < lines.length) {
    const line = lines[i];

    // 围栏代码块
    if (FENCE_RE.test(line)) {
      flushPara();
      const buf = [];
      i++;
      while (i < lines.length && !FENCE_RE.test(lines[i])) {
        buf.push(lines[i]);
        i++;
      }
      i++; // 跳过结束围栏（若存在）
      out.push(`<pre class="md-pre"><code>${escapeHtml(buf.join('\n'))}</code></pre>`);
      continue;
    }

    // 标题
    const h = line.match(HEADING_RE);
    if (h) {
      flushPara();
      const level = h[1].length;
      out.push(`<h${level}>${inline(h[2])}</h${level}>`);
      i++;
      continue;
    }

    // 分割线
    if (HR_RE.test(line)) {
      flushPara();
      out.push('<hr class="md-hr">');
      i++;
      continue;
    }

    // 引用
    if (QUOTE_RE.test(line)) {
      flushPara();
      const buf = [];
      while (i < lines.length && QUOTE_RE.test(lines[i])) {
        buf.push(lines[i].replace(QUOTE_RE, ''));
        i++;
      }
      out.push(`<blockquote class="md-quote">${renderMarkdown(buf.join('\n'))}</blockquote>`);
      continue;
    }

    // 列表（支持用缩进表现层级，两层缩进 = 1em 缩进）
    if (LIST_ITEM_RE.test(line)) {
      flushPara();
      const items = [];
      while (i < lines.length) {
        const m = lines[i].match(LIST_ITEM_RE);
        if (m) {
          const spaces = m[1].replace(/\t/g, '  ').length;
          items.push({
            indent: Math.floor(spaces / 2),
            ordered: /\d/.test(m[2]),
            text: m[3],
          });
          i++;
          continue;
        }
        // 非空且有缩进的续行并入上一项
        if (INDENTED_RE.test(lines[i]) && !FENCE_RE.test(lines[i]) && items.length) {
          items[items.length - 1].text += ' ' + lines[i].trim();
          i++;
          continue;
        }
        break;
      }

      // 以首项的标记类型决定整块用 ul 还是 ol
      const tag = items[0].ordered ? 'ol' : 'ul';
      const lis = items.map(({ indent, text }) => {
        const style = indent > 0 ? ` style="margin-left:${indent}em"` : '';
        return `<li${style}>${inline(text)}</li>`;
      }).join('');
      out.push(`<${tag}>${lis}</${tag}>`);
      continue;
    }

    // 空行 → 结束当前段落
    if (line.trim() === '') {
      flushPara();
      i++;
      continue;
    }

    // 普通文本行
    para.push(line);
    i++;
  }
  flushPara();

  return out.join('\n');
}
