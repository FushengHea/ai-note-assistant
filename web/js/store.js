// ═══════════════════════════════════════════════════════════
// 全局状态 + 轻量事件总线（避免模块间循环引用）
// ═══════════════════════════════════════════════════════════

const state = {
  notes: [],            // 笔记列表（后端返回，按更新时间倒序）
  activeNoteId: null,   // 当前选中的笔记
  filter: '',           // 搜索关键字
  providers: [],        // AI 提供商列表
  activeProviderId: null,
};

const listeners = new Map();

export const store = {
  get state() { return state; },

  set(patch) { Object.assign(state, patch); },

  on(event, fn) {
    if (!listeners.has(event)) listeners.set(event, []);
    listeners.get(event).push(fn);
  },

  off(event, fn) {
    const arr = listeners.get(event);
    if (arr) listeners.set(event, arr.filter(f => f !== fn));
  },

  emit(event, payload) {
    (listeners.get(event) || []).forEach(fn => {
      try { fn(payload); } catch (err) { console.error(`事件 ${event} 处理出错:`, err); }
    });
  },
};

// 常用事件约定：
//   notes:changed   { selectId? }  —— 笔记列表需重新加载
//   filter:changed                —— 搜索关键字变化，列表需重新过滤
//   providers:changed             —— 提供商变化，顶栏下拉框需刷新
