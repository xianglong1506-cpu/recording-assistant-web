let appConfig = {};
let modelProfiles = [];
let activeProfileId = '';
let providerKeysMasked = {};
let autoModels = {};
let remoteModelsCache = {};
let _activeModelListProvider = '';
let _activeModelListTarget = '';
let editingProfileId = null;
let providerPresets = {};
let elapsedBannerTimer = null;
let templatesCatalog = {};
let categories = [];
let categoryItems = [];
let meetingsCache = [];
let allMeetingsIndex = [];
let expandedFolders = new Set();
let foldersInitialized = false;
let activeCategory = '全部';
let activeTag = '';
let currentMeeting = null;
let activeTemplateKey = 'efficient';
let selectedFiles = [];
let importMode = 'audio';
let chatHistory = [];
let vpRecording = false;
let vpAbortFlag = false;
let draggingMeetingId = null;
let attachTargetId = null;
let attachFiles = [];
let mergeTargetId = null;
let mergeSelectedSourceId = null;
let homeViewMode = localStorage.getItem('mw_home_view_mode') || 'list';

const AUDIO_EXTS = new Set(['.m4a', '.mp3', '.wav', '.mp4', '.mov', '.aac', '.flac', '.ogg', '.webm', '.mkv', '.amr', '.wma']);
let editingSpeakerKey = null;
let pollTimer = null;
let notesTimer = null;
let searchTimer = null;

const SPEAKER_COLORS = ['#EA580C', '#0284C7', '#DC2626', '#2563EB', '#7C3AED', '#059669', '#D97706', '#DB2777'];
const SPEEDS = [0.75, 1.0, 1.25, 1.5, 2.0];
let speedIdx = 1;

const ICONS = {
  mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/>',
  globe: '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
  doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
  folder: '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/>',
  star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  starFill: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  clock: '<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>',
  edit: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  note: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  paperclip: '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  merge: '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>',
  home: '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  arrowUp: '<polyline points="18 15 12 9 6 15"/>',
  arrowDown: '<polyline points="6 9 12 15 18 9"/>',
  swap: '<polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>',
  sparkles: '<path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/>',
  import: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  alert: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
};

function svgIcon(name, cls = 'ui-ico') {
  const path = ICONS[name] || ICONS.doc;
  return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${path}</svg>`;
}

function showToast(msg, ms = 2600) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove('show'), ms);
}

function formatTs(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function escapeHtml(str) {
  return String(str || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function pauseAllAudio() {
  const a1 = document.getElementById('audio-el');
  if (a1 && !a1.paused) a1.pause();
}

function _hideAllMainViews() {
  ['view-ai-chat', 'view-home', 'view-todos', 'view-record', 'view-detail'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.add('hidden');
  });
  const recBtn = document.getElementById('btn-sidebar-record');
  if (recBtn) recBtn.classList.remove('active');
  ['nav-ai-chat', 'nav-home', 'nav-starred', 'nav-type-audio', 'nav-type-html', 'nav-type-doc', 'nav-todos'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.remove('active');
  });
}

async function _readSseStream(res, { onDelta, onDone, onError }) {
  if (!res.body) throw new Error('浏览器不支持流式读取');
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split('\n\n');
    buffer = frames.pop() || '';
    for (const frame of frames) {
      for (const line of frame.split('\n')) {
        const trimmed = line.trim();
        if (!trimmed.startsWith('data:')) continue;
        const raw = trimmed.slice(5).trim();
        if (!raw) continue;
        let evt = null;
        try { evt = JSON.parse(raw); } catch (_) { continue; }
        if (evt.type === 'delta' && evt.content && onDelta) onDelta(evt.content);
        else if (evt.type === 'done' && onDone) onDone(evt);
        else if (evt.type === 'error') {
          if (onError) onError(evt.detail || '流式生成出错');
          else throw new Error(evt.detail || '流式生成出错');
        }
      }
    }
  }
}

function toggleSidebar(forceState) {
  const shell = document.getElementById('app-shell');
  if (!shell) return;
  const collapsed = typeof forceState === 'boolean'
    ? forceState
    : !shell.classList.contains('sidebar-collapsed');
  shell.classList.toggle('sidebar-collapsed', collapsed);
  localStorage.setItem('mw_sidebar_collapsed', collapsed ? '1' : '0');
}

function _updateRecordingFloatBanner() {
  const banner = document.getElementById('recording-float-banner');
  const recView = document.getElementById('view-record');
  const badge = document.getElementById('sidebar-rec-badge');
  const onRecView = recView && !recView.classList.contains('hidden');
  const isAnyRecording = Boolean(recState.recording || macRecActive);
  const activeSec = recState.recording ? recState.elapsedSec : macRecElapsed;

  if (badge) {
    badge.textContent = isAnyRecording ? _formatRecClock(activeSec) : '录音页';
  }
  if (!banner) return;
  if (isAnyRecording && !onRecView) {
    banner.classList.remove('hidden');
    const dot = document.getElementById('float-rec-dot');
    const txt = document.getElementById('float-rec-text');
    if (dot) dot.className = (recState.recording && recState.paused) ? 'rec-dot paused' : 'rec-dot live';
    if (txt) {
      if (recState.recording && recState.paused) {
        txt.textContent = `录音已暂停 ${_formatRecClock(recState.elapsedSec)} · 点击返回录音页`;
      } else if (macRecActive && !recState.recording) {
        txt.textContent = `系统麦克风录音中 ${_formatRecClock(macRecElapsed)} · 后台持续采集与实时转写`;
      } else {
        txt.textContent = `正在录音中 ${_formatRecClock(recState.elapsedSec)} · 后台持续采集与实时转写`;
      }
    }
  } else {
    banner.classList.add('hidden');
  }
}

function returnToActiveRecording() {
  openRecordView();
  if (macRecActive && !recState.recording) {
    switchRecordMode('mac');
  } else {
    switchRecordMode('builtin');
  }
}

function renderMarkdown(md) {
  if (!md) return '<p style="color:var(--text-muted);">暂无纪要内容，点击上方「↻ 重新生成」即可调用 AI 生成。</p>';
  const lines = md.split('\n');
  let html = '';
  let inUl = false;
  let inOl = false;
  const sepRe = /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/;
  const closeLists = () => {
    if (inUl) { html += '</ul>'; inUl = false; }
    if (inOl) { html += '</ol>'; inOl = false; }
  };
  const inline = (t) => escapeHtml(t)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code style="background:rgba(0,0,0,0.06);padding:1px 5px;border-radius:4px;">$1</code>')
    .replace(/\[(\d{1,2}:\d{2}(?::\d{2})?)\](?!\()/g, '<button type="button" class="ts-pill-link" onclick="jumpToTimestamp(\'$1\')" title="点击跳转音频原声">[$1]</button>');
  const splitRow = (rowStr) => rowStr.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());

  for (let i = 0; i < lines.length; i++) {
    const s = lines[i].trim();
    if (!s) { closeLists(); continue; }
    if (s.includes('|') && i + 1 < lines.length && sepRe.test(lines[i + 1].trim())) {
      closeLists();
      const headers = splitRow(s);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim().includes('|') && lines[i].trim()) {
        bodyRows.push(splitRow(lines[i]));
        i++;
      }
      i--;
      const thHtml = headers.map(h => `<th>${inline(h)}</th>`).join('');
      const tbHtml = bodyRows.map(r => {
        const tds = headers.map((_, idx) => `<td>${inline(r[idx] || '')}</td>`).join('');
        return `<tr>${tds}</tr>`;
      }).join('');
      html += `<div class="md-table-wrap"><table class="md-table"><thead><tr>${thHtml}</tr></thead><tbody>${tbHtml}</tbody></table></div>`;
      continue;
    }
    const imgMatch = s.match(/^!\[([^\]]*)\]\(([^)]+)\)$/);
    if (imgMatch) {
      closeLists();
      const alt = escapeHtml(imgMatch[1] || '文档图片');
      const srcUrl = imgMatch[2].trim();
      if (srcUrl.startsWith('/api/') || srcUrl.startsWith('data:image/')) {
        html += `<figure class="doc-inline-fig"><img class="doc-inline-img" src="${escapeHtml(srcUrl)}" alt="${alt}" loading="lazy" onclick="window.open(this.src, '_blank', 'noopener')" title="点击新窗口查看大图" /></figure>`;
      }
      continue;
    }
    if (s.startsWith('### ')) { closeLists(); html += `<h3>${inline(s.slice(4))}</h3>`; }
    else if (s.startsWith('## ')) { closeLists(); html += `<h2>${inline(s.slice(3))}</h2>`; }
    else if (s.startsWith('# ')) { closeLists(); html += `<h1>${inline(s.slice(2))}</h1>`; }
    else if (s.startsWith('> ')) { closeLists(); html += `<blockquote>${inline(s.slice(2))}</blockquote>`; }
    else if (s.startsWith('- ') || s.startsWith('* ')) {
      if (inOl) { html += '</ol>'; inOl = false; }
      if (!inUl) { html += '<ul>'; inUl = true; }
      html += `<li>${inline(s.slice(2))}</li>`;
    } else if (/^\d+\.\s+/.test(s)) {
      if (inUl) { html += '</ul>'; inUl = false; }
      if (!inOl) { html += '<ol>'; inOl = true; }
      html += `<li>${inline(s.replace(/^\d+\.\s+/, ''))}</li>`;
    } else {
      closeLists();
      html += `<p style="margin-bottom:8px;">${inline(s)}</p>`;
    }
  }
  closeLists();
  return html;
}

// ---- Unified Minimal Dialog Helpers (replaces native confirm/prompt) ----
let _uiDialogResolve = null;

function closeUiDialog(result = null) {
  const backdrop = document.getElementById('modal-ui-dialog');
  if (backdrop) backdrop.classList.remove('open');
  const resolver = _uiDialogResolve;
  _uiDialogResolve = null;
  if (resolver) resolver(result);
}

function _openUiDialog({ title, bodyHtml, footerHtml, onOpen }) {
  if (_uiDialogResolve) closeUiDialog(null);
  return new Promise(resolve => {
    _uiDialogResolve = resolve;
    document.getElementById('ui-dialog-title').textContent = title || '提示';
    document.getElementById('ui-dialog-body').innerHTML = bodyHtml || '';
    document.getElementById('ui-dialog-footer').innerHTML = footerHtml || '';
    const backdrop = document.getElementById('modal-ui-dialog');
    backdrop.classList.add('open');
    if (typeof onOpen === 'function') onOpen();
  });
}

function uiConfirm({ title = '确认操作', message = '', confirmText = '确定', cancelText = '取消', danger = false } = {}) {
  return _openUiDialog({
    title,
    bodyHtml: `<p class="ui-dialog-msg">${escapeHtml(message)}</p>`,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(false)">${escapeHtml(cancelText)}</button>
      <button type="button" class="cfg-btn-save ${danger ? 'danger' : ''}" id="ui-dialog-confirm-btn" onclick="closeUiDialog(true)">${escapeHtml(confirmText)}</button>
    `,
    onOpen: () => {
      const btn = document.getElementById('ui-dialog-confirm-btn');
      if (btn) btn.focus();
    },
  });
}

function uiPrompt({ title = '输入内容', label = '', value = '', placeholder = '', confirmText = '确定' } = {}) {
  return _openUiDialog({
    title,
    bodyHtml: `
      <div class="cfg-field" style="margin-bottom:4px;">
        ${label ? `<label class="cfg-label" for="ui-dialog-input">${escapeHtml(label)}</label>` : ''}
        <input id="ui-dialog-input" class="cfg-input" value="${escapeHtml(value)}" placeholder="${escapeHtml(placeholder)}" />
      </div>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="ui-dialog-prompt-ok">${escapeHtml(confirmText)}</button>
    `,
    onOpen: () => {
      const inp = document.getElementById('ui-dialog-input');
      const okBtn = document.getElementById('ui-dialog-prompt-ok');
      const submit = () => closeUiDialog(inp ? inp.value : '');
      if (okBtn) okBtn.onclick = submit;
      if (inp) {
        inp.focus();
        inp.select();
        inp.onkeydown = (e) => {
          if (e.key === 'Enter') { e.preventDefault(); submit(); }
          else if (e.key === 'Escape') { e.preventDefault(); closeUiDialog(null); }
        };
      }
    },
  });
}

function uiEditTagsModal(currentTags = []) {
  const selected = new Set((currentTags || []).map(t => String(t).trim()).filter(Boolean));
  const allPool = new Set(selected);
  (allMeetingsIndex || []).forEach(m => (m.tags || []).forEach(t => {
    const s = String(t).trim();
    if (s) allPool.add(s);
  }));

  const renderPool = () => {
    const wrap = document.getElementById('ui-tag-pool');
    if (!wrap) return;
    const items = Array.from(allPool);
    if (!items.length) {
      wrap.innerHTML = '<span class="ui-dialog-sub" style="margin:0;">暂无已有标签，请在下方输入新标签</span>';
      return;
    }
    wrap.innerHTML = items.map(t => `
      <button type="button" class="ui-chip ${selected.has(t) ? 'active' : ''}" data-tag="${escapeHtml(t)}"># ${escapeHtml(t)}</button>
    `).join('');
    wrap.querySelectorAll('.ui-chip').forEach(btn => {
      btn.onclick = () => {
        const tag = btn.dataset.tag;
        if (selected.has(tag)) selected.delete(tag);
        else selected.add(tag);
        renderPool();
      };
    });
  };

  return _openUiDialog({
    title: '编辑会议标签',
    bodyHtml: `
      <div class="ui-dialog-sub">点击下方已有标签快速勾选，或输入新标签回车添加：</div>
      <div class="ui-chip-pool" id="ui-tag-pool"></div>
      <div class="ui-add-row">
        <input id="ui-new-tag-input" class="cfg-input" placeholder="输入新标签（如：资金计划、二期集成）" />
        <button type="button" class="cfg-test-btn" id="ui-new-tag-add">添加</button>
      </div>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="ui-tag-save-btn">保存标签</button>
    `,
    onOpen: () => {
      renderPool();
      const inp = document.getElementById('ui-new-tag-input');
      const addBtn = document.getElementById('ui-new-tag-add');
      const saveBtn = document.getElementById('ui-tag-save-btn');
      const addTag = () => {
        const raw = (inp ? inp.value : '').trim();
        if (!raw) return;
        raw.split(/[,，\s]+/).map(s => s.trim()).filter(Boolean).forEach(t => {
          allPool.add(t);
          selected.add(t);
        });
        if (inp) inp.value = '';
        renderPool();
      };
      if (addBtn) addBtn.onclick = addTag;
      if (inp) {
        inp.focus();
        inp.onkeydown = (e) => {
          if (e.key === 'Enter') { e.preventDefault(); addTag(); }
          else if (e.key === 'Escape') { e.preventDefault(); closeUiDialog(null); }
        };
      }
      if (saveBtn) saveBtn.onclick = () => closeUiDialog(Array.from(selected));
    },
  });
}

function uiPickSpeakerModal(currentDisplay = '', knownNames = []) {
  const pool = Array.from(new Set([
    ...(knownNames || []),
    ...(voiceprints || []).map(v => v.name),
  ].map(s => String(s || '').trim()).filter(Boolean)));

  return _openUiDialog({
    title: '切换本段说话人',
    bodyHtml: `
      <div class="ui-dialog-sub">仅修改当前这一段发言的说话人，可点选已有成员或输入新称呼：</div>
      ${pool.length ? `<div class="ui-chip-pool" id="ui-spk-pool">${pool.map(n => `
        <button type="button" class="ui-chip ${n === currentDisplay ? 'active' : ''}" data-spk="${escapeHtml(n)}">${escapeHtml(n)}</button>
      `).join('')}</div>` : ''}
      <div class="cfg-field" style="margin-bottom:4px;">
        <label class="cfg-label" for="ui-spk-input">说话人名称</label>
        <input id="ui-spk-input" class="cfg-input" value="${escapeHtml(currentDisplay)}" placeholder="例如：资金部-张总" />
      </div>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="ui-spk-save-btn">确认切换</button>
    `,
    onOpen: () => {
      const inp = document.getElementById('ui-spk-input');
      const saveBtn = document.getElementById('ui-spk-save-btn');
      const submit = () => closeUiDialog(inp ? inp.value : '');
      document.querySelectorAll('#ui-spk-pool .ui-chip').forEach(btn => {
        btn.onclick = () => {
          closeUiDialog(btn.dataset.spk);
        };
      });
      if (saveBtn) saveBtn.onclick = submit;
      if (inp) {
        inp.focus();
        inp.select();
        inp.onkeydown = (e) => {
          if (e.key === 'Enter') { e.preventDefault(); submit(); }
          else if (e.key === 'Escape') { e.preventDefault(); closeUiDialog(null); }
        };
      }
    },
  });
}

async function init() {
  if (localStorage.getItem('mw_sidebar_collapsed') === '1') {
    toggleSidebar(true);
  }
  await loadConfig();
  await Promise.all([loadMeetings(), loadVoiceprints(), pollMacRecordStatus()]);
  setupDropzone();
  setupAudioEvents();
  setupMindmapInteraction();
  _setupNoteImagePasteHandlers();
  _initDesktopTauriBridge();
  document.addEventListener('click', e => {
    const menu = document.getElementById('tpl-add-menu');
    if (menu && !menu.classList.contains('hidden') && !e.target.closest('.tpl-strip')) {
      menu.classList.add('hidden');
    }
    const pop = document.getElementById('rec-settings-popover');
    if (pop && !pop.classList.contains('hidden') && !e.target.closest('.rec-settings-wrap')) {
      pop.classList.add('hidden');
    }
    const sibMenu = document.getElementById('sibling-menu');
    if (sibMenu && !sibMenu.classList.contains('hidden') && !e.target.closest('.sibling-nav-wrap')) {
      sibMenu.classList.add('hidden');
    }
    if (!e.target.closest('#cfg-provider-wrap')) {
      closeProviderDropdown();
    }
    closeCtxMenu();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      closeCtxMenu();
      closeProviderDropdown();
    }
  });
  const sidebarScroll = document.getElementById('sidebar-categories');
  if (sidebarScroll) sidebarScroll.addEventListener('scroll', closeCtxMenu);
}

const GROUP_LABELS = {
  meetings: '📝 会议与调研',
  docs: '📚 知识与底稿',
  common: '📂 常用文件库',
};

function _normGroupKey(g) {
  return (g === 'docs' || g === 'common') ? g : 'meetings';
}

function _normalizeCategoriesPayload(data) {
  if (Array.isArray(data.category_items) && data.category_items.length) {
    categoryItems = data.category_items.map(x =>
      typeof x === 'string' ? { name: x, group: 'meetings' } : { name: String(x.name || ''), group: _normGroupKey(x.group) }
    ).filter(x => x.name);
    categories = categoryItems.map(x => x.name);
    return;
  }
  const raw = Array.isArray(data.categories) ? data.categories : [];
  if (raw.length) {
    categoryItems = raw.map(x =>
      typeof x === 'string' ? { name: x, group: 'meetings' } : { name: String(x.name || ''), group: _normGroupKey(x.group) }
    ).filter(x => x.name);
    categories = categoryItems.map(x => x.name);
  }
}

async function loadConfig() {
  const res = await fetch('/api/config');
  const data = await res.json();
  appConfig = data.config || {};
  modelProfiles = Array.isArray(data.profiles) ? data.profiles : [];
  activeProfileId = data.active_profile_id || (modelProfiles[0]?.id || '');
  providerKeysMasked = data.provider_keys_masked || {};
  autoModels = data.auto_models || {};
  providerPresets = data.presets || {};
  templatesCatalog = data.templates || {};
  _normalizeCategoriesPayload(data);
  updateApiStatusUI();
  populateCategorySelects();
  loadSystemCapabilities();
}

function updateApiStatusUI() {
  const dot = document.getElementById('api-status-dot');
  const txt = document.getElementById('api-status-text');
  const hint = document.getElementById('card-model-hint');
  const copilotChip = document.getElementById('copilot-model-chip');
  const aiChatChip = document.getElementById('ai-chat-model-chip');
  const base = appConfig.base_url || '';
  const isLocal = base.includes('127.0.0.1') || base.includes('localhost');
  const activeProf = modelProfiles.find(p => p.id === activeProfileId);
  const label = (activeProf && activeProf.model) || appConfig.model || 'API 已就绪';
  if (appConfig.has_api_key || isLocal) {
    if (dot) dot.className = 'status-dot ok';
    if (txt) txt.textContent = label;
    if (hint) hint.textContent = `当前模型：${label}`;
    const activeProv = (activeProf && activeProf.provider) || appConfig.provider || 'zhipu';
    const provIcon = (typeof _getProviderMeta === 'function' ? (_getProviderMeta(activeProv)?.icon || '') : '');
    const chipHtml = `<span class="model-chip-ico">${provIcon}</span><span>${escapeHtml(label)}</span><span class="model-chip-caret"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg></span>`;
    if (copilotChip) copilotChip.innerHTML = chipHtml;
    if (aiChatChip) aiChatChip.innerHTML = chipHtml;
  } else {
    if (dot) dot.className = 'status-dot warn';
    if (txt) txt.textContent = '未配置 API Key';
    if (hint) hint.textContent = '配置 Key 自动分析录音';
    if (copilotChip) copilotChip.textContent = '未配置模型 ▾';
    if (aiChatChip) aiChatChip.textContent = '未配置模型 ▾';
  }
}

function closeModelQuickPopover() {
  const pop = document.getElementById('model-quick-popover');
  if (pop) pop.classList.add('hidden');
  document.querySelectorAll('.model-chip.open').forEach(el => el.classList.remove('open'));
}

function _inferModelQuickBadge(providerId, modelName, isAuto) {
  if (isAuto) return { text: '默认推荐', cls: 'warm' };
  const ml = String(modelName || '').toLowerCase();
  if (ml.includes('5.4') || ml.includes('plus') || ml.includes('pro') || ml.includes('reasoner')) {
    return { text: '深度推理', cls: 'warm' };
  }
  if (ml.includes('flash') || ml.includes('air') || ml.includes('turbo')) {
    return { text: '极速低耗', cls: 'cool' };
  }
  return null;
}

function toggleModelQuickPopover(evt, anchorEl) {
  if (evt) evt.stopPropagation();
  const pop = document.getElementById('model-quick-popover');
  if (!pop) return;
  document.querySelectorAll('.model-chip.open').forEach(el => el.classList.remove('open'));
  if (!pop.classList.contains('hidden') && pop.dataset.anchorId === (anchorEl?.id || '')) {
    pop.classList.add('hidden');
    return;
  }
  pop.dataset.anchorId = anchorEl?.id || '';
  if (anchorEl && anchorEl.classList.contains('model-chip')) {
    anchorEl.classList.add('open');
  }

  const activeProf = modelProfiles.find(p => p.id === activeProfileId);
  const curProv = (activeProf && activeProf.provider) || appConfig.provider || 'zhipu';
  const curModelLow = String((activeProf && activeProf.model) || appConfig.model || '').trim().toLowerCase();

  // Build unified quick-switch items:
  // 1) All user-saved profiles
  // 2) All preset/fetched models for every provider that already has a saved API key (decoupled!)
  const items = [];
  const seen = new Set();

  for (const p of modelProfiles) {
    const prov = p.provider || 'zhipu';
    const mdl = String(p.model || '').trim();
    if (!mdl) continue;
    const key = `${prov}|${mdl.toLowerCase()}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const isAct = p.id === activeProfileId;
    const autoMdl = (typeof _getProviderAutoModel === 'function') ? _getProviderAutoModel(prov) : '';
    const isAuto = autoMdl && autoMdl.toLowerCase() === mdl.toLowerCase();
    items.push({
      type: 'profile',
      profileId: p.id,
      provider: prov,
      model: mdl,
      isAct,
      badge: _inferModelQuickBadge(prov, mdl, isAuto),
    });
  }

  const configuredProviders = new Set([curProv]);
  Object.keys(providerKeysMasked || {}).forEach(pk => {
    if (providerKeysMasked[pk]?.has_api_key) configuredProviders.add(pk);
  });
  for (const prov of configuredProviders) {
    const preset = providerPresets[prov] || {};
    const presetModels = Array.isArray(preset.models) ? preset.models : [];
    const autoMdl = (typeof _getProviderAutoModel === 'function') ? _getProviderAutoModel(prov) : '';
    for (const rawMdl of presetModels) {
      let mdl = String(rawMdl || '').trim();
      if (!mdl) continue;
      if (/^glm-/i.test(mdl)) mdl = 'GLM-' + mdl.slice(4);
      const key = `${prov}|${mdl.toLowerCase()}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const isAct = prov === curProv && mdl.toLowerCase() === curModelLow;
      const isAuto = autoMdl && autoMdl.toLowerCase() === mdl.toLowerCase();
      items.push({
        type: 'provider_model',
        provider: prov,
        model: mdl,
        isAct,
        badge: _inferModelQuickBadge(prov, mdl, isAuto),
      });
    }
  }

  const listHtml = items.length
    ? items.map(it => {
        const meta = (typeof _getProviderMeta === 'function') ? _getProviderMeta(it.provider) : { icon: '' };
        const badgeHtml = it.badge ? `<span class="mqp-badge ${it.badge.cls}">${escapeHtml(it.badge.text)}</span>` : '';
        const clickHandler = it.type === 'profile'
          ? `activateModelProfileQuick('${escapeHtml(it.profileId)}')`
          : `switchProviderModelQuick('${escapeHtml(it.provider)}','${escapeHtml(it.model)}')`;
        return `
          <button type="button" class="mqp-item ${it.isAct ? 'active' : ''}" onclick="${clickHandler}">
            <div class="mqp-item-left">
              <span class="mqp-prov-ico">${meta.icon || ''}</span>
              <span class="mqp-model-label">${escapeHtml(it.model)}</span>
              ${badgeHtml}
            </div>
            ${it.isAct ? '<span class="mqp-check">✓</span>' : ''}
          </button>
        `;
      }).join('')
    : '<div style="padding:12px;font-size:12px;color:var(--text-muted);text-align:center;">暂无可用模型，请点击下方配置</div>';

  pop.innerHTML = `
    <div class="mqp-list">${listHtml}</div>
    <div class="mqp-foot">
      <button type="button" class="mqp-manage-btn" onclick="closeModelQuickPopover();openConfigModal()">
        <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
        <span>配置自定义模型</span>
      </button>
    </div>
  `;
  pop.classList.remove('hidden');

  if (anchorEl) {
    const rect = anchorEl.getBoundingClientRect();
    const popW = pop.offsetWidth || 292;
    const popH = Math.min(370, pop.offsetHeight || 280);
    // Right-align popover with anchor button when on right side of screen, else left-align
    let left = (rect.right > window.innerWidth * 0.55) ? (rect.right - popW) : rect.left;
    if (left + popW > window.innerWidth - 12) left = window.innerWidth - popW - 12;
    if (left < 12) left = 12;
    let top = rect.top - popH - 8;
    if (top < 12) top = rect.bottom + 8;
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
  }
}

async function switchProviderModelQuick(providerId, modelName) {
  closeModelQuickPopover();
  try {
    const existing = modelProfiles.find(
      p => p.provider === providerId && String(p.model || '').toLowerCase() === String(modelName || '').toLowerCase()
    );
    if (existing) {
      await activateModelProfileQuick(existing.id);
      return;
    }
    const preset = providerPresets[providerId] || {};
    const res = await fetch('/api/config/profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider: providerId,
        base_url: preset.base_url || '',
        api_key: '',
        model: modelName,
        activate: true,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || '切换失败，请先在配置中填写该供应商 API Key', 3500);
      openConfigModal();
      return;
    }
    await loadConfig();
    showToast(`已切换为 ${modelName}`);
  } catch (e) {
    showToast('切换模型异常：' + e.message, 3000);
  }
}

async function activateModelProfileQuick(profileId) {
  closeModelQuickPopover();
  if (!profileId || profileId === activeProfileId) return;
  try {
    const res = await fetch(`/api/config/profiles/${encodeURIComponent(profileId)}/activate`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '切换模型失败');
    await loadConfig();
    const act = data.active_profile || {};
    showToast(`✅ 已切换当前模型：${act.model || act.name || profileId}`);
  } catch (e) {
    showToast(e.message || '切换模型失败', 3500);
  }
}

document.addEventListener('click', () => closeModelQuickPopover());
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    closeModelQuickPopover();
    document.querySelectorAll('.modal-backdrop.open').forEach(el => closeModal(el.id));
  }
});

function populateCategorySelects() {
  const items = categoryItems.length ? categoryItems : categories.map(c => ({ name: c, group: 'meetings' }));
  const meetingCats = items.filter(x => x.group === 'meetings');
  const docCats = items.filter(x => x.group === 'docs');
  const commonCats = items.filter(x => x.group === 'common');
  let opts = '';
  if (meetingCats.length) {
    opts += `<optgroup label="📝 会议与调研">${meetingCats.map(c => `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`).join('')}</optgroup>`;
  }
  if (docCats.length) {
    opts += `<optgroup label="📚 知识与底稿">${docCats.map(c => `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`).join('')}</optgroup>`;
  }
  if (commonCats.length) {
    opts += `<optgroup label="📂 常用文件库">${commonCats.map(c => `<option value="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`).join('')}</optgroup>`;
  }
  if (!opts) opts = categories.map(c => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');

  ['up-category', 'detail-category', 'rec-category'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    const prev = el.value;
    el.innerHTML = opts;
    if (prev && categories.includes(prev)) el.value = prev;
  });
}

const PROVIDER_CATALOG = [
  {
    id: 'zhipu',
    name: '智谱开放平台',
    group: 'main',
    keywords: 'zhipu bigmodel glm 智谱 清言',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none"><path d="M5 6.5h14l-9.5 11H19" stroke="#18181B" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  },
  {
    id: 'deepseek',
    name: '深度求索',
    group: 'main',
    keywords: 'deepseek ds 深度求索',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none"><path d="M4.5 13.5c1.5-4.5 6-7 10.5-5.5 2.4.8 4 2.7 4.5 5-2 1.8-4.7 2.8-7.7 2.8-3.2 0-5.8-1-7.3-2.3Z" fill="#18181B"/><circle cx="15" cy="11" r="1.2" fill="#FFFFFF"/></svg>',
  },
  {
    id: 'kimi',
    name: 'Kimi 中国版',
    group: 'main',
    keywords: 'kimi moonshot 月之暗面',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none"><rect x="3" y="3" width="18" height="18" rx="4.5" fill="#18181B"/><path d="M9 8v8M15 8l-4.5 4 4.5 4" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  },
  {
    id: 'minimax',
    name: 'MiniMax 中国版',
    group: 'main',
    keywords: 'minimax abab 海螺',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#18181B" stroke-width="1.9" stroke-linecap="round"><path d="M4 13v-2M7.5 16V8M11 18V6M14.5 15V9M18 17V7M21 13v-2"/></svg>',
  },
  {
    id: 'qwen',
    name: '通义千问 DashScope',
    group: 'main',
    keywords: 'qwen dashscope aliyun 阿里 通义千问',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#18181B" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/></svg>',
  },
  {
    id: 'gemini',
    name: 'Google Gemini',
    group: 'main',
    keywords: 'google gemini 谷歌',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="#18181B"><path d="M12 2.5c.8 4.9 4.6 8.7 9.5 9.5-4.9.8-8.7 4.6-9.5 9.5-.8-4.9-4.6-8.7-9.5-9.5 4.9-.8 8.7-4.6 9.5-9.5Z"/></svg>',
  },
  {
    id: 'openai',
    name: 'OpenAI',
    group: 'main',
    keywords: 'openai gpt chatgpt',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#18181B" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8"/><path d="M12 4v16M4 12h16"/></svg>',
  },
  {
    id: 'ollama',
    name: '本地 Ollama',
    group: 'main',
    keywords: 'ollama local 本地 离线',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#18181B" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m8 10 3 2-3 2M13 14h3"/></svg>',
  },
  {
    id: 'custom',
    name: '自定义',
    group: 'other',
    keywords: 'custom 其他 自定义 openai 兼容',
    icon: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="#18181B" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5c.7 4.3 4.2 7.8 8.5 8.5-4.3.7-7.8 4.2-8.5 8.5-.7-4.3-4.2-7.8-8.5-8.5 4.3-.7 7.8-4.2 8.5-8.5Z"/></svg>',
  },
];

const EYE_OFF_SVG = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" y1="2" x2="22" y2="22"/></svg>';
const EYE_ON_SVG = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>';

function _getProviderMeta(id) {
  return PROVIDER_CATALOG.find(p => p.id === id) || PROVIDER_CATALOG[0];
}

function _renderSelectedProviderTrigger(providerId) {
  const meta = _getProviderMeta(providerId);
  const hiddenInput = document.getElementById('cfg-provider');
  const iconEl = document.getElementById('cfg-provider-icon');
  const nameEl = document.getElementById('cfg-provider-name');
  if (hiddenInput) hiddenInput.value = meta.id;
  if (iconEl) iconEl.innerHTML = meta.icon;
  if (nameEl) nameEl.textContent = meta.name;
}

function renderProviderDropdown(filterText = '') {
  const listEl = document.getElementById('cfg-provider-list');
  if (!listEl) return;
  const q = String(filterText || '').trim().toLowerCase();
  const activeId = document.getElementById('cfg-provider')?.value || 'zhipu';
  const matches = PROVIDER_CATALOG.filter(p => !q || p.name.toLowerCase().includes(q) || p.keywords.toLowerCase().includes(q));
  const mainItems = matches.filter(p => p.group === 'main');
  const otherItems = matches.filter(p => p.group === 'other');

  const renderItem = p => `
    <button type="button" class="cfg-dropdown-item ${p.id === activeId ? 'selected' : ''}" onclick="selectCfgProvider('${p.id}')">
      <span class="cfg-provider-icon">${p.icon}</span>
      <span class="cfg-item-label">${escapeHtml(p.name)}</span>
      ${p.id === activeId ? '<svg class="cfg-check-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>' : ''}
    </button>
  `;

  let html = '';
  if (mainItems.length) html += mainItems.map(renderItem).join('');
  if (otherItems.length) {
    html += `<div class="cfg-dropdown-group">其他</div>` + otherItems.map(renderItem).join('');
  }
  if (!html) {
    html = '<div class="cfg-dropdown-empty">未找到匹配的供应商</div>';
  }
  listEl.innerHTML = html;
}

function toggleProviderDropdown(ev) {
  if (ev) ev.stopPropagation();
  const dd = document.getElementById('cfg-provider-dropdown');
  const trig = document.getElementById('cfg-provider-trigger');
  if (!dd || !trig) return;
  const willOpen = dd.classList.contains('hidden');
  dd.classList.toggle('hidden', !willOpen);
  trig.classList.toggle('open', willOpen);
  if (willOpen) {
    const searchEl = document.getElementById('cfg-provider-search');
    if (searchEl) {
      searchEl.value = '';
      renderProviderDropdown('');
      setTimeout(() => searchEl.focus(), 30);
    }
  }
}

function closeProviderDropdown() {
  const dd = document.getElementById('cfg-provider-dropdown');
  const trig = document.getElementById('cfg-provider-trigger');
  if (dd) dd.classList.add('hidden');
  if (trig) trig.classList.remove('open');
}

function selectCfgProvider(providerId) {
  _renderSelectedProviderTrigger(providerId);
  closeProviderDropdown();
  applyProviderPreset(providerId);
}

function _getRemoteCacheKey(providerId) {
  const burl = (document.getElementById('cfg-baseurl')?.value || '').trim().replace(/\/+$/, '');
  return `${providerId}|${burl}`;
}

function _getProviderAutoModel(providerId, mergedList) {
  const customAuto = (autoModels && autoModels[providerId]) ? String(autoModels[providerId]).trim() : '';
  if (customAuto) return customAuto;
  const preset = providerPresets[providerId] || {};
  if (preset.model) return preset.model;
  return (Array.isArray(mergedList) && mergedList[0]) ? mergedList[0] : '';
}

async function setCurrentModelAsAuto() {
  const providerId = document.getElementById('cfg-provider')?.value || 'zhipu';
  const mdl = _resolveSelectedModel();
  if (!mdl) {
    showToast('请先选择或输入一个模型', 2500);
    return;
  }
  const btn = document.getElementById('btn-cfg-set-auto');
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/config/auto-model', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider: providerId, model: mdl }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      showToast(data.detail || '设置失败', 3000);
      return;
    }
    autoModels = data.auto_models || { ...autoModels, [providerId]: data.model };
    _populateModelSelector(providerId, data.model, '');
    showToast(`已将 Auto 默认模型调整为 ${data.model}`);
  } catch (e) {
    showToast('设置失败：' + e.message, 3000);
  } finally {
    if (btn) btn.disabled = false;
  }
}

function _getCombinedModelsForProvider(providerId) {
  const preset = providerPresets[providerId] || {};
  const presetModels = Array.isArray(preset.models) ? preset.models : [];
  const cached = remoteModelsCache[_getRemoteCacheKey(providerId)] || [];
  const merged = [];
  const seen = new Set();
  for (const m of [...presetModels, ...cached]) {
    let s = String(m || '').trim();
    if (!s) continue;
    if (/^glm-/i.test(s)) s = 'GLM-' + s.slice(4);
    const low = s.toLowerCase();
    if (!seen.has(low)) {
      seen.add(low);
      merged.push(s);
    }
  }
  return { merged, cachedCount: cached.length, defaultModel: _getProviderAutoModel(providerId, merged) };
}

function _populateModelSelector(providerId, currentModel, filterKeyword = '') {
  const sel = document.getElementById('cfg-model-select');
  const customInput = document.getElementById('cfg-model');
  const filterEl = document.getElementById('cfg-model-filter');
  const statusEl = document.getElementById('cfg-models-status');
  if (!sel || !customInput) return;

  _activeModelListProvider = providerId;
  const { merged, cachedCount, defaultModel } = _getCombinedModelsForProvider(providerId);
  const targetModel = String(currentModel || '').trim() || defaultModel;
  _activeModelListTarget = targetModel;

  if (filterEl) {
    const showFilter = merged.length > 6 || cachedCount > 0;
    filterEl.classList.toggle('hidden', !showFilter);
    if (!filterKeyword) filterEl.value = '';
  }
  if (statusEl && !filterKeyword) {
    statusEl.textContent = cachedCount > 0 ? `（已拉取 ${cachedCount} 个可用模型）` : '';
  }

  const kw = String(filterKeyword || '').trim().toLowerCase();
  const visibleModels = kw ? merged.filter(m => m.toLowerCase().includes(kw)) : merged;

  const opts = [];
  if (!kw && defaultModel) {
    opts.push(`<option value="__auto__">Auto（${escapeHtml(defaultModel)}）</option>`);
  }
  visibleModels.forEach(m => {
    opts.push(`<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`);
  });
  if (kw && !visibleModels.length) {
    opts.push('<option value="__custom__" disabled>未匹配到模型，请选下方手动输入</option>');
  }
  opts.push('<option value="__custom__">手动输入其他模型...</option>');
  sel.innerHTML = opts.join('');

  if (kw) {
    if (visibleModels.length) {
      sel.value = visibleModels.includes(targetModel) ? targetModel : visibleModels[0];
      customInput.value = sel.value;
      customInput.classList.add('hidden');
    } else {
      sel.value = '__custom__';
      customInput.classList.remove('hidden');
    }
    return;
  }

  if (!merged.length) {
    sel.value = '__custom__';
    customInput.value = targetModel;
    customInput.classList.remove('hidden');
  } else if (!currentModel && defaultModel) {
    sel.value = '__auto__';
    customInput.value = defaultModel;
    customInput.classList.add('hidden');
  } else if (merged.includes(targetModel)) {
    sel.value = targetModel;
    customInput.value = targetModel;
    customInput.classList.add('hidden');
  } else {
    sel.value = '__custom__';
    customInput.value = targetModel;
    customInput.classList.remove('hidden');
  }
}

function filterCfgModelOptions(keyword) {
  const providerId = document.getElementById('cfg-provider')?.value || _activeModelListProvider || 'zhipu';
  const curModel = _resolveSelectedModel() || _activeModelListTarget;
  _populateModelSelector(providerId, curModel, keyword);
}

async function fetchRemoteModels(silent = false) {
  const btn = document.getElementById('btn-cfg-fetch-models');
  const statusEl = document.getElementById('cfg-models-status');
  const providerId = document.getElementById('cfg-provider')?.value || 'zhipu';
  const base_url = (document.getElementById('cfg-baseurl')?.value || '').trim();
  const api_key = (document.getElementById('cfg-apikey')?.value || '').trim();
  const curModel = _resolveSelectedModel();

  if (btn && !silent) { btn.disabled = true; btn.textContent = '拉取中...'; }
  if (statusEl && !silent) statusEl.textContent = '（正在拉取可用模型...）';
  try {
    const res = await fetch('/api/config/models', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider: providerId, base_url, api_key }),
    });
    const data = await res.json();
    if (res.ok && data.ok && Array.isArray(data.models) && data.models.length) {
      remoteModelsCache[_getRemoteCacheKey(providerId)] = data.models;
      _populateModelSelector(providerId, curModel || data.models[0], '');
      if (statusEl) statusEl.textContent = `（已拉取 ${data.models.length} 个可用模型）`;
      if (!silent) showToast(`已获取 ${data.models.length} 个可用模型，可在筛选框搜索`);
    } else if (!silent) {
      if (statusEl) statusEl.textContent = '';
      showToast(data.error || '未能拉取模型列表，请使用预设或手动输入', 3500);
    }
  } catch (e) {
    if (!silent) {
      if (statusEl) statusEl.textContent = '';
      showToast('拉取模型列表异常：' + e.message, 3500);
    }
  } finally {
    if (btn && !silent) { btn.disabled = false; btn.textContent = '↻ 获取可用模型'; }
  }
}

function onCfgApiKeyBlur() {
  const api_key = (document.getElementById('cfg-apikey')?.value || '').trim();
  const base_url = (document.getElementById('cfg-baseurl')?.value || '').trim();
  if (api_key.length >= 10 && base_url) {
    fetchRemoteModels(true);
  }
}

function onCfgModelSelectChange(val) {
  const customInput = document.getElementById('cfg-model');
  const providerId = document.getElementById('cfg-provider')?.value || 'zhipu';
  const preset = providerPresets[providerId] || {};
  if (!customInput) return;

  if (val === '__custom__') {
    customInput.classList.remove('hidden');
    setTimeout(() => customInput.focus(), 20);
  } else if (val === '__auto__') {
    customInput.value = _getProviderAutoModel(providerId);
    customInput.classList.add('hidden');
  } else {
    customInput.value = val;
    customInput.classList.add('hidden');
  }
  fetchModelQuota();
}

function switchCfgTab(tabId = 'model') {
  const valid = ['model', 'tuning', 'system'].includes(tabId) ? tabId : 'model';
  ['model', 'tuning', 'system'].forEach(k => {
    const pane = document.getElementById(`cfg-pane-${k}`);
    if (pane) pane.classList.toggle('hidden', k !== valid);
  });
  document.querySelectorAll('#cfg-tabs-bar .cfg-tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.cfgTab === valid);
  });
  const formCol = document.getElementById('cfg-form-col');
  if (formCol) formCol.scrollTop = 0;
}

function toggleCfgAdvanced(forceOpen) {
  if (forceOpen === true) switchCfgTab('system');
}

function toggleApiKeyVisibility() {
  const inp = document.getElementById('cfg-apikey');
  const btn = document.getElementById('cfg-eye-btn');
  if (!inp || !btn) return;
  const reveal = inp.type === 'password';
  inp.type = reveal ? 'text' : 'password';
  btn.innerHTML = reveal ? EYE_ON_SVG : EYE_OFF_SVG;
}

function _resolveSelectedModel() {
  const sel = document.getElementById('cfg-model-select');
  const customInput = document.getElementById('cfg-model');
  const providerId = document.getElementById('cfg-provider')?.value || 'zhipu';
  const preset = providerPresets[providerId] || {};
  if (sel && sel.value === '__auto__') return preset.model || (customInput ? customInput.value.trim() : '');
  if (sel && sel.value && sel.value !== '__custom__') return sel.value;
  return customInput ? customInput.value.trim() : '';
}

function formatTokenCount(n) {
  const v = Number(n || 0);
  if (v >= 1000000) return `${(v / 1000000).toFixed(2)}M`;
  if (v >= 1000) return `${(v / 1000).toFixed(1)}K`;
  return String(v);
}

async function fetchModelQuota(showToastOnDone = false) {
  const badge = document.getElementById('cfg-quota-badge');
  const detail = document.getElementById('cfg-quota-detail');
  const linkEl = document.getElementById('cfg-billing-link');
  const refreshBtn = document.getElementById('btn-cfg-quota-refresh');
  if (!badge || !detail) return;
  if (refreshBtn) { refreshBtn.disabled = true; refreshBtn.textContent = '刷新中...'; }
  try {
    const body = {
      provider: document.getElementById('cfg-provider')?.value || appConfig.provider || 'zhipu',
      base_url: document.getElementById('cfg-baseurl')?.value.trim() || '',
      api_key: document.getElementById('cfg-apikey')?.value.trim() || '',
      model: _resolveSelectedModel(),
    };
    const res = await fetch('/api/config/quota', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error('暂未加载到新版额度接口，请重启录音助手');
    const data = await res.json();
    const q = data.quota || {};
    badge.className = `cfg-quota-badge ${q.mode || ''}`;
    badge.textContent = q.balance_text || '暂无数据';
    detail.textContent = q.detail || '';

    if (linkEl) {
      if (data.billing_url) {
        linkEl.href = data.billing_url;
        linkEl.classList.remove('hidden');
      } else {
        linkEl.classList.add('hidden');
      }
    }

    const u = data.usage || {};
    const today = u.today || {};
    const total = u.total || {};
    const cur = u.current_model || {};
    const modelsArr = Array.isArray(u.models) ? u.models : [];
    const updEl = document.getElementById('cfg-quota-updated-at');
    if (updEl) updEl.textContent = data.refreshed_at ? `更新于 ${data.refreshed_at}` : '';

    const todayCallsEl = document.getElementById('cfg-usage-today-calls');
    const todayTokEl = document.getElementById('cfg-usage-today-tokens');
    const totalTokEl = document.getElementById('cfg-usage-total-tokens');
    const modelNoteEl = document.getElementById('cfg-usage-model-note');
    if (todayCallsEl) todayCallsEl.textContent = `${cur.today_calls || 0} 次 · ${formatTokenCount(cur.today_tokens || 0)}`;
    if (todayTokEl) todayTokEl.textContent = `${cur.calls || 0} 次 · ${formatTokenCount(cur.total_tokens || 0)}`;
    if (totalTokEl) {
      totalTokEl.textContent = `${formatTokenCount(total.total_tokens || 0)} Tokens`;
      totalTokEl.title = `全工作台今日 ${today.calls || 0} 次 / ${formatTokenCount(today.total_tokens || 0)} Tokens；总累计 ${total.calls || 0} 次`;
    }
    if (modelNoteEl) {
      modelNoteEl.textContent = `当前模型 (${data.model || '-'}) 今日 ${cur.today_calls || 0} 次 · 累计 ${cur.calls || 0} 次 / ${formatTokenCount(cur.total_tokens || 0)} Tokens`;
    }

    const wrapEl = document.getElementById('cfg-usage-models-wrap');
    const listEl = document.getElementById('cfg-usage-models-list');
    if (wrapEl && listEl) {
      if (modelsArr.length > 0) {
        wrapEl.classList.remove('hidden');
        listEl.innerHTML = modelsArr.map(m => {
          const isCur = m.key === cur.key;
          return `
            <div class="cfg-usage-model-row ${isCur ? 'current' : ''}">
              <span class="cfg-usage-model-name" title="${escapeHtml(m.key)}">${escapeHtml(m.model)} <span style="color:var(--text-muted);font-weight:400;">(${escapeHtml(m.provider)})</span></span>
              <span class="cfg-usage-model-stat">今日 ${m.today_calls}次/${formatTokenCount(m.today_tokens)} · 累计 ${m.total_calls}次/${formatTokenCount(m.total_tokens)}</span>
              <button type="button" class="cfg-usage-model-clr" title="清空该模型统计" onclick="resetLocalUsage('${escapeHtml(m.key)}')">✕</button>
            </div>
          `;
        }).join('');
      } else {
        wrapEl.classList.add('hidden');
        listEl.innerHTML = '';
      }
    }
    if (showToastOnDone) showToast(`已刷新用量（${data.refreshed_at || '刚刚'}）`);
  } catch (e) {
    badge.className = 'cfg-quota-badge error';
    badge.textContent = '未就绪';
    detail.textContent = e.message || '查询失败';
  } finally {
    if (refreshBtn) { refreshBtn.disabled = false; refreshBtn.textContent = '↻ 刷新'; }
  }
}

async function resetLocalUsage(modelKey = '') {
  const ok = await uiConfirm({
    title: modelKey ? '清空单模型统计' : '清空全部本地统计',
    message: modelKey
      ? `确定清空模型「${modelKey}」的本地 Token 消耗统计吗？`
      : '确定清空工作台所有模型的本地 Token 消耗统计吗？（不影响云端实际账单）',
    confirmText: '清空统计',
    danger: true,
  });
  if (!ok) return;
  const url = modelKey ? `/api/config/usage?model_key=${encodeURIComponent(modelKey)}` : '/api/config/usage';
  const res = await fetch(url, { method: 'DELETE' });
  if (res.ok) {
    showToast('已清空本地用量统计');
    fetchModelQuota();
  }
}

function renderConfigProfilesList() {
  const box = document.getElementById('cfg-profiles-list');
  if (!box) return;
  if (!modelProfiles.length) {
    box.innerHTML = '<div style="padding:12px;font-size:12px;color:var(--text-muted);text-align:center;">点击上方「＋ 新增」添加模型</div>';
    return;
  }
  box.innerHTML = modelProfiles.map(p => {
    const isSel = editingProfileId === p.id;
    const isAct = activeProfileId === p.id;
    const provName = (providerPresets[p.provider]?.name) || p.provider;
    return `
      <button type="button" class="cfg-profile-item ${isSel ? 'selected' : ''}" onclick="selectConfigProfile('${escapeHtml(p.id)}')">
        <div class="cfg-profile-item-top">
          <span class="cfg-profile-item-name">${escapeHtml(p.name || p.model || provName)}</span>
          ${isAct ? '<span class="cfg-profile-active-tag">当前</span>' : ''}
        </div>
        <div class="cfg-profile-item-sub">${escapeHtml(provName)} · ${escapeHtml(p.model || '-')}</div>
      </button>
    `;
  }).join('');
}

function _refreshProviderKeyHint(providerId, prof) {
  const keyInput = document.getElementById('cfg-apikey');
  const eyeBtn = document.getElementById('cfg-eye-btn');
  const hintEl = document.getElementById('cfg-key-hint');
  if (!keyInput) return;
  keyInput.value = '';
  keyInput.type = 'password';
  if (eyeBtn) eyeBtn.innerHTML = EYE_OFF_SVG;

  const shared = (providerId !== 'custom' && providerKeysMasked[providerId]) ? providerKeysMasked[providerId] : null;
  const provName = (providerPresets[providerId]?.label || providerPresets[providerId]?.name || providerId);
  if (prof && prof.has_api_key) {
    keyInput.placeholder = '留空保持当前已存 Key，或输入新 Key 替换';
    if (hintEl) hintEl.textContent = `（已保存：${prof.api_key_masked}）`;
  } else if (shared && shared.has_api_key) {
    keyInput.placeholder = `留空自动沿用「${provName}」已存 Key，或输入新 Key 统一替换`;
    if (hintEl) hintEl.textContent = `（已复用 ${provName} Key：${shared.api_key_masked}）`;
  } else {
    keyInput.placeholder = '输入你的 API Key（同供应商只需填一次）';
    if (hintEl) hintEl.textContent = '';
  }
}

function _fillConfigFormFromProfile(prof) {
  const isNew = !prof;
  const providerId = prof ? (prof.provider || 'zhipu') : 'zhipu';
  _renderSelectedProviderTrigger(providerId);
  closeProviderDropdown();

  const preset = providerPresets[providerId] || {};
  const nameEl = document.getElementById('cfg-profile-name');
  if (nameEl) nameEl.value = prof ? (prof.name || '') : '';
  document.getElementById('cfg-baseurl').value = (prof && prof.base_url) || preset.base_url || '';

  _refreshProviderKeyHint(providerId, prof);

  _populateModelSelector(providerId, (prof && prof.model) || preset.model || '');
  document.getElementById('cfg-whisper').value = appConfig.whisper_model || 'large-v3-turbo';
  const customPromptEl = document.getElementById('cfg-custom-prompt');
  if (customPromptEl) customPromptEl.value = appConfig.custom_prompt || '';
  const fastEl = document.getElementById('cfg-fast-model');
  if (fastEl) fastEl.value = appConfig.fast_model || '';
  const fastHintEl = document.getElementById('cfg-fast-model-hint');
  if (fastHintEl) {
    const autoFast = (preset && preset.fast_model) || '';
    const effFast = (appConfig.fast_model || '').trim() || autoFast;
    fastHintEl.textContent = effFast
      ? `双模型自动分工：导图 / 校对 / 问答自动走 ${effFast}（同 Key 免配；可在高级设置改绑）`
      : '双模型自动分工：导图 / 校对 / 问答默认跟随当前模型（可在高级设置改绑）';
  }
  const glossaryEl = document.getElementById('cfg-glossary');
  if (glossaryEl) {
    const gList = Array.isArray(appConfig.glossary) ? appConfig.glossary : [];
    glossaryEl.value = gList.join('\n');
  }
  const proofreadEl = document.getElementById('cfg-asr-proofread');
  if (proofreadEl) proofreadEl.checked = appConfig.asr_proofread !== false;
  const netModeEl = document.getElementById('cfg-network-mode');
  const proxyUrlEl = document.getElementById('cfg-proxy-url');
  if (netModeEl) {
    netModeEl.value = ['auto', 'direct', 'proxy'].includes(appConfig.network_mode) ? appConfig.network_mode : 'auto';
  }
  if (proxyUrlEl) {
    proxyUrlEl.value = appConfig.proxy_url || '';
    proxyUrlEl.classList.toggle('hidden', !netModeEl || netModeEl.value !== 'proxy');
  }

  const resEl = document.getElementById('cfg-test-result');
  resEl.textContent = '';
  resEl.className = 'cfg-test-result';

  const delBtn = document.getElementById('btn-cfg-delete');
  if (delBtn) delBtn.classList.toggle('hidden', isNew || modelProfiles.length <= 1);
  const saveBtn = document.getElementById('btn-cfg-save');
  if (saveBtn) saveBtn.textContent = isNew ? '添加并启用' : '保存并启用';

  switchCfgTab('model');
  fetchModelQuota();
}

function selectConfigProfile(pid) {
  editingProfileId = pid;
  const prof = modelProfiles.find(p => p.id === pid) || null;
  renderConfigProfilesList();
  _fillConfigFormFromProfile(prof);
}

function startNewConfigProfile() {
  editingProfileId = null;
  renderConfigProfilesList();
  _fillConfigFormFromProfile(null);
  const nameEl = document.getElementById('cfg-profile-name');
  if (nameEl) nameEl.focus();
}

async function deleteEditingConfigProfile() {
  if (!editingProfileId || modelProfiles.length <= 1) return;
  const prof = modelProfiles.find(p => p.id === editingProfileId);
  const ok = await uiConfirm({
    title: '删除模型配置',
    message: `确定删除模型「${prof ? (prof.name || prof.model) : editingProfileId}」吗？`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  const res = await fetch(`/api/config/profiles/${encodeURIComponent(editingProfileId)}`, { method: 'DELETE' });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.detail || '删除失败', 3500);
    return;
  }
  await loadConfig();
  editingProfileId = activeProfileId || (modelProfiles[0]?.id || null);
  renderConfigProfilesList();
  _fillConfigFormFromProfile(modelProfiles.find(p => p.id === editingProfileId) || null);
  showToast('已删除模型配置');
}

function openConfigModal() {
  closeModelQuickPopover();
  if (typeof closeCopilotScopeMenu === "function") closeCopilotScopeMenu();
  editingProfileId = activeProfileId || (modelProfiles[0]?.id || null);
  renderConfigProfilesList();
  const prof = modelProfiles.find(p => p.id === editingProfileId) || {
    id: 'default',
    name: '',
    provider: appConfig.provider || 'zhipu',
    base_url: appConfig.base_url || '',
    model: appConfig.model || '',
    has_api_key: appConfig.has_api_key,
    api_key_masked: appConfig.api_key_masked,
  };
  _fillConfigFormFromProfile(prof);
  document.getElementById('modal-config').classList.add('open');
  runSystemDiagnostics(false);
}

function applyProviderPreset(val) {
  const p = providerPresets[val] || {};
  if (p.base_url) document.getElementById('cfg-baseurl').value = p.base_url;
  else if (p.local_port) document.getElementById('cfg-baseurl').value = `${window.location.protocol}//127.0.0.1:${p.local_port}/v1`;
  else if (val === 'custom') document.getElementById('cfg-baseurl').value = '';
  _populateModelSelector(val, p.model || '');
  const curProf = editingProfileId ? modelProfiles.find(x => x.id === editingProfileId) : null;
  _refreshProviderKeyHint(val, curProf && curProf.provider === val ? curProf : null);
  if (val === 'custom' || val === 'ollama') {
    showToast('已切换为自定义接口，可在「备份与系统」页签填写 API Base URL', 2800);
  }
  const resEl = document.getElementById('cfg-test-result');
  if (resEl) { resEl.textContent = ''; resEl.className = 'cfg-test-result'; }
  fetchModelQuota();
}

function onNetworkModeChange() {
  const netModeEl = document.getElementById('cfg-network-mode');
  const proxyUrlEl = document.getElementById('cfg-proxy-url');
  if (proxyUrlEl) {
    proxyUrlEl.classList.toggle('hidden', !netModeEl || netModeEl.value !== 'proxy');
  }
}

async function testApiConfig() {
  const resEl = document.getElementById('cfg-test-result');
  const btn = document.getElementById('btn-cfg-test');
  resEl.className = 'cfg-test-result loading';
  resEl.textContent = '正在测试连接...';
  if (btn) { btn.disabled = true; btn.textContent = '测试中...'; }
  try {
    const body = {
      provider: document.getElementById('cfg-provider')?.value || 'zhipu',
      base_url: document.getElementById('cfg-baseurl').value.trim(),
      api_key: document.getElementById('cfg-apikey').value.trim(),
      model: _resolveSelectedModel(),
      network_mode: document.getElementById('cfg-network-mode')?.value || 'auto',
      proxy_url: (document.getElementById('cfg-proxy-url')?.value || '').trim(),
    };
    const res = await fetch('/api/config/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      resEl.className = 'cfg-test-result ok';
      const ms = typeof data.latency_ms === 'number' ? ` · 耗时 ${data.latency_ms}ms` : '';
      const directNote = data.retried_direct ? '（已自动绕过系统代理直连）' : '';
      resEl.textContent = `连接成功${ms} · 模型 ${data.model || body.model} 响应正常${directNote}`;
      fetchModelQuota();
      if (!remoteModelsCache[_getRemoteCacheKey(body.provider)]) {
        fetchRemoteModels(true);
      }
    } else {
      resEl.className = 'cfg-test-result err';
      const st = data.http_status ? `[HTTP ${data.http_status}] ` : '';
      resEl.textContent = `${st}${data.error || '连接失败，请检查 API Key 与模型名称'}`;
    }
  } catch (e) {
    resEl.className = 'cfg-test-result err';
    resEl.textContent = '网络请求异常：' + e.message;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '测试连接'; }
  }
}

async function saveApiConfig() {
  const provider = document.getElementById('cfg-provider').value;
  const base_url = document.getElementById('cfg-baseurl').value.trim();
  const api_key = document.getElementById('cfg-apikey').value.trim();
  const model = _resolveSelectedModel();
  const name = (document.getElementById('cfg-profile-name')?.value || '').trim();
  if (!model) {
    showToast('请先选择或输入模型名称', 3000);
    return;
  }
  const profRes = await fetch('/api/config/profiles', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      id: editingProfileId || null,
      name,
      provider,
      base_url,
      api_key: api_key || null,
      model,
      activate: true,
    }),
  });
  const profData = await profRes.json();
  if (!profRes.ok) {
    showToast(profData.detail || '保存模型配置失败', 3500);
    return;
  }
  await fetch('/api/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      whisper_model: document.getElementById('cfg-whisper').value,
      fast_model: (document.getElementById('cfg-fast-model')?.value || '').trim(),
      analysis_depth: getEffectiveAnalysisDepth(),
      custom_prompt: (document.getElementById('cfg-custom-prompt')?.value || '').trim(),
      glossary: (document.getElementById('cfg-glossary')?.value || '')
        .split(/[\n,，、]+/)
        .map(s => s.trim())
        .filter(Boolean),
      asr_proofread: document.getElementById('cfg-asr-proofread') ? Boolean(document.getElementById('cfg-asr-proofread').checked) : true,
      network_mode: document.getElementById('cfg-network-mode')?.value || 'auto',
      proxy_url: (document.getElementById('cfg-proxy-url')?.value || '').trim(),
    }),
  });
  await loadConfig();
  closeModal('modal-config');
  showToast(`已保存并启用模型：${model}`);
}

function closeModal(id) {
  if (id === 'modal-config') closeProviderDropdown();
  document.getElementById(id).classList.remove('open');
}

// ---- Dedicated Full-Screen Recording Workspace & External App Picker ----
let recState = {
  recording: false,
  paused: false,
  stream: null,
  mediaRecorder: null,
  recordedChunks: [],
  mimeType: '',
  audioCtx: null,
  analyser: null,
  processor: null,
  silentGain: null,
  pcmBuffers: [],
  pcmSampleRate: 48000,
  elapsedSec: 0,
  lastChunkSec: 0,
  timerId: null,
  chunkTimerId: null,
  meterRaf: null,
  liveInFlight: false,
  whisperFailed: false,
  whisperFailCount: 0,
  wakeLock: null,
  speechRec: null,
  speechActive: false,
  liveSegments: [],
};

window.addEventListener('beforeunload', e => {
  if (recState.recording) {
    e.preventDefault();
    e.returnValue = '当前正在录音中，离开页面将导致未保存的录音丢失';
    return e.returnValue;
  }
});

async function _acquireRecWakeLock() {
  try {
    if ('wakeLock' in navigator && navigator.wakeLock && !recState.wakeLock) {
      recState.wakeLock = await navigator.wakeLock.request('screen');
    }
  } catch (e) {}
}

function _releaseRecWakeLock() {
  try {
    if (recState.wakeLock) {
      recState.wakeLock.release();
      recState.wakeLock = null;
    }
  } catch (e) {}
}

let appCapabilities = {
  system_speech_available: false,
  cloud_asr_configured: false,
  cloud_asr_model: '',
  cloud_asr_provider: '',
  local_whisper_models: [],
  ffmpeg_ready: false,
};

function _updateBuiltinEngineBadge() {
  const badge = document.getElementById('rec-engine-badge');
  if (!badge) return;
  if (appCapabilities.cloud_asr_configured) {
    const m = appCapabilities.cloud_asr_model || '云端语音';
    badge.textContent = `云端 AI · ${m} · 每 9 秒刷新`;
    badge.className = 'rec-engine-badge';
  } else if (Array.isArray(appCapabilities.local_whisper_models) && appCapabilities.local_whisper_models.length) {
    badge.textContent = `本地转写 · ${appCapabilities.local_whisper_models[0]} · 每 9 秒刷新`;
    badge.className = 'rec-engine-badge';
  } else {
    badge.textContent = '未配置 API Key · 仅录音';
    badge.className = 'rec-engine-badge speech';
  }
}

async function loadSystemCapabilities() {
  try {
    const res = await fetch('/api/system/capabilities');
    if (!res.ok) return appCapabilities;
    const data = await res.json();
    appCapabilities = {
      system_speech_available: Boolean(data.system_speech_available),
      cloud_asr_configured: Boolean(data.cloud_asr_configured),
      cloud_asr_model: data.cloud_asr_model || '',
      cloud_asr_provider: data.cloud_asr_provider || '',
      local_whisper_models: Array.isArray(data.local_whisper_models) ? data.local_whisper_models : [],
      ffmpeg_ready: Boolean(data.ffmpeg_ready),
    };
    const tabMac = document.getElementById('rec-tab-mac');
    if (tabMac) {
      tabMac.classList.toggle('hidden', !appCapabilities.system_speech_available);
    }
    if (!recState.recording) {
      _updateBuiltinEngineBadge();
    }
  } catch (e) {
    // Keep defaults silently when capabilities check fails
  }
  return appCapabilities;
}

async function openRecordView() {
  pauseAllAudio();
  _hideAllMainViews();
  document.getElementById('view-record').classList.remove('hidden');
  document.getElementById('nav-home').classList.remove('active');
  document.getElementById('nav-starred').classList.remove('active');
  const recBtn = document.getElementById('btn-sidebar-record');
  if (recBtn) recBtn.classList.add('active');
  renderSidebarCategories();
  _updateRecordingFloatBanner();
  updateRecNotesCount();
  populateMicDevices();
  loadWhisperStatus();
  loadInstalledRecorders();
  await loadSystemCapabilities();
  // 本机若支持系统端侧转写，首次打开自动切到「系统麦克风」（毫秒级流式）；
  // 不支持时隐藏系统麦克风入口，直接使用云端 AI 在线录音。
  if (!_recModeAutoPicked) {
    _recModeAutoPicked = true;
    if (appCapabilities.system_speech_available) {
      switchRecordMode('mac');
    }
  } else if (!appCapabilities.system_speech_available && currentRecordMode === 'mac') {
    switchRecordMode('builtin');
  }
}

function toggleRecSettingsPopover(ev) {
  if (ev) ev.stopPropagation();
  const pop = document.getElementById('rec-settings-popover');
  if (pop) pop.classList.toggle('hidden');
}

let cachedWhisperModels = [];
let whisperDlPollTimer = null;
let macRecPollTimer = null;
let macRecElapsed = 0;
let macRecActive = false;
let currentRecordMode = 'builtin';
let _recModeAutoPicked = false;

function updateWhisperDownloadBtn() {
  const btn = document.getElementById('btn-download-whisper');
  const sel = document.getElementById('rec-live-model');
  if (!btn || !sel) return;
  const chosen = sel.value || 'large-v3-turbo';
  if (cachedWhisperModels.includes(chosen)) {
    btn.classList.add('hidden');
  } else {
    btn.classList.remove('hidden');
    btn.textContent = `⬇️ 下载高精度备选模型 (${chosen})`;
  }
}

async function loadWhisperStatus() {
  const hint = document.getElementById('rec-model-cache-hint');
  const sel = document.getElementById('rec-live-model');
  if (!hint || !sel) return;
  try {
    const res = await fetch('/api/whisper-status');
    const data = await res.json();
    const cached = data.cached_models || [];
    cachedWhisperModels = cached;
    const baseLabels = {
      'large-v3-turbo': 'large-v3-turbo（高精度 · 离线最强）',
    };
    Array.from(sel.options).forEach(opt => {
      const base = baseLabels[opt.value] || opt.value;
      opt.textContent = cached.includes(opt.value) ? `${base} ✓已缓存` : base;
    });
    const dl = data.download || {};
    if (dl.status === 'downloading') {
      hint.style.color = '#1D4ED8';
      hint.textContent = `⏳ ${dl.stage || '正在下载离线模型...'}`;
      if (!whisperDlPollTimer) _pollWhisperDownload();
    } else if (cached.includes('large-v3-turbo')) {
      hint.style.color = '#047857';
      hint.textContent = '✓ 本地已就绪：large-v3-turbo（100% 离线高精度转写）';
    } else {
      hint.style.color = '#B45309';
      hint.textContent = '⚠ 本地尚未下载 large-v3-turbo，点击下方按钮一键下载到本地即可 100% 离线转写';
    }
    updateWhisperDownloadBtn();
  } catch (e) {
    hint.textContent = '';
  }
}

async function downloadWhisperModel() {
  const btn = document.getElementById('btn-download-whisper');
  const hint = document.getElementById('rec-model-cache-hint');
  const modelName = 'large-v3-turbo';
  if (btn) { btn.disabled = true; btn.textContent = `⏳ 正在下载 ${modelName}...`; }
  try {
    const res = await fetch('/api/whisper/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model_name: modelName }),
    });
    if (res.status === 404) {
      throw new Error('旧版后台服务仍在运行，请先重启「录音助手」后再点下载');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '启动下载失败');
    if (data.already_cached) {
      showToast(`离线模型 ${modelName} 已在本地就绪`);
      await loadWhisperStatus();
      return;
    }
    if (hint) { hint.style.color = '#1D4ED8'; hint.textContent = `⏳ 正在后台下载 ${modelName} 到本地模型目录，请稍候...`; }
    showToast(`已开始下载备选语音模型 (${modelName})，下载完自动生效`, 3600);
    _pollWhisperDownload();
  } catch (e) {
    showToast('下载失败：' + e.message, 4000);
    if (btn) btn.disabled = false;
    updateWhisperDownloadBtn();
  }
}

function _pollWhisperDownload() {
  clearInterval(whisperDlPollTimer);
  whisperDlPollTimer = setInterval(async () => {
    try {
      const res = await fetch('/api/whisper-status');
      const data = await res.json();
      const dl = data.download || {};
      const hint = document.getElementById('rec-model-cache-hint');
      const btn = document.getElementById('btn-download-whisper');
      if (dl.status === 'downloading') {
        if (hint) { hint.style.color = '#1D4ED8'; hint.textContent = `⏳ ${dl.stage || '正在下载中...'}`; }
      } else {
        clearInterval(whisperDlPollTimer);
        whisperDlPollTimer = null;
        if (btn) btn.disabled = false;
        if (dl.status === 'completed') {
          showToast(`✅ 离线模型 ${dl.model || ''} 下载完成，现在可随时离线转写！`, 4000);
        } else if (dl.status === 'error') {
          showToast(`下载失败：${dl.error || '请检查网络连接'}`, 4500);
        }
        await loadWhisperStatus();
      }
    } catch (e) {}
  }, 2500);
}

function insertRecTimestamp() {
  const ta = document.getElementById('rec-live-notes');
  if (!ta) return;
  const tag = `[${formatTs(recState.elapsedSec)}] `;
  const start = ta.selectionStart || 0;
  const end = ta.selectionEnd || 0;
  const prefix = (start > 0 && ta.value[start - 1] !== '\n') ? '\n' : '';
  ta.value = ta.value.slice(0, start) + prefix + tag + ta.value.slice(end);
  const pos = start + prefix.length + tag.length;
  ta.focus();
  ta.setSelectionRange(pos, pos);
  updateRecNotesCount();
}

async function copyRecNotes() {
  const ta = document.getElementById('rec-live-notes');
  const txt = (ta ? ta.value : '').trim();
  if (!txt) { showToast('当前笔记为空'); return; }
  try {
    await navigator.clipboard.writeText(txt);
    showToast('已复制随手笔记');
  } catch (e) {
    showToast('复制失败，请手动选中复制');
  }
}

function updateRecNotesCount() {
  const ta = document.getElementById('rec-live-notes');
  const el = document.getElementById('rec-notes-count');
  if (!ta || !el) return;
  el.textContent = `${ta.value.length} 字`;
}

function switchRecordMode(mode) {
  currentRecordMode = mode;
  ['builtin', 'mac', 'external'].forEach(m => {
    const tab = document.getElementById(`rec-tab-${m}`);
    const pane = document.getElementById(`rec-pane-${m}`);
    if (tab) tab.classList.toggle('active', m === mode);
    if (pane) pane.classList.toggle('hidden', m !== mode);
  });
  if (mode === 'mac') {
    loadMacAudioDevices();
    pollMacRecordStatus();
  } else if (mode === 'external') {
    loadMacVoiceMemos();
    loadInstalledRecorders();
  }
}

// ---- Mac Native AVFoundation Recorder ----
let macLiveSegments = [];
let macLiveRenderedCount = 0;

let _macLiveLastPartial = '';

function _renderMacLiveSegments(segments, isRecording, livePartial, liveError) {
  const box = document.getElementById('mac-live-box');
  const interimEl = document.getElementById('mac-live-interim');
  const errEl = document.getElementById('mac-live-error');
  if (errEl) {
    if (liveError) {
      errEl.textContent = '⚠️ ' + liveError;
      errEl.classList.remove('hidden');
    } else {
      errEl.classList.add('hidden');
      errEl.textContent = '';
    }
  }
  // Keep bottom interim strip hidden because live streaming text now renders directly inside #mac-live-box
  if (interimEl) {
    interimEl.classList.add('hidden');
    interimEl.textContent = '';
  }
  if (!box) return;
  const list = Array.isArray(segments) ? segments : [];
  const pTxt = isRecording ? String(livePartial || '').trim() : '';
  macLiveSegments = list;

  if (!list.length && !pTxt) {
    _macLiveLastPartial = '';
    if (isRecording && macLiveRenderedCount === 0 && box.dataset.empty !== 'listening') {
      box.dataset.empty = 'listening';
      box.innerHTML = '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">🎙️ 正在聆听中，说话即可实时流式输出带标点的逐字稿...</div>';
    }
    return;
  }

  // Merge consecutive short utterances into natural readable paragraphs (gap < 6s & len < 180)
  const paras = [];
  for (const s of list) {
    const txt = String(s.text || '').trim();
    if (!txt) continue;
    const st = Number(s.start || 0);
    const ed = Number(s.end || st);
    const last = paras[paras.length - 1];
    if (last && (st - last.end) <= 6.0 && (last.text.length + txt.length) <= 180) {
      const needSep = !/[。！？，、；：,.!?;:]$/.test(last.text);
      last.text += (needSep ? '，' : '') + txt;
      last.end = Math.max(last.end, ed);
    } else {
      paras.push({ start: st, end: ed, text: txt });
    }
  }

  if (list.length !== macLiveRenderedCount || pTxt !== _macLiveLastPartial || box.dataset.empty !== '0') {
    box.dataset.empty = '0';
    const finalHtml = paras.map(p =>
      `<div class="rec-live-para"><span class="rec-live-ts">[${formatTs(p.start)}]</span>${escapeHtml(p.text)}</div>`
    ).join('');
    const streamHtml = pTxt
      ? `<div class="rec-live-para rec-live-streaming"><span class="rec-live-ts rec-live-ts-now">实时</span>${escapeHtml(pTxt)}<span class="rec-live-cursor"></span></div>`
      : '';
    box.innerHTML = finalHtml + streamHtml;
    macLiveRenderedCount = list.length;
    _macLiveLastPartial = pTxt;
    box.scrollTop = box.scrollHeight;
  }
}

async function copyMacLiveTranscript() {
  if (!macLiveSegments.length) { showToast('当前还没有实时转写内容'); return; }
  const text = macLiveSegments.map(s => `[${formatTs(s.start)}] ${s.text}`).join('\n');
  try {
    await navigator.clipboard.writeText(text);
    showToast('已复制实时转写文字');
  } catch (e) {
    showToast('复制失败，请手动选中复制');
  }
}

function _formatAudioDeviceLabel(name, idx) {
  const raw = String(name || '').trim();
  if (!raw || /macbook|built-in|内建/i.test(raw)) {
    return idx === 0 ? '系统麦克风（默认）' : '系统麦克风';
  }
  return raw;
}

async function loadMacAudioDevices() {
  const sel = document.getElementById('mac-device-select');
  if (!sel) return;
  try {
    const res = await fetch('/api/mac-audio-devices');
    const data = await res.json();
    const devs = data.devices || [];
    if (devs.length) {
      const prev = sel.value;
      sel.innerHTML = devs.map((d, idx) => `<option value="${escapeHtml(d.index)}">${escapeHtml(_formatAudioDeviceLabel(d.name, idx))}</option>`).join('');
      if (prev && devs.some(d => d.index === prev)) sel.value = prev;
    } else {
      sel.innerHTML = '<option value="0">系统默认麦克风</option>';
    }
  } catch (e) {
    sel.innerHTML = '<option value="0">系统默认麦克风</option>';
  }
}

(function _initSavedMacHotwords() {
  window.addEventListener('DOMContentLoaded', () => {
    const el = document.getElementById('mac-hotwords-input');
    if (el) {
      try { el.value = localStorage.getItem('mw_mac_hotwords') || ''; } catch (_) {}
    }
  });
})();

function _setMacRecUI(active, elapsedSec, fileSize, liveStatus) {
  macRecActive = Boolean(active);
  macRecElapsed = elapsedSec || 0;
  const dot = document.getElementById('mac-rec-dot');
  const timer = document.getElementById('mac-rec-timer');
  const label = document.getElementById('mac-rec-state-label');
  const sizeEl = document.getElementById('mac-rec-size');
  const badge = document.getElementById('mac-engine-badge');
  const btnStart = document.getElementById('btn-mac-rec-start');
  const btnStop = document.getElementById('btn-mac-rec-stop');
  const btnDisc = document.getElementById('btn-mac-rec-discard');
  if (dot) dot.className = active ? 'rec-dot live' : 'rec-dot';
  if (timer) timer.textContent = _formatRecClock(macRecElapsed);
  if (label) label.textContent = active ? '系统麦克风正在录制并实时转写中...' : '系统麦克风直录 · 稳定收音，不受浏览器休眠影响';
  if (sizeEl) sizeEl.textContent = active && fileSize > 0 ? `已录 ${(fileSize / 1024).toFixed(0)} KB` : '';
  if (badge && liveStatus) {
    badge.textContent = String(liveStatus)
      .replace(/🍎\s*/g, '')
      .replace(/Apple\s*原生端侧/gi, '系统端侧')
      .replace(/Apple\s*原生/gi, '系统')
      .replace(/Apple\s*/gi, '系统');
  }
  if (btnStart) btnStart.classList.toggle('hidden', active);
  if (btnStop) btnStop.classList.toggle('hidden', !active);
  if (btnDisc) btnDisc.classList.toggle('hidden', !active);
  _updateRecordingFloatBanner();
}

async function pollMacRecordStatus() {
  try {
    const res = await fetch('/api/mac-record/status');
    if (!res.ok) return;
    const data = await res.json();
    _setMacRecUI(Boolean(data.recording), data.elapsed || 0, data.file_size || 0, data.live_status || '');
    const lvlBar = document.getElementById('mac-level-bar');
    if (lvlBar) {
      const pct = data.recording ? Math.min(100, Math.round((Number(data.live_level || 0)) * 100)) : 0;
      lvlBar.style.width = `${pct}%`;
    }
    _renderMacLiveSegments(data.live_segments || [], Boolean(data.recording), data.live_partial || '', data.live_error || '');
    if (data.recording && !macRecPollTimer) {
      macRecPollTimer = setInterval(pollMacRecordStatus, 400);
    } else if (!data.recording && macRecPollTimer) {
      clearInterval(macRecPollTimer);
      macRecPollTimer = null;
    }
  } catch (e) {}
}

async function startMacRecording() {
  const sel = document.getElementById('mac-device-select');
  const devIdx = sel ? sel.value : '0';
  const devName = sel && sel.selectedOptions[0] ? sel.selectedOptions[0].textContent : '';
  const title = (document.getElementById('rec-title').value || '').trim();
  const category = document.getElementById('rec-category').value || '调研访谈';
  const model = (document.getElementById('rec-live-model').value || 'large-v3-turbo');
  const diarize = document.getElementById('rec-diarize').checked;
  const autoAi = document.getElementById('rec-auto-ai').checked;
  const liveEnable = document.getElementById('rec-live-enable').checked;
  const liveEngine = (document.getElementById('rec-mac-engine')?.value || 'apple');
  const hotwords = (document.getElementById('mac-hotwords-input')?.value || '').trim();
  try { localStorage.setItem('mw_mac_hotwords', hotwords); } catch (_) {}
  const btn = document.getElementById('btn-mac-rec-start');
  if (btn) { btn.disabled = true; btn.textContent = '正在启动...'; }
  try {
    const res = await fetch('/api/mac-record/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        device_index: devIdx,
        device_name: devName,
        title,
        category,
        whisper_model: model,
        enable_diarization: diarize,
        auto_analyze: autoAi,
        live_transcribe: liveEnable,
        live_engine: liveEngine,
        hotwords,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '启动系统麦克风录音失败');
    macLiveSegments = [];
    macLiveRenderedCount = 0;
    const box = document.getElementById('mac-live-box');
    if (box) {
      box.dataset.empty = 'listening';
      box.innerHTML = liveEngine === 'apple'
        ? '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">🎙️ 已连接系统端侧语音识别引擎，开始说话即可毫秒级流式出字...</div>'
        : '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">🎙️ 正在通过系统麦克风录音并实时聆听，说话后将自动输出云端/备选转写文字...</div>';
    }
    _setMacRecUI(true, 0, 0, liveEngine === 'apple' ? '系统端侧识别 · 实时流式中' : `备选转写引擎 (${model}) · 实时转写已开启`);
    clearInterval(macRecPollTimer);
    macRecPollTimer = setInterval(pollMacRecordStatus, 400);
    showToast('🎙️ 系统麦克风录音与实时转写已开始');
  } catch (e) {
    showToast(e.message, 4500);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '● 启动系统麦克风录音'; }
  }
}

async function stopMacRecording(discard) {
  if (discard) {
    const ok = await uiConfirm({
      title: '放弃录音',
      message: '确定放弃本次系统麦克风录音吗？未保存的音频将不会保留。',
      confirmText: '确定放弃',
      danger: true,
    });
    if (!ok) return;
  }
  clearInterval(macRecPollTimer);
  macRecPollTimer = null;
  const stopBtn = document.getElementById('btn-mac-rec-stop');
  if (stopBtn) { stopBtn.disabled = true; stopBtn.textContent = '正在保存...'; }
  try {
    const title = (document.getElementById('rec-title').value || '').trim();
    const category = document.getElementById('rec-category').value || '调研访谈';
    const notes = (document.getElementById('mac-live-notes').value || '').trim();
    const res = await fetch('/api/mac-record/stop', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, category, notes, discard: Boolean(discard) }),
    });
    const data = await res.json();
    _setMacRecUI(false, 0, 0, '系统端侧识别 · 毫秒级流式');
    macLiveSegments = [];
    macLiveRenderedCount = 0;
    const interimEl = document.getElementById('mac-live-interim');
    if (interimEl) { interimEl.classList.add('hidden'); interimEl.textContent = ''; }
    const errEl = document.getElementById('mac-live-error');
    if (errEl) { errEl.classList.add('hidden'); errEl.textContent = ''; }
    const box = document.getElementById('mac-live-box');
    if (box) {
      box.dataset.empty = '1';
      box.innerHTML = '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">点击上方「● 启动系统麦克风录音」即可调用系统端侧语音识别引擎，实现毫秒级逐字流式输出与自动标点。</div>';
    }
    if (!res.ok) throw new Error(data.detail || '停止保存失败');
    if (discard) {
      showToast('已放弃本次系统麦克风录音');
      return;
    }
    document.getElementById('rec-title').value = '';
    document.getElementById('mac-live-notes').value = '';
    const lvlBar = document.getElementById('mac-level-bar');
    if (lvlBar) lvlBar.style.width = '0%';
    // Fire image uploads asynchronously so stop-to-detail transition is instant
    _flushPendingRecImages(data.id).catch(() => {});
    showToast('✅ 录音已秒存，后台正在区分说话人并调用大模型分析（关闭网页也不中断）', 4000);
    loadMeetings();
    await openMeeting(data.id);
    startPollingProgress();
    showPostRecordArchetypePrompt(data.id, data.title || title, data.category || category);
  } catch (e) {
    showToast(e.message, 4200);
  } finally {
    if (stopBtn) { stopBtn.disabled = false; stopBtn.textContent = '⏹ 结束并保存转写'; }
  }
}

function insertMacRecTimestamp() {
  const ta = document.getElementById('mac-live-notes');
  if (!ta) return;
  const tag = `[${formatTs(macRecElapsed)}] `;
  const start = ta.selectionStart || 0;
  const end = ta.selectionEnd || 0;
  const prefix = (start > 0 && ta.value[start - 1] !== '\n') ? '\n' : '';
  ta.value = ta.value.slice(0, start) + prefix + tag + ta.value.slice(end);
  const pos = start + prefix.length + tag.length;
  ta.focus();
  ta.setSelectionRange(pos, pos);
}

// ---- Mac Voice Memos One-Click Sync ----
async function loadMacVoiceMemos() {
  const listEl = document.getElementById('mac-voice-memos-list');
  const hintEl = document.getElementById('mac-memos-hint');
  if (!listEl) return;
  listEl.innerHTML = '<div style="color:var(--text-muted);font-size:12.5px;padding:10px 0;">正在扫描语音备忘录目录...</div>';
  try {
    const res = await fetch('/api/mac-voice-memos');
    const data = await res.json();
    if (hintEl) {
      if (data.permission_hint) {
        hintEl.textContent = '⚠️ ' + data.permission_hint;
        hintEl.classList.remove('hidden');
      } else {
        hintEl.classList.add('hidden');
      }
    }
    const memos = data.memos || [];
    if (!memos.length) {
      listEl.innerHTML = '<div style="color:var(--text-muted);font-size:12.5px;padding:10px 0;">暂未扫描到语音备忘录文件；你也可以直接从「语音备忘录」把录音拖入右上角「导入录音」。</div>';
      return;
    }
    listEl.innerHTML = memos.map(m => `
      <div class="mac-memo-item">
        <div style="min-width:0;flex:1;">
          <div style="font-size:13.5px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">🎙️ ${escapeHtml(m.title)}</div>
          <div class="mac-memo-meta">
            <span>📅 ${escapeHtml(m.modified_at)}</span>
            <span>💾 ${m.size_mb} MB</span>
          </div>
        </div>
        <button type="button" class="btn accent" style="padding:5px 11px;font-size:12px;flex-shrink:0;" data-path="${escapeHtml(m.path)}" data-title="${escapeHtml(m.title)}" onclick="importMacVoiceMemo(this.dataset.path, this.dataset.title, this)">一键导入转写</button>
      </div>
    `).join('');
  } catch (e) {
    listEl.innerHTML = '<div style="color:#DC2626;font-size:12.5px;padding:10px 0;">扫描语音备忘录失败</div>';
  }
}

async function importMacVoiceMemo(memoPath, memoTitle, btnEl) {
  if (btnEl) { btnEl.disabled = true; btnEl.textContent = '导入中...'; }
  try {
    const category = document.getElementById('rec-category').value || '调研访谈';
    const res = await fetch('/api/mac-voice-memos/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        path: memoPath,
        title: memoTitle,
        category,
        enable_diarization: document.getElementById('rec-diarize').checked,
        auto_analyze: document.getElementById('rec-auto-ai').checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '导入失败');
    showToast(`✅ 已导入「${memoTitle}」，正在本地离线转写...`, 3500);
    await loadMeetings();
    await openMeeting(data.id);
    startPollingProgress();
    if (autoAi) {
      showPostRecordArchetypePrompt(data.id, data.title || finalTitle, data.category || category);
    }
  } catch (e) {
    showToast('导入失败：' + e.message, 4000);
    if (btnEl) { btnEl.disabled = false; btnEl.textContent = '一键导入转写'; }
  }
}

async function populateMicDevices() {
  const sel = document.getElementById('rec-mic-select');
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    const mics = devices.filter(d => d.kind === 'audioinput');
    const cur = sel.value;
    sel.innerHTML = '<option value="">系统默认麦克风</option>' + mics.map((m, i) =>
      `<option value="${escapeHtml(m.deviceId)}">${escapeHtml(m.label || `麦克风 ${i + 1}`)}</option>`
    ).join('');
    if (cur) sel.value = cur;
  } catch (e) {}
}

async function loadInstalledRecorders() {
  const wrap = document.getElementById('installed-apps-list');
  try {
    const res = await fetch('/api/installed-recorders');
    const data = await res.json();
    const apps = data.apps || [];
    if (!apps.length) {
      wrap.innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:16px;">未检测到已安装的常见录音软件，建议直接使用「在线录音」模式。</div>';
      return;
    }
    wrap.innerHTML = apps.map(a => `
      <button type="button" class="installed-app-card" data-app="${escapeHtml(a.app_name)}" data-display="${escapeHtml(a.display_name)}" onclick="launchExternalRecorder(this.dataset.app, this.dataset.display)">
        <div class="installed-app-icon">${a.icon || '🎙️'}</div>
        <div style="min-width:0;">
          <div class="installed-app-name">${escapeHtml(a.display_name)}</div>
          <div class="installed-app-desc">${escapeHtml(a.desc)}</div>
        </div>
      </button>
    `).join('');
  } catch (e) {
    wrap.innerHTML = '<div style="color:#DC2626;font-size:13px;padding:16px;">获取本机录音软件列表失败</div>';
  }
}

async function launchExternalRecorder(appName, displayName) {
  try {
    const res = await fetch('/api/open-recorder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ app_name: appName }),
    });
    const data = await res.json();
    if (res.ok) {
      showToast(`已启动「${displayName}」，录完后点击「导入录完的音频」即可转写分析`, 3800);
    } else {
      showToast(data.detail || `无法启动 ${displayName}`);
    }
  } catch (e) {
    showToast(`启动 ${displayName} 失败`);
  }
}

function _formatRecClock(sec) {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function _encodeWav16k(floatChunks, srcRate) {
  let totalLen = 0;
  for (const c of floatChunks) totalLen += c.length;
  if (!totalLen) return null;
  const merged = new Float32Array(totalLen);
  let offset = 0;
  for (const c of floatChunks) { merged.set(c, offset); offset += c.length; }

  const targetRate = 16000;
  const ratio = srcRate / targetRate;
  const newLen = Math.max(1, Math.floor(merged.length / ratio));
  const down = new Int16Array(newLen);
  for (let i = 0; i < newLen; i++) {
    const idx = Math.min(merged.length - 1, Math.floor(i * ratio));
    const s = Math.max(-1, Math.min(1, merged[idx]));
    down[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
  }

  const buffer = new ArrayBuffer(44 + down.length * 2);
  const view = new DataView(buffer);
  const writeStr = (pos, str) => { for (let i = 0; i < str.length; i++) view.setUint8(pos + i, str.charCodeAt(i)); };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + down.length * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, down.length * 2, true);
  let p = 44;
  for (let i = 0; i < down.length; i++, p += 2) view.setInt16(p, down[i], true);
  return new Blob([buffer], { type: 'audio/wav' });
}

function _appendLiveSegment(startSec, endSec, text) {
  const clean = String(text || '').trim();
  if (!clean) return;
  recState.liveSegments.push({ start: startSec, end: endSec, text: clean });
  const box = document.getElementById('rec-live-box');
  if (!box) return;
  if (box.dataset.empty !== '0') { box.innerHTML = ''; box.dataset.empty = '0'; }
  box.innerHTML += `<div class="rec-live-line"><span class="rec-live-ts">[${formatTs(startSec)}]</span>${escapeHtml(clean)}</div>`;
  box.scrollTop = box.scrollHeight;
}

function _showLiveError(msg) {
  const el = document.getElementById('rec-live-error');
  if (!el) return;
  if (!msg) {
    el.classList.add('hidden');
    el.textContent = '';
  } else {
    el.textContent = msg;
    el.classList.remove('hidden');
  }
}

function _computeChunksRms(chunks) {
  let sumSq = 0;
  let count = 0;
  for (const c of chunks) {
    for (let i = 0; i < c.length; i += 4) {
      const v = c[i];
      sumSq += v * v;
      count++;
    }
  }
  return count ? Math.sqrt(sumSq / count) : 0;
}

function _startBrowserSpeechPreview() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec || !document.getElementById('rec-live-enable').checked) return;
  _stopBrowserSpeechPreview();
  try {
    const sr = new SpeechRec();
    sr.lang = 'zh-CN';
    sr.continuous = true;
    sr.interimResults = true;
    sr.onresult = ev => {
      if (!recState.recording || recState.paused) return;
      let interim = '';
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const r = ev.results[i];
        const txt = (r[0] && r[0].transcript) ? r[0].transcript.trim() : '';
        if (!txt) continue;
        if (r.isFinal) {
          if (recState.whisperFailed) {
            const nowSec = recState.elapsedSec;
            _appendLiveSegment(Math.max(0, nowSec - 3), nowSec, txt);
          }
        } else {
          interim += txt;
        }
      }
      const bar = document.getElementById('rec-live-interim');
      if (bar) {
        if (interim) {
          bar.textContent = `🎙️ 正在识别：${interim}`;
          bar.classList.remove('hidden');
        } else {
          bar.classList.add('hidden');
        }
      }
    };
    sr.onerror = () => {};
    sr.onend = () => {
      if (recState.recording && !recState.paused && recState.speechRec === sr) {
        try { sr.start(); } catch (e) {}
      }
    };
    sr.start();
    recState.speechRec = sr;
    recState.speechActive = true;
  } catch (e) {
    recState.speechRec = null;
    recState.speechActive = false;
  }
}

function _stopBrowserSpeechPreview() {
  const sr = recState.speechRec;
  recState.speechRec = null;
  recState.speechActive = false;
  if (sr) {
    try { sr.onend = null; sr.stop(); } catch (e) {}
  }
  const bar = document.getElementById('rec-live-interim');
  if (bar) { bar.classList.add('hidden'); bar.textContent = ''; }
}

async function _flushLiveChunk() {
  if (!recState.recording || recState.paused || recState.liveInFlight || recState.whisperFailed) return;
  if (!document.getElementById('rec-live-enable').checked) {
    recState.pcmBuffers = [];
    return;
  }
  if (!recState.pcmBuffers.length) return;
  const chunks = recState.pcmBuffers;
  recState.pcmBuffers = [];
  if (_computeChunksRms(chunks) < 0.004) {
    recState.lastChunkSec = recState.elapsedSec;
    return;
  }
  const wavBlob = _encodeWav16k(chunks, recState.pcmSampleRate);
  if (!wavBlob || wavBlob.size < 4000) return;

  recState.liveInFlight = true;
  const snapEnd = recState.elapsedSec;
  const snapStart = Math.max(0, Math.min(recState.lastChunkSec, snapEnd));
  recState.lastChunkSec = snapEnd;
  const stateLabel = document.getElementById('rec-state-label');
  const badge = document.getElementById('rec-engine-badge');
  const isCloud = Boolean(appCapabilities.cloud_asr_configured);
  stateLabel.textContent = isCloud ? '录音中 · 云端 AI 实时识别中...' : '录音中 · 实时识别中...';
  try {
    const fd = new FormData();
    fd.append('file', wavBlob, 'chunk.wav');
    fd.append('whisper_model', document.getElementById('rec-live-model').value || 'large-v3-turbo');
    const res = await fetch('/api/transcribe-chunk', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const reason = data.error || `实时转写接口异常 (${res.status})`;
      if (res.status === 400 || data.code === 'no_asr_engine') {
        recState.whisperFailed = true;
        _showLiveError(`⚠️ ${reason}`);
        if (badge) {
          badge.textContent = '仅保存录音 · 需配置 API Key';
          badge.className = 'rec-engine-badge speech';
        }
        return;
      }
      recState.whisperFailCount = (recState.whisperFailCount || 0) + 1;
      if (recState.whisperFailCount >= 3) {
        recState.whisperFailed = true;
        _showLiveError(`⚠️ ${reason}（已继续完整录制，结束后可自动全量精转）`);
      } else {
        _showLiveError(`⚠️ 实时识别偶发波动（${recState.whisperFailCount}/3），下一段将自动重试...`);
      }
      return;
    }
    recState.whisperFailCount = 0;
    _showLiveError('');
    if (badge) {
      if (data.engine === 'cloud') {
        badge.textContent = `云端 AI · ${data.model_used || appCapabilities.cloud_asr_model || '实时转写'}`;
      } else {
        badge.textContent = `本地转写 · ${data.model_used || 'Whisper'}`;
      }
      badge.className = 'rec-engine-badge';
    }
    if (data.text) {
      _appendLiveSegment(snapStart, snapEnd, data.text);
    }
  } catch (e) {
    recState.whisperFailCount = (recState.whisperFailCount || 0) + 1;
    if (recState.whisperFailCount >= 3) recState.whisperFailed = true;
    _showLiveError(`⚠️ 实时转写请求失败（${recState.whisperFailCount}/3）：${e.message || '网络异常'}`);
  } finally {
    recState.liveInFlight = false;
    if (recState.recording && !recState.paused) {
      stateLabel.textContent = recState.whisperFailed
        ? '录音中 · 仅保存完整音频（结束后可重新转写）'
        : (appCapabilities.cloud_asr_configured
          ? '录音中 · 云端 AI 实时转写已开启（每 9 秒刷新）'
          : '录音中 · 实时转写已开启（防息屏保护中）');
    }
  }
}

async function copyLiveTranscript() {
  if (!recState.liveSegments.length) { showToast('当前还没有实时转写内容'); return; }
  const text = recState.liveSegments.map(s => `[${formatTs(s.start)}] ${s.text}`).join('\n');
  try {
    await navigator.clipboard.writeText(text);
    showToast('已复制实时转写文字');
  } catch (e) {
    showToast('复制失败，请手动选中复制');
  }
}

async function startBuiltinRecording() {
  if (recState.recording) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast('当前浏览器不支持麦克风录音，请使用 Chrome / Safari 打开录音助手', 3500);
    return;
  }
  try {
    const deviceId = document.getElementById('rec-mic-select').value;
    const audioConstraint = deviceId ? { deviceId: { exact: deviceId } } : true;
    const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraint });
    populateMicDevices();

    const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'];
    let mimeType = '';
    for (const t of preferredTypes) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported(t)) { mimeType = t; break; }
    }
    const mr = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    recState.stream = stream;
    recState.mediaRecorder = mr;
    recState.mimeType = mimeType || mr.mimeType || 'audio/webm';
    recState.recordedChunks = [];
    recState.pcmBuffers = [];
    recState.liveSegments = [];
    recState.elapsedSec = 0;
    recState.lastChunkSec = 0;
    recState.whisperFailed = false;
    recState.whisperFailCount = 0;
    recState.recording = true;
    recState.paused = false;
    _acquireRecWakeLock();
    _showLiveError('');
    _updateBuiltinEngineBadge();

    mr.ondataavailable = e => { if (e.data && e.data.size > 0) recState.recordedChunks.push(e.data); };
    mr.start(1000);

    // Zero-echo Web Audio pipeline (GainNode = 0 prevents speaker feedback)
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const audioCtx = new AudioCtx();
    const src = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    const processor = audioCtx.createScriptProcessor(4096, 1, 1);
    const silentGain = audioCtx.createGain();
    silentGain.gain.value = 0;
    processor.onaudioprocess = ev => {
      if (!recState.recording || recState.paused) return;
      const input = ev.inputBuffer.getChannelData(0);
      recState.pcmBuffers.push(new Float32Array(input));
    };
    src.connect(analyser);
    src.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(audioCtx.destination);
    recState.audioCtx = audioCtx;
    recState.analyser = analyser;
    recState.processor = processor;
    recState.silentGain = silentGain;
    recState.pcmSampleRate = audioCtx.sampleRate || 48000;

    const dataArr = new Uint8Array(analyser.frequencyBinCount);
    const drawMeter = () => {
      if (!recState.recording) return;
      if (!recState.paused) {
        analyser.getByteTimeDomainData(dataArr);
        let peak = 0;
        for (let i = 0; i < dataArr.length; i++) peak = Math.max(peak, Math.abs(dataArr[i] - 128));
        const pct = Math.min(100, Math.round((peak / 128) * 180));
        document.getElementById('rec-meter-bar').style.width = `${pct}%`;
      } else {
        document.getElementById('rec-meter-bar').style.width = '0%';
      }
      recState.meterRaf = requestAnimationFrame(drawMeter);
    };
    recState.meterRaf = requestAnimationFrame(drawMeter);

    recState.timerId = setInterval(() => {
      if (!recState.paused) {
        recState.elapsedSec += 1;
        document.getElementById('rec-timer-text').textContent = _formatRecClock(recState.elapsedSec);
        _updateRecordingFloatBanner();
      }
    }, 1000);
    recState.chunkTimerId = setInterval(_flushLiveChunk, 9000);

    const liveEnabled = document.getElementById('rec-live-enable').checked;
    const hasLiveEngine = Boolean(
      appCapabilities.cloud_asr_configured ||
      (Array.isArray(appCapabilities.local_whisper_models) && appCapabilities.local_whisper_models.length)
    );
    document.getElementById('rec-dot').className = 'rec-dot live';
    document.getElementById('rec-state-label').textContent = !liveEnabled
      ? '录音中 · 结束后自动转写（防息屏保护中）'
      : (appCapabilities.cloud_asr_configured
        ? '录音中 · 云端 AI 实时转写已开启（每 9 秒刷新）'
        : (hasLiveEngine
          ? '录音中 · 本地实时转写已开启（每 9 秒刷新）'
          : '录音中 · 仅保存完整音频（需配置 API Key 开启实时转写）'));
    document.getElementById('btn-rec-start').classList.add('hidden');
    document.getElementById('btn-rec-pause').classList.remove('hidden');
    document.getElementById('btn-rec-pause').textContent = '⏸ 暂停';
    document.getElementById('btn-rec-stop').classList.remove('hidden');
    document.getElementById('btn-rec-discard').classList.remove('hidden');
    const liveBox = document.getElementById('rec-live-box');
    liveBox.dataset.empty = '1';
    liveBox.innerHTML = hasLiveEngine
      ? '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">🎙️ 正在聆听，请开始讲话...（每 9 秒自动刷新云端 AI 实时转写，结束后自动精转全量音频）</div>'
      : '<div style="color:var(--text-muted);font-size:13.5px;padding-top:16px;">🎙️ 正在安全录制完整音频... 当前未配置支持语音转写的 API Key，可在左下角「设置」中填写智谱等 API Key 后开启实时转写。</div>';
    _updateRecordingFloatBanner();
  } catch (e) {
    showToast('无法访问麦克风，请在浏览器或系统设置中允许麦克风权限：' + e.message, 4500);
  }
}

function togglePauseBuiltinRecording() {
  if (!recState.recording || !recState.mediaRecorder) return;
  const btn = document.getElementById('btn-rec-pause');
  if (!recState.paused) {
    recState.paused = true;
    if (recState.mediaRecorder.state === 'recording') recState.mediaRecorder.pause();
    _stopBrowserSpeechPreview();
    document.getElementById('rec-dot').className = 'rec-dot paused';
    document.getElementById('rec-state-label').textContent = '已暂停录音';
    btn.textContent = '▶ 继续录音';
  } else {
    recState.paused = false;
    if (recState.mediaRecorder.state === 'paused') recState.mediaRecorder.resume();
    document.getElementById('rec-dot').className = 'rec-dot live';
    document.getElementById('rec-state-label').textContent = appCapabilities.cloud_asr_configured
      ? '录音中 · 云端 AI 实时转写已开启（每 9 秒刷新）'
      : '录音中 · 实时转写已开启';
    btn.textContent = '⏸ 暂停';
  }
  _updateRecordingFloatBanner();
}

async function discardBuiltinRecording() {
  if (!recState.recording) return;
  const ok = await uiConfirm({
    title: '放弃录音',
    message: '确定放弃本次未保存的录音吗？',
    confirmText: '确定放弃',
    danger: true,
  });
  if (!ok) return;
  _cleanupRecorder();
  showToast('已放弃本次录音');
}

function _cleanupRecorder() {
  recState.recording = false;
  recState.paused = false;
  clearInterval(recState.timerId);
  clearInterval(recState.chunkTimerId);
  cancelAnimationFrame(recState.meterRaf);
  _releaseRecWakeLock();
  _stopBrowserSpeechPreview();
  try { if (recState.processor) recState.processor.disconnect(); } catch (e) {}
  try { if (recState.silentGain) recState.silentGain.disconnect(); } catch (e) {}
  try { if (recState.audioCtx) recState.audioCtx.close(); } catch (e) {}
  try { if (recState.stream) recState.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
  recState.stream = null;
  recState.mediaRecorder = null;
  recState.audioCtx = null;
  recState.processor = null;
  recState.silentGain = null;
  recState.pcmBuffers = [];
  document.getElementById('rec-dot').className = 'rec-dot';
  document.getElementById('rec-meter-bar').style.width = '0%';
  document.getElementById('rec-timer-text').textContent = '00:00:00';
  document.getElementById('rec-state-label').textContent = '待开始 · 点击下方按钮启动麦克风';
  document.getElementById('btn-rec-start').classList.remove('hidden');
  document.getElementById('btn-rec-pause').classList.add('hidden');
  document.getElementById('btn-rec-stop').classList.add('hidden');
  document.getElementById('btn-rec-discard').classList.add('hidden');
  _updateRecordingFloatBanner();
}

async function stopAndSaveBuiltinRecording() {
  if (!recState.recording || !recState.mediaRecorder) return;
  const stopBtn = document.getElementById('btn-rec-stop');
  stopBtn.disabled = true;
  stopBtn.textContent = '正在保存录音...';

  const mr = recState.mediaRecorder;
  const mime = recState.mimeType || 'audio/webm';
  const ext = mime.includes('mp4') ? '.m4a' : (mime.includes('ogg') ? '.ogg' : '.webm');
  const savedLiveSegments = [...recState.liveSegments];
  const savedLiveNotes = (document.getElementById('rec-live-notes').value || '').trim();

  const stoppedPromise = new Promise(resolve => { mr.onstop = resolve; });
  try { mr.stop(); } catch (e) {}
  await stoppedPromise;

  const fullBlob = new Blob(recState.recordedChunks, { type: mime });
  const titleInput = document.getElementById('rec-title').value.trim();
  const nowStr = new Date().toLocaleString('zh-CN', { hour12: false }).replace(/[/:\s]+/g, '-');
  const finalTitle = titleInput || `现场录音_${nowStr}`;
  const category = document.getElementById('rec-category').value || '未分类';
  const enableDiarize = document.getElementById('rec-diarize').checked;
  const autoAi = document.getElementById('rec-auto-ai').checked;

  _cleanupRecorder();
  stopBtn.disabled = false;
  stopBtn.textContent = '⏹ 结束并保存转写';

  if (fullBlob.size < 500) {
    showToast('录音时间过短，未保存');
    return;
  }

  try {
    const fd = new FormData();
    fd.append('file', fullBlob, `recording${ext}`);
    fd.append('title', finalTitle);
    fd.append('category', category);
    fd.append('tags', '现场录音');
    fd.append('enable_diarization', enableDiarize ? 'true' : 'false');
    fd.append('whisper_model', appConfig.whisper_model || 'large-v3-turbo');
    fd.append('auto_analyze', autoAi ? 'true' : 'false');
    fd.append('initial_segments', JSON.stringify(savedLiveSegments));
    fd.append('initial_notes', savedLiveNotes);

    const res = await fetch('/api/meetings/upload', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '保存失败');

    document.getElementById('rec-title').value = '';
    document.getElementById('rec-live-notes').value = '';
    updateRecNotesCount();
    await _flushPendingRecImages(data.id);
    showToast('录音已保存，已为你保留实时草稿并在后台进行高精度全量转写', 3600);
    await loadMeetings();
    await openMeeting(data.id);
    startPollingProgress();
  } catch (e) {
    try {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(fullBlob);
      a.download = `紧急备份_${finalTitle}${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      showToast('后台保存失败，已自动把录音紧急下载到本地防止丢失：' + e.message, 6000);
    } catch (dlErr) {
      showToast('保存录音失败：' + e.message, 4500);
    }
  }
}

// ---- Unified File / HTML / Folder Import (with recursive folder drop) ----
function _todayIsoDate() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function openUploadModal() {
  selectedFiles = [];
  importMode = 'audio';
  document.getElementById('file-input').value = '';
  document.getElementById('folder-input').value = '';
  document.getElementById('up-paired-audio').value = '';
  document.getElementById('dropzone-text').textContent = '拖拽单条/多条录音、HTML 页面、整个文件夹、文档或 ZIP 到这里';
  document.getElementById('up-title').value = '';
  const upDate = document.getElementById('up-date');
  if (upDate) upDate.value = _todayIsoDate();
  document.getElementById('up-tags').value = '';
  document.getElementById('up-whisper').value = appConfig.whisper_model || 'large-v3-turbo';
  document.getElementById('import-mode-banner').classList.add('hidden');
  document.getElementById('audio-import-opts').classList.remove('hidden');
  document.getElementById('existing-import-opts').classList.add('hidden');
  document.getElementById('entry-html-group').classList.add('hidden');
  document.getElementById('btn-start-upload').textContent = '开始导入';
  document.getElementById('modal-upload').classList.add('open');
}

function _getExt(name) {
  const i = String(name || '').lastIndexOf('.');
  return i >= 0 ? name.slice(i).toLowerCase() : '';
}

function _getRelPath(f) {
  return (f._customRelPath || f.webkitRelativePath || f.name || '').replace(/\\/g, '/').replace(/^\/+/, '');
}

function _computeNormalizedRelPaths(files) {
  const rawRels = files.map(f => _getRelPath(f));
  const firstParts = new Set(rawRels.filter(r => r.includes('/')).map(r => r.split('/')[0]));
  const stripPrefix = (firstParts.size === 1 && rawRels.every(r => r.includes('/'))) ? (Array.from(firstParts)[0] + '/') : '';
  return rawRels.map(r => (stripPrefix && r.startsWith(stripPrefix)) ? r.slice(stripPrefix.length) : r);
}

function onFilesPicked(fileList, isFolder) {
  const arr = Array.from(fileList || []).filter(f => {
    const p = _getRelPath(f);
    return f.name !== '.DS_Store' && !p.includes('__MACOSX');
  });
  if (!arr.length) return;
  selectedFiles = arr;

  const first = arr[0];
  const isAudioFile = f => AUDIO_EXTS.has(_getExt(f.name)) || (f.type && (f.type.startsWith('audio/') || f.type.startsWith('video/')));
  const allAudio = arr.length > 0 && arr.every(isAudioFile);

  const banner = document.getElementById('import-mode-banner');
  const audioOpts = document.getElementById('audio-import-opts');
  const existOpts = document.getElementById('existing-import-opts');
  const entryGroup = document.getElementById('entry-html-group');
  const entrySel = document.getElementById('up-entry-html');
  const btn = document.getElementById('btn-start-upload');

  if (allAudio) {
    importMode = 'audio';
    const totalMb = (arr.reduce((s, f) => s + f.size, 0) / 1024 / 1024).toFixed(1);
    document.getElementById('dropzone-text').textContent = arr.length === 1
      ? `已选择录音：${first.name} (${totalMb} MB)`
      : `已批量选择 ${arr.length} 条录音（总计 ${totalMb} MB）`;
    banner.className = 'mode-banner';
    banner.textContent = arr.length === 1
      ? '🎙️ 已识别为音频/视频文件：将启动后台 AI 语音转写与说话人区分'
      : `🎙️ 已识别为批量录音（${arr.length} 条）：将按顺序逐条导入并排队后台转写`;
    audioOpts.classList.remove('hidden');
    existOpts.classList.add('hidden');
    btn.textContent = arr.length === 1 ? '开始转写' : `批量导入 ${arr.length} 条录音`;
    return;
  }

  importMode = 'existing';
  audioOpts.classList.add('hidden');
  existOpts.classList.remove('hidden');
  btn.textContent = '立即导入';

  const rels = _computeNormalizedRelPaths(arr);
  const htmlEntries = rels.filter(r => /\.html?$/i.test(r));
  const hasZip = arr.some(f => _getExt(f.name) === '.zip');

  if (isFolder || arr.length > 1) {
    const folderName = _getRelPath(first).includes('/') ? _getRelPath(first).split('/')[0] : '';
    document.getElementById('dropzone-text').textContent = `已选择 ${arr.length} 个文件${folderName ? `（文件夹：${folderName}）` : ''}，含 ${htmlEntries.length} 个 HTML 页面`;
    banner.className = 'mode-banner html';
    banner.textContent = '🌐 已识别为多文件 HTML 纪要合集：将完整保留文件夹层级与子页面相对链接，无需重复转写';
    if (folderName && !document.getElementById('up-title').value) {
      document.getElementById('up-title').value = folderName;
    }
  } else if (hasZip || /\.html?$/i.test(first.name)) {
    document.getElementById('dropzone-text').textContent = `已选择：${first.name} (${(first.size / 1024).toFixed(1)} KB)`;
    banner.className = 'mode-banner html';
    banner.textContent = hasZip
      ? '📦 已识别为 HTML 压缩包：将自动解压并保留页面间相对链接，立即导入'
      : '🌐 已识别为 HTML 会议纪要：将原样内嵌展示并纳入首页全文检索，无需重复转写';
  } else {
    const ext = _getExt(first.name);
    const isImg = ['.png', '.jpg', '.jpeg', '.webp'].includes(ext);
    const isOffice = ['.pdf', '.docx', '.doc', '.xlsx', '.xls', '.csv', '.pptx'].includes(ext);
    document.getElementById('dropzone-text').textContent = `已选择文件：${first.name} (${(first.size / 1024).toFixed(1)} KB)`;
    banner.className = 'mode-banner html';
    banner.textContent = isImg
      ? '🖼️ 已识别为图片资料：将直接导入并支持纯文档阅读模式与全文检索'
      : (isOffice
        ? '📄 已识别为办公文档 / PDF：将直接导入并支持纯文档阅读模式与全文检索'
        : '📄 已识别为文本/纪要文档（Markdown / TXT）：将直接导入正文并支持分类、笔记与全文检索');
  }

  if (htmlEntries.length > 1) {
    entryGroup.classList.remove('hidden');
    const sorted = [...htmlEntries].sort((a, b) => {
      const rank = p => {
        const low = p.toLowerCase();
        const name = low.split('/').pop();
        if (name === 'index.html' || name === 'index.htm') return 0;
        if (/(总览|目录|汇总|overview|summary)/i.test(p)) return 1;
        return 2 + p.split('/').length;
      };
      return rank(a) - rank(b) || a.localeCompare(b);
    });
    entrySel.innerHTML = sorted.map(p => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join('');
  } else {
    entryGroup.classList.add('hidden');
    entrySel.innerHTML = '';
  }
}

async function _traverseFileEntry(entry, prefix = '') {
  if (entry.isFile) {
    return new Promise(resolve => {
      entry.file(f => {
        f._customRelPath = prefix + f.name;
        resolve([f]);
      }, () => resolve([]));
    });
  }
  if (entry.isDirectory) {
    const reader = entry.createReader();
    const allEntries = [];
    await new Promise(resolve => {
      const readBatch = () => {
        reader.readEntries(batch => {
          if (!batch.length) resolve();
          else { allEntries.push(...batch); readBatch(); }
        }, () => resolve());
      };
      readBatch();
    });
    const out = [];
    for (const child of allEntries) {
      out.push(...await _traverseFileEntry(child, prefix + entry.name + '/'));
    }
    return out;
  }
  return [];
}

function setupDropzone() {
  const dz = document.getElementById('dropzone');
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('dragover'); }));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('dragover'); }));
  dz.addEventListener('drop', async e => {
    const items = e.dataTransfer.items;
    if (items && items.length && typeof items[0].webkitGetAsEntry === 'function') {
      let hasDir = false;
      const entries = [];
      for (const item of items) {
        const ent = item.webkitGetAsEntry();
        if (ent) {
          if (ent.isDirectory) hasDir = true;
          entries.push(ent);
        }
      }
      if (hasDir) {
        const collected = [];
        for (const ent of entries) collected.push(...await _traverseFileEntry(ent, ''));
        if (collected.length) { onFilesPicked(collected, true); return; }
      }
    }
    if (e.dataTransfer.files && e.dataTransfer.files.length) {
      onFilesPicked(e.dataTransfer.files, false);
    }
  });
}

async function submitUpload() {
  if (!selectedFiles.length) { showToast('请先选择文件或文件夹'); return; }
  const btn = document.getElementById('btn-start-upload');
  const prevText = btn.textContent;
  btn.disabled = true;
  btn.textContent = importMode === 'audio' ? '上传中...' : '正在导入...';
  const meetingDate = (document.getElementById('up-date')?.value || '').trim();
  try {
    if (importMode === 'audio') {
      const total = selectedFiles.length;
      const catVal = document.getElementById('up-category').value;
      const tagsVal = document.getElementById('up-tags').value;
      const diarizeVal = document.getElementById('up-diarize').checked ? 'true' : 'false';
      const modelVal = document.getElementById('up-whisper').value;
      const autoAiVal = document.getElementById('up-auto-ai').checked ? 'true' : 'false';
      const customTitle = document.getElementById('up-title').value.trim();

      for (let i = 0; i < total; i++) {
        btn.textContent = total > 1 ? `上传中 (${i + 1}/${total})...` : '上传中...';
        const fd = new FormData();
        fd.append('file', selectedFiles[i]);
        fd.append('title', total === 1 ? customTitle : '');
        fd.append('category', catVal);
        fd.append('tags', tagsVal);
        fd.append('meeting_date', meetingDate);
        fd.append('enable_diarization', diarizeVal);
        fd.append('whisper_model', modelVal);
        fd.append('auto_analyze', autoAiVal);
        const res = await fetch('/api/meetings/upload', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `第 ${i + 1} 条上传失败`);
      }
      closeModal('modal-upload');
      showToast(total > 1 ? `已批量入队 ${total} 条录音，正在后台排队转写` : '已开始后台 AI 转写，完成后自动更新', 3500);
      await loadMeetings();
      startPollingProgress();
    } else {
      const fd = new FormData();
      const relPaths = selectedFiles.map(f => _getRelPath(f));
      selectedFiles.forEach(f => fd.append('files', f));
      fd.append('relative_paths', JSON.stringify(relPaths));
      fd.append('title', document.getElementById('up-title').value);
      fd.append('category', document.getElementById('up-category').value);
      fd.append('tags', document.getElementById('up-tags').value);
      fd.append('meeting_date', meetingDate);
      const entrySel = document.getElementById('up-entry-html');
      if (entrySel && entrySel.value) fd.append('entry_html', entrySel.value);
      const pairedAudio = document.getElementById('up-paired-audio').files[0];
      if (pairedAudio) fd.append('audio_file', pairedAudio);

      const res = await fetch('/api/meetings/import-existing', { method: 'POST', body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || '导入失败');
      closeModal('modal-upload');
      showToast(data.source_type === 'html' ? `已导入 ${data.html_count || 1} 个 HTML 会议页面` : '已成功导入文件并纳入全文检索');
      await loadMeetings();
      await openMeeting(data.id);
    }
  } catch (e) {
    showToast('导入失败：' + e.message, 3500);
  } finally {
    btn.disabled = false;
    btn.textContent = prevText;
  }
}

function startPollingProgress() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    await loadMeetings();
    if (currentMeeting) {
      const idxItem = allMeetingsIndex.find(m => m.id === currentMeeting.id);
      const wasBusy = currentMeeting.status === 'processing' || (currentMeeting.active_job && currentMeeting.active_job.status === 'running');
      if (idxItem) {
        const nowBusy = idxItem.status === 'processing' || (idxItem.active_job && idxItem.active_job.status === 'running');
        if (nowBusy) {
          currentMeeting.status = idxItem.status;
          currentMeeting.progress = idxItem.progress;
          currentMeeting.stage = idxItem.stage;
          currentMeeting.active_job = idxItem.active_job || null;
          renderDetailStatusBanner();
        } else if (wasBusy) {
          const curTab = document.querySelector('.center-tab.active')?.id?.replace('ctab-', '') || undefined;
          await openMeeting(currentMeeting.id, curTab);
        }
      }
    }
    const stillRunning = allMeetingsIndex.some(m => m.status === 'processing' || (m.active_job && m.active_job.status === 'running'));
    if (!stillRunning) {
      clearInterval(pollTimer);
      pollTimer = null;
      if (currentMeeting && (currentMeeting.status === 'processing' || (currentMeeting.active_job && currentMeeting.active_job.status === 'running'))) {
        const curTab = document.querySelector('.center-tab.active')?.id?.replace('ctab-', '') || undefined;
        await openMeeting(currentMeeting.id, curTab);
      }
    }
  }, 2000);
}

function debouncedLoadMeetings() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadMeetings, 220);
}

async function loadMeetings() {
  const q = document.getElementById('global-search').value.trim();
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  const isSpecialView = activeCategory && activeCategory.startsWith('__');
  if (activeCategory && activeCategory !== '全部' && !isSpecialView) {
    params.set('category', activeCategory);
  }
  if (activeTag) params.set('tag', activeTag);

  const hasFilter = Boolean(q || activeTag || (activeCategory && activeCategory !== '全部' && !isSpecialView));
  const [res, fullRes] = await Promise.all([
    fetch('/api/meetings?' + params.toString()),
    hasFilter ? fetch('/api/meetings') : Promise.resolve(null),
  ]);
  const data = await res.json();
  let list = data.meetings || [];
  if (activeCategory === '__starred__') list = list.filter(m => m.starred);
  else if (activeCategory === '__type_audio__') list = list.filter(m => m.has_audio || m.source_type === 'audio');
  else if (activeCategory === '__type_html__') list = list.filter(m => m.has_html || m.source_type === 'html');
  else if (activeCategory === '__type_doc__') list = list.filter(m => m.source_type === 'document');
  meetingsCache = list;
  _normalizeCategoriesPayload(data);

  if (fullRes) {
    const fullData = await fullRes.json();
    allMeetingsIndex = fullData.meetings || [];
  } else {
    allMeetingsIndex = data.meetings || [];
  }

  _updateSidebarTypeCounts();
  renderSidebarCategories();
  renderHomeFilters();
  renderMeetingList(list);

  if (allMeetingsIndex.some(m => m.status === 'processing' || (m.active_job && m.active_job.status === 'running')) && !pollTimer) {
    startPollingProgress();
  }
}

function _updateSidebarTypeCounts() {
  const setCnt = (id, n) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(n);
  };
  setCnt('cnt-all', allMeetingsIndex.length);
  setCnt('cnt-starred', allMeetingsIndex.filter(m => m.starred).length);
  setCnt('cnt-audio', allMeetingsIndex.filter(m => m.has_audio || m.source_type === 'audio').length);
  setCnt('cnt-html', allMeetingsIndex.filter(m => m.has_html || m.source_type === 'html').length);
  setCnt('cnt-doc', allMeetingsIndex.filter(m => m.source_type === 'document').length);
  setCnt('cnt-todos', allMeetingsIndex.reduce((acc, m) => acc + (m.pending_actions || 0), 0));
}

// ---- Minimalist Sidebar Category Nav + Right-Click Context Menu + Drag-and-Drop ----
function renderSidebarCategories() {
  const countByCat = {};
  for (const m of allMeetingsIndex) {
    const c = m.category || (categories[0] || '调研访谈');
    countByCat[c] = (countByCat[c] || 0) + 1;
  }
  const onHome = !document.getElementById('view-home').classList.contains('hidden');
  const onDetail = !document.getElementById('view-detail').classList.contains('hidden');
  const wrap = document.getElementById('sidebar-categories');

  const items = categoryItems.length ? categoryItems : categories.map(c => ({ name: c, group: 'meetings' }));
  const sections = [
    { key: 'meetings', label: '会议与调研', cats: items.filter(x => x.group === 'meetings') },
    { key: 'docs', label: '知识与底稿', cats: items.filter(x => x.group === 'docs') },
    { key: 'common', label: '常用文件库', cats: items.filter(x => x.group === 'common') },
  ];

  const renderFolder = (catObj) => {
    const c = catObj.name;
    const cnt = countByCat[c] || 0;
    const isFolderActive = onHome && activeCategory === c;
    const isInDetail = onDetail && currentMeeting && currentMeeting.category === c;
    return `
      <div class="tree-folder">
        <div class="tree-folder-head ${isFolderActive ? 'active' : ''} ${isInDetail ? 'in-detail' : ''}" data-cat="${escapeHtml(c)}"
          onclick="showHome(this.dataset.cat)"
          oncontextmenu="openFolderCtxMenu(event, this.dataset.cat)"
          ondragover="onFolderDragOver(event)"
          ondragleave="onFolderDragLeave(event)"
          ondrop="onFolderDrop(event, this.dataset.cat)"
          title="点击筛选「${escapeHtml(c)}」 · 支持拖拽文件到此归类">
          <div class="nav-left">
            ${svgIcon('folder')}
            <span class="label">${escapeHtml(c)}</span>
          </div>
          <div class="tree-folder-right">
            <button type="button" class="tree-more-btn" title="管理分组" onclick="event.stopPropagation();openFolderCtxMenu(event, '${escapeHtml(c)}')">⋯</button>
            <span class="nav-count">${cnt}</span>
          </div>
        </div>
      </div>
    `;
  };

  wrap.innerHTML = sections.map((sec, idx) => `
    ${idx > 0 ? '<div class="sidebar-group-divider"></div>' : ''}
    <div class="sidebar-group-header">
      <span>${sec.label}</span>
      <button type="button" class="icon-btn" style="padding:2px 5px;font-size:13px;" title="在此分区新建分组" onclick="addCategoryPrompt('${sec.key}')">＋</button>
    </div>
    ${sec.cats.length ? sec.cats.map(renderFolder).join('') : '<div style="font-size:11.5px;color:var(--text-muted);padding:4px 12px;">暂无分组，点击 ＋ 新建</div>'}
  `).join('');
}

function onMeetingDragStart(ev, mid) {
  draggingMeetingId = mid;
  ev.dataTransfer.effectAllowed = 'move';
  ev.dataTransfer.setData('text/plain', mid);
  if (ev.currentTarget) ev.currentTarget.classList.add('dragging');
}

function onMeetingDragEnd(ev) {
  draggingMeetingId = null;
  if (ev.currentTarget) ev.currentTarget.classList.remove('dragging');
  document.querySelectorAll('.tree-folder-head.drag-over').forEach(el => el.classList.remove('drag-over'));
}

function onFolderDragOver(ev) {
  if (!draggingMeetingId) return;
  ev.preventDefault();
  ev.dataTransfer.dropEffect = 'move';
  if (ev.currentTarget) ev.currentTarget.classList.add('drag-over');
}

function onFolderDragLeave(ev) {
  if (ev.currentTarget) ev.currentTarget.classList.remove('drag-over');
}

async function onFolderDrop(ev, targetCat) {
  ev.preventDefault();
  if (ev.currentTarget) ev.currentTarget.classList.remove('drag-over');
  const mid = draggingMeetingId || ev.dataTransfer.getData('text/plain');
  draggingMeetingId = null;
  if (!mid || !targetCat) return;
  await moveMeetingToCategory(mid, targetCat);
}

function closeCtxMenu() {
  const el = document.getElementById('ctx-menu');
  if (el) el.classList.add('hidden');
}

function _positionCtxMenu(ev) {
  const el = document.getElementById('ctx-menu');
  if (!el) return;
  el.classList.remove('hidden');
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const rect = el.getBoundingClientRect();
  let x = ev.clientX || 180;
  let y = ev.clientY || 180;
  if (x + rect.width > vw - 10) x = Math.max(10, vw - rect.width - 10);
  if (y + rect.height > vh - 10) y = Math.max(10, vh - rect.height - 10);
  el.style.left = `${x}px`;
  el.style.top = `${y}px`;
}

function openFolderCtxMenu(ev, cat) {
  ev.preventDefault();
  ev.stopPropagation();
  const item = categoryItems.find(x => x.name === cat) || { name: cat, group: 'meetings' };
  const otherGroups = ['meetings', 'docs', 'common'].filter(g => g !== item.group);
  const moveGroupBtns = otherGroups.map(g =>
    `<button type="button" class="ctx-item" data-cat="${escapeHtml(cat)}" data-tgrp="${g}" onclick="closeCtxMenu();moveCategory(this.dataset.cat, {group:this.dataset.tgrp})">${svgIcon('swap', 'ui-ico sm')} 移到「${GROUP_LABELS[g]}」</button>`
  ).join('');
  const el = document.getElementById('ctx-menu');
  el.innerHTML = `
    <div class="ctx-header">${svgIcon('folder', 'ui-ico sm')} ${escapeHtml(cat)}</div>
    <button type="button" class="ctx-item" data-cat="${escapeHtml(cat)}" onclick="closeCtxMenu();showHome(this.dataset.cat)">${svgIcon('home', 'ui-ico sm')} 在首页筛选查看</button>
    <button type="button" class="ctx-item" data-cat="${escapeHtml(cat)}" onclick="closeCtxMenu();renameCategoryPrompt(this.dataset.cat)">${svgIcon('edit', 'ui-ico sm')} 重命名分组</button>
    <button type="button" class="ctx-item" data-grp="${escapeHtml(item.group)}" onclick="closeCtxMenu();addCategoryPrompt(this.dataset.grp)">${svgIcon('plus', 'ui-ico sm')} 在本区新建分组</button>
    <div class="ctx-sep"></div>
    <button type="button" class="ctx-item" data-cat="${escapeHtml(cat)}" onclick="closeCtxMenu();moveCategory(this.dataset.cat, {direction:'up'})">${svgIcon('arrowUp', 'ui-ico sm')} 上移排序</button>
    <button type="button" class="ctx-item" data-cat="${escapeHtml(cat)}" onclick="closeCtxMenu();moveCategory(this.dataset.cat, {direction:'down'})">${svgIcon('arrowDown', 'ui-ico sm')} 下移排序</button>
    ${moveGroupBtns}
    <div class="ctx-sep"></div>
    <button type="button" class="ctx-item danger" data-cat="${escapeHtml(cat)}" onclick="closeCtxMenu();deleteCategoryPrompt(this.dataset.cat)">${svgIcon('trash', 'ui-ico sm')} 删除分组</button>
  `;
  _positionCtxMenu(ev);
}

function openMeetingCtxMenu(ev, mid) {
  ev.preventDefault();
  ev.stopPropagation();
  const m = allMeetingsIndex.find(x => x.id === mid);
  if (!m) return;
  const el = document.getElementById('ctx-menu');
  const otherCats = categories.filter(c => c !== m.category);
  const moveHtml = otherCats.length ? `
    <div class="ctx-sep"></div>
    <div class="ctx-sub-label">快速移动到分组</div>
    <div class="ctx-move-pills">
      ${otherCats.map(c => `<button type="button" class="ctx-move-pill" data-mid="${escapeHtml(mid)}" data-cat="${escapeHtml(c)}" onclick="closeCtxMenu();moveMeetingToCategory(this.dataset.mid, this.dataset.cat)">${escapeHtml(c)}</button>`).join('')}
    </div>
  ` : '';
  el.innerHTML = `
    <div class="ctx-header">${escapeHtml(m.title)}</div>
    <button type="button" class="ctx-item" data-mid="${escapeHtml(mid)}" onclick="closeCtxMenu();renameMeetingPrompt(this.dataset.mid)">${svgIcon('edit', 'ui-ico sm')} 重命名</button>
    <button type="button" class="ctx-item" data-mid="${escapeHtml(mid)}" onclick="closeCtxMenu();toggleStarById(this.dataset.mid)">${svgIcon(m.starred ? 'starFill' : 'star', 'ui-ico sm')} ${m.starred ? '取消收藏' : '加入收藏'}</button>
    <button type="button" class="ctx-item" data-mid="${escapeHtml(mid)}" onclick="closeCtxMenu();openAttachModal(this.dataset.mid)">${svgIcon('paperclip', 'ui-ico sm')} 追加挂载 HTML / 录音</button>
    <button type="button" class="ctx-item" data-mid="${escapeHtml(mid)}" onclick="closeCtxMenu();openMergeModal(this.dataset.mid)">${svgIcon('merge', 'ui-ico sm')} 合并另一条记录</button>
    ${moveHtml}
    <div class="ctx-sep"></div>
    <button type="button" class="ctx-item danger" data-mid="${escapeHtml(mid)}" onclick="closeCtxMenu();deleteMeetingById(this.dataset.mid)">${svgIcon('trash', 'ui-ico sm')} 删除此记录</button>
  `;
  _positionCtxMenu(ev);
}

async function renameCategoryPrompt(oldName) {
  const newName = await uiPrompt({
    title: '重命名分组',
    label: `将分组「${oldName}」重命名为：`,
    value: oldName,
    placeholder: '输入新的分组名称',
    confirmText: '保存',
  });
  if (!newName || !newName.trim() || newName.trim() === oldName) return;
  const res = await fetch('/api/categories/rename', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ old_name: oldName, new_name: newName.trim() }),
  });
  const data = await res.json();
  if (!res.ok) { showToast(data.detail || '重命名失败'); return; }
  if (activeCategory === oldName) activeCategory = newName.trim();
  if (expandedFolders.has(oldName)) {
    expandedFolders.delete(oldName);
    expandedFolders.add(newName.trim());
  }
  if (currentMeeting && currentMeeting.category === oldName) {
    currentMeeting.category = newName.trim();
  }
  await loadConfig();
  await loadMeetings();
  if (currentMeeting) renderDetailHeader();
  showToast(`分组已重命名为「${newName.trim()}」（已同步更新 ${data.migrated || 0} 条记录）`);
}

async function moveCategory(name, payload) {
  const res = await fetch('/api/categories/move', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(Object.assign({ name }, payload)),
  });
  const data = await res.json();
  if (!res.ok) { showToast(data.detail || '调整分组失败'); return; }
  await loadConfig();
  await loadMeetings();
  showToast(payload.group ? `已将「${name}」移动到${GROUP_LABELS[payload.group] || payload.group}` : '分组排序已更新');
}

async function deleteCategoryPrompt(name) {
  if (categories.length <= 1) { showToast('至少需要保留一个分组'); return; }
  const count = allMeetingsIndex.filter(m => m.category === name).length;
  const fallback = categories.find(c => c !== name) || '';
  const msg = count > 0
    ? `确定删除分组「${name}」吗？该分组下的 ${count} 条记录会自动迁移到「${fallback}」，不会丢失任何文件。`
    : `确定删除空分组「${name}」吗？`;
  const ok = await uiConfirm({
    title: '删除分组',
    message: msg,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  const res = await fetch('/api/categories', {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, fallback }),
  });
  const data = await res.json();
  if (!res.ok) { showToast(data.detail || '删除失败'); return; }
  if (activeCategory === name) activeCategory = '全部';
  expandedFolders.delete(name);
  await loadConfig();
  await loadMeetings();
  showToast(count > 0 ? `已删除「${name}」，${data.migrated || 0} 条记录已迁移至「${data.fallback}」` : `已删除分组「${name}」`);
}

async function renameMeetingPrompt(mid) {
  const m = allMeetingsIndex.find(x => x.id === mid);
  if (!m) return;
  const next = await uiPrompt({
    title: '重命名记录',
    label: '请输入新的记录标题',
    value: m.title,
    placeholder: '输入记录标题',
    confirmText: '保存',
  });
  if (!next || !next.trim() || next.trim() === m.title) return;
  const res = await fetch(`/api/meetings/${mid}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: next.trim() }),
  });
  const updated = await res.json();
  if (currentMeeting && currentMeeting.id === mid) {
    currentMeeting = updated;
    renderDetailHeader();
  }
  await loadMeetings();
  showToast('标题已更新');
}

async function moveMeetingToCategory(mid, targetCat) {
  const m = allMeetingsIndex.find(x => x.id === mid);
  if (m && m.category === targetCat) return;
  const res = await fetch(`/api/meetings/${mid}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category: targetCat }),
  });
  if (!res.ok) { showToast('移动分组失败'); return; }
  const updated = await res.json();
  expandedFolders.add(targetCat);
  if (currentMeeting && currentMeeting.id === mid) {
    currentMeeting = updated;
    renderDetailHeader();
  }
  await loadMeetings();
  showToast(`已移动到「${targetCat}」`);
}

async function toggleStarById(mid) {
  const m = allMeetingsIndex.find(x => x.id === mid);
  if (!m) return;
  const res = await fetch(`/api/meetings/${mid}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ starred: !m.starred }),
  });
  const updated = await res.json();
  if (currentMeeting && currentMeeting.id === mid) {
    currentMeeting = updated;
    renderDetailHeader();
  }
  await loadMeetings();
  showToast(updated.starred ? '⭐ 已加入收藏' : '已取消收藏');
}

async function deleteMeetingById(mid) {
  const m = allMeetingsIndex.find(x => x.id === mid);
  if (!m) return;
  const ok = await uiConfirm({
    title: '永久删除记录',
    message: `确定要永久删除「${m.title}」及其本地文件吗？此操作不可撤销。`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  await fetch(`/api/meetings/${mid}`, { method: 'DELETE' });
  if (currentMeeting && currentMeeting.id === mid) {
    currentMeeting = null;
    showHome('全部');
  } else {
    await loadMeetings();
  }
  showToast('已删除记录');
}

let homeTagsExpanded = false;

function toggleHomeTagsExpanded() {
  homeTagsExpanded = !homeTagsExpanded;
  renderHomeFilters();
}

function renderHomeFilters() {
  const tagSet = new Set();
  allMeetingsIndex.forEach(m => (m.tags || []).forEach(t => tagSet.add(t)));
  const tagWrap = document.getElementById('home-tag-pills');
  if (!tagWrap) return;
  if (tagSet.size === 0) { tagWrap.innerHTML = ''; return; }
  const allTags = Array.from(tagSet).slice(0, 18);
  const limit = 6;
  const needToggle = allTags.length > limit;
  const visibleTags = (homeTagsExpanded || !needToggle) ? allTags : allTags.slice(0, limit);
  const pillsHtml = visibleTags.map(t => `
    <button class="pill ${activeTag === t ? 'active' : ''}" style="font-size:11.5px;padding:4px 10px;" data-tag="${escapeHtml(t)}" onclick="toggleTagFilter(this.dataset.tag)"># ${escapeHtml(t)}</button>
  `).join('');
  const toggleBtn = needToggle
    ? `<button type="button" class="pill tag-toggle-pill" onclick="toggleHomeTagsExpanded()">${homeTagsExpanded ? '收起标签' : `展开全部 (${allTags.length})`}</button>`
    : '';
  tagWrap.innerHTML = pillsHtml + toggleBtn;
}

function toggleTagFilter(t) {
  activeTag = activeTag === t ? '' : t;
  loadMeetings();
}

async function addCategoryPrompt(group = 'meetings') {
  const grpLabel = GROUP_LABELS[group] || '会议与调研';
  const name = await uiPrompt({
    title: `在「${grpLabel}」新建分组`,
    label: '分组名称',
    value: '',
    placeholder: '如：常用模板、产品评审',
    confirmText: '创建分组',
  });
  if (!name || !name.trim()) return;
  const res = await fetch('/api/categories', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: name.trim(), group }),
  });
  if (!res.ok) { showToast('新建分组失败'); return; }
  expandedFolders.add(name.trim());
  await loadConfig();
  await loadMeetings();
  showToast(`已在「${grpLabel}」添加分组「${name.trim()}」`);
}

function setHomeViewMode(mode) {
  homeViewMode = mode === 'card' ? 'card' : 'list';
  localStorage.setItem('mw_home_view_mode', homeViewMode);
  renderMeetingList(meetingsCache);
}

let homeSortMode = 'meeting_date';
let batchMode = false;
let selectedMeetingIds = new Set();

function setHomeSortMode(mode) {
  homeSortMode = ['meeting_date', 'created_at', 'duration'].includes(mode) ? mode : 'meeting_date';
  renderMeetingList(meetingsCache);
}

function toggleBatchMode(force) {
  batchMode = typeof force === 'boolean' ? force : !batchMode;
  if (!batchMode) selectedMeetingIds.clear();
  const btn = document.getElementById('btn-batch-mode');
  const bar = document.getElementById('batch-action-bar');
  if (btn) btn.classList.toggle('active', batchMode);
  if (bar) bar.classList.toggle('hidden', !batchMode);
  _updateBatchSelectedCount();
  renderMeetingList(meetingsCache);
}

function _updateBatchSelectedCount() {
  const el = document.getElementById('batch-selected-count');
  if (el) el.textContent = `已选 ${selectedMeetingIds.size} 项`;
}

function toggleSelectMeeting(mid) {
  if (selectedMeetingIds.has(mid)) selectedMeetingIds.delete(mid);
  else selectedMeetingIds.add(mid);
  _updateBatchSelectedCount();
}

function batchSelectAll() {
  const visible = _getSortedMeetings(meetingsCache);
  if (visible.every(m => selectedMeetingIds.has(m.id))) {
    visible.forEach(m => selectedMeetingIds.delete(m.id));
  } else {
    visible.forEach(m => selectedMeetingIds.add(m.id));
  }
  _updateBatchSelectedCount();
  renderMeetingList(meetingsCache);
}

function uiPickCategoryModal(title = '选择目标分组') {
  const pool = categories.length ? categories : ['调研访谈'];
  return _openUiDialog({
    title,
    bodyHtml: `
      <div class="ui-dialog-sub">点击下方分组将已选记录统一归类：</div>
      <div class="ui-chip-pool">${pool.map(c => `
        <button type="button" class="ui-chip" data-cat="${escapeHtml(c)}">${escapeHtml(c)}</button>
      `).join('')}</div>
    `,
    footerHtml: `<button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>`,
    onOpen: () => {
      document.querySelectorAll('#ui-dialog-body .ui-chip').forEach(btn => {
        btn.onclick = () => closeUiDialog(btn.dataset.cat);
      });
    },
  });
}

async function batchMoveCategory() {
  if (!selectedMeetingIds.size) { showToast('请先勾选要整理的记录'); return; }
  const targetCat = await uiPickCategoryModal(`将 ${selectedMeetingIds.size} 条记录移至分组`);
  if (!targetCat) return;
  const ids = Array.from(selectedMeetingIds);
  await Promise.all(ids.map(id => fetch(`/api/meetings/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category: targetCat }),
  })));
  expandedFolders.add(targetCat);
  toggleBatchMode(false);
  await loadMeetings();
  showToast(`已将 ${ids.length} 条记录移至「${targetCat}」`);
}

async function batchAddTags() {
  if (!selectedMeetingIds.size) { showToast('请先勾选要打标签的记录'); return; }
  const tags = await uiEditTagsModal([]);
  if (!tags || !tags.length) return;
  const ids = Array.from(selectedMeetingIds);
  await Promise.all(ids.map(id => {
    const rec = allMeetingsIndex.find(m => m.id === id);
    const merged = Array.from(new Set([...(rec?.tags || []), ...tags]));
    return fetch(`/api/meetings/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tags: merged }),
    });
  }));
  toggleBatchMode(false);
  await loadMeetings();
  showToast(`已为 ${ids.length} 条记录添加标签`);
}

async function batchDeleteMeetings() {
  if (!selectedMeetingIds.size) { showToast('请先勾选要删除的记录'); return; }
  const ids = Array.from(selectedMeetingIds);
  const ok = await uiConfirm({
    title: '批量永久删除',
    message: `确定要永久删除已选中的 ${ids.length} 条记录及其本地文件吗？此操作不可撤销。`,
    confirmText: `删除 ${ids.length} 项`,
    danger: true,
  });
  if (!ok) return;
  await Promise.all(ids.map(id => fetch(`/api/meetings/${id}`, { method: 'DELETE' })));
  toggleBatchMode(false);
  await loadMeetings();
  showToast(`已删除 ${ids.length} 条记录`);
}

function _getSortedMeetings(list) {
  const arr = [...(list || [])];
  if (homeSortMode === 'created_at') {
    arr.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
  } else if (homeSortMode === 'duration') {
    arr.sort((a, b) => (b.duration || 0) - (a.duration || 0));
  } else {
    arr.sort((a, b) => {
      const d = String(b.meeting_date || '').localeCompare(String(a.meeting_date || ''));
      return d !== 0 ? d : String(b.created_at || '').localeCompare(String(a.created_at || ''));
    });
  }
  return arr;
}

function renderMeetingList(rawList) {
  _syncQuickDocUploadButton();
  const list = _getSortedMeetings(rawList);
  const heading = document.getElementById('list-heading');
  const titleMap = {
    '全部': '全部文件',
    '__starred__': '收藏纪要',
    '__type_audio__': '现场录音',
    '__type_html__': 'HTML 报告',
    '__type_doc__': '文档资料',
  };
  heading.textContent = titleMap[activeCategory] || activeCategory;
  document.getElementById('list-count').textContent = `共 ${list.length} 项`;
  const vmList = document.getElementById('vm-list');
  const vmCard = document.getElementById('vm-card');
  if (vmList) vmList.classList.toggle('active', homeViewMode === 'list');
  if (vmCard) vmCard.classList.toggle('active', homeViewMode === 'card');

  const wrap = document.getElementById('meeting-list');
  if (!list.length) {
    wrap.innerHTML = `<div style="text-align:center;padding:56px 20px;color:var(--text-muted);background:#fff;border-radius:16px;">暂无匹配的记录，点击上方「导入文件」或「开始录音」添加</div>`;
    return;
  }

  if (homeViewMode === 'list') {
    wrap.className = 'meeting-list compact';
    wrap.innerHTML = list.map(m => {
      const st = m.source_type || 'audio';
      const iconSvg = svgIcon(st === 'html' ? 'globe' : (st === 'document' ? 'doc' : 'mic'), 'ui-ico meeting-row-ico');
      const isBusy = m.status === 'processing' || (m.active_job && m.active_job.status === 'running');
      const busyPct = (m.active_job && m.active_job.progress) || m.progress || 15;
      const busyStage = (m.active_job && m.active_job.stage) || m.stage || 'AI 分析中';
      const statusHtml = isBusy
        ? `<span class="row-status proc" title="${escapeHtml(busyStage)}"><span class="ai-pulse-dot" style="width:6px;height:6px;margin-right:4px;"></span>分析中 ${busyPct}%</span>`
        : (m.status === 'error' ? '<span class="row-status err">异常</span>' : '');
      const durHtml = (st === 'audio' || m.duration > 0) ? `<span class="meta-inline">${svgIcon('clock', 'ui-ico xs')} ${formatTs(m.duration)}</span>` : '';
      const todoHtml = (m.pending_actions || 0) > 0 ? `<span class="todo-badge">待办 ${m.pending_actions}</span>` : '';
      const attHtml = (m.attachments_count || 0) > 0 ? `<span class="source-badge doc">附件 ${m.attachments_count}</span>` : '';
      const checked = selectedMeetingIds.has(m.id);
      return `
        <div class="meeting-row" draggable="${!batchMode}" data-mid="${escapeHtml(m.id)}"
          onclick="${batchMode ? `toggleSelectMeeting('${escapeHtml(m.id)}');renderMeetingList(meetingsCache)` : 'openMeeting(this.dataset.mid)'}"
          oncontextmenu="openMeetingCtxMenu(event, this.dataset.mid)"
          ondragstart="onMeetingDragStart(event, this.dataset.mid)"
          ondragend="onMeetingDragEnd(event)">
          <div class="meeting-row-main">
            ${batchMode ? `<input type="checkbox" class="batch-check" ${checked ? 'checked' : ''} onclick="event.stopPropagation();toggleSelectMeeting('${escapeHtml(m.id)}')" />` : ''}
            <span class="meeting-row-icon">${iconSvg}</span>
            ${m.starred ? svgIcon('starFill', 'ui-ico sm star-filled') : ''}
            <span class="meeting-row-title">${escapeHtml(m.title)}</span>
            ${statusHtml}
            ${todoHtml}
            ${attHtml}
            ${m.html_file_count > 1 ? `<span class="source-badge">${m.html_file_count}页</span>` : ''}
          </div>
          <div class="meeting-row-right">
            <span class="cat-badge">${escapeHtml(m.category)}</span>
            ${(m.tags || []).slice(0, 2).map(t => `<span class="tag-chip">#${escapeHtml(t)}</span>`).join('')}
            <span class="meeting-row-meta">${durHtml}<span>${escapeHtml((m.created_at || '').slice(5, 16))}</span></span>
            <button type="button" class="tree-more-btn row-more-btn" title="更多操作" onclick="event.stopPropagation();openMeetingCtxMenu(event, '${escapeHtml(m.id)}')">⋯</button>
          </div>
        </div>
      `;
    }).join('');
    return;
  }

  _syncQuickDocUploadButton();
  wrap.className = 'meeting-list';
  wrap.innerHTML = list.map(m => {
    const st = m.source_type || 'audio';
    const badgeHtml = st === 'html'
      ? `<span class="source-badge">${m.html_file_count > 1 ? `HTML 合集 · ${m.html_file_count} 页` : 'HTML 纪要'}</span>`
      : (st === 'document' ? `<span class="source-badge doc">${escapeHtml(_formatDocExtBadge(m))}</span>` : '');
    const sourceTag = st === 'html' ? '网页原样' : (st === 'document' ? '本地文件' : '本地离线');
    const todoHtml = (m.pending_actions || 0) > 0 ? `<span class="todo-badge">待办 ${m.pending_actions}</span>` : '';
    const checked = selectedMeetingIds.has(m.id);
    return `
    <div class="meeting-card" draggable="${!batchMode}" data-mid="${escapeHtml(m.id)}"
      onclick="${batchMode ? `toggleSelectMeeting('${escapeHtml(m.id)}');renderMeetingList(meetingsCache)` : 'openMeeting(this.dataset.mid)'}"
      oncontextmenu="openMeetingCtxMenu(event, this.dataset.mid)"
      ondragstart="onMeetingDragStart(event, this.dataset.mid)"
      ondragend="onMeetingDragEnd(event)">
      <div class="meeting-card-body">
        <div class="meeting-card-top">
          ${batchMode ? `<input type="checkbox" class="batch-check" ${checked ? 'checked' : ''} onclick="event.stopPropagation();toggleSelectMeeting('${escapeHtml(m.id)}')" />` : ''}
          ${m.starred ? svgIcon('starFill', 'ui-ico sm star-filled') : ''}
          <span class="meeting-card-title">${escapeHtml(m.title)}</span>
          ${badgeHtml}
          ${todoHtml}
          <span class="cat-badge">${escapeHtml(m.category)}</span>
          ${(m.tags || []).slice(0, 3).map(t => `<span class="tag-chip">#${escapeHtml(t)}</span>`).join('')}
          <button type="button" class="tree-more-btn" style="margin-left:auto;" title="更多操作" onclick="event.stopPropagation();openMeetingCtxMenu(event, '${escapeHtml(m.id)}')">⋯</button>
        </div>
        <div class="meeting-card-snippet">${escapeHtml(m.abstract || '暂无摘要')}</div>
        ${(m.status === 'processing' || (m.active_job && m.active_job.status === 'running')) ? `
          <div style="font-size:12.5px;color:var(--accent);margin-bottom:4px;display:flex;align-items:center;gap:6px;"><span class="ai-pulse-dot" style="width:7px;height:7px;"></span><span>${escapeHtml((m.active_job && m.active_job.stage) || m.stage || 'AI 后台分析中...')} (${(m.active_job && m.active_job.progress) || m.progress || 15}%)</span></div>
          <div class="progress-wrap"><div class="progress-bar" style="width:${(m.active_job && m.active_job.progress) || m.progress || 15}%"></div></div>
        ` : `
          <div class="meeting-card-meta">
            ${(st === 'audio' || m.duration > 0) ? `<span class="meta-inline">${svgIcon('clock', 'ui-ico xs')} ${formatTs(m.duration)}</span>` : ''}
            <span>${escapeHtml(m.created_at)}</span>
            ${st === 'audio' ? `<span>${m.speaker_count || 1} 位说话人</span>` : ''}
            ${m.status === 'error' ? '<span style="color:var(--rec-red);">处理异常</span>' : `<span>${sourceTag}</span>`}
          </div>
        `}
      </div>
      <div class="meeting-thumb">
        <div class="thumb-line accent"></div>
        <div class="thumb-line"></div>
        <div class="thumb-line short"></div>
        <div class="thumb-line"></div>
        <div class="thumb-line short"></div>
      </div>
    </div>
  `;
  }).join('');
}

// ---- Global Todo Center ----
let allTodosCache = [];
let todoCenterFilter = 'pending';

async function showTodosCenter() {
  pauseAllAudio();
  _hideAllMainViews();
  document.getElementById('view-todos')?.classList.remove('hidden');
  document.getElementById('nav-todos')?.classList.add('active');
  renderSidebarCategories();
  _updateRecordingFloatBanner();
  await loadTodosCenter();
}

function setTodoCenterFilter(mode) {
  todoCenterFilter = mode === 'all' ? 'all' : 'pending';
  document.getElementById('todo-filter-pending')?.classList.toggle('active', todoCenterFilter === 'pending');
  document.getElementById('todo-filter-all')?.classList.toggle('active', todoCenterFilter === 'all');
  renderTodosCenter();
}

async function loadTodosCenter() {
  const res = await fetch('/api/todos');
  if (!res.ok) { showToast('加载全局待办失败'); return; }
  const data = await res.json();
  allTodosCache = data.todos || [];
  const cntEl = document.getElementById('cnt-todos');
  if (cntEl) cntEl.textContent = String(data.pending_count || 0);
  renderTodosCenter();
}

function renderTodosCenter() {
  const statsEl = document.getElementById('todos-center-stats');
  const wrap = document.getElementById('todos-center-list');
  const ownerSel = document.getElementById('todo-filter-owner');
  const priSel = document.getElementById('todo-filter-priority');
  if (!wrap) return;

  if (ownerSel) {
    const prevOwner = ownerSel.value;
    const owners = Array.from(new Set(allTodosCache.map(t => (t.owner || '').trim()).filter(Boolean)));
    ownerSel.innerHTML = '<option value="">全部负责人</option>' + owners.map(o => `<option value="${escapeHtml(o)}">${escapeHtml(o)}</option>`).join('');
    if (owners.includes(prevOwner)) ownerSel.value = prevOwner;
  }
  const selOwner = ownerSel ? ownerSel.value : '';
  const selPri = priSel ? priSel.value : '';

  const pending = allTodosCache.filter(t => !t.done).length;
  const done = allTodosCache.length - pending;
  if (statsEl) {
    statsEl.innerHTML = `<span>待完成 <strong>${pending}</strong> 项</span><span>·</span><span>已完成 ${done} 项</span><span>·</span><span>共 ${allTodosCache.length} 项</span>`;
  }
  let items = todoCenterFilter === 'pending' ? allTodosCache.filter(t => !t.done) : allTodosCache;
  if (selOwner) items = items.filter(t => (t.owner || '').trim() === selOwner);
  if (selPri) items = items.filter(t => (t.priority || '中').includes(selPri));

  if (!items.length) {
    wrap.innerHTML = `<div style="text-align:center;padding:56px 20px;color:var(--text-muted);background:#fff;border-radius:16px;">${todoCenterFilter === 'pending' ? '当前筛选条件下没有未完成待办' : '暂无匹配的待办事项'}</div>`;
    return;
  }
  wrap.innerHTML = items.map(t => `
    <div class="global-todo-row ${t.done ? 'done' : ''}">
      <div class="global-todo-left">
        <input type="checkbox" class="action-chk" ${t.done ? 'checked' : ''} onchange="toggleGlobalTodo('${escapeHtml(t.meeting_id)}', ${t.index}, this.checked)" />
        <div style="min-width:0;flex:1;">
          <div class="global-todo-task">${escapeHtml(t.task || '未填写事项')}</div>
          <div class="global-todo-meta">
            <button type="button" class="global-todo-src" onclick="openMeeting('${escapeHtml(t.meeting_id)}')">${escapeHtml(t.meeting_title)}</button>
            <span>${escapeHtml(t.meeting_date || '')}</span>
            ${t.owner ? `<span>负责人：${escapeHtml(t.owner)}</span>` : ''}
            ${t.deadline ? `<span>截止：${escapeHtml(t.deadline)}</span>` : ''}
            ${t.priority ? `<span class="action-pri ${t.priority === '高' ? 'high' : ''}">${escapeHtml(t.priority)}优先级</span>` : ''}
          </div>
        </div>
      </div>
    </div>
  `).join('');
}

async function toggleGlobalTodo(meetingId, idx, checked) {
  const res = await fetch(`/api/meetings/${meetingId}`);
  if (!res.ok) return;
  const m = await res.json();
  const list = Array.isArray(m.action_items) ? [...m.action_items] : [];
  if (!list[idx]) return;
  list[idx] = Object.assign({}, list[idx], { done: Boolean(checked) });
  await fetch(`/api/meetings/${meetingId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action_items: list }),
  });
  await Promise.all([loadTodosCenter(), loadMeetings()]);
  showToast(checked ? '已完成待办' : '已重新打开待办');
}

function showHome(cat = '全部') {
  pauseAllAudio();
  activeCategory = cat;
  _hideAllMainViews();
  document.getElementById('view-home').classList.remove('hidden');
  document.getElementById('nav-home')?.classList.toggle('active', cat === '全部');
  document.getElementById('nav-starred')?.classList.toggle('active', cat === '__starred__');
  document.getElementById('nav-type-audio')?.classList.toggle('active', cat === '__type_audio__');
  document.getElementById('nav-type-html')?.classList.toggle('active', cat === '__type_html__');
  document.getElementById('nav-type-doc')?.classList.toggle('active', cat === '__type_doc__');
  _updateRecordingFloatBanner();
  loadMeetings();
}

async function openMeeting(id, preferredTab) {
  if (chatAbortCtrl) { try { chatAbortCtrl.abort(); } catch (_) {} chatAbortCtrl = null; _chatInFlightPrompt = ''; }
  pauseAllAudio();
  const res = await fetch(`/api/meetings/${id}`);
  if (!res.ok) { showToast('加载会议失败'); return; }
  currentMeeting = await res.json();
  expandedFolders.add(currentMeeting.category || '未分类');

  _hideAllMainViews();
  document.getElementById('nav-home').classList.remove('active');
  document.getElementById('nav-starred').classList.remove('active');
  document.getElementById('view-detail').classList.remove('hidden');
  renderSidebarCategories();
  _updateRecordingFloatBanner();

  const summariesObj = currentMeeting.summaries || {};
  const existingKeys = Object.keys(summariesObj).filter(k => summariesObj[k]);
  activeTemplateKey = (currentMeeting.active_template && summariesObj[currentMeeting.active_template])
    ? currentMeeting.active_template
    : (existingKeys[0] || currentMeeting.active_template || 'efficient');

  updateCopilotContextLabel();
  chatHistory = Array.isArray(currentMeeting.chat_history) ? [...currentMeeting.chat_history] : [];
  renderChatMessages();

  _applyDetailViewMode(currentMeeting);
  renderDetailHeader();
  renderSiblingSwitcher();
  document.getElementById('ts-quote-bar')?.classList.add('hidden');
  renderDetailStatusBanner();
  renderDetailAttachments();
  renderTemplatePills();
  renderDetailHtmlTab();
  renderTranscript();
  if (splitTranscriptOpen) renderSplitTranscript();
  renderChapters();
  renderSummaryAndActions();
  renderNotes();
  renderDetailNoteImages();
  setupAudioSource();
  renderMindmap();

  const hasHtml = Boolean((currentMeeting.html_files || []).length || currentMeeting.html_entry);
  const hasSegs = Boolean((currentMeeting.segments || []).length);
  const hasSummary = Boolean((currentMeeting.summaries || {})[activeTemplateKey]);

  let targetTab = preferredTab;
  if (!targetTab) {
    if (hasHtml && !hasSegs && !hasSummary) targetTab = 'html';
    else if (currentMeeting.source_type === 'html' && hasHtml) targetTab = 'html';
    else if (hasSummary || currentMeeting.source_type === 'document') targetTab = 'summary';
    else targetTab = 'transcript';
  }
  switchCenterTab(targetTab);
  if (currentMeeting.status === 'processing' || (currentMeeting.active_job && currentMeeting.active_job.status === 'running')) {
    startPollingProgress();
  }
}

function _encodeRelUrlPath(relPath) {
  return String(relPath || '').split('/').map(seg => encodeURIComponent(seg)).join('/');
}

function renderDetailHtmlTab() {
  if (!currentMeeting) return;
  const files = currentMeeting.html_files || [];
  const entry = currentMeeting.html_entry || files[0] || '';
  const pageSel = document.getElementById('detail-html-page-select');
  const hint = document.getElementById('detail-html-hint');
  const emptyWrap = document.getElementById('detail-html-empty');
  const iframe = document.getElementById('detail-html-iframe');
  const fullBtn = document.getElementById('btn-html-fullscreen');
  const genBtn = document.getElementById('btn-gen-html');
  _syncDetailHtmlArchetypeSelect();

  if (files.length > 0 && entry) {
    emptyWrap.classList.add('hidden');
    iframe.classList.remove('hidden');
    fullBtn.classList.remove('hidden');
    if (genBtn) genBtn.textContent = '↻ 重新生成 HTML';
    if (files.length > 1) {
      pageSel.classList.remove('hidden');
      pageSel.innerHTML = files.map(f => `<option value="${escapeHtml(f)}">${escapeHtml(f)}</option>`).join('');
      pageSel.value = entry;
      hint.textContent = `共 ${files.length} 个 HTML 页面`;
    } else {
      pageSel.classList.add('hidden');
      pageSel.innerHTML = '';
      hint.textContent = `当前页面：${entry}`;
    }
    switchDetailHtmlPage(entry);
  } else {
    pageSel.classList.add('hidden');
    pageSel.innerHTML = '';
    hint.textContent = '录音结束后可一键生成或追加挂载 HTML 报告';
    emptyWrap.classList.remove('hidden');
    iframe.classList.add('hidden');
    iframe.removeAttribute('src');
    fullBtn.classList.add('hidden');
    if (genBtn) genBtn.textContent = '✨ 一键生成 HTML';
  }
}

function switchDetailHtmlPage(relPath) {
  if (!currentMeeting || !relPath) return;
  const iframe = document.getElementById('detail-html-iframe');
  if (iframe) {
    iframe.src = `/api/meetings/${currentMeeting.id}/html/${_encodeRelUrlPath(relPath)}`;
  }
}

function openDetailHtmlFullscreen() {
  const iframe = document.getElementById('detail-html-iframe');
  if (iframe && iframe.src) window.open(iframe.src, '_blank', 'noopener');
}

async function generateMeetingHtmlWithCustomPrompt() {
  if (!currentMeeting) return;
  const result = await _openUiDialog({
    title: '自定义 HTML 报告排版与侧重',
    bodyHtml: `
      <div class="ui-dialog-sub">默认仍在内置 6 原型标准模板内按你的要求调整侧重、模块顺序或配色主题（如「待办优先」「商务灰」「暖色主题」），确保稳定零截断：</div>
      <textarea id="ui-custom-html-prompt" class="cfg-input" rows="4" style="resize:vertical;min-height:96px;line-height:1.5;font-family:inherit;" placeholder="例如：待办优先、采用商务灰主题、突出成本与风险要点...">${escapeHtml(appConfig.custom_prompt || '')}</textarea>
      <label style="display:flex;align-items:center;gap:8px;margin-top:10px;font-size:12.5px;color:var(--text-secondary);cursor:pointer;">
        <input type="checkbox" id="ui-html-ai-freeform" />
        <span>实验：由 AI 自由排版（不套标准模板；若生成失败将自动回退到标准模板并提示）</span>
      </label>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="ui-custom-html-ok">按此要求生成 HTML</button>
    `,
    onOpen: () => {
      const ta = document.getElementById('ui-custom-html-prompt');
      const ff = document.getElementById('ui-html-ai-freeform');
      const okBtn = document.getElementById('ui-custom-html-ok');
      if (okBtn) okBtn.onclick = () => closeUiDialog({ prompt: ta ? ta.value.trim() : '', freeform: Boolean(ff && ff.checked) });
      if (ta) ta.focus();
    },
  });
  if (result === null) return;
  await generateMeetingHtml(result.prompt || '', Boolean(result.freeform));
}

async function generateMeetingHtml(customPrompt = '', aiFreeform = false) {
  if (!currentMeeting) return;
  const btn = document.getElementById('btn-gen-html');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 后台生成中...'; }
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/generate-html`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_key: activeTemplateKey || 'auto',
        custom_prompt: customPrompt || '',
        archetype: (document.getElementById('detail-html-archetype')?.value || 'auto'),
        ai_freeform: Boolean(aiFreeform),
        background: true,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '启动 HTML 生成失败');
    if (data.started && data.active_job) {
      currentMeeting.active_job = data.active_job;
      switchCenterTab('html');
      renderDetailStatusBanner();
      startPollingProgress();
      showToast('🌐 已在后台启动大模型生成 HTML 报告（切换或关闭网页也不会中断）', 4000);
      return;
    }
    currentMeeting = data.meeting || data;
    _syncMeetingInIndex(currentMeeting);
    renderDetailHtmlTab();
    switchCenterTab('html');
  } catch (e) {
    showToast('生成 HTML 失败：' + e.message, 3600);
  } finally {
    if (btn) {
      btn.disabled = false;
      const hasHtml = Boolean(currentMeeting && (currentMeeting.html_files || []).length);
      btn.textContent = hasHtml ? '↻ 重新生成 HTML' : '✨ 一键生成 HTML';
    }
  }
}

function openAttachModal(meetingId) {
  const mid = meetingId || (currentMeeting && currentMeeting.id);
  if (!mid) return;
  attachTargetId = mid;
  attachFiles = [];
  const rec = allMeetingsIndex.find(m => m.id === mid) || currentMeeting;
  document.getElementById('attach-target-desc').textContent = `正在为「${rec ? rec.title : '当前记录'}」追加挂载 HTML 报告、文件夹、ZIP 或录音文件，统一归档到同一条记录中。`;
  document.getElementById('attach-picked-text').textContent = '点击选择 HTML 文件、ZIP 压缩包或录音文件';
  document.getElementById('attach-file-input').value = '';
  document.getElementById('attach-folder-input').value = '';
  document.getElementById('modal-attach').classList.add('open');
}

function onAttachFilesPicked(fileList) {
  const arr = Array.from(fileList || []).filter(f => {
    const p = _getRelPath(f);
    return f.name !== '.DS_Store' && !p.includes('__MACOSX');
  });
  if (!arr.length) return;
  attachFiles = arr;
  const htmlCnt = arr.filter(f => /\.html?$/i.test(f.name)).length;
  const audioCnt = arr.filter(f => AUDIO_EXTS.has(_getExt(f.name))).length;
  const zipCnt = arr.filter(f => _getExt(f.name) === '.zip').length;
  const parts = [];
  if (htmlCnt) parts.push(`${htmlCnt} 个 HTML`);
  if (zipCnt) parts.push(`${zipCnt} 个 ZIP`);
  if (audioCnt) parts.push(`${audioCnt} 个音频`);
  document.getElementById('attach-picked-text').textContent = `已选择 ${arr.length} 个文件${parts.length ? `（${parts.join('、')}）` : ''}`;
}

async function submitAttach() {
  if (!attachTargetId || !attachFiles.length) {
    showToast('请先选择要挂载的文件或文件夹');
    return;
  }
  const btn = document.getElementById('btn-submit-attach');
  btn.disabled = true;
  btn.textContent = '正在挂载...';
  try {
    const fd = new FormData();
    const relPaths = attachFiles.map(f => _getRelPath(f));
    attachFiles.forEach(f => fd.append('files', f));
    fd.append('relative_paths', JSON.stringify(relPaths));
    const res = await fetch(`/api/meetings/${attachTargetId}/attach`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '挂载失败');
    closeModal('modal-attach');
    const msgParts = [];
    if (data.added_html) msgParts.push(`${data.added_html} 个 HTML 页面`);
    if (data.added_attachments) msgParts.push(`${data.added_attachments} 个参考附件`);
    if (data.added_audio) msgParts.push('1 个录音文件');
    showToast(`挂载成功${msgParts.length ? `（${msgParts.join('、')}）` : ''}`);
    await loadMeetings();
    if (currentMeeting && currentMeeting.id === attachTargetId) {
      await openMeeting(attachTargetId, data.added_html ? 'html' : undefined);
    }
  } catch (e) {
    showToast('挂载失败：' + e.message, 3600);
  } finally {
    btn.disabled = false;
    btn.textContent = '确认挂载';
  }
}

function renderDetailAttachments() {
  const bar = document.getElementById('detail-attachments-bar');
  if (!bar || !currentMeeting) return;
  const atts = currentMeeting.attachments || [];
  if (!atts.length) {
    bar.classList.add('hidden');
    bar.innerHTML = '';
    return;
  }
  bar.classList.remove('hidden');
  bar.innerHTML = `<span class="att-bar-label">参考附件 (${atts.length})：</span>` + atts.map(a => {
    const url = `/api/meetings/${encodeURIComponent(currentMeeting.id)}/attachments/${encodeURIComponent(a.name)}`;
    const isPdf = String(a.ext || '').toUpperCase() === 'PDF';
    return `
      <span class="att-pill">
        <span class="att-ext-tag">${escapeHtml(a.ext || 'FILE')}</span>
        <a href="${url}" ${isPdf ? 'target="_blank" rel="noopener"' : `download="${escapeHtml(a.name)}"`} style="color:inherit;text-decoration:none;" title="${isPdf ? '点击在新标签预览 PDF' : '点击下载附件'}">${escapeHtml(a.name)}</a>
        <button type="button" class="att-del-btn" title="移除附件" onclick="deleteAttachment('${escapeHtml(a.name)}')">×</button>
      </span>
    `;
  }).join('');
}

async function deleteAttachment(filename) {
  if (!currentMeeting) return;
  const ok = await uiConfirm({
    title: '移除参考附件',
    message: `确定移除附件「${filename}」吗？`,
    confirmText: '移除',
    danger: true,
  });
  if (!ok) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}/attachments/${encodeURIComponent(filename)}`, { method: 'DELETE' });
  if (!res.ok) { showToast('移除附件失败'); return; }
  const data = await res.json();
  currentMeeting = data.meeting || currentMeeting;
  renderDetailAttachments();
  await loadMeetings();
  showToast('已移除附件');
}

function openMergeModal(targetId) {
  const tid = targetId || (currentMeeting && currentMeeting.id);
  if (!tid) return;
  mergeTargetId = tid;
  mergeSelectedSourceId = null;
  const target = allMeetingsIndex.find(m => m.id === tid) || currentMeeting;
  document.getElementById('merge-target-desc').textContent = `主记录：「${target ? target.title : ''}」。选择另一条要合并进来的记录，其 HTML、录音、逐字稿、纪要与笔记都会汇总到主记录中。`;
  document.getElementById('merge-search').value = '';
  renderMergeCandidates();
  document.getElementById('modal-merge').classList.add('open');
}

function renderMergeCandidates() {
  const q = (document.getElementById('merge-search').value || '').trim().toLowerCase();
  const list = allMeetingsIndex.filter(m => m.id !== mergeTargetId && (!q || (m.title || '').toLowerCase().includes(q) || (m.category || '').toLowerCase().includes(q)));
  const wrap = document.getElementById('merge-candidates-list');
  if (!list.length) {
    wrap.innerHTML = '<div style="text-align:center;color:var(--text-muted);font-size:13px;padding:24px;">没有可合并的匹配记录</div>';
    return;
  }
  wrap.innerHTML = list.map(m => {
    const active = mergeSelectedSourceId === m.id;
    const badges = [];
    if (m.has_audio) badges.push('🎙️音频');
    if (m.has_html || m.source_type === 'html') badges.push('🌐HTML');
    if (m.source_type === 'document') badges.push('📄文档');
    return `
      <div class="merge-option ${active ? 'selected' : ''}" data-mid="${escapeHtml(m.id)}" onclick="selectMergeCandidate(this.dataset.mid)">
        <div class="merge-option-title">${escapeHtml(m.title)}</div>
        <div class="merge-option-meta">
          <span>📁 ${escapeHtml(m.category || '未分类')}</span>
          <span>${escapeHtml(m.created_at || '')}</span>
          <span>${badges.join(' ')}</span>
        </div>
      </div>
    `;
  }).join('');
}

function selectMergeCandidate(sourceId) {
  mergeSelectedSourceId = sourceId;
  renderMergeCandidates();
}

async function confirmMergeMeeting() {
  if (!mergeTargetId || !mergeSelectedSourceId) {
    showToast('请先选择一条要合并进来的记录');
    return;
  }
  const btn = document.getElementById('btn-confirm-merge');
  btn.disabled = true;
  btn.textContent = '正在合并...';
  try {
    const res = await fetch(`/api/meetings/${mergeTargetId}/merge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_id: mergeSelectedSourceId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '合并失败');
    closeModal('modal-merge');
    showToast('🔗 两条记录已成功合并');
    await loadMeetings();
    await openMeeting(mergeTargetId);
  } catch (e) {
    showToast('合并失败：' + e.message, 3600);
  } finally {
    btn.disabled = false;
    btn.textContent = '确认合并';
  }
}

function _syncMeetingInIndex(updated) {
  const idx = allMeetingsIndex.findIndex(m => m.id === updated.id);
  if (idx >= 0) {
    allMeetingsIndex[idx].title = updated.title;
    allMeetingsIndex[idx].category = updated.category;
    allMeetingsIndex[idx].starred = updated.starred;
    allMeetingsIndex[idx].tags = updated.tags || [];
    allMeetingsIndex[idx].has_html = Boolean((updated.html_files || []).length || updated.html_entry);
    allMeetingsIndex[idx].has_audio = Boolean(updated.audio_file);
  }
  renderSidebarCategories();
}

function _updateTabAiDots(activeJob) {
  const running = activeJob && activeJob.status === 'running';
  const steps = (activeJob && Array.isArray(activeJob.steps)) ? activeJob.steps : [];
  const isStepRunning = (k) => running && steps.some(s => s.key === k && s.status === 'running');
  const map = {
    'ctab-transcript': isStepRunning('transcribe') || isStepRunning('diarize'),
    'ctab-summary': isStepRunning('minutes') || isStepRunning('struct') || (running && activeJob.type === 'analyze_minutes'),
    'ctab-html': isStepRunning('html') || (running && activeJob.type === 'generate_html'),
  };
  Object.entries(map).forEach(([tabId, show]) => {
    const tab = document.getElementById(tabId);
    if (!tab) return;
    let dot = tab.querySelector('.tab-ai-dot');
    if (show && !dot) {
      dot = document.createElement('span');
      dot.className = 'tab-ai-dot';
      tab.appendChild(dot);
    } else if (!show && dot) {
      dot.remove();
    }
  });

  // HTML tab overlay visibility
  const htmlOv = document.getElementById('detail-html-loading');
  if (htmlOv) {
    const htmlBusy = Boolean(map['ctab-html']);
    htmlOv.classList.toggle('hidden', !htmlBusy);
    if (htmlBusy) {
      const tEl = document.getElementById('detail-html-loading-title');
      const sEl = document.getElementById('detail-html-loading-sub');
      const mdl = activeJob?.model || appConfig.model || '大模型';
      const sec = activeJob?.started_at ? Math.max(0, Math.floor(Date.now() / 1000 - activeJob.started_at)) : (activeJob?.elapsed_sec || 0);
      if (tEl) tEl.textContent = `正在调用 ${mdl} 生成交互式 HTML 报告...（已用 ${sec}s）`;
      if (sEl) sEl.textContent = '后台持续运行中 · 切换页面或关闭网页也不会中断';
    }
  }
}

function renderDetailStatusBanner() {
  const el = document.getElementById('detail-status-banner');
  if (!el || !currentMeeting) return;
  const aj = currentMeeting.active_job || null;
  const isRunning = (aj && aj.status === 'running') || currentMeeting.status === 'processing';
  _updateTabAiDots(aj);

  if (isRunning) {
    const pct = Math.max(5, Math.min(100, Number((aj && aj.progress) || currentMeeting.progress || 15)));
    const stage = (aj && aj.stage) || currentMeeting.stage || '正在后台处理中，请稍候...';
    const mdl = (aj && aj.model) || appConfig.model || '';
    const sec = (aj && aj.started_at) ? Math.max(0, Math.floor(Date.now() / 1000 - aj.started_at)) : Number(aj?.elapsed_sec || 0);
    const steps = (aj && Array.isArray(aj.steps) && aj.steps.length) ? aj.steps : [];
    const stepsHtml = steps.length
      ? `<div class="pipeline-steps-row">${steps.map(st => {
          const ico = st.status === 'done' ? '✓' : (st.status === 'running' ? '⟳' : (st.status === 'error' ? '✕' : '○'));
          return `<span class="pipeline-step-pill ${st.status || 'pending'}">${ico} ${escapeHtml(st.label || st.key)}</span>`;
        }).join('')}</div>`
      : '';

    el.className = 'detail-status-banner processing';
    el.innerHTML = `
      <div class="pipeline-head-row">
        <div class="pipeline-left">
          <span class="ai-pulse-dot"></span>
          <span>${escapeHtml(stage)}</span>
          ${mdl ? `<span class="pipeline-model-badge">${escapeHtml(mdl)}</span>` : ''}
        </div>
        <div class="pipeline-right">
          <span class="pipeline-bg-tip">关闭网页后后台仍会继续完成</span>
          <span id="pipeline-elapsed-txt">已用 ${sec}s</span>
          <span style="font-weight:700;">${pct}%</span>
          <button type="button" class="pipeline-stop-btn" id="btn-stop-ai-job" onclick="cancelActiveMeetingJob()">■ 停止</button>
        </div>
      </div>
      ${stepsHtml}
      <div class="progress-wrap" style="margin-top:8px;"><div class="progress-bar" style="width:${pct}%"></div></div>
    `;
    if (!elapsedBannerTimer) {
      elapsedBannerTimer = setInterval(() => {
        if (!currentMeeting) { clearInterval(elapsedBannerTimer); elapsedBannerTimer = null; return; }
        const curAj = currentMeeting.active_job;
        if (!curAj || curAj.status !== 'running') {
          if (currentMeeting.status !== 'processing') {
            clearInterval(elapsedBannerTimer);
            elapsedBannerTimer = null;
          }
          return;
        }
        const s = Math.max(0, Math.floor(Date.now() / 1000 - (curAj.started_at || Date.now() / 1000)));
        const t = document.getElementById('pipeline-elapsed-txt');
        if (t) t.textContent = `已用 ${s}s`;
        _updateTabAiDots(curAj);
      }, 1000);
    }
    return;
  }
  if (elapsedBannerTimer) {
    clearInterval(elapsedBannerTimer);
    elapsedBannerTimer = null;
  }
  if (currentMeeting.status === 'error') {
    const errTxt = currentMeeting.error_message || '处理过程中发生异常';
    const retryBtn = currentMeeting.audio_file
      ? `<button type="button" class="btn accent" style="padding:5px 12px;font-size:12.5px;flex-shrink:0;" onclick="retranscribeCurrentMeeting()">${svgIcon('refresh', 'ui-ico sm')} 一键云端 AI 重试转写</button>`
      : '';
    el.className = 'detail-status-banner error';
    el.innerHTML = `
      <div class="detail-banner-row">
        <span style="min-width:0;word-break:break-word;display:inline-flex;align-items:center;gap:7px;">${svgIcon('alert', 'ui-ico sm')} 转写/处理异常：${escapeHtml(errTxt)}</span>
        ${retryBtn}
      </div>
    `;
    return;
  }
  el.className = 'detail-status-banner hidden';
  el.innerHTML = '';
}

function renderDetailHeader() {
  document.getElementById('detail-title').value = currentMeeting.title || '';
  const dateEl = document.getElementById('detail-date');
  if (dateEl) dateEl.value = currentMeeting.meeting_date || (currentMeeting.created_at || '').slice(0, 10);
  document.getElementById('btn-star').innerHTML = svgIcon(currentMeeting.starred ? 'starFill' : 'star');
  document.getElementById('btn-star').style.color = currentMeeting.starred ? '#D97706' : '';
  document.getElementById('detail-category').value = currentMeeting.category || (categories[0] || '调研访谈');

  const tagsWrap = document.getElementById('detail-tags-wrap');
  tagsWrap.innerHTML = (currentMeeting.tags || []).map(t => `<span class="tag-chip">#${escapeHtml(t)}</span>`).join('');
}

async function saveMeetingDate() {
  if (!currentMeeting) return;
  const val = (document.getElementById('detail-date')?.value || '').trim();
  if (!val) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ meeting_date: val }),
  });
  if (!res.ok) { showToast('修改日期失败'); return; }
  currentMeeting = await res.json();
  await loadMeetings();
  showToast(`已更新发生日期为 ${val}`);
}

function renderSiblingSwitcher() {
  const btn = document.getElementById('btn-sibling-switcher');
  const menu = document.getElementById('sibling-menu');
  if (!btn || !menu || !currentMeeting) return;
  menu.classList.add('hidden');
  const siblings = allMeetingsIndex.filter(m => m.category === currentMeeting.category);
  const idx = siblings.findIndex(m => m.id === currentMeeting.id);
  btn.textContent = siblings.length ? `同组 ${idx >= 0 ? idx + 1 : 1}/${siblings.length} ▾` : '同组 ▾';
  menu.innerHTML = siblings.length
    ? siblings.map(m => {
        const iconName = m.source_type === 'html' ? 'globe' : (m.source_type === 'document' ? 'doc' : 'mic');
        const active = m.id === currentMeeting.id;
        return `<div class="sibling-item ${active ? 'active' : ''}" data-mid="${escapeHtml(m.id)}" onclick="document.getElementById('sibling-menu').classList.add('hidden');openMeeting(this.dataset.mid)">
          ${svgIcon(iconName, 'ui-ico sm')}
          <span class="sibling-item-title">${escapeHtml(m.title)}</span>
        </div>`;
      }).join('')
    : '<div style="padding:10px 12px;font-size:12px;color:var(--text-muted);">当前分组暂无其他文件</div>';
}

function toggleSiblingMenu(ev) {
  if (ev) ev.stopPropagation();
  const menu = document.getElementById('sibling-menu');
  if (menu) menu.classList.toggle('hidden');
}

let activeCenterTab = 'summary';
let splitTranscriptOpen = false;
let copilotScope = 'current';

// ---- Unified Center Tabs & Copilot Toggle ----
function switchCenterTab(tab) {
  activeCenterTab = tab;
  ['summary', 'html', 'transcript', 'mindmap', 'notes'].forEach(t => {
    const tabBtn = document.getElementById(`ctab-${t}`);
    const pane = document.getElementById(`cpane-${t}`);
    if (tabBtn) tabBtn.classList.toggle('active', t === tab);
    if (pane) pane.classList.toggle('hidden', t !== tab);
  });
  const searchEl = document.getElementById('in-meeting-search');
  if (searchEl) searchEl.classList.toggle('hidden', tab !== 'transcript');
  _syncSplitTranscriptVisibility();
  if (tab === 'mindmap') setTimeout(() => { renderMindmap(); mmFit(); }, 30);
}

function _syncSplitTranscriptVisibility() {
  const pane = document.getElementById('split-transcript-pane');
  const btn = document.getElementById('btn-toggle-split-transcript');
  const show = Boolean(splitTranscriptOpen && activeCenterTab !== 'transcript');
  if (pane) pane.classList.toggle('hidden', !show);
  if (btn) btn.classList.toggle('active', Boolean(splitTranscriptOpen));
  if (show) renderSplitTranscript();
}

function toggleSplitTranscript(force) {
  splitTranscriptOpen = typeof force === 'boolean' ? force : !splitTranscriptOpen;
  if (splitTranscriptOpen && activeCenterTab === 'transcript') {
    switchCenterTab('summary');
    return;
  }
  _syncSplitTranscriptVisibility();
}

function renderSplitTranscript() {
  const wrap = document.getElementById('split-transcript-list');
  if (!wrap || !currentMeeting) return;
  const qEl = document.getElementById('split-transcript-search');
  const q = qEl ? qEl.value.trim().toLowerCase() : '';
  const segs = currentMeeting.segments || [];
  if (!segs.length) {
    wrap.innerHTML = `<div style="padding:28px 10px;text-align:center;color:var(--text-muted);font-size:12.5px;">暂无逐字稿分段</div>`;
    return;
  }
  const spkMap = currentMeeting.speaker_names || {};
  const filtered = q
    ? segs.filter(s => (s.text || '').toLowerCase().includes(q) || (spkMap[s.speaker] || s.speaker || '').toLowerCase().includes(q))
    : segs;
  if (!filtered.length) {
    wrap.innerHTML = `<div style="padding:28px 10px;text-align:center;color:var(--text-muted);font-size:12.5px;">未匹配到相关逐字稿</div>`;
    return;
  }
  wrap.innerHTML = filtered.map(seg => {
    const spkKey = seg.speaker || '说话人1';
    const spkName = spkMap[spkKey] || spkKey;
    const color = getSpeakerColor(spkKey);
    let txtHtml = escapeHtml(seg.text || '');
    if (q) {
      const re = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
      txtHtml = txtHtml.replace(re, '<mark>$1</mark>');
    }
    return `
      <div class="split-seg-item" onclick="jumpToSegment(${seg.start})" title="点击跳转音频原声">
        <div class="split-seg-meta">
          <span class="split-seg-spk" style="color:${color};">${escapeHtml(spkName)}</span>
          <span class="split-seg-ts">[${formatTs(seg.start)}]</span>
        </div>
        <div class="split-seg-txt">${txtHtml}</div>
      </div>
    `;
  }).join('');
}

function toggleCopilotScopeMenu(ev) {
  if (ev) ev.stopPropagation();
  const menu = document.getElementById('copilot-scope-menu');
  if (!menu) return;
  const willOpen = menu.classList.contains('hidden');
  closeCopilotScopeMenu();
  if (willOpen) {
    updateCopilotContextLabel();
    menu.classList.remove('hidden');
  }
}

function closeCopilotScopeMenu() {
  const menu = document.getElementById('copilot-scope-menu');
  if (menu) menu.classList.add('hidden');
}

document.addEventListener('click', () => closeCopilotScopeMenu());

function setCopilotScope(scope) {
  copilotScope = ['current', 'category', 'all'].includes(scope) ? scope : 'current';
  document.querySelectorAll('#copilot-scope-menu .copilot-scope-opt').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.scope === copilotScope);
  });
  updateCopilotContextLabel();
}

function updateCopilotContextLabel() {
  const trigger = document.getElementById('copilot-scope-trigger');
  const lbl = document.getElementById('copilot-scope-label');
  const inp = document.getElementById('chat-input');
  const subCur = document.getElementById('copilot-scope-sub-current');
  const subCat = document.getElementById('copilot-scope-sub-category');
  const subAll = document.getElementById('copilot-scope-sub-all');
  if (!currentMeeting) return;

  const title = currentMeeting.title || '当前会议';
  const cat = currentMeeting.category || '未分类';
  const catCnt = allMeetingsIndex.filter(m => m.category === cat).length || 1;
  const totalCnt = allMeetingsIndex.length || 1;

  if (subCur) { subCur.textContent = title; subCur.title = title; }
  if (subCat) subCat.textContent = `${cat}（共 ${catCnt} 条）`;
  if (subAll) subAll.textContent = `跨全库检索（共 ${totalCnt} 条）`;

  if (copilotScope === 'category') {
    if (lbl) lbl.textContent = cat;
    if (trigger) {
      trigger.title = `对话范围：当前分组「${cat}」（共 ${catCnt} 条）`;
      trigger.classList.add('is-wide');
    }
    if (inp) inp.placeholder = `基于「${cat}」分组内 ${catCnt} 条记录跨会议提问...`;
  } else if (copilotScope === 'all') {
    if (lbl) lbl.textContent = `全库 ${totalCnt}条`;
    if (trigger) {
      trigger.title = `对话范围：全部 ${totalCnt} 条记录`;
      trigger.classList.add('is-wide');
    }
    if (inp) inp.placeholder = `跨全部 ${totalCnt} 条记录提问（Enter 发送）...`;
  } else {
    if (lbl) lbl.textContent = '当前记录';
    if (trigger) {
      trigger.title = `对话范围：当前记录「${title}」`;
      trigger.classList.remove('is-wide');
    }
    if (inp) inp.placeholder = '有问题，尽管问（Enter 发送，Shift+Enter 换行）';
  }
}

function toggleCopilotPane() {
  const shell = document.getElementById('view-detail');
  const pane = document.getElementById('pane-copilot');
  const btn = document.getElementById('btn-toggle-copilot');
  const hidden = pane.classList.toggle('hidden');
  shell.classList.toggle('copilot-hidden', hidden);
  if (btn) btn.textContent = hidden ? '✨ 展开协作区' : '✨ 协作区';
}

// ---- Multi-Template '+' Pills (no ghost pill on failure) ----
function _getTemplatesMap() {
  if (templatesCatalog && Object.keys(templatesCatalog).length) return templatesCatalog;
  return {
    efficient: { name: '高效会议纪要', desc: '提炼核心结论、议题拆解与行动清单' },
    interview: { name: '调研访谈纪要', desc: '现状、痛点、需求与改进建议' },
    action: { name: '项目推进与待办', desc: '里程碑、阻塞项、分工与截止时间' },
    executive: { name: '高层汇报摘要', desc: '极简一页纸，结论先行' },
  };
}

function renderTemplatePills() {
  if (!currentMeeting) return;
  const tplMap = _getTemplatesMap();
  const summaries = currentMeeting.summaries || {};
  const generatedKeys = Object.keys(summaries).filter(k => summaries[k]);
  if (!generatedKeys.length) {
    generatedKeys.push(activeTemplateKey || currentMeeting.archetype || 'meeting');
  } else if (!generatedKeys.includes(activeTemplateKey)) {
    activeTemplateKey = generatedKeys[0];
  }

  const pillsWrap = document.getElementById('tpl-pills-wrap');
  pillsWrap.innerHTML = generatedKeys.map(k => {
    const name = (tplMap[k] && tplMap[k].name) || k;
    return `<button type="button" class="tpl-pill ${k === activeTemplateKey ? 'active' : ''}" data-tpl="${escapeHtml(k)}" onclick="selectTemplatePill(this.dataset.tpl)">${escapeHtml(name)}</button>`;
  }).join('') + `<button type="button" class="tpl-pill" title="叠加新模板视角（不覆盖已有纪要）" onclick="toggleAddTemplateMenu(event)">＋</button>`;

  const menu = document.getElementById('tpl-add-menu');
  const autoItem = `
    <div class="tpl-add-item" data-tpl="auto" onclick="addAndGenerateTemplate('auto')">
      <div style="display:flex;align-items:center;justify-content:space-between;font-weight:600;">
        <span>自动（按标题匹配 6 原型）</span>
        <span style="font-size:11px;color:var(--accent);">推荐</span>
      </div>
      <small>根据会议标题自动路由调研/例会/培训/评审/沟通/底稿原型</small>
    </div>
  `;
  const v2Keys = ['survey', 'meeting', 'comm', 'training', 'review', 'workpaper'];
  const orderedEntries = [
    ...v2Keys.filter(k => tplMap[k]).map(k => [k, tplMap[k]]),
    ...Object.entries(tplMap).filter(([k]) => !v2Keys.includes(k)),
  ];
  menu.innerHTML = autoItem + orderedEntries.map(([k, info]) => {
    const exists = Boolean(summaries[k]);
    return `
      <div class="tpl-add-item" data-tpl="${escapeHtml(k)}" onclick="addAndGenerateTemplate(this.dataset.tpl)">
        <div style="display:flex;align-items:center;justify-content:space-between;font-weight:600;">
          <span>${escapeHtml(info.name || k)}</span>
          ${exists ? '<span style="font-size:11px;color:#059669;">已生成</span>' : '<span style="font-size:11px;color:var(--accent);">＋ 生成</span>'}
        </div>
        <small>${escapeHtml(info.desc || '')}</small>
      </div>
    `;
  }).join('');
}

function toggleAddTemplateMenu(ev) {
  if (ev) ev.stopPropagation();
  document.getElementById('tpl-add-menu').classList.toggle('hidden');
}

function selectTemplatePill(tplKey) {
  activeTemplateKey = tplKey;
  if (currentMeeting) currentMeeting.active_template = tplKey;
  document.getElementById('tpl-add-menu').classList.add('hidden');
  renderTemplatePills();
  renderSummaryAndActions();
  if (currentMeeting) {
    fetch(`/api/meetings/${currentMeeting.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ active_template: tplKey }),
    });
  }
}

async function addAndGenerateTemplate(tplKey) {
  document.getElementById('tpl-add-menu').classList.add('hidden');
  if (!currentMeeting) return;
  if ((currentMeeting.summaries || {})[tplKey]) {
    selectTemplatePill(tplKey);
    return;
  }
  await runAiAnalyze(tplKey);
}

async function copyActiveSummary() {
  if (!currentMeeting) return;
  const md = (currentMeeting.summaries || {})[activeTemplateKey] || '';
  if (!md) { showToast('当前模板暂无内容可复制'); return; }
  try {
    await navigator.clipboard.writeText(md);
    showToast('已复制当前纪要 Markdown 到剪贴板');
  } catch (e) {
    showToast('复制失败，请手动选中复制');
  }
}

function getSpeakerColor(speakerKey) {
  const keys = Object.keys(currentMeeting.speaker_names || {});
  let idx = keys.indexOf(speakerKey);
  if (idx < 0) idx = 0;
  return SPEAKER_COLORS[idx % SPEAKER_COLORS.length];
}

function renderTranscript() {
  const wrap = document.getElementById('transcript-list');
  const q = document.getElementById('in-meeting-search').value.trim().toLowerCase();
  const segs = currentMeeting.segments || [];
  if (!segs.length) {
    wrap.innerHTML = `<div style="padding:40px 16px;text-align:center;color:var(--text-muted);">${currentMeeting.status === 'processing' ? '⏳ 正在本地转写中，请稍候...' : '暂无逐字稿内容'}</div>`;
    return;
  }
  const spkMap = currentMeeting.speaker_names || {};
  wrap.innerHTML = segs.map(seg => {
    const spkKey = seg.speaker || '说话人1';
    const spkName = spkMap[spkKey] || spkKey;
    const color = getSpeakerColor(spkKey);
    let textHtml = escapeHtml(seg.text);
    if (q) {
      const re = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
      textHtml = textHtml.replace(re, '<mark>$1</mark>');
    }
    const rawBadge = (seg.raw_text && seg.raw_text !== seg.text)
      ? `<span class="seg-proofread-tag" title="校对前原文：${escapeHtml(seg.raw_text)}">已校对</span>`
      : '';
    const failCls = seg.asr_failed ? ' seg-failed' : '';
    return `
      <div class="seg-item${failCls}" data-id="${escapeHtml(seg.id)}" data-start="${seg.start}" data-end="${seg.end}" onclick="jumpToSegment(${seg.start})">
        <div class="seg-head">
          <span class="speaker-label" style="color:${color};" data-spk="${escapeHtml(spkKey)}" title="点击全局批量修改此说话人名称" onclick="event.stopPropagation();openSpeakerModal(this.dataset.spk)">${escapeHtml(spkName)}</span>
          <span class="seg-ts">${formatTs(seg.start)}</span>${rawBadge}
          <span class="seg-actions" onclick="event.stopPropagation()">
            <button type="button" class="seg-action-btn" title="仅修改这一段的说话人" onclick="openSingleSegmentSpeakerPrompt('${escapeHtml(seg.id)}')">${svgIcon('user', 'ui-ico xs')} 换说话人</button>
            <button type="button" class="seg-action-btn" title="原地修改这段文字" onclick="startEditSegmentText('${escapeHtml(seg.id)}')">${svgIcon('edit', 'ui-ico xs')} 编辑</button>
          </span>
        </div>
        <div class="seg-text" ondblclick="event.stopPropagation();startEditSegmentText('${escapeHtml(seg.id)}')">${textHtml}</div>
      </div>
    `;
  }).join('');
  if (splitTranscriptOpen) renderSplitTranscript();
}

async function openSingleSegmentSpeakerPrompt(segId) {
  if (!currentMeeting) return;
  const seg = (currentMeeting.segments || []).find(s => s.id === segId);
  if (!seg) return;
  const spkMap = currentMeeting.speaker_names || {};
  const knownNames = Array.from(new Set(Object.values(spkMap).filter(Boolean)));
  const curDisplay = spkMap[seg.speaker] || seg.speaker || '说话人1';
  const next = await uiPickSpeakerModal(curDisplay, knownNames);
  if (!next || !next.trim() || next.trim() === curDisplay) return;
  const clean = next.trim();
  const matchedKey = Object.keys(spkMap).find(k => spkMap[k] === clean) || clean;
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/segment-speaker`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segment_id: segId, speaker: matchedKey }),
    });
    if (!res.ok) throw new Error('修改失败');
    currentMeeting = await res.json();
    renderTranscript();
    showToast(`已将该段说话人切换为「${clean}」`);
  } catch (e) {
    showToast('修改说话人失败：' + e.message);
  }
}

function startEditSegmentText(segId) {
  if (!currentMeeting) return;
  const seg = (currentMeeting.segments || []).find(s => s.id === segId);
  const itemEl = document.querySelector(`.seg-item[data-id="${CSS.escape(segId)}"]`);
  if (!seg || !itemEl) return;
  const textEl = itemEl.querySelector('.seg-text');
  if (!textEl || itemEl.querySelector('.seg-edit-box')) return;

  const box = document.createElement('div');
  box.className = 'seg-edit-box';
  box.onclick = (e) => e.stopPropagation();
  box.innerHTML = `
    <textarea class="seg-edit-input" rows="3">${escapeHtml(seg.text)}</textarea>
    <div class="seg-edit-btns">
      <button type="button" class="btn" style="padding:3px 10px;font-size:12px;" onclick="renderTranscript()">取消</button>
      <button type="button" class="btn primary" style="padding:3px 10px;font-size:12px;">保存 (⌘+Enter)</button>
    </div>
  `;
  const ta = box.querySelector('textarea');
  const saveBtn = box.querySelector('.btn.primary');
  saveBtn.onclick = () => saveSegmentText(segId, ta.value);
  ta.addEventListener('keydown', e => {
    if (e.key === 'Escape') { e.preventDefault(); renderTranscript(); }
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); saveSegmentText(segId, ta.value); }
  });
  textEl.replaceWith(box);
  ta.focus();
  ta.setSelectionRange(ta.value.length, ta.value.length);
}

async function saveSegmentText(segId, newText) {
  if (!currentMeeting) return;
  const clean = String(newText || '').trim();
  if (!clean) { showToast('逐字稿内容不能为空'); return; }
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/segment-text`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segment_id: segId, text: clean }),
    });
    if (!res.ok) throw new Error('保存失败');
    currentMeeting = await res.json();
    renderTranscript();
    showToast('逐字稿已更新');
  } catch (e) {
    showToast('保存逐字稿失败：' + e.message);
  }
}

function openSpeakerModal(spkKey) {
  editingSpeakerKey = spkKey;
  const curName = (currentMeeting.speaker_names || {})[spkKey] || spkKey;
  document.getElementById('spk-modal-label').textContent = `将「${curName}」批量重命名为：`;
  document.getElementById('spk-new-name').value = curName;
  document.getElementById('modal-speaker').classList.add('open');
  setTimeout(() => document.getElementById('spk-new-name').focus(), 50);
}

async function confirmRenameSpeaker() {
  const newName = document.getElementById('spk-new-name').value.trim();
  if (!newName || !editingSpeakerKey) return;
  const map = Object.assign({}, currentMeeting.speaker_names || {});
  map[editingSpeakerKey] = newName;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ speaker_names: map }),
  });
  currentMeeting = await res.json();
  closeModal('modal-speaker');
  renderTranscript();
  showToast(`已将说话人更新为「${newName}」`);
}

function renderChapters() {
  const chapters = currentMeeting.chapters || [];
  const pill = document.getElementById('chapter-pill');
  const menu = document.getElementById('chapter-menu');
  menu.classList.add('hidden');
  if (!chapters.length) {
    pill.classList.add('hidden');
    return;
  }
  pill.classList.remove('hidden');
  document.getElementById('chapter-pill-text').textContent = chapters[0].title;
  menu.innerHTML = chapters.map(ch => `
    <div class="chapter-opt" data-start="${ch.start}" data-title="${escapeHtml(ch.title)}" onclick="jumpToChapter(Number(this.dataset.start), this.dataset.title)">
      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(ch.title)}</span>
      <span style="color:var(--text-muted);font-size:11.5px;flex-shrink:0;">${formatTs(ch.start)}</span>
    </div>
  `).join('');
}

function toggleChapterMenu() {
  document.getElementById('chapter-menu').classList.toggle('hidden');
}

function jumpToChapter(sec, title) {
  document.getElementById('chapter-pill-text').textContent = title;
  document.getElementById('chapter-menu').classList.add('hidden');
  jumpToSegment(sec);
}

let editingActionIdx = -1;
let addingActionItem = false;

function renderSummaryWithSectionButtons(md) {
  if (!md) return renderMarkdown(md);
  const parts = md.split(/^###\s+/m);
  let html = renderMarkdown(parts[0] || '');
  for (let k = 1; k < parts.length; k++) {
    const chunk = parts[k];
    const nl = chunk.indexOf('\n');
    const title = (nl >= 0 ? chunk.slice(0, nl) : chunk).trim();
    const body = nl >= 0 ? chunk.slice(nl + 1) : '';
    html += `<h3 class="sec-h3"><span class="sec-h3-title">${escapeHtml(title)}</span> <button type="button" class="sec-regen-btn" title="单独重新生成这一节" onclick="regenSection(this)">↻ 重新生成</button></h3>`;
    if (body.trim()) html += renderMarkdown(body);
  }
  return html;
}

let sectionRegenAbort = null;

async function regenSection(btn) {
  if (!currentMeeting) return;
  const h3 = btn ? btn.closest('h3') : null;
  const titleSpan = h3 ? h3.querySelector('.sec-h3-title') : null;
  const sectionTitle = titleSpan ? titleSpan.textContent.trim() : '';
  if (!sectionTitle) { showToast('未识别小节标题'); return; }
  if (sectionRegenAbort) { sectionRegenAbort.abort(); sectionRegenAbort = null; }
  sectionRegenAbort = new AbortController();
  if (btn) { btn.textContent = '生成中…'; btn.disabled = true; }
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/analyze/section`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ section_title: sectionTitle }),
      signal: sectionRegenAbort.signal,
    });
    if (!res.ok) {
      let msg = '重新生成失败';
      try { msg = (await res.json()).detail || msg; } catch (_) {}
      throw new Error(msg);
    }
    let doneMeeting = null;
    await _readSseStream(res, {
      onDelta: () => {},
      onDone: (evt) => { doneMeeting = evt.meeting || null; },
      onError: () => {},
    });
    if (doneMeeting) {
      currentMeeting = doneMeeting;
      _syncMeetingInIndex(currentMeeting);
      renderSummaryAndActions();
      showToast('✅ 该小节已重新生成');
    } else {
      showToast('未获取到更新结果', 3000);
    }
  } catch (e) {
    if (e.name !== 'AbortError') showToast('重新生成失败：' + e.message, 4000);
  } finally {
    sectionRegenAbort = null;
    if (btn) { btn.textContent = '↻ 重新生成'; btn.disabled = false; }
  }
}

function renderSummaryAndActions() {
  const md = (currentMeeting.summaries || {})[activeTemplateKey] || '';
  document.getElementById('summary-content').innerHTML = renderSummaryWithSectionButtons(md);

  const items = currentMeeting.action_items || [];
  const wrap = document.getElementById('action-items-wrap');
  const doneCnt = items.filter(it => it.done).length;
  const rowsHtml = items.map((it, idx) => {
    if (editingActionIdx === idx) {
      return `
        <tr class="action-inline-form">
          <td></td>
          <td><input id="act-edit-task" class="form-control" style="padding:4px 8px;font-size:12.5px;" value="${escapeHtml(it.task || '')}" /></td>
          <td><input id="act-edit-owner" class="form-control" style="padding:4px 8px;font-size:12.5px;" value="${escapeHtml(it.owner || '待定')}" /></td>
          <td><input id="act-edit-deadline" class="form-control" style="padding:4px 8px;font-size:12.5px;" value="${escapeHtml(it.deadline || '待定')}" /></td>
          <td>
            <select id="act-edit-priority" class="form-control" style="padding:4px 6px;font-size:12px;">
              ${['高', '中', '低'].map(p => `<option value="${p}" ${(it.priority || '中') === p ? 'selected' : ''}>${p}</option>`).join('')}
            </select>
          </td>
          <td style="white-space:nowrap;">
            <button type="button" class="seg-action-btn" onclick="commitEditActionItem(${idx})">保存</button>
            <button type="button" class="seg-action-btn" onclick="editingActionIdx=-1;renderSummaryAndActions()">取消</button>
          </td>
        </tr>
      `;
    }
    return `
      <tr class="action-row ${it.done ? 'done' : ''}">
        <td style="text-align:center;"><input type="checkbox" ${it.done ? 'checked' : ''} onchange="toggleActionItemDone(${idx}, this.checked)" /></td>
        <td class="act-task-cell">${escapeHtml(it.task)}</td>
        <td>${escapeHtml(it.owner || '待定')}</td>
        <td>${escapeHtml(it.deadline || '待定')}</td>
        <td>${escapeHtml(it.priority || '中')}</td>
        <td style="white-space:nowrap;">
          <button type="button" class="seg-action-btn" title="编辑" onclick="editingActionIdx=${idx};addingActionItem=false;renderSummaryAndActions()">✎</button>
          <button type="button" class="seg-action-btn" title="删除" onclick="deleteActionItem(${idx})">✕</button>
        </td>
      </tr>
    `;
  }).join('');

  const addRowHtml = addingActionItem ? `
    <tr class="action-inline-form">
      <td></td>
      <td><input id="act-new-task" class="form-control" style="padding:4px 8px;font-size:12.5px;" placeholder="输入待办事项..." /></td>
      <td><input id="act-new-owner" class="form-control" style="padding:4px 8px;font-size:12.5px;" placeholder="负责人" /></td>
      <td><input id="act-new-deadline" class="form-control" style="padding:4px 8px;font-size:12.5px;" placeholder="截止时间" /></td>
      <td>
        <select id="act-new-priority" class="form-control" style="padding:4px 6px;font-size:12px;">
          <option value="高">高</option><option value="中" selected>中</option><option value="低">低</option>
        </select>
      </td>
      <td style="white-space:nowrap;">
        <button type="button" class="seg-action-btn" onclick="commitNewActionItem()">添加</button>
        <button type="button" class="seg-action-btn" onclick="addingActionItem=false;renderSummaryAndActions()">取消</button>
      </td>
    </tr>
  ` : '';

  wrap.innerHTML = `
    <div class="action-header-row">
      <h3 style="font-size:15px;font-weight:700;color:var(--text-primary);display:inline-flex;align-items:center;gap:7px;">${svgIcon('check', 'ui-ico sm')} 待办与行动清单 ${items.length ? `<span style="font-size:12.5px;font-weight:500;color:var(--text-muted);margin-left:4px;">(${doneCnt}/${items.length} 已完成)</span>` : ''}</h3>
      <button type="button" class="btn" style="padding:4px 11px;font-size:12.5px;" onclick="addingActionItem=true;editingActionIdx=-1;renderSummaryAndActions()">＋ 新增待办</button>
    </div>
    ${(items.length || addingActionItem) ? `
      <table class="action-table">
        <thead><tr><th style="width:42px;text-align:center;">完成</th><th>行动事项</th><th style="width:90px;">负责人</th><th style="width:84px;">截止时间</th><th style="width:58px;">优先级</th><th style="width:74px;">操作</th></tr></thead>
        <tbody>${rowsHtml}${addRowHtml}</tbody>
      </table>
    ` : '<div style="font-size:12.5px;color:var(--text-muted);padding:8px 0;">暂无待办事项，点击右上角「＋ 新增待办」可手动添加。</div>'}
  `;
}

async function saveActionItems(nextItems) {
  if (!currentMeeting) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action_items: nextItems }),
  });
  if (!res.ok) { showToast('保存待办失败'); return; }
  currentMeeting = await res.json();
  renderSummaryAndActions();
}

async function toggleActionItemDone(idx, checked) {
  const items = (currentMeeting.action_items || []).map((it, i) => i === idx ? Object.assign({}, it, { done: Boolean(checked) }) : it);
  await saveActionItems(items);
}

async function commitEditActionItem(idx) {
  const task = (document.getElementById('act-edit-task')?.value || '').trim();
  if (!task) { showToast('行动事项不能为空'); return; }
  const owner = (document.getElementById('act-edit-owner')?.value || '').trim() || '待定';
  const deadline = (document.getElementById('act-edit-deadline')?.value || '').trim() || '待定';
  const priority = document.getElementById('act-edit-priority')?.value || '中';
  const items = (currentMeeting.action_items || []).map((it, i) => i === idx ? Object.assign({}, it, { task, owner, deadline, priority }) : it);
  editingActionIdx = -1;
  await saveActionItems(items);
  showToast('待办已更新');
}

async function commitNewActionItem() {
  const task = (document.getElementById('act-new-task')?.value || '').trim();
  if (!task) { showToast('请输入待办事项'); return; }
  const owner = (document.getElementById('act-new-owner')?.value || '').trim() || '待定';
  const deadline = (document.getElementById('act-new-deadline')?.value || '').trim() || '待定';
  const priority = document.getElementById('act-new-priority')?.value || '中';
  const items = [...(currentMeeting.action_items || []), { task, owner, deadline, priority, done: false }];
  addingActionItem = false;
  await saveActionItems(items);
  showToast('已添加待办');
}

async function deleteActionItem(idx) {
  const items = (currentMeeting.action_items || []).filter((_, i) => i !== idx);
  if (editingActionIdx === idx) editingActionIdx = -1;
  await saveActionItems(items);
  showToast('已删除待办');
}

function renderNotes() {
  document.getElementById('notes-textarea').value = currentMeeting.notes || '';
  document.getElementById('notes-status').textContent = '已同步到本地';
}

function debouncedSaveNotes() {
  document.getElementById('notes-status').textContent = '保存中...';
  clearTimeout(notesTimer);
  notesTimer = setTimeout(async () => {
    const val = document.getElementById('notes-textarea').value;
    await fetch(`/api/meetings/${currentMeeting.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ notes: val }),
    });
    currentMeeting.notes = val;
    document.getElementById('notes-status').textContent = '✓ 已自动保存';
  }, 550);
}

async function saveTitle() {
  const t = document.getElementById('detail-title').value.trim();
  if (!t || !currentMeeting) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: t }),
  });
  currentMeeting = await res.json();
  updateCopilotContextLabel();
  _syncMeetingInIndex(currentMeeting);
  showToast('标题已更新');
}

async function saveCategory() {
  const c = document.getElementById('detail-category').value;
  if (!currentMeeting) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category: c }),
  });
  currentMeeting = await res.json();
  expandedFolders.add(c);
  updateCopilotContextLabel();
  _syncMeetingInIndex(currentMeeting);
  renderSiblingSwitcher();
  showToast(`已归类到「${c}」`);
}

async function toggleStar() {
  if (!currentMeeting) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ starred: !currentMeeting.starred }),
  });
  currentMeeting = await res.json();
  _syncMeetingInIndex(currentMeeting);
  renderDetailHeader();
}

async function editTagsPrompt() {
  if (!currentMeeting) return;
  const tags = await uiEditTagsModal(currentMeeting.tags || []);
  if (tags === null) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags }),
  });
  currentMeeting = await res.json();
  _syncMeetingInIndex(currentMeeting);
  renderDetailHeader();
  showToast('标签已更新');
}

let analyzeAbortCtrl = null;

async function runAiAnalyzeWithCustomPrompt() {
  if (!currentMeeting) return;
  const promptText = await _openUiDialog({
    title: '自定义 AI 纪要与导图要求',
    bodyHtml: `
      <div class="ui-dialog-sub">输入你的个性化设计思路，大模型将按你的要求重新组织本场纪要与导图；留空则严格按内置 v2.0 模版生成：</div>
      <textarea id="ui-custom-ai-prompt" class="cfg-input" rows="4" style="resize:vertical;min-height:96px;line-height:1.5;font-family:inherit;" placeholder="例如：请站在集团财务总监视角提炼，用表格对比各业务线口径差异，并单列一段向董事长汇报的 200 字结论...">${escapeHtml(appConfig.custom_prompt || '')}</textarea>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="ui-custom-ai-ok">按此要求重新生成</button>
    `,
    onOpen: () => {
      const ta = document.getElementById('ui-custom-ai-prompt');
      const okBtn = document.getElementById('ui-custom-ai-ok');
      if (okBtn) okBtn.onclick = () => closeUiDialog(ta ? ta.value.trim() : '');
      if (ta) ta.focus();
    },
  });
  if (promptText === null) return;
  await runAiAnalyze(undefined, promptText);
}

let currentAnalysisDepth = 'standard';

function getEffectiveAnalysisDepth() {
  return currentAnalysisDepth || appConfig.analysis_depth || 'standard';
}

function setAnalysisDepth(depth) {
  currentAnalysisDepth = depth === 'deep' ? 'deep' : 'standard';
  const stdBtn = document.getElementById('btn-depth-standard');
  const deepBtn = document.getElementById('btn-depth-deep');
  if (stdBtn) stdBtn.classList.toggle('active', currentAnalysisDepth === 'standard');
  if (deepBtn) deepBtn.classList.toggle('active', currentAnalysisDepth === 'deep');
}

async function regenerateMindmapOnly() {
  if (!currentMeeting) return;
  const btn = document.getElementById('btn-mm-regen');
  const oldTxt = btn ? btn.textContent : '↻ 重生成导图';
  if (btn) {
    btn.disabled = true;
    btn.textContent = '生成中...';
  }
  showToast('正在按当前纪要单独重新生成思维导图...', 4000);
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/regenerate-mindmap`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ depth: getEffectiveAnalysisDepth() }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '导图重新生成失败');
    if (data.meeting) {
      currentMeeting = data.meeting;
      renderMindmap();
      renderMeetingsList();
    }
    showToast(`思维导图已刷新（${data.model || '快速模型'} · ${data.elapsed_sec || '-'}s）`, 3200);
  } catch (err) {
    showToast(err.message || '导图生成失败', 4000);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = oldTxt;
    }
  }
}

async function runAiAnalyze(overrideTpl, customPrompt = '', opts = {}) {
  if (!currentMeeting) return;
  const minutesOnly = Boolean(opts && opts.minutesOnly);
  const btn = document.getElementById(minutesOnly ? 'btn-ai-analyze' : 'btn-ai-analyze-all') || document.getElementById('btn-ai-analyze');
  const defaultBtnText = minutesOnly ? '↻ 重生成纪要' : '⚡ 全套重跑';
  if (analyzeAbortCtrl) {
    analyzeAbortCtrl.abort();
    analyzeAbortCtrl = null;
    if (btn) btn.textContent = defaultBtnText;
    showToast('已停止生成纪要');
    return;
  }
  const tpl = overrideTpl || (activeTemplateKey && !['efficient', 'interview', 'action'].includes(activeTemplateKey) ? activeTemplateKey : 'auto');
  const depth = getEffectiveAnalysisDepth();
  analyzeAbortCtrl = new AbortController();
  if (btn) btn.textContent = '■ 停止生成';

  const summaryEl = document.getElementById('summary-content');
  if (summaryEl) summaryEl.innerHTML = '<p class="chat-streaming-cursor">正在调用大模型流式生成纪要（关闭网页后后台仍会自动完成）...</p>';
  currentMeeting.active_job = {
    type: 'analyze_minutes',
    status: 'running',
    stage: `正在调用 ${appConfig.model || '大模型'}（${depth === 'deep' ? '深度思考' : '标准极速'}）提炼结构化纪要...`,
    progress: 25,
    model: appConfig.model || '',
    started_at: Date.now() / 1000,
    steps: minutesOnly
      ? [{ key: 'minutes', label: '提炼结构化纪要', status: 'running' }]
      : [
          { key: 'minutes', label: '提炼结构化纪要', status: 'running' },
          { key: 'struct', label: '提取待办与导图', status: 'pending' },
          { key: 'html', label: '生成 HTML 报告', status: 'pending' },
        ],
  };
  renderDetailStatusBanner();
  startPollingProgress();
  let acc = '';
  let doneMeeting = null;
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/analyze/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_key: tpl, custom_prompt: customPrompt || '', depth, minutes_only: minutesOnly }),
      signal: analyzeAbortCtrl.signal,
    });
    if (!res.ok) {
      let msg = 'AI 分析失败';
      try { msg = (await res.json()).detail || msg; } catch (_) {}
      throw new Error(msg);
    }
    await _readSseStream(res, {
      onDelta: (chunk) => {
        acc += chunk;
        if (summaryEl) summaryEl.innerHTML = renderMarkdown(acc) + '<span class="chat-typing-dot"></span>';
      },
      onDone: (evt) => {
        doneMeeting = evt.meeting || null;
      },
    });
    if (doneMeeting) {
      currentMeeting = doneMeeting;
      activeTemplateKey = doneMeeting.active_template || tpl;
      _syncMeetingInIndex(currentMeeting);
      renderDetailHeader();
      renderTemplatePills();
      renderChapters();
      renderSummaryAndActions();
      renderMindmap();
      renderDetailHtmlTab();
      if (doneMeeting.struct_error) {
        showToast('纪要已生成，但导图/待办提取异常（已用简化版导图兜底）：' + doneMeeting.struct_error, 5500);
      } else if (minutesOnly) {
        showToast('✨ AI 纪要已重新生成（导图与 HTML 保持不变）');
      } else {
        showToast('✨ AI 纪要、思维导图与 HTML 报告已同步更新');
      }
    }
  } catch (e) {
    if (e.name === 'AbortError') {
      if (acc.trim()) {
        currentMeeting.summaries = currentMeeting.summaries || {};
        currentMeeting.summaries[tpl] = acc.trim();
        renderSummaryAndActions();
      } else {
        renderSummaryAndActions();
      }
    } else {
      showToast('分析失败：' + e.message, 4000);
      renderSummaryAndActions();
    }
  } finally {
    analyzeAbortCtrl = null;
    if (btn) btn.textContent = defaultBtnText;
  }
}

// ---- Right Persistent AI Copilot ----
function renderChatMessages() {
  const box = document.getElementById('chat-messages');
  if (!box) return;
  if (!chatHistory.length) {
    box.innerHTML = `
      <div class="copilot-empty">
        <h4>会议纪要协作助手</h4>
        <p>已自动挂载当前会议全文，点击下方快捷指令或直接提问即可二次加工。</p>
      </div>
    `;
    return;
  }
  box.innerHTML = chatHistory.map((msg, idx) => {
    if (msg.role === 'user') {
      return `<div class="chat-bubble user">${escapeHtml(msg.content)}</div>`;
    }
    return `
      <div class="chat-bubble assistant">
        <div class="md-content">${renderMarkdown(msg.content)}</div>
        <div class="chat-msg-actions">
          <button type="button" class="seg-action-btn" onclick="copyChatMsg(${idx})">${svgIcon('copy', 'ui-ico xs')} 复制</button>
          <button type="button" class="seg-action-btn" onclick="appendChatMsgToNotes(${idx})">${svgIcon('note', 'ui-ico xs')} 追加到笔记</button>
        </div>
      </div>
    `;
  }).join('');
  box.scrollTop = box.scrollHeight;
}

async function copyChatMsg(idx) {
  const msg = chatHistory[idx];
  if (!msg || !msg.content) return;
  try {
    await navigator.clipboard.writeText(msg.content);
    showToast('已复制 AI 回复');
  } catch (e) {
    showToast('复制失败');
  }
}

async function appendChatMsgToNotes(idx) {
  const msg = chatHistory[idx];
  if (!msg || !msg.content || !currentMeeting) return;
  const cur = (currentMeeting.notes || '').trim();
  const next = cur ? `${cur}\n\n${msg.content}` : msg.content;
  const res = await fetch(`/api/meetings/${currentMeeting.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ notes: next }),
  });
  if (!res.ok) { showToast('写入笔记失败'); return; }
  currentMeeting = await res.json();
  renderNotes();
  showToast('已追加到本场会议「笔记随记」');
}

async function resetCopilotChat(persistClear = false) {
  chatHistory = [];
  renderChatMessages();
  if (persistClear && currentMeeting) {
    await fetch(`/api/meetings/${currentMeeting.id}/chat`, { method: 'DELETE' });
    currentMeeting.chat_history = [];
    showToast('已清空当前会话');
  }
}

let _chatInFlightPrompt = '';

function sendQuickPrompt(promptText) {
  const txt = String(promptText || '').trim();
  if (!txt) return;
  if (chatAbortCtrl) {
    if (_chatInFlightPrompt === txt) {
      showToast('AI 正在思考回复中，请稍候几秒...', 2200);
      return;
    }
    chatAbortCtrl.abort();
    chatAbortCtrl = null;
    _chatInFlightPrompt = '';
  }
  const input = document.getElementById('chat-input');
  if (!input) return;
  input.value = txt;
  sendChat(true);
}

let chatAbortCtrl = null;

async function sendChat(fromQuickPrompt = false) {
  const sendBtn = document.getElementById('btn-chat-send');
  if (chatAbortCtrl && !fromQuickPrompt) {
    chatAbortCtrl.abort();
    chatAbortCtrl = null;
    _chatInFlightPrompt = '';
    if (sendBtn) sendBtn.textContent = '发送 ↑';
    return;
  }
  const input = document.getElementById('chat-input');
  const q = input.value.trim();
  if (!q || !currentMeeting) return;
  input.value = '';
  _chatInFlightPrompt = q;
  const box = document.getElementById('chat-messages');
  const emptyEl = box.querySelector('.copilot-empty');
  if (emptyEl) emptyEl.remove();

  box.innerHTML += `<div class="chat-bubble user">${escapeHtml(q)}</div>`;
  const loadingId = 'chat-load-' + Date.now();
  box.innerHTML += `<div class="chat-bubble assistant" id="${loadingId}"><div class="md-content"><span class="chat-streaming-cursor">思考中...</span></div></div>`;
  box.scrollTop = box.scrollHeight;

  chatAbortCtrl = new AbortController();
  if (sendBtn) sendBtn.textContent = '■ 停止';
  let acc = '';
  let donePayload = null;
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, history: chatHistory, scope: copilotScope }),
      signal: chatAbortCtrl.signal,
    });
    if (!res.ok) {
      let errMsg = '请求失败';
      try { errMsg = (await res.json()).detail || errMsg; } catch (_) {}
      throw new Error(errMsg);
    }
    const ld = document.getElementById(loadingId);
    const mdWrap = ld ? ld.querySelector('.md-content') : null;
    await _readSseStream(res, {
      onDelta: (chunk) => {
        acc += chunk;
        if (mdWrap) {
          mdWrap.innerHTML = renderMarkdown(acc) + '<span class="chat-typing-dot"></span>';
          box.scrollTop = box.scrollHeight;
        }
      },
      onDone: (evt) => { donePayload = evt; },
    });

    if (donePayload && Array.isArray(donePayload.chat_history)) {
      chatHistory = donePayload.chat_history;
    } else if (acc.trim()) {
      chatHistory = [...chatHistory, { role: 'user', content: q }, { role: 'assistant', content: acc.trim() }];
    } else {
      throw new Error('模型未返回有效文本内容');
    }
    currentMeeting.chat_history = chatHistory;
    renderChatMessages();
  } catch (e) {
    if (e.name === 'AbortError') {
      if (acc.trim()) {
        chatHistory = [...chatHistory, { role: 'user', content: q }, { role: 'assistant', content: acc.trim() }];
        renderChatMessages();
      } else {
        document.getElementById(loadingId)?.remove();
      }
      showToast('已停止回复');
    } else {
      const ld = document.getElementById(loadingId);
      if (ld) ld.textContent = '❌ ' + e.message;
    }
  } finally {
    chatAbortCtrl = null;
    _chatInFlightPrompt = '';
    if (sendBtn) sendBtn.textContent = '发送 ↑';
  }
  box.scrollTop = box.scrollHeight;
}

async function deleteCurrentMeeting() {
  if (!currentMeeting) return;
  const ok = await uiConfirm({
    title: '永久删除会议',
    message: `确定要永久删除会议「${currentMeeting.title}」及其本地录音文件吗？此操作不可撤销。`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  await fetch(`/api/meetings/${currentMeeting.id}`, { method: 'DELETE' });
  currentMeeting = null;
  showToast('已删除会议');
  showHome('全部');
}

function exportFile(type) {
  if (!currentMeeting) return;
  const tpl = activeTemplateKey || 'efficient';
  const a = document.createElement('a');
  a.href = `/api/meetings/${currentMeeting.id}/export/${type}?template_key=${encodeURIComponent(tpl)}`;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---- Compact Top Audio Bar (±15s) & One-Click Re-Transcribe ----
function setupAudioSource() {
  const bar = document.getElementById('top-audio-bar');
  const audio = document.getElementById('audio-el');
  const reBtn = document.getElementById('btn-retranscribe');
  if (!currentMeeting.audio_file) {
    bar.classList.add('hidden');
    audio.pause();
    audio.removeAttribute('src');
    return;
  }
  bar.classList.remove('hidden');
  audio.src = `/api/meetings/${currentMeeting.id}/audio`;
  audio.playbackRate = SPEEDS[speedIdx];
  document.getElementById('btn-play').textContent = '▶';
  document.getElementById('audio-scrubber').value = 0;
  document.getElementById('audio-time').textContent = `00:00 / ${formatTs(currentMeeting.duration)}`;
  if (reBtn) {
    const isBusy = currentMeeting.status === 'processing';
    reBtn.disabled = isBusy;
    reBtn.textContent = isBusy ? '⏳ 转写中...' : '🔄 重新转写';
  }
}

async function retranscribeCurrentMeeting() {
  if (!currentMeeting || !currentMeeting.audio_file) return;
  const btn = document.getElementById('btn-retranscribe');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 启动中...'; }
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/retranscribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enable_diarization: true, auto_analyze: true }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '启动重新转写失败');
    currentMeeting.status = 'processing';
    currentMeeting.progress = 5;
    currentMeeting.stage = '正在使用云端 AI 重新转写，完成后自动刷新...';
    delete currentMeeting.error_message;
    renderDetailStatusBanner();
    if (btn) btn.textContent = '⏳ 转写中...';
    showToast('🔄 正在使用云端 AI 重新转写，完成后自动刷新', 3800);
    await loadMeetings();
    startPollingProgress();
  } catch (e) {
    showToast('重新转写失败：' + e.message, 4000);
    if (btn) { btn.disabled = false; btn.textContent = '🔄 重新转写'; }
  }
}

function setupAudioEvents() {
  const audio = document.getElementById('audio-el');
  audio.addEventListener('timeupdate', () => {
    const dur = audio.duration || (currentMeeting ? currentMeeting.duration : 0) || 1;
    const cur = audio.currentTime || 0;
    document.getElementById('audio-scrubber').max = dur;
    document.getElementById('audio-scrubber').value = cur;
    document.getElementById('audio-time').textContent = `${formatTs(cur)} / ${formatTs(dur)}`;

    document.querySelectorAll('.seg-item').forEach(el => {
      const s = parseFloat(el.dataset.start);
      const e = parseFloat(el.dataset.end);
      el.classList.toggle('playing', cur >= s && cur <= e + 0.3);
    });
  });
  audio.addEventListener('play', () => { document.getElementById('btn-play').textContent = '⏸'; });
  audio.addEventListener('pause', () => { document.getElementById('btn-play').textContent = '▶'; });
}

function togglePlay() {
  const audio = document.getElementById('audio-el');
  if (audio.paused) audio.play().catch(() => {});
  else audio.pause();
}

function jumpToSegment(sec) {
  const audio = document.getElementById('audio-el');
  if (!audio.src) return;
  audio.currentTime = sec;
  audio.play().catch(() => {});
}

function jumpToTimestamp(tsStr) {
  const parts = String(tsStr || '').trim().split(':').map(Number);
  if (parts.some(n => Number.isNaN(n))) return;
  let sec = 0;
  if (parts.length === 2) sec = parts[0] * 60 + parts[1];
  else if (parts.length === 3) sec = parts[0] * 3600 + parts[1] * 60 + parts[2];
  else return;

  const audio = document.getElementById('audio-el');
  if (audio && audio.src) {
    jumpToSegment(sec);
    const bar = document.getElementById('audio-bar');
    if (bar) bar.classList.remove('hidden');
  }

  // Locate closest transcript segment for traceability highlight & quote bar
  const segs = (currentMeeting && currentMeeting.segments) || [];
  let matched = null;
  if (segs.length) {
    matched = segs.reduce((best, s) => {
      const dist = Math.abs((s.start || 0) - sec);
      if (!best || dist < best.dist) return { seg: s, dist };
      return best;
    }, null)?.seg || null;
  }

  if (matched) {
    const segEl = document.querySelector(`.seg-item[data-id="${CSS.escape(matched.id)}"]`);
    if (segEl && activeCenterTab === 'transcript') {
      segEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      segEl.classList.remove('ts-flash');
      void segEl.offsetWidth;
      segEl.classList.add('ts-flash');
    }
    if (splitTranscriptOpen && activeCenterTab !== 'transcript') {
      const splitItems = document.querySelectorAll('#split-transcript-list .split-seg-item');
      splitItems.forEach(el => {
        if ((el.getAttribute('onclick') || '').includes(`(${matched.start})`)) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          el.classList.remove('ts-flash');
          void el.offsetWidth;
          el.classList.add('ts-flash');
        }
      });
    }
    const qBar = document.getElementById('ts-quote-bar');
    if (qBar) {
      const spkMap = currentMeeting.speaker_names || {};
      const spk = spkMap[matched.speaker] || matched.speaker || '说话人';
      qBar.classList.remove('hidden');
      qBar.innerHTML = `
        <div class="ts-quote-text">
          <strong style="color:var(--accent);">[${escapeHtml(tsStr)}] ${escapeHtml(spk)}：</strong>${escapeHtml(matched.text || '')}
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
          ${!splitTranscriptOpen && activeCenterTab !== 'transcript' ? `<button type="button" class="btn" style="padding:2px 8px;font-size:11.5px;" onclick="toggleSplitTranscript(true)">对照逐字稿</button>` : ''}
          <button type="button" class="att-del-btn" title="关闭" onclick="document.getElementById('ts-quote-bar').classList.add('hidden')">×</button>
        </div>
      `;
    }
  } else if (!audio || !audio.src) {
    showToast('当前记录暂无可回放的音频或逐字稿');
    return;
  }
  showToast(`已定位到 ${tsStr}`);
}

function seekAudio(val) {
  document.getElementById('audio-el').currentTime = parseFloat(val);
}

function skipAudio(delta) {
  const audio = document.getElementById('audio-el');
  audio.currentTime = Math.max(0, audio.currentTime + delta);
}

function cycleSpeed() {
  speedIdx = (speedIdx + 1) % SPEEDS.length;
  const spd = SPEEDS[speedIdx];
  document.getElementById('audio-el').playbackRate = spd;
  document.getElementById('btn-speed').textContent = `${spd}x`;
}

// ---- Local Voiceprint Library (with safe abort & zero-echo pipeline) ----
async function openVoiceprintModal() {
  vpAbortFlag = false;
  document.getElementById('modal-voiceprint').classList.add('open');
  document.getElementById('vp-countdown').textContent = '';
  document.getElementById('vp-meter-bar').style.width = '0%';
  document.getElementById('vp-rec-status').textContent = '点击下方按钮朗读一段自然话语（约 8 秒自动完成）';
  await loadVoiceprints();
}

function closeVoiceprintModal() {
  if (vpRecording) {
    vpAbortFlag = true;
  }
  closeModal('modal-voiceprint');
}

async function loadVoiceprints() {
  try {
    const res = await fetch('/api/voiceprints');
    const data = await res.json();
    const list = data.voiceprints || [];
    const cntEl = document.getElementById('sidebar-vp-count');
    if (cntEl) cntEl.textContent = String(list.length);

    const wrap = document.getElementById('vp-list');
    if (!wrap) return;
    if (!list.length) {
      wrap.innerHTML = '<div style="font-size:12.5px;color:var(--text-muted);padding:12px 0;">暂无已录入声纹，录入后离线转写将自动识别并标出姓名</div>';
      return;
    }
    wrap.innerHTML = list.map(vp => `
      <div class="vp-item">
        <div>
          <div style="font-size:13.5px;font-weight:600;display:flex;align-items:center;gap:6px;">
            <span>🗣️ ${escapeHtml(vp.name)}</span>
            <span class="vp-badge">${vp.sample_duration || 0}s 声纹</span>
          </div>
          <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px;">录入时间：${escapeHtml(vp.created_at || '')}</div>
        </div>
        <button type="button" class="btn danger" style="padding:4px 9px;font-size:12px;" data-vpid="${escapeHtml(vp.id)}" data-vpname="${escapeHtml(vp.name)}" onclick="deleteVoiceprint(this.dataset.vpid, this.dataset.vpname)">删除</button>
      </div>
    `).join('');
  } catch (e) {}
}

async function recordVoiceprintSample() {
  if (vpRecording) return;
  const name = document.getElementById('vp-name').value.trim();
  if (!name) {
    showToast('请先输入声纹对应的姓名或称呼');
    document.getElementById('vp-name').focus();
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast('当前浏览器不支持麦克风录音，可点击「从本地音频导入」', 3500);
    return;
  }

  vpRecording = true;
  vpAbortFlag = false;
  const btn = document.getElementById('btn-vp-rec');
  const statusEl = document.getElementById('vp-rec-status');
  const cdEl = document.getElementById('vp-countdown');
  const meterEl = document.getElementById('vp-meter-bar');
  btn.disabled = true;
  btn.textContent = '录音采集中...';

  let stream = null, audioCtx = null, processor = null, silentGain = null, rafId = null;
  const pcmChunks = [];
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    audioCtx = new AudioCtx();
    const src = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    processor = audioCtx.createScriptProcessor(4096, 1, 1);
    silentGain = audioCtx.createGain();
    silentGain.gain.value = 0;
    processor.onaudioprocess = ev => {
      if (!vpAbortFlag) pcmChunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
    };
    src.connect(analyser);
    src.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(audioCtx.destination);
    const sampleRate = audioCtx.sampleRate || 48000;

    const dataArr = new Uint8Array(analyser.frequencyBinCount);
    const draw = () => {
      if (!vpRecording || vpAbortFlag) return;
      analyser.getByteTimeDomainData(dataArr);
      let peak = 0;
      for (let i = 0; i < dataArr.length; i++) peak = Math.max(peak, Math.abs(dataArr[i] - 128));
      meterEl.style.width = `${Math.min(100, Math.round((peak / 128) * 180))}%`;
      rafId = requestAnimationFrame(draw);
    };
    rafId = requestAnimationFrame(draw);

    statusEl.textContent = '请用正常语速自然朗读，正在采集声纹特征...';
    for (let left = 8; left > 0; left--) {
      if (vpAbortFlag) return;
      cdEl.textContent = `${left}s`;
      await new Promise(r => setTimeout(r, 1000));
    }
    if (vpAbortFlag) return;
    cdEl.textContent = '提取中...';

    const wavBlob = _encodeWav16k(pcmChunks, sampleRate);
    if (!wavBlob || wavBlob.size < 4000) throw new Error('未采集到有效音频');

    const fd = new FormData();
    fd.append('file', wavBlob, 'voiceprint.wav');
    fd.append('name', name);
    const res = await fetch('/api/voiceprints', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '声纹录入失败');

    document.getElementById('vp-name').value = '';
    statusEl.textContent = `✅ 已成功录入「${data.name}」的本地声纹（${data.sample_duration}s）`;
    cdEl.textContent = '';
    showToast(`声纹「${data.name}」已保存`);
    await loadVoiceprints();
  } catch (e) {
    if (!vpAbortFlag) {
      statusEl.textContent = '❌ ' + e.message;
      cdEl.textContent = '';
      showToast('声纹采集失败：' + e.message, 3500);
    }
  } finally {
    vpRecording = false;
    cancelAnimationFrame(rafId);
    meterEl.style.width = '0%';
    try { if (processor) processor.disconnect(); } catch (e) {}
    try { if (silentGain) silentGain.disconnect(); } catch (e) {}
    try { if (audioCtx) audioCtx.close(); } catch (e) {}
    try { if (stream) stream.getTracks().forEach(t => t.stop()); } catch (e) {}
    btn.disabled = false;
    btn.textContent = '🎙️ 录制 8 秒声纹';
  }
}

async function uploadVoiceprintFile(file) {
  if (!file) return;
  const nameInput = document.getElementById('vp-name');
  const name = nameInput.value.trim() || file.name.replace(/\.[^.]+$/, '');
  const statusEl = document.getElementById('vp-rec-status');
  statusEl.textContent = '正在提取本地音频声纹特征...';
  try {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('name', name);
    const res = await fetch('/api/voiceprints', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '导入失败');
    nameInput.value = '';
    statusEl.textContent = `✅ 已成功导入「${data.name}」的本地声纹（${data.sample_duration}s）`;
    showToast(`声纹「${data.name}」已保存`);
    await loadVoiceprints();
  } catch (e) {
    statusEl.textContent = '❌ ' + e.message;
    showToast('导入声纹失败：' + e.message, 3500);
  } finally {
    document.getElementById('vp-file-input').value = '';
  }
}

async function deleteVoiceprint(vpId, vpName) {
  const ok = await uiConfirm({
    title: '删除声纹',
    message: `确定删除「${vpName}」的本地声纹吗？`,
    confirmText: '确认删除',
    danger: true,
  });
  if (!ok) return;
  await fetch(`/api/voiceprints/${vpId}`, { method: 'DELETE' });
  showToast(`已删除声纹「${vpName}」`);
  await loadVoiceprints();
}

// ---- Interactive SVG Mindmap (XMind-Style Bidirectional & Logic Tree) ----
let mmTransform = { x: 40, y: 40, k: 1 };
let mmCollapsed = new Set();
let mmLayoutMode = localStorage.getItem('mw_mm_layout') || 'bidirectional';

const MM_BRANCH_THEMES = [
  { main: '#059669', soft: '#ECFDF5', border: '#6EE7B7', text: '#065F46' }, // Emerald
  { main: '#2563EB', soft: '#EFF6FF', border: '#93C5FD', text: '#1E40AF' }, // Royal Blue
  { main: '#D97706', soft: '#FFFBEB', border: '#FCD34D', text: '#92400E' }, // Warm Amber
  { main: '#7C3AED', soft: '#F5F3FF', border: '#C4B5FD', text: '#5B21B6' }, // Violet
  { main: '#E11D48', soft: '#FFF1F2', border: '#FDA4AF', text: '#9F1239' }, // Rose
  { main: '#0D9488', soft: '#F0FDFA', border: '#5EEAD4', text: '#115E59' }, // Teal
];

function setMmLayout(mode) {
  mmLayoutMode = mode === 'right' ? 'right' : 'bidirectional';
  try { localStorage.setItem('mw_mm_layout', mmLayoutMode); } catch (_) {}
  document.getElementById('btn-mm-layout-bi')?.classList.toggle('active', mmLayoutMode === 'bidirectional');
  document.getElementById('btn-mm-layout-right')?.classList.toggle('active', mmLayoutMode === 'right');
  renderMindmap();
  setTimeout(mmFit, 20);
}

function renderMindmap() {
  const svg = document.getElementById('mindmap-svg');
  if (!svg || !currentMeeting) return;
  const simpBanner = document.getElementById('mm-simplified-banner');
  if (simpBanner) {
    const isSimplified = currentMeeting.mindmap_mode === 'simplified';
    simpBanner.classList.toggle('hidden', !isSimplified);
    const simpText = document.getElementById('mm-simplified-text');
    if (simpText && isSimplified) {
      simpText.textContent = currentMeeting.struct_error
        ? `当前导图为简化版（${currentMeeting.struct_error}），可重新生成完整导图。`
        : '当前思维导图为简化版，可重新生成完整导图。';
    }
  }
  document.getElementById('btn-mm-layout-bi')?.classList.toggle('active', mmLayoutMode === 'bidirectional');
  document.getElementById('btn-mm-layout-right')?.classList.toggle('active', mmLayoutMode === 'right');

  const rootData = currentMeeting.mindmap || { title: currentMeeting.title || '会议导图', children: [] };
  const V_GAP = 14;
  const BRANCH_GAP = 26;
  const H_GAP = 56;

  function wrapLines(str, depth) {
    const text = String(str || '').trim() || '节点';
    const isRoot = depth === 0;
    const isL1 = depth === 1;
    const maxLineW = isRoot ? 240 : (isL1 ? 200 : 220);
    const charW = ch => (/[\u4e00-\u9fff]/.test(ch) ? (isRoot ? 15 : 13.5) : (isRoot ? 8.5 : 7.5));
    const lines = [];
    let cur = '';
    let curW = 0;
    for (const ch of text) {
      const cw = charW(ch);
      if (curW + cw > maxLineW && cur) {
        lines.push(cur);
        if (lines.length >= 2) break;
        cur = ch;
        curW = cw;
      } else {
        cur += ch;
        curW += cw;
      }
    }
    if (cur && lines.length < 2) lines.push(cur);
    if (lines.length === 2 && lines.join('').length < text.length) {
      lines[1] = lines[1].slice(0, -1) + '…';
    }
    const maxW = Math.max(...lines.map(l => {
      let w = 0;
      for (const c of l) w += charW(c);
      return w;
    }));
    const padX = isRoot ? 44 : (isL1 ? 34 : 28);
    const boxW = Math.min(290, Math.max(isRoot ? 120 : 88, Math.ceil(maxW + padX)));
    const boxH = isRoot ? (lines.length > 1 ? 56 : 44) : (lines.length > 1 ? 50 : 36);
    return { lines, boxW, boxH };
  }

  function buildTree(node, depth = 0, path = '0', branchIdx = 0) {
    const safeNode = (node && typeof node === 'object') ? node : { title: String(node || ''), children: [] };
    const id = path;
    const rawTitle = String(safeNode.title || safeNode.name || '');
    const { lines, boxW, boxH } = wrapLines(rawTitle, depth);
    const rawChildren = Array.isArray(safeNode.children) ? safeNode.children : [];
    const collapsed = mmCollapsed.has(id);
    const children = collapsed
      ? []
      : rawChildren.map((ch, i) => buildTree(ch, depth + 1, `${path}.${i}`, depth === 0 ? i : branchIdx));
    const gap = depth === 0 ? BRANCH_GAP : V_GAP;
    const subH = children.length
      ? children.reduce((sum, c) => sum + c.subH, 0) + gap * (children.length - 1)
      : boxH;
    return {
      id, lines, fullTitle: rawTitle, depth, branchIdx,
      w: boxW, h: boxH, subH,
      hasKids: rawChildren.length > 0, kidCount: rawChildren.length,
      collapsed, children, dir: 1,
    };
  }

  const tree = buildTree(rootData);
  const nodes = [];
  const edges = [];

  function layoutSubtree(node, x, yTop, dir) {
    node.dir = dir;
    node.x = dir === 1 ? x : (x - node.w);
    node.y = yTop + (node.subH - node.h) / 2;
    nodes.push(node);
    let curY = yTop;
    for (const ch of node.children) {
      const nextX = dir === 1 ? (node.x + node.w + H_GAP) : (node.x - H_GAP);
      layoutSubtree(ch, nextX, curY, dir);
      edges.push({ from: node, to: ch, dir });
      curY += ch.subH + V_GAP;
    }
  }

  const useBi = mmLayoutMode === 'bidirectional' && tree.children.length >= 2;
  if (useBi) {
    // Balance left and right sides by subtree height
    const rightKids = [];
    const leftKids = [];
    let rH = 0, lH = 0;
    for (const ch of tree.children) {
      if (rH <= lH) {
        rightKids.push(ch);
        rH += ch.subH + BRANCH_GAP;
      } else {
        leftKids.push(ch);
        lH += ch.subH + BRANCH_GAP;
      }
    }
    const totalRH = rightKids.length ? rightKids.reduce((s, c) => s + c.subH, 0) + BRANCH_GAP * (rightKids.length - 1) : tree.h;
    const totalLH = leftKids.length ? leftKids.reduce((s, c) => s + c.subH, 0) + BRANCH_GAP * (leftKids.length - 1) : tree.h;
    const maxH = Math.max(totalRH, totalLH, tree.h);
    tree.x = 0;
    tree.y = (maxH - tree.h) / 2;
    tree.dir = 0;
    nodes.push(tree);

    let ry = (maxH - totalRH) / 2;
    for (const ch of rightKids) {
      layoutSubtree(ch, tree.x + tree.w + H_GAP + 10, ry, 1);
      edges.push({ from: tree, to: ch, dir: 1 });
      ry += ch.subH + BRANCH_GAP;
    }
    let ly = (maxH - totalLH) / 2;
    for (const ch of leftKids) {
      layoutSubtree(ch, tree.x - H_GAP - 10, ly, -1);
      edges.push({ from: tree, to: ch, dir: -1 });
      ly += ch.subH + BRANCH_GAP;
    }
  } else {
    tree.x = 0;
    tree.y = (tree.subH - tree.h) / 2;
    tree.dir = 1;
    nodes.push(tree);
    let curY = 0;
    for (const ch of tree.children) {
      layoutSubtree(ch, tree.x + tree.w + H_GAP + 8, curY, 1);
      edges.push({ from: tree, to: ch, dir: 1 });
      curY += ch.subH + BRANCH_GAP;
    }
  }

  // Normalize coordinates so minX >= 40, minY >= 40
  const minX = Math.min(...nodes.map(n => n.x));
  const minY = Math.min(...nodes.map(n => n.y));
  const shiftX = 48 - minX;
  const shiftY = 40 - minY;
  for (const n of nodes) {
    n.x += shiftX;
    n.y += shiftY;
  }

  const defsSvg = `
    <defs>
      <linearGradient id="mm-root-grad" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#0F172A"/>
        <stop offset="100%" stop-color="#1E293B"/>
      </linearGradient>
      <filter id="mm-shadow" x="-10%" y="-15%" width="120%" height="140%">
        <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.08"/>
      </filter>
    </defs>
  `;

  let edgesSvg = '';
  for (const e of edges) {
    const theme = MM_BRANCH_THEMES[e.to.branchIdx % MM_BRANCH_THEMES.length];
    const x1 = e.dir === 1 ? (e.from.x + e.from.w) : e.from.x;
    const y1 = e.from.y + e.from.h / 2;
    const x2 = e.dir === 1 ? e.to.x : (e.to.x + e.to.w);
    const y2 = e.to.y + e.to.h / 2;
    const cx1 = x1 + (x2 - x1) * 0.45;
    const cx2 = x2 - (x2 - x1) * 0.45;
    const sw = e.to.depth === 1 ? 2.6 : (e.to.depth === 2 ? 2.0 : 1.5);
    const op = e.to.depth === 1 ? 0.8 : 0.55;
    edgesSvg += `<path d="M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}" fill="none" stroke="${theme.main}" stroke-opacity="${op}" stroke-width="${sw}" stroke-linecap="round" />`;
  }

  let nodesSvg = '';
  for (const n of nodes) {
    const theme = MM_BRANCH_THEMES[n.branchIdx % MM_BRANCH_THEMES.length];
    const isRoot = n.depth === 0;
    const isL1 = n.depth === 1;
    const isL2 = n.depth === 2;
    const rx = isRoot ? 14 : (isL1 ? 10 : 8);
    const fill = isRoot ? 'url(#mm-root-grad)' : (isL1 ? theme.soft : '#FFFFFF');
    const stroke = isRoot ? 'none' : (isL1 ? theme.border : '#E2E8F0');
    const strokeW = isRoot ? 0 : (isL1 ? 1.6 : 1.1);
    const textFill = isRoot ? '#FFFFFF' : (isL1 ? theme.text : (isL2 ? '#0F172A' : '#334155'));
    const fontSize = isRoot ? 15 : (isL1 ? 13.5 : 12.8);
    const fontWeight = isRoot ? 700 : (isL1 ? 650 : (isL2 ? 500 : 400));
    const textX = isRoot ? (n.w / 2) : (isL2 ? (n.dir === -1 ? 13 : 16) : 14);
    const anchor = isRoot ? 'middle' : 'start';
    const tspanHtml = n.lines.length > 1
      ? `<tspan x="${textX}" dy="-7">${escapeHtml(n.lines[0])}</tspan><tspan x="${textX}" dy="17">${escapeHtml(n.lines[1])}</tspan>`
      : escapeHtml(n.lines[0]);

    const accentBar = isL2
      ? `<rect x="${n.dir === -1 ? (n.w - 4) : 0}" y="4" width="4" height="${n.h - 8}" rx="2" fill="${theme.main}" />`
      : '';

    const badgeX = n.dir === -1 ? 0 : n.w;
    const badgeHtml = (n.hasKids && !isRoot) ? `
      <circle cx="${badgeX}" cy="${n.h / 2}" r="8" fill="${n.collapsed ? theme.main : '#FFFFFF'}" stroke="${theme.main}" stroke-width="1.5" />
      <text x="${badgeX}" y="${n.h / 2 + 3.5}" text-anchor="middle" fill="${n.collapsed ? '#FFFFFF' : theme.main}" font-size="${n.collapsed ? 9.5 : 11}" font-weight="700">${n.collapsed ? n.kidCount : '−'}</text>
    ` : '';

    nodesSvg += `
      <g class="mm-node" transform="translate(${n.x}, ${n.y})" style="cursor:pointer;" onclick="toggleMmNode('${n.id}')">
        <title>${escapeHtml(n.fullTitle)}</title>
        <rect width="${n.w}" height="${n.h}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${strokeW}" filter="url(#mm-shadow)" />
        ${accentBar}
        <text x="${textX}" y="${n.h / 2 + 5}" text-anchor="${anchor}" fill="${textFill}" font-size="${fontSize}" font-weight="${fontWeight}" font-family="-apple-system, BlinkMacSystemFont, PingFang SC, sans-serif">${tspanHtml}</text>
        ${badgeHtml}
      </g>
    `;
  }

  svg.innerHTML = `${defsSvg}<g id="mm-viewport" transform="translate(${mmTransform.x}, ${mmTransform.y}) scale(${mmTransform.k})">${edgesSvg}${nodesSvg}</g>`;
  const maxX = Math.max(...nodes.map(n => n.x + n.w)) + 48;
  const maxY = Math.max(...nodes.map(n => n.y + n.h)) + 40;
  svg._bbox = { width: maxX, height: maxY };
  _updateMmZoomLabel();
}

function _updateMmZoomLabel() {
  const el = document.getElementById('mm-zoom-label');
  if (el) el.textContent = `${Math.round((mmTransform.k || 1) * 100)}%`;
}

function toggleMmNode(id) {
  if (mmCollapsed.has(id)) mmCollapsed.delete(id);
  else mmCollapsed.add(id);
  renderMindmap();
}

function mmExpandAll() {
  mmCollapsed.clear();
  renderMindmap();
  setTimeout(mmFit, 20);
}

function mmCollapseAll() {
  if (!currentMeeting) return;
  const rootData = currentMeeting.mindmap || { children: [] };
  mmCollapsed.clear();
  const kids = Array.isArray(rootData.children) ? rootData.children : [];
  kids.forEach((ch, i) => {
    if (Array.isArray(ch?.children) && ch.children.length) mmCollapsed.add(`0.${i}`);
  });
  renderMindmap();
  setTimeout(mmFit, 20);
}

function applyMmTransform() {
  const vp = document.getElementById('mm-viewport');
  if (vp) vp.setAttribute('transform', `translate(${mmTransform.x}, ${mmTransform.y}) scale(${mmTransform.k})`);
  _updateMmZoomLabel();
}

function mmZoom(factor) {
  mmTransform.k = Math.min(2.4, Math.max(0.35, mmTransform.k * factor));
  applyMmTransform();
}

function mmFit() {
  const svg = document.getElementById('mindmap-svg');
  if (!svg) return;
  const rect = svg.getBoundingClientRect();
  const bbox = svg._bbox || { width: 800, height: 500 };
  if (!rect.width || !rect.height) return;
  const fitK = Math.min((rect.width - 40) / bbox.width, (rect.height - 40) / bbox.height);
  mmTransform.k = Math.max(0.52, Math.min(1.05, fitK));
  mmTransform.x = (rect.width - bbox.width * mmTransform.k) / 2;
  mmTransform.y = Math.max(16, (rect.height - bbox.height * mmTransform.k) / 2);
  applyMmTransform();
}

function setupMindmapInteraction() {
  const svg = document.getElementById('mindmap-svg');
  let dragging = false, sx = 0, sy = 0, ox = 0, oy = 0;
  svg.addEventListener('mousedown', e => {
    if (e.target.closest('.mm-node')) return;
    dragging = true; sx = e.clientX; sy = e.clientY; ox = mmTransform.x; oy = mmTransform.y;
  });
  window.addEventListener('mousemove', e => {
    if (!dragging) return;
    mmTransform.x = ox + (e.clientX - sx);
    mmTransform.y = oy + (e.clientY - sy);
    applyMmTransform();
  });
  window.addEventListener('mouseup', () => { dragging = false; });
  svg.addEventListener('wheel', e => {
    e.preventDefault();
    mmZoom(e.deltaY < 0 ? 1.08 : 0.92);
  }, { passive: false });
}

function exportMindmapSvg() {
  const svg = document.getElementById('mindmap-svg');
  const blob = new Blob([svg.outerHTML], { type: 'image/svg+xml;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${(currentMeeting?.title || 'mindmap')}.svg`;
  a.click();
}

// ---- Global AI Chat Center ----
let globalChatsList = [];
let activeGlobalChat = null;
let globalChatAbortCtrl = null;

async function showAiChatCenter() {
  pauseAllAudio();
  _hideAllMainViews();
  document.getElementById('view-ai-chat')?.classList.remove('hidden');
  document.getElementById('nav-ai-chat')?.classList.add('active');
  renderSidebarCategories();
  _updateRecordingFloatBanner();
  const chip = document.getElementById('ai-chat-model-chip');
  if (chip) chip.textContent = (appConfig && appConfig.model) ? appConfig.model : '未配置模型';
  await loadGlobalChats();
  if (!activeGlobalChat) {
    if (globalChatsList.length) {
      await openGlobalChat(globalChatsList[0].id);
    } else {
      await createNewGlobalChat(false);
    }
  } else {
    renderGlobalChatView();
  }
}

async function loadGlobalChats() {
  try {
    const res = await fetch('/api/chats');
    if (res.ok) {
      const data = await res.json();
      globalChatsList = data.chats || [];
    }
  } catch (_) {}
  renderGlobalChatHistoryDrawer();
}

function toggleGlobalChatHistory() {
  document.getElementById('ai-chat-history-drawer')?.classList.toggle('hidden');
}

function renderGlobalChatHistoryDrawer() {
  const drawer = document.getElementById('ai-chat-history-drawer');
  const histBtn = document.getElementById('btn-ai-chat-history');
  if (histBtn) {
    histBtn.textContent = globalChatsList.length ? `历史会话 (${globalChatsList.length})` : '历史会话';
  }
  if (!drawer) return;
  if (!globalChatsList.length) {
    drawer.innerHTML = '<span style="font-size:12.5px;color:var(--text-muted);">暂无历史对话</span>';
    return;
  }
  drawer.innerHTML = globalChatsList.map(c => {
    const act = activeGlobalChat && activeGlobalChat.id === c.id;
    return `
      <span class="chat-hist-pill ${act ? 'active' : ''}" onclick="openGlobalChat('${escapeHtml(c.id)}')" ondblclick="event.stopPropagation();renameGlobalChatPrompt('${escapeHtml(c.id)}')">
        <span>${escapeHtml(c.title || '新对话')}</span>
        <button type="button" class="chat-hist-edit-btn" title="重命名会话" onclick="event.stopPropagation();renameGlobalChatPrompt('${escapeHtml(c.id)}')">✎</button>
        <button type="button" class="att-del-btn" title="删除会话" onclick="event.stopPropagation();deleteGlobalChat('${escapeHtml(c.id)}')">×</button>
      </span>
    `;
  }).join('');
}

function focusGlobalChatTitle() {
  const el = document.getElementById('ai-chat-title');
  if (!el) return;
  el.focus();
  el.select();
}

function _syncGlobalChatTitleWidth(el) {
  if (!el) return;
  const txt = String(el.value || el.placeholder || '新对话');
  const approx = Math.min(300, Math.max(96, txt.length * 16 + 24));
  el.style.width = `${approx}px`;
}

async function saveGlobalChatTitle() {
  if (!activeGlobalChat) return;
  const el = document.getElementById('ai-chat-title');
  if (!el) return;
  const nextTitle = (el.value || '').trim().slice(0, 40);
  const prevTitle = (activeGlobalChat.title || '新对话').trim();
  if (!nextTitle) {
    el.value = prevTitle;
    _syncGlobalChatTitleWidth(el);
    return;
  }
  if (nextTitle === prevTitle) {
    _syncGlobalChatTitleWidth(el);
    return;
  }
  try {
    const res = await fetch(`/api/chats/${activeGlobalChat.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: nextTitle }),
    });
    if (!res.ok) throw new Error('保存失败');
    const updated = await res.json();
    activeGlobalChat.title = updated.title || nextTitle;
    el.value = activeGlobalChat.title;
    _syncGlobalChatTitleWidth(el);
    await loadGlobalChats();
    showToast('对话标题已更新');
  } catch (e) {
    el.value = prevTitle;
    _syncGlobalChatTitleWidth(el);
    showToast('更新标题失败：' + e.message);
  }
}

async function renameGlobalChatPrompt(chatId) {
  const target = globalChatsList.find(c => c.id === chatId) || (activeGlobalChat && activeGlobalChat.id === chatId ? activeGlobalChat : null);
  if (!target) return;
  const curTitle = target.title || '新对话';
  const next = await uiPrompt({
    title: '重命名对话',
    label: '请输入新的对话标题',
    value: curTitle,
    placeholder: '输入对话标题（最多 40 字）',
    confirmText: '保存',
  });
  if (!next || !next.trim() || next.trim() === curTitle) return;
  const clean = next.trim().slice(0, 40);
  const res = await fetch(`/api/chats/${chatId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: clean }),
  });
  if (!res.ok) { showToast('重命名失败'); return; }
  const updated = await res.json();
  if (activeGlobalChat && activeGlobalChat.id === chatId) {
    activeGlobalChat.title = updated.title || clean;
    const el = document.getElementById('ai-chat-title');
    if (el) {
      el.value = activeGlobalChat.title;
      _syncGlobalChatTitleWidth(el);
    }
  }
  await loadGlobalChats();
  showToast('对话标题已更新');
}

async function createNewGlobalChat(closeDrawer = true) {
  const res = await fetch('/api/chats', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: '新对话', mounted_ids: [], mounted_categories: [] }),
  });
  if (!res.ok) { showToast('创建会话失败'); return; }
  activeGlobalChat = await res.json();
  if (closeDrawer) document.getElementById('ai-chat-history-drawer')?.classList.add('hidden');
  await loadGlobalChats();
  renderGlobalChatView();
}

async function openGlobalChat(chatId) {
  const res = await fetch(`/api/chats/${chatId}`);
  if (!res.ok) { showToast('加载会话失败'); return; }
  activeGlobalChat = await res.json();
  renderGlobalChatHistoryDrawer();
  renderGlobalChatView();
}

async function deleteGlobalChat(chatId) {
  const ok = await uiConfirm({
    title: '删除对话',
    message: '确定删除这条跨会议对话记录吗？',
    confirmText: '删除',
    danger: true,
  });
  if (!ok) return;
  await fetch(`/api/chats/${chatId}`, { method: 'DELETE' });
  if (activeGlobalChat && activeGlobalChat.id === chatId) activeGlobalChat = null;
  await loadGlobalChats();
  if (!activeGlobalChat) {
    if (globalChatsList.length) await openGlobalChat(globalChatsList[0].id);
    else await createNewGlobalChat(false);
  }
}

function renderGlobalChatView() {
  if (!activeGlobalChat) return;
  const titleEl = document.getElementById('ai-chat-title');
  if (titleEl) {
    titleEl.value = activeGlobalChat.title || '新对话';
    _syncGlobalChatTitleWidth(titleEl);
  }
  renderGlobalMountedTags();
  const box = document.getElementById('ai-chat-messages');
  if (!box) return;
  const msgs = activeGlobalChat.messages || [];
  if (!msgs.length) {
    box.innerHTML = `
      <div class="ai-chat-empty">
        <h3>跨会议 AI 对话中心</h3>
        <p>可点击下方「＋ 挂载文件 / 分组」精准指定多场会议或整个分组；不指定时将自动检索全库最相关记录作答。</p>
        <div class="ai-chat-quick-grid">
          <button type="button" class="quick-chip" onclick="sendGlobalQuickPrompt('请跨会议汇总近期讨论中暴露的所有核心痛点，并按影响程度分类整理成表格。')">跨会议汇总核心痛点</button>
          <button type="button" class="quick-chip" onclick="sendGlobalQuickPrompt('请基于已挂载或近期的会议与纪要，合并生成一份条理清晰的本周工作周报。')">合并生成本周工作周报</button>
          <button type="button" class="quick-chip" onclick="sendGlobalQuickPrompt('请对比分析这几场会议中的关键决策共识与尚未解决的分歧点。')">对比多场会议的决策分歧</button>
          <button type="button" class="quick-chip" onclick="sendGlobalQuickPrompt('请提炼所有记录中未完成的待跟进事项、负责人与时间节点。')">提炼待跟进事项</button>
        </div>
      </div>
    `;
    return;
  }
  box.innerHTML = msgs.map((msg, idx) => {
    if (msg.role === 'user') {
      return `<div class="chat-bubble user">${escapeHtml(msg.content)}</div>`;
    }
    return `
      <div class="chat-bubble assistant">
        <div class="md-content">${renderMarkdown(msg.content)}</div>
        <div class="chat-msg-actions">
          <button type="button" class="seg-action-btn" onclick="copyGlobalChatMsg(${idx})">${svgIcon('copy', 'ui-ico xs')} 复制</button>
        </div>
      </div>
    `;
  }).join('');
  box.scrollTop = box.scrollHeight;
}

async function copyGlobalChatMsg(idx) {
  const msg = (activeGlobalChat?.messages || [])[idx];
  if (!msg || !msg.content) return;
  try {
    await navigator.clipboard.writeText(msg.content);
    showToast('已复制回复内容');
  } catch (_) {}
}

function renderGlobalMountedTags() {
  const wrap = document.getElementById('ai-chat-mounted-tags');
  if (!wrap || !activeGlobalChat) return;
  const cats = activeGlobalChat.mounted_categories || [];
  const ids = activeGlobalChat.mounted_ids || [];
  if (!cats.length && !ids.length) {
    wrap.innerHTML = `<span style="font-size:12px;color:var(--text-muted);">当前：智能检索全库记录（可点击下方「＋ 挂载文件 / 分组」限定范围）</span>`;
    return;
  }
  const catTags = cats.map(c => `
    <span class="mounted-tag">分组：${escapeHtml(c)}<button type="button" onclick="removeMountedItem('cat', '${escapeHtml(c)}')">×</button></span>
  `);
  const idTags = ids.map(id => {
    const m = allMeetingsIndex.find(x => x.id === id);
    const label = m ? m.title : id;
    return `<span class="mounted-tag">${escapeHtml(label.slice(0, 18))}${label.length > 18 ? '…' : ''}<button type="button" onclick="removeMountedItem('id', '${escapeHtml(id)}')">×</button></span>`;
  });
  wrap.innerHTML = catTags.concat(idTags).join('');
}

async function removeMountedItem(kind, val) {
  if (!activeGlobalChat) return;
  if (kind === 'cat') {
    activeGlobalChat.mounted_categories = (activeGlobalChat.mounted_categories || []).filter(c => c !== val);
  } else {
    activeGlobalChat.mounted_ids = (activeGlobalChat.mounted_ids || []).filter(id => id !== val);
  }
  renderGlobalMountedTags();
  await fetch(`/api/chats/${activeGlobalChat.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      mounted_ids: activeGlobalChat.mounted_ids,
      mounted_categories: activeGlobalChat.mounted_categories,
    }),
  });
}

function openMountContextModal() {
  if (!activeGlobalChat) return;
  const selCats = new Set(activeGlobalChat.mounted_categories || []);
  const selIds = new Set(activeGlobalChat.mounted_ids || []);
  const catList = categories.length ? categories : [];

  const renderModalContent = (filterTxt = '') => {
    const q = filterTxt.trim().toLowerCase();
    const catWrap = document.getElementById('mount-cat-pool');
    if (catWrap) {
      catWrap.innerHTML = catList.map(c => `
        <button type="button" class="ui-chip ${selCats.has(c) ? 'active' : ''}" data-cat="${escapeHtml(c)}">${escapeHtml(c)}</button>
      `).join('') || '<span class="ui-dialog-sub">暂无分组</span>';
      catWrap.querySelectorAll('.ui-chip').forEach(btn => {
        btn.onclick = () => {
          const c = btn.dataset.cat;
          if (selCats.has(c)) selCats.delete(c);
          else selCats.add(c);
          renderModalContent(document.getElementById('mount-search-inp')?.value || '');
        };
      });
    }
    const recWrap = document.getElementById('mount-rec-list');
    if (recWrap) {
      const matched = allMeetingsIndex.filter(m => !q || (m.title || '').toLowerCase().includes(q) || (m.category || '').toLowerCase().includes(q));
      recWrap.innerHTML = matched.slice(0, 40).map(m => `
        <label class="merge-option ${selIds.has(m.id) ? 'selected' : ''}" style="display:flex;align-items:center;gap:10px;padding:8px 10px;">
          <input type="checkbox" class="batch-check" ${selIds.has(m.id) ? 'checked' : ''} data-mid="${escapeHtml(m.id)}" />
          <div style="min-width:0;flex:1;">
            <div class="merge-option-title" style="font-size:13px;">${escapeHtml(m.title)}</div>
            <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(m.category)} · ${escapeHtml(m.meeting_date || '')}</div>
          </div>
        </label>
      `).join('') || '<div style="padding:18px;text-align:center;color:var(--text-muted);font-size:12.5px;">无匹配记录</div>';
      recWrap.querySelectorAll('input[type="checkbox"]').forEach(chk => {
        chk.onchange = () => {
          const id = chk.dataset.mid;
          if (chk.checked) selIds.add(id);
          else selIds.delete(id);
          chk.closest('label')?.classList.toggle('selected', chk.checked);
        };
      });
    }
  };

  _openUiDialog({
    title: '挂载会议 / 分组上下文',
    bodyHtml: `
      <div class="ui-dialog-sub">可整组勾选或挑选多条记录，AI 将聚焦这些资料回答：</div>
      <div class="ui-chip-pool" id="mount-cat-pool" style="max-height:110px;"></div>
      <input id="mount-search-inp" class="cfg-input" placeholder="搜索会议或文档标题..." style="margin-bottom:8px;" />
      <div id="mount-rec-list" class="merge-list" style="max-height:220px;overflow-y:auto;"></div>
    `,
    footerHtml: `
      <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
      <button type="button" class="cfg-btn-save" id="mount-save-btn">确认挂载</button>
    `,
    onOpen: () => {
      renderModalContent('');
      const inp = document.getElementById('mount-search-inp');
      if (inp) inp.oninput = () => renderModalContent(inp.value);
      const saveBtn = document.getElementById('mount-save-btn');
      if (saveBtn) {
        saveBtn.onclick = async () => {
          activeGlobalChat.mounted_categories = Array.from(selCats);
          activeGlobalChat.mounted_ids = Array.from(selIds);
          renderGlobalMountedTags();
          closeUiDialog(true);
          await fetch(`/api/chats/${activeGlobalChat.id}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              mounted_ids: activeGlobalChat.mounted_ids,
              mounted_categories: activeGlobalChat.mounted_categories,
            }),
          });
          showToast('已更新对话挂载范围');
        };
      }
    },
  });
}

function sendGlobalQuickPrompt(txt) {
  const inp = document.getElementById('ai-chat-input');
  if (!inp) return;
  inp.value = txt;
  sendGlobalChat();
}

async function sendGlobalChat() {
  const sendBtn = document.getElementById('btn-ai-chat-send');
  if (globalChatAbortCtrl) {
    globalChatAbortCtrl.abort();
    globalChatAbortCtrl = null;
    if (sendBtn) sendBtn.textContent = '发送 ↑';
    return;
  }
  const inp = document.getElementById('ai-chat-input');
  const q = inp ? inp.value.trim() : '';
  if (!q || !activeGlobalChat) return;
  inp.value = '';

  const box = document.getElementById('ai-chat-messages');
  box.querySelector('.ai-chat-empty')?.remove();
  box.innerHTML += `<div class="chat-bubble user">${escapeHtml(q)}</div>`;
  const loadId = 'gchat-load-' + Date.now();
  box.innerHTML += `<div class="chat-bubble assistant" id="${loadId}"><div class="md-content"><span class="chat-streaming-cursor">正在检索并思考...</span></div></div>`;
  box.scrollTop = box.scrollHeight;

  globalChatAbortCtrl = new AbortController();
  if (sendBtn) sendBtn.textContent = '■ 停止';
  let acc = '';
  let doneChat = null;
  try {
    const res = await fetch(`/api/chats/${activeGlobalChat.id}/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question: q,
        mounted_ids: activeGlobalChat.mounted_ids || [],
        mounted_categories: activeGlobalChat.mounted_categories || [],
      }),
      signal: globalChatAbortCtrl.signal,
    });
    if (!res.ok) {
      let msg = '请求失败';
      try { msg = (await res.json()).detail || msg; } catch (_) {}
      throw new Error(msg);
    }
    const ld = document.getElementById(loadId);
    const mdWrap = ld ? ld.querySelector('.md-content') : null;
    await _readSseStream(res, {
      onDelta: (chunk) => {
        acc += chunk;
        if (mdWrap) {
          mdWrap.innerHTML = renderMarkdown(acc) + '<span class="chat-typing-dot"></span>';
          box.scrollTop = box.scrollHeight;
        }
      },
      onDone: (evt) => { doneChat = evt.chat || null; },
    });
    if (doneChat) {
      activeGlobalChat = doneChat;
      await loadGlobalChats();
    } else if (acc.trim()) {
      activeGlobalChat.messages = [...(activeGlobalChat.messages || []), { role: 'user', content: q }, { role: 'assistant', content: acc.trim() }];
    }
    renderGlobalChatView();
  } catch (e) {
    if (e.name === 'AbortError') {
      if (acc.trim()) {
        activeGlobalChat.messages = [...(activeGlobalChat.messages || []), { role: 'user', content: q }, { role: 'assistant', content: acc.trim() }];
        renderGlobalChatView();
      } else {
        document.getElementById(loadId)?.remove();
      }
      showToast('已停止回复');
    } else {
      const ld = document.getElementById(loadId);
      if (ld) ld.textContent = '❌ ' + e.message;
    }
  } finally {
    globalChatAbortCtrl = null;
    if (sendBtn) sendBtn.textContent = '发送 ↑';
  }
}

// ---- Stage 2 (P1): Live Assist (Insight & Q&A) + Cmd+V Note Images & VLM ----
let liveAssistAbortCtrl = null;
let recPendingImages = [];

function switchRecRightTab(mode, tab) {
  const isNotes = tab === 'notes';
  document.getElementById(`rtab-${mode}-notes`)?.classList.toggle('active', isNotes);
  document.getElementById(`rtab-${mode}-assist`)?.classList.toggle('active', !isNotes);
  document.getElementById(`rbody-${mode}-notes`)?.classList.toggle('hidden', !isNotes);
  document.getElementById(`rbody-${mode}-assist`)?.classList.toggle('hidden', isNotes);
  const pillBar = document.getElementById(`rbar-${mode}-notes`);
  if (pillBar) pillBar.classList.toggle('hidden', !isNotes);
}

function _getLiveTranscriptAndNotes(mode) {
  if (mode === 'mac') {
    const txt = (macLiveSegments || []).map(s => `[${formatTs(s.start)}] ${s.text}`).join('\n');
    const notes = (document.getElementById('mac-live-notes')?.value || '').trim();
    return { transcript: txt, notes };
  }
  const txt = (recState.liveSegments || []).map(s => `[${formatTs(s.start)}] ${s.text}`).join('\n');
  const notes = (document.getElementById('rec-live-notes')?.value || '').trim();
  return { transcript: txt, notes };
}

async function runLiveInsight(mode) {
  const btn = document.getElementById(`btn-insight-${mode}`);
  const box = document.getElementById(`assist-stream-${mode}`);
  if (!box) return;
  if (liveAssistAbortCtrl) {
    liveAssistAbortCtrl.abort();
    liveAssistAbortCtrl = null;
    if (btn) btn.textContent = '✨ 一键实时洞察（提炼追问方向与风险）';
    return;
  }
  const { transcript, notes } = _getLiveTranscriptAndNotes(mode);
  if (!transcript && !notes) {
    showToast('请先开始录音并说出几句话，或先记录少量笔记');
    return;
  }
  box.querySelector('.rec-assist-empty')?.remove();
  const card = document.createElement('div');
  card.className = 'rec-assist-card md-content';
  card.innerHTML = '<span class="chat-streaming-cursor">正在提炼实时追问与风险提示...</span>';
  box.appendChild(card);
  box.scrollTop = box.scrollHeight;

  liveAssistAbortCtrl = new AbortController();
  if (btn) btn.textContent = '■ 停止生成';
  let acc = '';
  try {
    const res = await fetch('/api/live-assist/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ transcript, notes, mode: 'insight' }),
      signal: liveAssistAbortCtrl.signal,
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || '请求失败');
    await _readSseStream(res, {
      onDelta: (chunk) => {
        acc += chunk;
        card.innerHTML = renderMarkdown(acc) + '<span class="chat-typing-dot"></span>';
        box.scrollTop = box.scrollHeight;
      },
      onDone: () => {
        card.innerHTML = renderMarkdown(acc);
      },
    });
  } catch (e) {
    if (e.name === 'AbortError') {
      card.innerHTML = acc ? renderMarkdown(acc) : '<span style="color:var(--text-muted);">已停止</span>';
    } else {
      card.textContent = '❌ ' + e.message;
    }
  } finally {
    liveAssistAbortCtrl = null;
    if (btn) btn.textContent = '✨ 一键实时洞察（提炼追问方向与风险）';
  }
}

async function sendLiveAssistQa(mode) {
  const btn = document.getElementById(`btn-assist-send-${mode}`);
  const inp = document.getElementById(`assist-input-${mode}`);
  const box = document.getElementById(`assist-stream-${mode}`);
  if (!box || !inp) return;
  if (liveAssistAbortCtrl) {
    liveAssistAbortCtrl.abort();
    liveAssistAbortCtrl = null;
    if (btn) btn.textContent = '问';
    return;
  }
  const q = inp.value.trim();
  if (!q) return;
  const { transcript, notes } = _getLiveTranscriptAndNotes(mode);
  if (!transcript && !notes) {
    showToast('当前尚无实时转写或笔记可供核对');
    return;
  }
  inp.value = '';
  box.querySelector('.rec-assist-empty')?.remove();
  const qEl = document.createElement('div');
  qEl.className = 'chat-bubble user';
  qEl.style.alignSelf = 'flex-end';
  qEl.textContent = q;
  box.appendChild(qEl);

  const card = document.createElement('div');
  card.className = 'rec-assist-card md-content';
  card.innerHTML = '<span class="chat-streaming-cursor">核对中...</span>';
  box.appendChild(card);
  box.scrollTop = box.scrollHeight;

  liveAssistAbortCtrl = new AbortController();
  if (btn) btn.textContent = '停';
  let acc = '';
  try {
    const res = await fetch('/api/live-assist/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ transcript, notes, question: q, mode: 'qa' }),
      signal: liveAssistAbortCtrl.signal,
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || '请求失败');
    await _readSseStream(res, {
      onDelta: (chunk) => {
        acc += chunk;
        card.innerHTML = renderMarkdown(acc) + '<span class="chat-typing-dot"></span>';
        box.scrollTop = box.scrollHeight;
      },
      onDone: () => {
        card.innerHTML = renderMarkdown(acc);
      },
    });
  } catch (e) {
    if (e.name === 'AbortError') {
      card.innerHTML = acc ? renderMarkdown(acc) : '<span style="color:var(--text-muted);">已停止</span>';
    } else {
      card.textContent = '❌ ' + e.message;
    }
  } finally {
    liveAssistAbortCtrl = null;
    if (btn) btn.textContent = '问';
  }
}

function _setupNoteImagePasteHandlers() {
  const bindTarget = (elId, targetType) => {
    const el = document.getElementById(elId);
    if (!el) return;
    el.addEventListener('paste', async (e) => {
      const items = Array.from(e.clipboardData?.items || []);
      const imgItem = items.find(it => it.type && it.type.startsWith('image/'));
      if (!imgItem) return;
      e.preventDefault();
      const file = imgItem.getAsFile();
      if (file) await _handleNoteImageFile(file, targetType);
    });
    el.addEventListener('dragover', (e) => { e.preventDefault(); });
    el.addEventListener('drop', async (e) => {
      const files = Array.from(e.dataTransfer?.files || []).filter(f => f.type && f.type.startsWith('image/'));
      if (!files.length) return;
      e.preventDefault();
      for (const f of files) await _handleNoteImageFile(f, targetType);
    });
  };
  bindTarget('rec-live-notes', 'builtin');
  bindTarget('mac-live-notes', 'mac');
  bindTarget('notes-textarea', 'detail');
}

async function _handleNoteImageFile(file, targetType) {
  if (targetType === 'detail') {
    if (!currentMeeting) return;
    const audio = document.getElementById('audio-el');
    const ts = audio && audio.currentTime ? audio.currentTime : 0;
    const fd = new FormData();
    fd.append('file', file, file.name || 'paste.png');
    fd.append('timestamp', String(ts));
    fd.append('analyze_vlm', 'true');
    showToast('正在上传截图并调用 glm-4v-flash 提取要点...');
    const res = await fetch(`/api/meetings/${currentMeeting.id}/images`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) { showToast(data.detail || '上传失败'); return; }
    currentMeeting = data.meeting || currentMeeting;
    renderDetailNoteImages();
    showToast(data.image?.caption ? '截图已保存并完成 AI 识图' : '截图已保存到本场笔记');
    return;
  }

  let ts = 0;
  if (targetType === 'builtin' && recState.recording) {
    ts = Math.floor((Date.now() - recState.startTime - recState.pausedMs) / 1000);
  } else if (targetType === 'mac') {
    const timerTxt = document.getElementById('mac-rec-timer')?.textContent || '00:00:00';
    const ps = timerTxt.split(':').map(Number);
    if (ps.length === 3 && !ps.some(Number.isNaN)) ts = ps[0] * 3600 + ps[1] * 60 + ps[2];
  }
  const previewUrl = URL.createObjectURL(file);
  recPendingImages.push({ file, previewUrl, timestamp: Math.max(0, ts), targetType });
  _renderPendingRecImages();
  showToast('已暂存贴图，录音保存时将自动归档并 AI 识图');
}

function _renderPendingRecImages() {
  ['builtin', 'mac'].forEach(mode => {
    const wrap = document.getElementById(mode === 'mac' ? 'mac-notes-images' : 'rec-notes-images');
    if (!wrap) return;
    if (!recPendingImages.length) {
      wrap.classList.add('hidden');
      wrap.innerHTML = '';
      return;
    }
    wrap.classList.remove('hidden');
    wrap.innerHTML = recPendingImages.map((item, idx) => `
      <div class="note-img-thumb" onclick="openImageLightbox('${item.previewUrl}', '暂存贴图 [${formatTs(item.timestamp)}]', '录音保存后将自动调用 glm-4v-flash 提取图中要点')">
        <img src="${item.previewUrl}" alt="贴图" />
        <span class="note-img-ts">${formatTs(item.timestamp)}</span>
        <button type="button" class="note-img-del" onclick="event.stopPropagation();removePendingRecImage(${idx})">×</button>
      </div>
    `).join('');
  });
}

function removePendingRecImage(idx) {
  recPendingImages.splice(idx, 1);
  _renderPendingRecImages();
}

async function _flushPendingRecImages(meetingId) {
  if (!recPendingImages.length || !meetingId) return;
  const items = [...recPendingImages];
  recPendingImages = [];
  _renderPendingRecImages();
  for (const item of items) {
    try {
      const fd = new FormData();
      fd.append('file', item.file, item.file.name || 'paste.png');
      fd.append('timestamp', String(item.timestamp || 0));
      fd.append('analyze_vlm', 'true');
      fd.append('async_vlm', 'true');
      await fetch(`/api/meetings/${meetingId}/images`, { method: 'POST', body: fd });
    } catch (_) {}
  }
}

function renderDetailNoteImages() {
  const wrap = document.getElementById('detail-notes-images');
  if (!wrap || !currentMeeting) return;
  const imgs = currentMeeting.images || [];
  if (!imgs.length) {
    wrap.classList.add('hidden');
    wrap.innerHTML = '';
    return;
  }
  wrap.classList.remove('hidden');
  wrap.innerHTML = imgs.map(im => {
    const url = `/api/meetings/${encodeURIComponent(currentMeeting.id)}/images/${encodeURIComponent(im.name)}`;
    const tsLabel = formatTs(Number(im.timestamp || 0));
    return `
      <div class="note-img-thumb" data-url="${escapeHtml(url)}" data-title="贴图 [${escapeHtml(tsLabel)}]" data-cap="${escapeHtml(im.caption || '')}" onclick="openImageLightbox(this.dataset.url, this.dataset.title, this.dataset.cap)">
        <img src="${url}" alt="笔记贴图" />
        <span class="note-img-ts">${tsLabel}</span>
        <button type="button" class="note-img-del" title="删除图片" onclick="event.stopPropagation();deleteNoteImage('${escapeHtml(im.name)}')">×</button>
      </div>
    `;
  }).join('');
}

async function deleteNoteImage(filename) {
  if (!currentMeeting) return;
  const ok = await uiConfirm({
    title: '删除笔记贴图',
    message: '确定删除这张笔记截图吗？',
    confirmText: '删除',
    danger: true,
  });
  if (!ok) return;
  const res = await fetch(`/api/meetings/${currentMeeting.id}/images/${encodeURIComponent(filename)}`, { method: 'DELETE' });
  if (!res.ok) { showToast('删除失败'); return; }
  const data = await res.json();
  currentMeeting = data.meeting || currentMeeting;
  renderDetailNoteImages();
  showToast('已删除贴图');
}

function openImageLightbox(url, title, caption) {
  document.getElementById('lightbox-title').textContent = title || '笔记贴图预览';
  document.getElementById('lightbox-img').src = url;
  const capEl = document.getElementById('lightbox-caption');
  if (capEl) {
    if (caption && caption.trim()) {
      capEl.textContent = 'AI 识图要点：' + caption;
      capEl.classList.remove('hidden');
    } else {
      capEl.classList.add('hidden');
      capEl.textContent = '';
    }
  }
  document.getElementById('modal-lightbox')?.classList.add('open');
}

// ---- Stage 3 (P2): Home AI One-Click Organize ----
async function openAiOrganizeModal() {
  const btn = document.getElementById('btn-ai-organize');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 扫描中...'; }
  try {
    const res = await fetch('/api/meetings/ai-organize/preview', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '扫描失败');
    const items = data.suggestions || [];
    if (!items.length) {
      showToast('所有记录均已规范命名与归类，无需整理');
      return;
    }
    const catPool = categories.length ? categories : ['调研访谈', '项目例会', '工作总结'];
    const dlgModal = document.querySelector('#modal-ui-dialog .ui-dialog-modal');
    if (dlgModal) dlgModal.style.width = '720px';

    _openUiDialog({
      title: `AI 智能整理建议（共 ${items.length} 条待归档）`,
      bodyHtml: `
        <div class="ui-dialog-sub">已扫描出文件名标题、未分类或无标签的记录，勾选并可微调后一键归档：</div>
        <div class="org-list" id="ai-organize-list">
          ${items.map((it, i) => `
            <div class="org-row" data-idx="${i}" data-mid="${escapeHtml(it.id)}">
              <input type="checkbox" class="batch-check org-chk" checked style="margin-top:6px;" />
              <div class="org-row-body">
                <div class="org-meta-old">原记录：${escapeHtml(it.current_title)} · 原分组：${escapeHtml(it.current_category)} · ${escapeHtml(it.reason || '')}</div>
                <div class="org-fields">
                  <input class="cfg-input org-title" style="flex:2;min-width:200px;" value="${escapeHtml(it.suggested_title || it.current_title)}" />
                  <select class="cfg-select-native org-cat" style="width:140px;padding:6px 10px;font-size:12.5px;">
                    ${catPool.map(c => `<option value="${escapeHtml(c)}" ${c === it.suggested_category ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
                  </select>
                  <input class="cfg-input org-tags" style="flex:1;min-width:130px;" value="${escapeHtml((it.suggested_tags || []).join(', '))}" placeholder="标签逗号分隔" />
                </div>
              </div>
            </div>
          `).join('')}
        </div>
      `,
      footerHtml: `
        <button type="button" class="cfg-btn-cancel" onclick="closeUiDialog(null)">取消</button>
        <button type="button" class="cfg-btn-save" id="btn-apply-organize">确认应用归档</button>
      `,
      onOpen: () => {
        const applyBtn = document.getElementById('btn-apply-organize');
        if (applyBtn) {
          applyBtn.onclick = async () => {
            const payload = [];
            document.querySelectorAll('#ai-organize-list .org-row').forEach(row => {
              if (!row.querySelector('.org-chk')?.checked) return;
              const title = row.querySelector('.org-title')?.value.trim();
              const category = row.querySelector('.org-cat')?.value;
              const tagsRaw = row.querySelector('.org-tags')?.value || '';
              const tags = tagsRaw.split(/[,，\s]+/).map(s => s.trim()).filter(Boolean);
              payload.push({ id: row.dataset.mid, title, category, tags });
            });
            if (!payload.length) { showToast('请至少勾选一条记录'); return; }
            applyBtn.disabled = true;
            applyBtn.textContent = '归档中...';
            const r2 = await fetch('/api/meetings/ai-organize/apply', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ items: payload }),
            });
            const d2 = await r2.json();
            closeUiDialog(true);
            await loadMeetings();
            showToast(`已成功整理归档 ${d2.updated_count || payload.length} 条记录`);
          };
        }
      },
    }).finally(() => {
      if (dlgModal) dlgModal.style.width = '';
    });
  } catch (e) {
    showToast('AI 整理失败：' + e.message, 3600);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '✨ AI 整理'; }
  }
}

function exportFullBackup() {
  showToast('正在打包全库数据，请稍候...', 3500);
  const a = document.createElement('a');
  a.href = '/api/backup/export';
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---- Desktop Shell Bridge (Tauri v2 Auto-Update & Data Directory) ----
function _isDesktopApp() {
  return Boolean(window.__TAURI_INTERNALS__ && typeof window.__TAURI_INTERNALS__.invoke === 'function');
}

async function _tauriInvoke(cmd, args = {}) {
  if (!_isDesktopApp()) throw new Error('当前非桌面客户端环境');
  return await window.__TAURI_INTERNALS__.invoke(cmd, args);
}

let _currentAppVersion = '1.0.3';
let _latestUpdateInfo = null;

function _renderSidebarVersion(ver, updateInfo) {
  if (ver) _currentAppVersion = ver;
  const sideText = document.getElementById('sidebar-version-text');
  const cfgText = document.getElementById('desktop-app-version');
  const sideBtn = document.getElementById('sidebar-version-btn');
  const pill = document.getElementById('sidebar-update-pill');
  if (sideText) sideText.textContent = `v${_currentAppVersion}`;
  if (cfgText) cfgText.textContent = `v${_currentAppVersion}`;
  const hasUpd = Boolean(updateInfo && updateInfo.has_update);
  if (pill) {
    if (hasUpd) {
      pill.textContent = updateInfo.latest_version ? `新版本 v${updateInfo.latest_version}` : '有新版本';
      pill.classList.remove('hidden');
    } else {
      pill.classList.add('hidden');
    }
  }
  if (sideBtn) {
    sideBtn.classList.toggle('has-update', hasUpd);
    sideBtn.title = hasUpd
      ? `发现新版本 v${updateInfo.latest_version || ''}，点击查看并一键更新`
      : `当前版本 v${_currentAppVersion}，点击检查更新`;
  }
}

function onSidebarVersionClick() {
  if (_latestUpdateInfo && _latestUpdateInfo.has_update) {
    const banner = document.getElementById('desktop-update-banner');
    if (banner) banner.classList.remove('hidden');
    return;
  }
  checkDesktopUpdate(true);
}

async function _initDesktopTauriBridge() {
  const isDesktop = _isDesktopApp();
  const ctrlBox = document.getElementById('desktop-app-controls');
  if (ctrlBox) ctrlBox.classList.remove('hidden');
  const openDirBtn = document.getElementById('btn-open-desktop-data-dir');
  if (openDirBtn) openDirBtn.classList.toggle('hidden', !isDesktop);
  const sideRestartBtn = document.getElementById('btn-sidebar-restart');
  if (sideRestartBtn) sideRestartBtn.classList.toggle('hidden', isDesktop);
  const cfgRestartBtn = document.getElementById('btn-safe-restart');
  if (cfgRestartBtn) cfgRestartBtn.classList.toggle('hidden', isDesktop);
  const labelEl = document.getElementById('app-update-section-label');
  if (labelEl) labelEl.textContent = isDesktop ? '客户端版本与数据目录' : '网页版版本与在线更新';

  try {
    const res = await fetch('/api/app/info', { cache: 'no-store' });
    if (res.ok) {
      const info = await res.json();
      if (info.version) _renderSidebarVersion(info.version, _latestUpdateInfo);
    }
  } catch (_) {}

  if (isDesktop) {
    setTimeout(() => { checkDesktopUpdate(false); }, 4000);
  } else {
    // 网页版：启动不阻塞，加载后后台静默检查更新（后端严格 3 秒超时兜底）
    setTimeout(() => { checkDesktopUpdate(false); }, 2500);
  }
}

async function openDesktopDataDir() {
  try {
    await _tauriInvoke('open_user_data_dir');
  } catch (e) {
    showToast('无法打开数据目录：' + e.message, 3200);
  }
}

async function checkDesktopUpdate(manual = false) {
  const btn = document.getElementById('btn-check-update');
  const sideBtn = document.getElementById('sidebar-version-btn');
  if (manual && btn) { btn.disabled = true; btn.textContent = '检查中...'; }
  if (manual && sideBtn) { sideBtn.disabled = true; }
  try {
    if (_isDesktopApp()) {
      const res = await _tauriInvoke('check_app_update');
      if (res && res.available) {
        _latestUpdateInfo = { has_update: true, latest_version: res.version || '', notes: res.notes || '' };
        _renderSidebarVersion(_currentAppVersion, _latestUpdateInfo);
        const banner = document.getElementById('desktop-update-banner');
        const titleEl = document.getElementById('desktop-update-title');
        const notesEl = document.getElementById('desktop-update-notes');
        if (titleEl) titleEl.textContent = `发现新版本 v${res.version || ''}`;
        if (notesEl) {
          notesEl.textContent = res.notes
            ? `${res.notes}（你的本地会议与文档数据不会受影响）`
            : '包含功能优化与问题修复，你的本地会议、文档与配置数据不会受影响。';
        }
        if (banner) banner.classList.remove('hidden');
        if (manual) closeModal('modal-config');
      } else if (manual) {
        _latestUpdateInfo = { has_update: false };
        _renderSidebarVersion(_currentAppVersion, _latestUpdateInfo);
        showToast(`当前已是最新版本（v${_currentAppVersion}）`);
      }
      return;
    }

    // 网页版后台静默检查（3 秒超时兜底，离线不打扰）
    const resp = await fetch('/api/web-update/check', { cache: 'no-store' });
    if (!resp.ok) {
      if (manual) showToast('检查更新失败，请稍后重试', 3000);
      return;
    }
    const data = await resp.json();
    if (data.current_version) _currentAppVersion = data.current_version;
    if (!data.reachable) {
      _renderSidebarVersion(_currentAppVersion, _latestUpdateInfo);
      if (manual) showToast('暂未连接到更新源，继续使用本机当前版本即可', 3200);
      return;
    }
    if (data.has_update) {
      _latestUpdateInfo = {
        has_update: true,
        latest_version: data.latest_version || '',
        notes: data.notes || '',
        auto_restart: Boolean(data.auto_restart),
      };
      _renderSidebarVersion(_currentAppVersion, _latestUpdateInfo);
      const banner = document.getElementById('desktop-update-banner');
      const titleEl = document.getElementById('desktop-update-title');
      const notesEl = document.getElementById('desktop-update-notes');
      const applyBtn = document.getElementById('btn-install-update');
      if (titleEl) titleEl.textContent = `发现新版本 v${data.latest_version || ''}`;
      if (notesEl) {
        notesEl.textContent = data.notes
          ? `${data.notes}（仅更新程序代码，你的本地会议、文档与配置数据不会受影响）`
          : '仅更新程序代码，你的本地会议、文档与配置数据不会受影响。';
      }
      if (applyBtn) {
        applyBtn.disabled = false;
        applyBtn.textContent = data.auto_restart ? '一键更新并重启' : '一键更新';
      }
      if (banner) banner.classList.remove('hidden');
      if (manual) closeModal('modal-config');
    } else {
      _latestUpdateInfo = { has_update: false };
      _renderSidebarVersion(_currentAppVersion, _latestUpdateInfo);
      if (manual) showToast(`当前已是最新版本（v${data.current_version || _currentAppVersion}）`);
    }
  } catch (e) {
    if (manual) showToast('检查更新失败：' + e.message, 3500);
  } finally {
    if (manual && btn) { btn.disabled = false; btn.textContent = '检查更新'; }
    if (manual && sideBtn) { sideBtn.disabled = false; }
  }
}

function _waitForWebServerAndReload() {
  setTimeout(() => {
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts += 1;
      try {
        const r = await fetch('/api/health', { cache: 'no-store' });
        if (r.ok) {
          clearInterval(timer);
          window.location.reload();
        }
      } catch (_) {
        if (attempts >= 35) {
          clearInterval(timer);
          showToast('服务重启耗时较长，请手动刷新页面或重新打开启动脚本', 5000);
        }
      }
    }, 900);
  }, 1300);
}

async function restartLocalServer() {
  if (_isDesktopApp()) {
    showToast('桌面客户端请直接关闭后重新打开', 3000);
    return;
  }
  const isRecording = Boolean((typeof recState !== 'undefined' && recState.recording) || (typeof macRecActive !== 'undefined' && macRecActive));
  const ok = await uiConfirm({
    title: isRecording ? '当前正在录音，确定重启？' : '安全重启本地服务',
    message: isRecording
      ? '检测到正在录音，此时重启会中断本次未保存的录音。建议先结束并保存录音后再重启，是否仍要立即重启？'
      : '将安全重启本地后台服务，你的会议记录、逐字稿与配置均不会受影响，几秒后页面会自动刷新。',
    confirmText: isRecording ? '仍要重启' : '立即安全重启',
    danger: isRecording,
  });
  if (!ok) return;

  const sideBtn = document.getElementById('btn-sidebar-restart');
  const cfgBtn = document.getElementById('btn-safe-restart');
  if (sideBtn) sideBtn.disabled = true;
  if (cfgBtn) { cfgBtn.disabled = true; cfgBtn.textContent = '重启中...'; }
  closeModal('modal-config');
  showToast('正在安全重启本地服务，页面将在几秒内自动刷新...', 5000);
  try {
    const res = await fetch('/api/app/restart', { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      throw new Error(data.detail || '重启请求失败');
    }
    _waitForWebServerAndReload();
  } catch (e) {
    showToast('安全重启失败：' + e.message, 4000);
    if (sideBtn) sideBtn.disabled = false;
    if (cfgBtn) { cfgBtn.disabled = false; cfgBtn.textContent = '安全重启'; }
  }
}

async function runSystemDiagnostics(manual = false) {
  const grid = document.getElementById('sys-diag-grid');
  const btn = document.getElementById('btn-run-diag');
  if (!grid) return;
  if (manual && btn) { btn.disabled = true; btn.textContent = '体检中...'; }
  try {
    const res = await fetch('/api/system/diagnostics');
    if (!res.ok) throw new Error('体检接口返回异常');
    const data = await res.json();
    const checks = data.checks || {};
    const rows = [
      {
        status: 'ok',
        name: `当前版本 v${data.version || '1.0.3'}`,
        detail: `${data.supervisor_managed ? '守护托管运行' : '独立运行'} · ${data.meeting_count || 0} 条记录 · ${data.pending_todos || 0} 条待办`,
      },
    ];
    Object.entries(checks).forEach(([k, item]) => {
      if (!item) return;
      const dot = item.ok ? 'ok' : (k === 'system_speech' || k === 'updater' ? 'warn' : 'err');
      rows.push({ status: dot, name: item.label || k, detail: item.detail || '' });
    });
    grid.innerHTML = rows.map(r => `
      <div class="sys-diag-item">
        <span class="diag-dot ${r.status}"></span>
        <div style="min-width:0;flex:1;">
          <div class="sys-diag-name">${escapeHtml(r.name)}</div>
          <div class="sys-diag-detail">${escapeHtml(r.detail)}</div>
        </div>
      </div>
    `).join('');
    if (manual) showToast('已完成本机运行状态自检');
  } catch (e) {
    grid.innerHTML = `<div style="font-size:12px;color:#DC2626;">自检失败：${escapeHtml(e.message)}</div>`;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '↻ 立即体检'; }
  }
}

async function shutdownLocalServer() {
  if (_isDesktopApp()) {
    showToast('桌面客户端请直接关闭应用窗口');
    return;
  }
  const isRecording = Boolean((typeof recState !== 'undefined' && recState.recording) || (typeof macRecActive !== 'undefined' && macRecActive));
  const ok = await uiConfirm({
    title: isRecording ? '当前正在录音，确定退出服务？' : '安全退出后台服务',
    message: isRecording
      ? '检测到正在录音，此时退出将中断并丢失尚未保存的录音。建议先结束并保存录音后再退出！'
      : '将安全关闭本地后台服务并释放端口（会议与配置已自动保存），之后请直接关闭当前工作台窗口。',
    confirmText: isRecording ? '强制退出服务' : '安全退出',
    danger: true,
  });
  if (!ok) return;

  try {
    const res = await fetch(`/api/app/shutdown?force=${isRecording ? 'true' : 'false'}`, { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '退出失败');
    closeModal('modal-config');
    showToast(data.message || '后台服务已安全退出，现在可以关闭窗口', 8000);
  } catch (e) {
    showToast('安全退出失败：' + e.message, 4000);
  }
}

async function installDesktopUpdate() {
  const btn = document.getElementById('btn-install-update');
  if (btn) { btn.disabled = true; btn.textContent = '正在下载更新...'; }
  try {
    if (_isDesktopApp()) {
      await _tauriInvoke('install_app_update');
      return;
    }
    const res = await fetch('/api/web-update/apply', { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      throw new Error(data.detail || '更新失败');
    }
    const notesEl = document.getElementById('desktop-update-notes');
    if (data.restarting) {
      if (btn) btn.textContent = '正在自动重启...';
      if (notesEl) notesEl.textContent = '新版本代码已应用，正在自动重启服务并刷新页面...';
      _waitForWebServerAndReload();
    } else {
      if (btn) btn.textContent = '已完成';
      if (notesEl) notesEl.textContent = data.message || '更新完成，重新运行启动脚本即可生效。';
      showToast(data.message || '更新完成，请重新启动服务生效', 4500);
    }
  } catch (e) {
    showToast('更新失败：' + e.message, 4000);
    if (btn) { btn.disabled = false; btn.textContent = '立即更新并重启'; }
  }
}

function triggerImportPatchZip() {
  const input = document.getElementById('patch-zip-input');
  if (input) {
    input.value = '';
    input.click();
  }
}

async function importLocalPatchZip(inputEl) {
  const file = inputEl && inputEl.files && inputEl.files[0];
  if (!file) return;
  const btn = document.getElementById('btn-import-patch');
  if (btn) { btn.disabled = true; btn.textContent = '正在导入补丁...'; }
  try {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/web-update/import-patch', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      throw new Error(data.detail || '导入补丁失败');
    }
    showToast(data.message || '补丁导入成功，正在重启...', 4500);
    if (data.restarting) {
      if (btn) btn.textContent = '正在自动重启...';
      _waitForWebServerAndReload();
    } else if (btn) {
      btn.disabled = false;
      btn.textContent = '导入本地补丁包';
    }
  } catch (e) {
    showToast('补丁导入失败：' + e.message, 4500);
    if (btn) { btn.disabled = false; btn.textContent = '导入本地补丁包'; }
  }
}

function showUserGuide(sectionId) {
  const hash = sectionId ? `#${encodeURIComponent(sectionId)}` : '';
  const url = `/static/manual.html?v=20261215-1${hash}`;
  // 注意：window.open(..., '_blank', 'noopener') 按浏览器规范必然返回 null，
  // 不可用 if (!win) 回退到 window.location.href，否则会覆盖当前工作台页面。
  const a = document.createElement('a');
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

init();


function closeDetailExportMenu() {
  const m = document.getElementById("detail-export-menu");
  if (m) m.classList.add("hidden");
}

function toggleDetailExportMenu(evt) {
  if (evt) evt.stopPropagation();
  const m = document.getElementById("detail-export-menu");
  if (!m) return;
  m.classList.toggle("hidden");
}

document.addEventListener("click", () => closeDetailExportMenu());


async function cancelActiveMeetingJob() {
  if (!currentMeeting) return;
  const btn = document.getElementById("btn-stop-ai-job");
  if (btn) { btn.disabled = true; btn.textContent = "停止中..."; }
  if (typeof analyzeAbortCtrl !== "undefined" && analyzeAbortCtrl) {
    try { analyzeAbortCtrl.abort(); } catch (_) {}
    analyzeAbortCtrl = null;
  }
  try {
    const res = await fetch(`/api/meetings/${encodeURIComponent(currentMeeting.id)}/jobs/cancel`, { method: "POST" });
    if (!res.ok) {
      if (btn) { btn.disabled = false; btn.textContent = "■ 停止"; }
      if (res.status === 404) {
        showToast("⚠️ 后台服务尚未加载「停止」接口，请重启一次「录音助手」", 4800);
      } else {
        showToast(`停止失败 (${res.status})`, 3200);
      }
      return;
    }
    currentMeeting.active_job = null;
    if (currentMeeting.status === "processing") currentMeeting.status = "completed";
    renderDetailStatusBanner();
    await loadMeetings();
    showToast("⏹ 已停止当前模型调用");
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = "■ 停止"; }
    showToast("停止失败：" + (e.message || e), 3000);
  }
}


// ---- HTML Archetype Selector & Post-Recording Reminder ----
const HTML_ARCHETYPE_OPTIONS = [
  { key: 'survey', short: '调研访谈', label: '调研访谈 · 三级流程图', desc: 'L1→L2→L3 流程图与痛点拆解' },
  { key: 'meeting', short: '项目例会', label: '项目例会 · 行动看板', desc: '决策摘要、行动项与风险看板' },
  { key: 'comm', short: '专项沟通', label: '专项沟通 · 双栏对齐', desc: '共识分歧双栏、角色路线图' },
  { key: 'training', short: '培训实操', label: '培训实操 · SOP 手册', desc: '分步操作指南与避坑清单' },
  { key: 'review', short: '方案评审', label: '方案评审 · 对比矩阵', desc: '多方案横向评估与决策结论' },
  { key: 'workpaper', short: '工作底稿', label: '工作底稿 · 口径速查', desc: '字段口径、规则表与速查台账' },
];

function _predictArchetypeKey(title = '', category = '') {
  const txt = `${title || ''} ${category || ''}`;
  if (/调研|访谈|需求|流程|梳理|现状|痛点|共享中心|管理制度/.test(txt)) return 'survey';
  if (/例会|周会|月会|启动会|安排|进度|复盘|项目会/.test(txt)) return 'meeting';
  if (/1-on-1|1on1|一对一|谈心|绩效|晋升|沟通|对齐|成长|规划/.test(txt)) return 'comm';
  if (/培训|教学|演示|操作|手册|SOP|上手|实操|讲解/.test(txt)) return 'training';
  if (/评审|选型|比选|架构|招标|决策|立项|方案对比/.test(txt)) return 'review';
  if (/底稿|口径|清单|台账|指标|科目|编码|速查|核算/.test(txt)) return 'workpaper';
  return 'survey';
}

function _getArchetypeMeta(key) {
  return HTML_ARCHETYPE_OPTIONS.find(x => x.key === key) || HTML_ARCHETYPE_OPTIONS[0];
}

function _syncDetailHtmlArchetypeSelect() {
  const sel = document.getElementById('detail-html-archetype');
  if (!sel || !currentMeeting) return;
  const pref = (currentMeeting.preferred_html_archetype || '').trim().toLowerCase();
  const autoKey = (currentMeeting.archetype || '').trim().toLowerCase() || _predictArchetypeKey(currentMeeting.title, currentMeeting.category);
  const autoMeta = _getArchetypeMeta(autoKey);
  const autoOpt = sel.querySelector('option[value="auto"]');
  if (autoOpt) autoOpt.textContent = `模版：自动（${autoMeta.short}）`;
  sel.value = (pref && HTML_ARCHETYPE_OPTIONS.some(x => x.key === pref)) ? pref : 'auto';
}

async function onDetailHtmlArchetypeChange(val) {
  if (!currentMeeting) return;
  const nextPref = (!val || val === 'auto') ? '' : val;
  currentMeeting.preferred_html_archetype = nextPref;
  try {
    await fetch(`/api/meetings/${currentMeeting.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preferred_html_archetype: nextPref }),
    });
    const label = nextPref ? _getArchetypeMeta(nextPref).label : '自动识别（按标题）';
    showToast(`已切换 HTML 模版为「${label}」，点击「重新生成 HTML」即可生效`, 2800);
  } catch (e) {
    showToast('保存模版偏好失败：' + e.message, 3200);
  }
}

let _postRecArchTimer = null;
let _postRecArchPaused = false;
let _postRecArchMeetingId = null;

function dismissPostRecordArchetypePrompt() {
  if (_postRecArchTimer) { clearInterval(_postRecArchTimer); _postRecArchTimer = null; }
  _postRecArchMeetingId = null;
  const card = document.getElementById('post-record-archetype-card');
  if (card) card.classList.add('hidden');
}

async function selectPostRecordArchetype(meetingId, archKey) {
  dismissPostRecordArchetypePrompt();
  const nextPref = (!archKey || archKey === 'auto') ? '' : archKey;
  if (currentMeeting && currentMeeting.id === meetingId) {
    currentMeeting.preferred_html_archetype = nextPref;
    _syncDetailHtmlArchetypeSelect();
  }
  try {
    await fetch(`/api/meetings/${meetingId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preferred_html_archetype: nextPref }),
    });
    const meta = _getArchetypeMeta(nextPref);
    showToast(
      nextPref
        ? `✅ 已指定 HTML 模版「${meta.label}」，后台转写完成后将按此生成`
        : '✅ 将按标题自动识别模版生成 HTML 报告',
      3600
    );
  } catch (e) {
    showToast('设置 HTML 模版失败：' + e.message, 3200);
  }
}

function showPostRecordArchetypePrompt(meetingId, title = '', category = '') {
  const card = document.getElementById('post-record-archetype-card');
  const grid = document.getElementById('post-rec-arch-grid');
  const sub = document.getElementById('post-rec-arch-sub');
  const fill = document.getElementById('post-rec-arch-bar-fill');
  const hint = document.getElementById('post-rec-arch-hint');
  if (!card || !grid || !meetingId) return;

  dismissPostRecordArchetypePrompt();
  _postRecArchMeetingId = meetingId;
  _postRecArchPaused = false;

  const predictedKey = _predictArchetypeKey(title, category);
  const predictedMeta = _getArchetypeMeta(predictedKey);

  grid.innerHTML = HTML_ARCHETYPE_OPTIONS.map(opt => {
    const isDef = opt.key === predictedKey;
    return `
      <button type="button" class="post-rec-arch-pill${isDef ? ' is-default' : ''}" onclick="selectPostRecordArchetype('${escapeHtml(meetingId)}', '${opt.key}')">
        <span class="post-rec-arch-pill-name">${escapeHtml(opt.short)}${isDef ? '<span class="post-rec-arch-badge">默认推荐</span>' : ''}</span>
        <span class="post-rec-arch-pill-desc">${escapeHtml(opt.desc)}</span>
      </button>
    `;
  }).join('');

  const TOTAL_SEC = 8;
  let remain = TOTAL_SEC;
  const updateSub = () => {
    if (sub) {
      sub.innerHTML = `录音已秒存并启动后台分析；不选将在 <strong>${remain}</strong>s 后默认按「<strong>${escapeHtml(predictedMeta.short)}</strong>」生成`;
    }
    if (fill) fill.style.width = `${Math.max(0, (remain / TOTAL_SEC) * 100)}%`;
  };
  updateSub();
  card.classList.remove('hidden');

  card.onmouseenter = () => {
    _postRecArchPaused = true;
    if (hint) hint.textContent = '已暂停倒计时，点击任意模版即可生效';
  };
  card.onmouseleave = () => {
    _postRecArchPaused = false;
    if (hint) hint.textContent = '悬停可暂停倒计时';
  };

  _postRecArchTimer = setInterval(() => {
    if (_postRecArchPaused) return;
    remain -= 1;
    if (remain <= 0) {
      dismissPostRecordArchetypePrompt();
      return;
    }
    updateSub();
  }, 1000);
}


// ---- Pure Document Reader Mode (Non-Recording Files) ----
function _isPureDocumentMode(m) {
  if (!m) return false;
  const isDoc = m.source_type === 'document';
  const hasAudio = Boolean(m.audio_file);
  const hasSegs = Boolean((m.segments || []).length);
  return isDoc && !hasAudio && !hasSegs;
}

function _applyDetailViewMode(m) {
  const isDoc = _isPureDocumentMode(m);
  const viewEl = document.getElementById('view-detail');
  if (viewEl) viewEl.classList.toggle('doc-reader-mode', isDoc);

  // Close split transcript panel if entering document mode
  if (isDoc && typeof splitTranscriptOpen !== 'undefined' && splitTranscriptOpen) {
    splitTranscriptOpen = false;
    document.getElementById('center-split-body')?.classList.remove('split-open');
    document.getElementById('split-transcript-col')?.classList.add('hidden');
  }

  const ctabSummary = document.getElementById('ctab-summary');
  const ctabHtml = document.getElementById('ctab-html');
  const ctabMindmap = document.getElementById('ctab-mindmap');
  const docBar = document.getElementById('doc-reader-bar');
  const pdfFrame = document.getElementById('doc-pdf-preview');
  const scrollWrap = document.getElementById('summary-scroll-wrap');
  const extBadge = document.getElementById('doc-ext-badge');
  const fileLabel = document.getElementById('doc-file-label');
  const dlBtn = document.getElementById('btn-doc-download');
  const quickRow = document.getElementById('copilot-quick-row');

  if (isDoc) {
    if (ctabSummary) ctabSummary.textContent = '📄 文档正文';
    const hasHtml = Boolean((m.html_files || []).length || m.html_entry);
    const hasMindmap = Boolean(m.mindmap && Array.isArray(m.mindmap.children) && m.mindmap.children.length > 0);
    if (ctabHtml) ctabHtml.classList.toggle('hidden', !hasHtml);
    if (ctabMindmap) ctabMindmap.classList.toggle('hidden', !hasMindmap);

    if (docBar) docBar.classList.remove('hidden');
    const extRaw = (m.doc_ext || '').replace(/^\./, '').toUpperCase()
      || (/docx$/i.test(m.title || '') ? 'DOCX' : (/pdf$/i.test(m.title || '') ? 'PDF' : '文档'));
    if (extBadge) extBadge.textContent = extRaw;
    if (fileLabel) fileLabel.textContent = m.doc_file ? `原文件：${m.doc_file}` : '纯文档阅读模式 · 不使用会议录音模版';

    const openLocalBtn = document.getElementById('btn-doc-open-local');
    if (dlBtn) {
      if (m.doc_file) {
        dlBtn.href = `/api/meetings/${m.id}/doc-file?download=1`;
        dlBtn.classList.remove('hidden');
      } else {
        dlBtn.classList.add('hidden');
      }
    }
    if (openLocalBtn) openLocalBtn.classList.toggle('hidden', !m.doc_file);

    const extLow = (m.doc_ext || '').toLowerCase();
    const isPdfFile = Boolean(m.doc_file && extLow === '.pdf');
    const isImgFile = Boolean(m.doc_file && ['.png', '.jpg', '.jpeg', '.webp'].includes(extLow));
    const imgWrap = document.getElementById('doc-img-preview-wrap');
    const imgEl = document.getElementById('doc-img-preview');
    if (pdfFrame && scrollWrap) {
      if (isPdfFile) {
        pdfFrame.src = `/api/meetings/${m.id}/doc-file`;
        pdfFrame.classList.remove('hidden');
        if (imgWrap) imgWrap.classList.add('hidden');
        scrollWrap.classList.add('hidden');
      } else if (isImgFile && imgWrap && imgEl) {
        pdfFrame.removeAttribute('src');
        pdfFrame.classList.add('hidden');
        imgEl.src = `/api/meetings/${m.id}/doc-file`;
        imgWrap.classList.remove('hidden');
        scrollWrap.classList.add('hidden');
      } else {
        pdfFrame.removeAttribute('src');
        pdfFrame.classList.add('hidden');
        if (imgWrap) imgWrap.classList.add('hidden');
        scrollWrap.classList.remove('hidden');
      }
    }

    if (quickRow) {
      quickRow.innerHTML = `
        <button class="quick-chip" onclick="sendQuickPrompt('请帮我提炼这份文档的核心要点与关键规则，用清晰的分点列出。')">提炼要点</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请把这份文档里的具体操作步骤按先后顺序整理成一步步的执行清单。')">操作步骤</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请找出这份文档里容易出错的注意事项、禁忌或前置条件。')">注意事项</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请把这份文档整理成一张简明的日常速查表。')">生成速查表</button>
      `;
    }
    const emptyTitle = document.querySelector('#chat-messages .copilot-empty h4');
    const emptyDesc = document.querySelector('#chat-messages .copilot-empty p');
    if (emptyTitle) emptyTitle.textContent = '文档阅读助手';
    if (emptyDesc) emptyDesc.textContent = '已自动挂载当前文档全文，可直接提问、查找规定或提炼步骤。';
  } else {
    if (ctabSummary) ctabSummary.textContent = 'AI 纪要';
    if (ctabHtml) ctabHtml.classList.remove('hidden');
    if (ctabMindmap) ctabMindmap.classList.remove('hidden');
    if (docBar) docBar.classList.add('hidden');
    if (pdfFrame) { pdfFrame.removeAttribute('src'); pdfFrame.classList.add('hidden'); }
    document.getElementById('doc-img-preview-wrap')?.classList.add('hidden');
    if (scrollWrap) scrollWrap.classList.remove('hidden');
    if (quickRow) {
      quickRow.innerHTML = `
        <button class="quick-chip" onclick="sendQuickPrompt('请基于本次会议内容，提炼一份适合发给高层领导的 300 字汇报摘要（结论先行）。')">高层汇报</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请基于本次会议起草一封正式的会议纪要同步邮件，包含核心结论与各方待办。')">生成邮件</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请列出本次会议中暴露的所有核心痛点、风险点及对应的待跟进事项。')">风险与待办</button>
        <button class="quick-chip" onclick="sendQuickPrompt('请按步骤梳理本次会议讨论的业务流程现状与优化建议。')">流程梳理</button>
      `;
    }
  }
}

function askCopilotSummarizeDoc() {
  const copilotPanel = document.getElementById('copilot-panel');
  if (copilotPanel && copilotPanel.classList.contains('collapsed')) {
    toggleCopilotPanel();
  }
  sendQuickPrompt('请帮我提炼这份文档的核心要点、关键操作步骤和注意事项，方便我快速查阅。');
}


function _formatDocExtBadge(m) {
  const ext = String(m.doc_ext || '').replace(/^\./, '').toUpperCase();
  if (['PNG', 'JPG', 'JPEG', 'WEBP'].includes(ext)) return '图片';
  if (ext) return ext;
  const t = String(m.title || '');
  if (/docx?$/i.test(t)) return 'DOCX';
  if (/xlsx?$/i.test(t)) return 'XLSX';
  if (/pptx?$/i.test(t)) return 'PPTX';
  if (/pdf$/i.test(t)) return 'PDF';
  return '常用文件';
}

function _isCommonLibraryView() {
  if (typeof activeFilter === 'undefined') return false;
  if (activeFilter === 'docs') return true;
  if (typeof activeCategory !== 'undefined' && activeCategory) {
    const catObj = (typeof categoryItems !== 'undefined' ? categoryItems : []).find(c => c.name === activeCategory);
    if (catObj && catObj.group === 'common') return true;
    if (activeCategory === '常用文件') return true;
  }
  return false;
}

function _syncQuickDocUploadButton() {
  const btn = document.getElementById('btn-quick-upload-doc');
  if (!btn) return;
  btn.classList.toggle('hidden', !_isCommonLibraryView());
}

async function handleQuickDocUpload(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  const targetCat = (typeof activeCategory !== 'undefined' && activeCategory) ? activeCategory : '常用文件';
  showToast(`正在上传 ${files.length} 个文件到「${targetCat}」...`, 2400);
  let lastId = null;
  let okCount = 0;
  for (const f of files) {
    try {
      const fd = new FormData();
      fd.append('files', f, f.name);
      fd.append('category', targetCat);
      fd.append('title', f.name.replace(/\.[^.]+$/, ''));
      const res = await fetch('/api/meetings/import-existing', { method: 'POST', body: fd });
      const data = await res.json();
      if (res.ok && data.id) {
        okCount += 1;
        lastId = data.id;
      }
    } catch (e) {}
  }
  if (okCount > 0) {
    showToast(`✅ 已上传 ${okCount} 个文件到「${targetCat}」`, 3000);
    await loadMeetings();
    if (okCount === 1 && lastId) await openMeeting(lastId);
  } else {
    showToast('上传失败，请检查文件格式', 3200);
  }
}

async function openCurrentDocInLocalApp() {
  if (!currentMeeting) return;
  try {
    const res = await fetch(`/api/meetings/${currentMeeting.id}/open-doc-file`, { method: 'POST' });
    if (!res.ok) {
      const d = await res.json().catch(() => ({}));
      throw new Error(d.detail || '打开失败');
    }
    showToast('已调用本机默认软件打开原文件', 2200);
  } catch (e) {
    showToast(e.message, 3200);
  }
}

async function handleReplaceDocFile(file) {
  if (!currentMeeting || !file) return;
  showToast('正在更新文件并重新建立检索索引...', 2400);
  try {
    const fd = new FormData();
    fd.append('file', file, file.name);
    const res = await fetch(`/api/meetings/${currentMeeting.id}/replace-doc`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '更新失败');
    currentMeeting = data;
    await openMeeting(currentMeeting.id);
    loadMeetings();
    showToast(`✅ 已更新为新版文件：${file.name}（标签、笔记与对话已保留）`, 3200);
  } catch (e) {
    showToast('更新文件失败：' + e.message, 3500);
  }
}
