/* LocalHub / LocalFavorites 前端逻辑 —— 原生 JS，无依赖 */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let S = { sites: [], categories: [], settings: {}, stats: {}, server: {} };
let F = { groups: [], items: [], stats: {} };
let appMode = localStorage.getItem('localhub-mode') || 'hub';
let activeCat = '__all__', favCat = 'all', keyword = '', onlineOnly = false, sortBy = 'custom';

async function api(path, method = 'GET', body) {
  const opt = { method, headers: {} };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  let j; try { j = await r.json(); } catch { throw new Error('响应解析失败'); }
  if (!r.ok || j.ok === false) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}
function toast(msg, kind = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + kind; el.textContent = msg;
  $('#toast').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = '.25s'; setTimeout(() => el.remove(), 260); }, 2600);
}
function accent(site) {
  if (site.color) return site.color;
  const cat = S.categories.find(c => c.name === site.category);
  if (cat && cat.color) return cat.color;
  const palette = ['#2563eb','#7c3aed','#0891b2','#059669','#d97706','#db2777','#4f46e5','#0d9488'];
  let h = 0; for (const ch of (site.name || 'x')) h = (h * 31 + ch.charAt(0)) >>> 0;
  return palette[h % palette.length];
}
function favAccent(x) {
  if (x.color) return x.color;
  const palette = ['#2563eb','#7c3aed','#0891b2','#059669','#d97706','#db2777','#4f46e5','#0d9488'];
  let h = 0; for (const ch of (x.name || 'x')) h = (h * 31 + ch.charAt(0)) >>> 0;
  return palette[h % palette.length];
}
function iconOf(x) { return esc(x.icon || (x.name || '?').trim().charAt(0).toUpperCase()); }
function hostOf(url) { try { return new URL(url.includes('://') ? url : 'http://' + url).host; } catch { return url; } }
function normalizeURL(u) {
  u = (u || '').trim();
  return /^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(u) ? u : 'http://' + u;
}
function shortURL(s) {
  const u = s.resolved_url || '';
  if (!u) return '未配置地址';
  if (s.mode === 'file') return s.entry || 'index.html';
  if (s.mode === 'folder') return '/s/' + s.id + '/' + (s.entry || 'index.html');
  if (s.mode === 'script') return u ? hostOf(u) : (s.launch_cmd || s.root_path || '脚本服务');
  return hostOf(u);
}
async function copyText(t, label) {
  if (!t) return toast((label || '内容') + '为空', 'err');
  try { await navigator.clipboard.writeText(t); }
  catch {
    const ta = document.createElement('textarea');
    ta.value = t; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch {} ta.remove();
  }
  toast(`${label || '内容'}已复制`, 'ok');
}

/* ---------- 模式切换 ---------- */
function applyAppMode() {
  const fav = appMode === 'fav';
  $$('.hub-only').forEach(e => e.classList.toggle('hidden', fav));
  $$('.fav-only').forEach(e => e.classList.toggle('hidden', !fav));
  $('#brandName').textContent = fav ? 'LocalFavorites' : 'LocalHub';
  $('#brandSub').textContent = fav ? '网址收藏与账号备忘录' : '本地网站聚合管理';
  document.title = (fav ? 'LocalFavorites' : 'LocalHub') + ' · 本地工作台';
  $$('#modeSwitch .ms-btn').forEach(b => b.classList.toggle('active', b.dataset.mode === appMode));
  $('#search').placeholder = fav ? '搜索名称、网址、账号、备注…' : '搜索名称、地址、标签、描述…';
  $('#sideTitle').textContent = fav ? '收藏分类' : '分类';
  $('#statTitle').textContent = fav ? '收藏概览' : '状态概览';
}
async function switchAppMode(mode) {
  if (mode === appMode) return;
  appMode = mode;
  localStorage.setItem('localhub-mode', mode);
  keyword = ''; $('#search').value = '';
  onlineOnly = false; $('#onlineOnlyToggle').classList.remove('on');
  closeModals();
  applyAppMode();
  render();
}
$('#modeSwitch').onclick = (e) => {
  const b = e.target.closest('.ms-btn'); if (b) switchAppMode(b.dataset.mode);
};

/* ---------- 数据刷新 ---------- */
async function refresh(silent = true) {
  try {
    const [hub, fav] = await Promise.all([api('/api/bootstrap'), api('/api/fav/bootstrap')]);
    S = { sites: hub.sites, categories: hub.categories, settings: hub.settings, stats: hub.stats, server: hub.server || {} };
    F = { groups: fav.groups, items: fav.items, stats: fav.stats };
    render();
    if (!silent) toast('状态已刷新', 'ok');
  } catch (e) { toast('刷新失败: ' + e.message, 'err'); }
}
function render() { appMode === 'fav' ? renderFav() : renderHub(); }

const ICONS = {
  open: '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><path d="M15 3h6v6M10 14L21 3"></path>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"></rect>',
  launch: '<path d="M6 4l14 8-14 8z"></path>',
  logs: '<path d="M4 6h16M4 12h16M4 18h10"></path>',
  edit: '<path d="M12 20h9"></path><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4z"></path>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path>',
  memo: '<path d="M5 3h11l3 3v15H5z"></path><path d="M16 3v4h3M8 11h8M8 15h8M8 19h5"></path>',
  enter: '<path d="M5 12h14M13 6l6 6-6 6"></path>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"></rect><path d="M5 15V5a2 2 0 0 1 2-2h10"></path>',
};
const svg = k => `<svg viewBox="0 0 24 24" class="ico">${ICONS[k]}</svg>`;
const mini = (act, title, label, k, cls = '', extra = '') =>
  `<button class="mini ${cls}" data-act="${act}" title="${esc(title)}" ${extra}>${svg(k)}${label}</button>`;

/* ================= LocalHub ================= */
function renderSideHub() {
  const counts = {};
  S.sites.forEach(s => { const k = s.category || ''; counts[k] = (counts[k] || 0) + 1; });
  const items = [
    { key: '__all__', name: '全部站点', color: '#2563eb', n: S.sites.length },
    ...(S.sites.some(s => s.mode === 'script')
      ? [{ key: '__scripts__', name: '脚本服务', color: '#c2620b', n: S.sites.filter(s => s.mode === 'script').length }]
      : []),
    ...S.categories.map(c => ({ key: c.name, name: c.name, color: c.color || '', n: counts[c.name] || 0 })),
    ...(counts[''] ? [{ key: '__none__', name: '未分类', color: '#94a3b8', n: counts[''] }] : []),
  ];
  $('#catList').innerHTML = items.map(i => `
    <div class="cat-item ${activeCat === i.key ? 'active' : ''}" data-cat="${esc(i.key)}" title="${esc(i.name)} (${i.n})">
      <span class="cat-dot" style="background:${i.color || 'var(--muted)'}"></span>
      <span>${esc(i.name)}</span><span class="cat-count">${i.n}</span>
    </div>`).join('');
  $$('#catList .cat-item').forEach(el => el.onclick = () => { activeCat = el.dataset.cat; render(); });
  $('#catOptions').innerHTML = S.categories.map(c => `<option value="${esc(c.name)}">`).join('');
  const st = S.stats || {};
  $('#statBox').innerHTML = `
    <div class="stat-cell"><div class="stat-num">${st.total || 0}</div><div class="stat-lbl">站点总数</div></div>
    <div class="stat-cell green"><div class="stat-num">${st.online || 0}</div><div class="stat-lbl">当前在线</div></div>
    <div class="stat-cell"><div class="stat-num">${st.running || 0}</div><div class="stat-lbl">托管服务</div></div>
    <div class="stat-cell"><div class="stat-num">${st.categories || 0}</div><div class="stat-lbl">分类数</div></div>`;
  $('#hubAddr').textContent = '127.0.0.1:' + (S.server.port || S.settings.hub_port || 8787);
  const checked = S.sites.find(s => s.last_checked)?.last_checked;
  $('#lastCheck').textContent = checked ? ('最近检测 ' + checked) : '尚未检测';
}

function visibleSites() {
  let list = S.sites.filter(s => {
    if (activeCat === '__none__') { if (s.category) return false; }
    else if (activeCat === '__scripts__') { if (s.mode !== 'script') return false; }
    else if (activeCat !== '__all__' && s.category !== activeCat) return false;
    if (onlineOnly && s.status !== 'online') return false;
    if (keyword) {
      const hay = [s.name, s.url, s.description, s.category, s.local_path,
                   s.root_path, s.launch_cmd, ...(s.tags || [])].join(' ').toLowerCase();
      if (!hay.includes(keyword)) return false;
    }
    return true;
  });
  if (sortBy === 'name') list.sort((a, b) => a.name.localeCompare(b.name, 'zh'));
  else if (sortBy === 'status') list.sort((a, b) => (b.status === 'online') - (a.status === 'online') || (b.pinned - a.pinned));
  else if (sortBy === 'visits') list.sort((a, b) => b.visits - a.visits);
  else list.sort((a, b) => (b.pinned - a.pinned) || (a.sort_order - b.sort_order) || (a.id - b.id));
  return list;
}

function cardHTML(s) {
  const online = s.status === 'online';
  const stateCls = online ? 'online' : s.status === 'running' ? 'running' : s.status === 'local' ? 'local' : '';
  const stat = online ? `● ${s.latency_ms ?? '-'}ms`
    : (s.status === 'offline' ? '离线' : s.status === 'local' ? '本地'
       : s.status === 'running' ? '运行中' : s.status === 'stopped' ? '未运行' : '未检测');
  const badge = s.mode === 'folder' ? '<span class="badge-host">内置托管</span>'
    : s.mode === 'file' ? '<span class="badge-file">本地文件</span>'
    : s.mode === 'script' ? '<span class="badge-script">脚本服务</span>' : '';
  const modeBadge = s.mode === 'script'
    ? `<span class="badge-mode">${s.run_mode === 'foreground' ? '前台窗口' : '后台'}</span>` : '';
  const portBadge = s.port
    ? `<span class="badge-port" title="占用端口 ${s.port}">端口 ${s.port}</span>` : '';
  const canLaunch = !!s.launch_cmd;
  const actions = [
    (s.mode !== 'script' || s.resolved_url) ? mini('open', '打开站点', '打开', 'open') : '',
    canLaunch ? (s.pid
      ? mini('stop', s.run_mode === 'foreground' ? '停止并关闭控制台窗口' : '停止服务', '停止', 'stop', 'stop')
      : mini('launch', '启动服务', '启动', 'launch', 'launch')) : '',
    canLaunch ? mini('logs', '查看日志', '', 'logs', 'icon-btn') : '',
    mini('edit', '编辑', '', 'edit', 'icon-btn'),
    (s.local_path || s.root_path) ? mini('folder', '打开根路径 / 本地目录', '', 'folder', 'icon-btn') : '',
  ].join('');
  return `<div class="card" style="--card-accent:${accent(s)}" data-id="${s.id}">
    <div class="card-top">
      <div class="site-ico">${iconOf(s)}</div>
      <div class="site-meta">
        <div class="site-name"><span class="status-dot ${s.status}"></span><span title="${esc(s.name)}">${esc(s.name)}</span>${s.pinned ? '<span class="pin">★</span>' : ''}</div>
        <div class="site-url" title="${esc(s.resolved_url)}">${esc(shortURL(s))}</div>
      </div>
    </div>
    <div class="card-badges">${badge}${modeBadge}${portBadge}${s.pid ? '<span class="badge-run">PID ' + s.pid + '</span>' : ''}<span class="card-state ${stateCls}">${stat}</span></div>
    ${s.description ? `<p class="site-desc">${esc(s.description)}</p>` : '<p class="site-desc"></p>'}
    ${(s.tags && s.tags.length) ? `<div class="tags">${s.tags.map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>` : ''}
    <div class="card-foot">${actions}</div>
  </div>`;
}

function renderHub() {
  renderSideHub();
  const list = visibleSites();
  $('#grid').innerHTML = list.map(cardHTML).join('');
  $('#empty').classList.toggle('hidden', list.length > 0);
  $('#emptyTitle').textContent = '这里还没有站点';
  $('#emptyText').textContent = '点击右上角「新增站点」，把你的本地网站登记进来';
  $('#emptyBtn').textContent = '添加第一个站点';
  $('#viewTitle').textContent = activeCat === '__all__' ? '全部站点'
    : activeCat === '__none__' ? '未分类' : activeCat === '__scripts__' ? '脚本 / Mock 服务' : activeCat;
  $('#viewSub').textContent = `共 ${list.length} 个站点 · ${S.stats.online || 0} 个在线 · ${S.stats.hosted || 0} 个内置托管 · ${S.sites.filter(s => s.mode === 'script').length} 个脚本服务 · ${S.stats.running || 0} 个启动的服务`;
  $$('#grid .card').forEach(card => {
    card.querySelectorAll('[data-act]').forEach(btn => btn.onclick = (e) => { e.stopPropagation(); siteAction(+card.dataset.id, btn.dataset.act); });
  });
}

async function siteAction(id, act) {
  const s = S.sites.find(x => x.id === id); if (!s) return;
  try {
    if (act === 'open') {
      if (s.mode === 'file') {
        const r = await api(`/api/sites/${id}/open-file`, 'POST', {});
        toast(r.message || '已打开', 'ok'); await refresh();
      } else {
        const u = s.resolved_url || s.url;
        if (!u) return toast('该站点未配置访问地址', 'err');
        window.open(u, '_blank');
        api(`/api/sites/${id}/visit`, 'POST', {}).then(r => { s.visits = r.site.visits; });
      }
    } else if (act === 'folder') {
      await api(`/api/sites/${id}/open-folder`, 'POST', {});
      toast('已打开本地目录', 'ok');
    } else if (act === 'launch') {
      toast('正在启动服务…');
      const r = await api(`/api/sites/${id}/launch`, 'POST', {});
      toast(r.message || '已启动', 'ok');
      await refresh(); setTimeout(() => api(`/api/sites/${id}/check`, 'POST', {}).then(refresh), 1200);
    } else if (act === 'stop') {
      const r = await api(`/api/sites/${id}/stop`, 'POST', {});
      toast(r.message || '已停止', 'ok'); await refresh();
    } else if (act === 'logs') {
      openLogs(s);
    } else if (act === 'edit') {
      openModal(s);
    }
  } catch (e) { toast(e.message, 'err'); await refresh(); }
}

/* ---------- 站点编辑弹窗 ---------- */
function openModal(site) {
  const s = site || {};
  $('#modalTitle').textContent = site ? '编辑站点' : '新增站点';
  $('#f_id').value = s.id || '';
  const set = (id, v) => $(id).value = v ?? '';
  set('#f_mode', s.mode || 'url'); set('#f_entry', s.entry || 'index.html');
  set('#f_name', s.name); set('#f_url', s.url); set('#f_category', s.category);
  set('#f_tags', (s.tags || []).join(', ')); set('#f_icon', s.icon);
  set('#f_color', s.color || ''); $('#f_colorPicker').value = /^#[0-9a-fA-F]{6}$/.test(s.color || '') ? s.color : '#2563eb';
  set('#f_description', s.description); set('#f_local_path', s.local_path);
  set('#f_launch_cmd', s.launch_cmd); set('#f_launch_cwd', s.launch_cwd); set('#f_port', s.port);
  set('#f_root_path', s.root_path); set('#f_script_cmd', s.launch_cmd);
  set('#f_run_mode', s.run_mode || 'background'); set('#f_stop_mode', s.stop_mode || 'kill');
  set('#f_stop_cmd', s.stop_cmd); set('#f_script_url', s.url); set('#f_script_port', s.port);
  $('#f_auto_start').checked = !!s.auto_start; $('#f_pinned').checked = !!s.pinned;
  $('#btnDelete').classList.toggle('hidden', !s.id);
  applyMode();
  $('#siteModal').classList.remove('hidden');
  setTimeout(() => $('#f_name').focus(), 50);
}
function applyMode() {
  const m = $('#f_mode').value;
  const isScript = m === 'script';
  const isLocal = m === 'folder' || m === 'file';
  $('#field_url').classList.toggle('hidden', m !== 'url');
  $('#launchSection').classList.toggle('hidden', m !== 'url');
  $('#scriptSection').classList.toggle('hidden', !isScript);
  $('#field_local_path').classList.toggle('hidden', isScript);
  $('#autoStartWrap').classList.toggle('hidden', isLocal);
  $('#field_entry').classList.toggle('hidden', !isLocal);
  $('#pathRequired').classList.toggle('hidden', !isLocal);
  $('#field_stop_cmd').classList.toggle('hidden', !isScript || $('#f_stop_mode').value !== 'command');
  $('#modeTip').innerHTML = m === 'folder'
    ? '内置托管：LocalHub 把这个文件夹挂到 <code>/s/&lt;id&gt;/</code>，无需启动任何服务，html/css/js 相对路径可正常加载。页面内请使用相对路径引用资源。'
    : m === 'file'
    ? '浏览器直开：用系统默认浏览器打开 <code>file://</code> 入口文件，不经过 HTTP。若页面用了 fetch / ES module，可能受浏览器本地文件限制，建议改用「内置托管」。'
    : isScript
    ? '脚本 / Mock 服务：填根路径与启动指令。<b>后台</b>隐藏运行、输出写入日志文件；<b>前台</b>弹出控制台窗口可直接看输出。停止默认结束进程树并关闭窗口，也可配置先执行停止指令做优雅关闭。'
    : 'HTTP 服务：填写访问地址；如需 LocalHub 帮你拉起服务，在下方填写启动命令。';
}
$('#f_mode').onchange = applyMode;
$('#f_stop_mode').onchange = applyMode;
function closeModals() { $$('.modal-mask,.drawer-mask').forEach(e => e.classList.add('hidden')); clearInterval(logTimer); }

$('#f_colorPicker').oninput = (e) => $('#f_color').value = e.target.value;
$('#f_color').oninput = (e) => { if (/^#[0-9a-fA-F]{6}$/.test(e.target.value)) $('#f_colorPicker').value = e.target.value; };

$('#btnSave').onclick = async () => {
  const id = $('#f_id').value;
  const mode = $('#f_mode').value;
  const payload = {
    mode, entry: $('#f_entry').value.trim() || 'index.html',
    name: $('#f_name').value.trim(),
    url: mode === 'script' ? $('#f_script_url').value.trim() : $('#f_url').value.trim(),
    category: $('#f_category').value.trim(), tags: $('#f_tags').value.split(/[,，]/).map(x => x.trim()).filter(Boolean),
    icon: $('#f_icon').value.trim(), color: $('#f_color').value.trim(),
    description: $('#f_description').value.trim(), local_path: $('#f_local_path').value.trim(),
    launch_cmd: mode === 'script' ? $('#f_script_cmd').value.trim() : $('#f_launch_cmd').value.trim(),
    launch_cwd: $('#f_launch_cwd').value.trim(),
    port: mode === 'script' ? $('#f_script_port').value : $('#f_port').value,
    root_path: $('#f_root_path').value.trim(), run_mode: $('#f_run_mode').value,
    stop_mode: $('#f_stop_mode').value, stop_cmd: $('#f_stop_cmd').value.trim(),
    auto_start: $('#f_auto_start').checked, pinned: $('#f_pinned').checked,
  };
  if (!payload.name) return toast('请填写站点名称', 'err');
  if (mode === 'folder' || mode === 'file') {
    if (!payload.local_path) return toast('请填写本地目录', 'err');
    payload.url = '';
  }
  if (mode === 'script') {
    if (!payload.root_path) return toast('请填写根路径', 'err');
    if (!payload.launch_cmd) return toast('请填写启动指令', 'err');
  }
  try {
    const r = await api(id ? `/api/sites/${id}` : '/api/sites', id ? 'PUT' : 'POST', payload);
    closeModals(); toast(id ? '已保存' : '站点已添加', 'ok'); await refresh();
    if (!id && r.site) api(`/api/sites/${r.site.id}/check`, 'POST', {}).then(refresh);
  } catch (e) { toast(e.message, 'err'); }
};
$('#btnDelete').onclick = async () => {
  const id = $('#f_id').value;
  if (!confirm('确定删除这个站点吗？（不会删除本地文件）')) return;
  try { await api(`/api/sites/${id}`, 'DELETE'); closeModals(); toast('已删除', 'ok'); await refresh(); }
  catch (e) { toast(e.message, 'err'); }
};

/* ---------- 日志 ---------- */
let logSite = null, logTimer = null;
async function openLogs(s) {
  logSite = s;
  $('#logTitle').textContent = `运行日志 · ${s.name}`;
  $('#logDrawer').classList.remove('hidden');
  const load = async () => {
    try { const r = await api(`/api/sites/${s.id}/logs?lines=300`); $('#logContent').textContent = r.logs || '（暂无日志）'; }
    catch (e) { $('#logContent').textContent = e.message; }
  };
  await load();
  clearInterval(logTimer); logTimer = setInterval(load, 3000);
}
$('#btnClearLog').onclick = async () => {
  if (!logSite) return;
  await api(`/api/sites/${logSite.id}/logs/clear`, 'POST', {});
  $('#logContent').textContent = '（已清空）'; toast('日志已清空', 'ok');
};

/* ---------- 设置 ---------- */
function renderCatManager() {
  $('#catManager').innerHTML = S.categories.map(c => `<span class="cat-pill"><b>${esc(c.name)}</b><span data-del="${c.id}" title="删除分类">×</span></span>`).join('') || '<span style="color:var(--muted);font-size:12px">暂无自定义分类</span>';
  $$('#catManager [data-del]').forEach(el => el.onclick = async () => {
    if (!confirm('删除该分类？关联站点会变为「未分类」')) return;
    await api('/api/categories/' + el.dataset.del, 'DELETE');
    toast('分类已删除', 'ok'); await refresh(); renderCatManager();
  });
}
function openSettings() {
  $('#s_interval').value = S.settings.probe_interval || 60;
  $('#s_timeout').value = S.settings.probe_timeout || 2;
  $('#s_auto_check').checked = String(S.settings.auto_check) === '1';
  $('#s_tools_root').value = S.settings.tools_root || '';
  renderCatManager();
  $('#settingsModal').classList.remove('hidden');
}
$('#btnSaveSettings').onclick = async () => {
  try {
    await api('/api/settings', 'PUT', {
      probe_interval: $('#s_interval').value, probe_timeout: $('#s_timeout').value,
      auto_check: $('#s_auto_check').checked ? '1' : '0',
      tools_root: $('#s_tools_root').value.trim(),
    });
    toast('设置已保存', 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};
$('#btnAddCat').onclick = async () => {
  const name = $('#newCatName').value.trim(); if (!name) return;
  try { await api('/api/categories', 'POST', { name }); $('#newCatName').value = ''; toast('分类已添加', 'ok'); await refresh(); renderCatManager(); }
  catch (e) { toast(e.message, 'err'); }
};
$('#btnExport').onclick = async () => {
  const r = await api('/api/export');
  const blob = new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'localhub-backup-' + new Date().toISOString().slice(0, 10) + '.json';
  a.click(); URL.revokeObjectURL(a.href); toast('备份已导出', 'ok');
};
$('#btnImport').onclick = () => $('#importFile').click();
$('#importFile').onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const payload = JSON.parse(await f.text());
    const r = await api('/api/import', 'POST', { payload, merge: true });
    toast(`导入完成：新增 ${r.added}，更新 ${r.updated}${r.favorites ? `，收藏分组 ${r.favorites.groups}，收藏 ${r.favorites.added}` : ''}`, 'ok');
    await refresh(); renderCatManager();
  } catch (err) { toast('导入失败: ' + err.message, 'err'); }
  e.target.value = '';
};

/* ---------- 批量扫描本地文件夹 ---------- */
let scanItems = [];
function updateScanBtn() {
  const n = scanItems.filter(c => c.checked !== false && !c.exists).length;
  $('#btnImportFolders').hidden = n === 0;
  $('#btnImportFolders').textContent = `导入选中项 (${n})`;
}
function renderScan() {
  $('#scanResult').innerHTML = scanItems.length ? scanItems.map((c, i) => `
    <div class="scan-item">
      <input type="checkbox" data-i="${i}" ${c.exists ? 'disabled' : ''} ${(c.checked !== false && !c.exists) ? 'checked' : ''}>
      <b>${esc(c.name)}</b><span class="p" title="${esc(c.path)}">${esc(c.path)}</span>
      ${c.exists ? '<span class="dup">已登记</span>' : `<span class="tag">${esc(c.entry)}</span>`}
    </div>`).join('') : '<div class="scan-item" style="color:var(--muted)">未发现含 index.html 的目录</div>';
  updateScanBtn();
}
$('#scanResult').onchange = (e) => {
  if (e.target.type !== 'checkbox') return;
  scanItems[+e.target.dataset.i].checked = e.target.checked;
  updateScanBtn();
};
$('#btnScan').onclick = async () => {
  const path = $('#scanPath').value.trim();
  if (!path) return toast('请填写要扫描的父目录', 'err');
  const b = $('#btnScan'); b.disabled = true; b.textContent = '扫描中…';
  try {
    const r = await api('/api/scan-folder', 'POST', {
      path, recursive: $('#scanRecursive').checked, max_depth: 2,
    });
    scanItems = r.candidates.map(c => ({ ...c, checked: true }));
    renderScan();
    toast(`发现 ${scanItems.length} 个含入口页面的目录`, 'ok');
  } catch (e) { toast(e.message, 'err'); }
  finally { b.disabled = false; b.textContent = '扫描'; }
};
$('#btnImportFolders').onclick = async () => {
  const items = scanItems.filter(c => c.checked !== false && !c.exists)
    .map(c => ({ name: c.name, path: c.path, entry: c.entry }));
  if (!items.length) return;
  try {
    const r = await api('/api/import-folders', 'POST', {
      items, mode: $('#scanMode').value, category: $('#scanCategory').value.trim(),
    });
    toast(`已导入 ${r.added} 个站点${r.skipped.length ? `，跳过 ${r.skipped.length} 个` : ''}`, 'ok');
    scanItems = []; renderScan(); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};

/* ---------- 工具库 ---------- */
let toolItems = [], toolsRoot = '', toolsScannedAt = '';
function openTools() {
  $('#toolsRoot').value = S.settings.tools_root || toolsRoot || '';
  $('#toolsModal').classList.remove('hidden');
}
function toolDesc(it) { return (it.readme_summary || '').slice(0, 120); }
function renderTools() {
  const sug = toolItems.reduce((n, i) => n + i.suggestions.length, 0);
  $('#toolsSummary').innerHTML = toolItems.length
    ? `根目录 <b>${esc(toolsRoot)}</b> · 扫描于 ${esc(toolsScannedAt)} · 共 <b>${toolItems.length}</b> 个工具 · ${toolItems.filter(i => i.has_readme).length} 个含 README · ${toolItems.filter(i => i.linked.length).length} 个已登记 · <b>${sug} 条登记建议</b>`
    : '点击「扫描」，查看各工具文件夹的内容与登记建议。';
  $('#toolsList').innerHTML = toolItems.length ? toolItems.map(it => {
    const idx = toolItems.indexOf(it);
    const detected = [
      ...it.html_entries.map(f => `网页入口 ${f}`),
      ...it.py_files.slice(0, 6).map(f => `Python ${f}`),
    ];
    return `<div class="tool-card">
      <div class="tool-head">
        <b title="${esc(it.name)}">${esc(it.name)}</b>
        <span class="tool-meta">${it.file_count} 文件 · ${esc(it.latest_mtime || '-')}</span>
      </div>
      <div class="tool-path" title="${esc(it.path)}">${esc(it.path)}</div>
      ${it.has_readme
        ? `<div class="tool-readme"><span class="rd-label">README</span>${it.readme_title ? `<span class="rd-title">${esc(it.readme_title)}</span> · ` : ''}${esc(it.readme_summary) || '（无正文）'}<button class="tool-link" data-readme="${idx}">查看全文</button></div>`
        : '<div class="tool-readme no-doc">未找到 README.md</div>'}
      ${detected.length ? `<div class="tool-files">检测到：${detected.map(d => `<code>${esc(d)}</code>`).join(' · ')}${it.py_files.length > 6 ? ` 等 ${it.py_files.length} 个 py 文件` : ''}</div>` : ''}
      ${it.linked.length ? `<div class="tool-linked">已登记：${it.linked.map(l => esc(l.name)).join('、')}</div>` : ''}
      <div class="tool-actions">
        ${it.suggestions.length ? '<span class="tool-hint">检测到以下内容，是否添加？</span>' : '<span class="tool-hint"></span>'}
        ${it.suggestions.map(s => `<button class="btn ghost sm" data-add="${idx}:${s.kind}">+ ${esc(s.label)}</button>`).join('')}
        <button class="btn ghost sm" data-open="${idx}">打开目录</button>
      </div>
    </div>`;
  }).join('') : '<div class="tool-readme no-doc" style="grid-column:1/-1;text-align:center;padding:24px">没有符合条件的工具文件夹</div>';
}
async function runToolsScan(notify = true) {
  const root = $('#toolsRoot').value.trim();
  if (!root) return toast('请填写工具库根目录', 'err');
  const b = $('#btnToolsScan'); b.disabled = true; b.textContent = '扫描中…';
  try {
    const r = await api('/api/tools/scan', 'POST', { path: root, depth: +$('#toolsDepth').value });
    toolItems = r.items; toolsRoot = r.root; toolsScannedAt = r.scanned_at;
    renderTools();
    if (notify) toast(`扫描完成：${r.stats.total} 个工具，${r.stats.suggestions} 条登记建议`, 'ok');
  } catch (e) { toast(e.message, 'err'); }
  finally { b.disabled = false; b.textContent = '扫描'; }
}
async function toolAdd(idx, kind) {
  const it = toolItems[idx]; if (!it) return;
  const s = it.suggestions.find(x => x.kind === kind); if (!s) return;
  if (kind === 'web') {
    if (!confirm(`把「${it.name}」添加为网页（内置托管）吗？\n入口：${s.entry}`)) return;
    try {
      await api('/api/sites', 'POST', {
        name: it.readme_title || it.name, mode: 'folder', local_path: it.path,
        entry: s.entry, description: toolDesc(it), url: '', tags: [], category: '',
      });
      toast('已添加为网页', 'ok');
      await refresh(); await runToolsScan(false);
    } catch (e) { toast(e.message, 'err'); }
    return;
  }
  $('#toolsModal').classList.add('hidden');
  openModal({
    name: it.readme_title || it.name, mode: 'script', root_path: it.path,
    launch_cmd: s.cmd, run_mode: s.run_mode, stop_mode: 'kill',
    description: toolDesc(it), category: '', tags: [], icon: '', color: '', port: '', url: '',
  });
  toast('已预填启动配置，请确认端口 / 访问地址后保存');
}
$('#btnTools').onclick = openTools;
$('#btnOpenTools').onclick = () => { closeModals(); openTools(); };
$('#btnToolsScan').onclick = () => runToolsScan(true);
$('#toolsRoot').onkeydown = e => { if (e.key === 'Enter') runToolsScan(true); };
$('#toolsList').onclick = async (e) => {
  const btn = e.target.closest('button'); if (!btn) return;
  const d = btn.dataset;
  if (d.add) { const [i, k] = d.add.split(':'); await toolAdd(+i, k); }
  else if (d.open !== undefined) {
    try { await api('/api/open-folder', 'POST', { path: toolItems[+d.open].path }); }
    catch (err) { toast(err.message, 'err'); }
  } else if (d.readme !== undefined) {
    const card = btn.closest('.tool-card');
    let pre = card.querySelector('.tool-readme-full');
    if (pre && !pre.classList.contains('hidden')) { pre.classList.add('hidden'); btn.textContent = '查看全文'; return; }
    if (!pre) {
      pre = document.createElement('pre'); pre.className = 'tool-readme-full';
      card.insertBefore(pre, card.querySelector('.tool-actions'));
    }
    try {
      const r = await api('/api/tools/readme', 'POST',
        { path: toolItems[+d.readme].path, root: $('#toolsRoot').value.trim() });
      pre.textContent = r.content || '（空文件）';
      pre.classList.remove('hidden'); btn.textContent = '收起';
      pre.scrollIntoView({ block: 'nearest' });
    } catch (err) { toast(err.message, 'err'); }
  }
};

/* ================= LocalFavorites ================= */
function favMatch(i, kw) {
  const hay = [i.name, i.url, i.description, i.group_name, i.username,
               i.account_note, i.memo, ...(i.tags || [])].join(' ').toLowerCase();
  return hay.includes(kw);
}
function groupMatch(g, kw) {
  return [g.name, g.description].join(' ').toLowerCase().includes(kw);
}
function renderSideFav() {
  const gs = F.groups, items = F.items;
  const ungrouped = items.filter(i => !i.group_id).length;
  const grouped = items.filter(i => i.group_id).length;
  const nav = [
    { key: 'all', name: '全部', color: '#2563eb', n: gs.length + ungrouped, cls: '' },
    { key: 'grouped', name: '分组', color: '#8b5cf6', n: grouped, cls: '' },
    ...gs.map(g => ({ key: 'g:' + g.id, name: g.name, color: g.color || '', n: g.count, cls: 'sub' })),
    { key: 'ungrouped', name: '未分组', color: '#94a3b8', n: ungrouped, cls: '' },
  ];
  $('#catList').innerHTML = nav.map(i => `
    <div class="cat-item ${i.cls} ${favCat === i.key ? 'active' : ''}" data-cat="${esc(i.key)}" title="${esc(i.name)} (${i.n})">
      <span class="cat-dot" style="background:${i.color || 'var(--muted)'}"></span>
      <span>${esc(i.name)}</span><span class="cat-count">${i.n}</span>
    </div>`).join('');
  $$('#catList .cat-item').forEach(el => el.onclick = () => { favCat = el.dataset.cat; render(); });
  $('#catOptions').innerHTML = '';
  const st = F.stats || {};
  $('#statBox').innerHTML = `
    <div class="stat-cell"><div class="stat-num">${st.groups || 0}</div><div class="stat-lbl">分组</div></div>
    <div class="stat-cell green"><div class="stat-num">${st.items || 0}</div><div class="stat-lbl">收藏总数</div></div>
    <div class="stat-cell"><div class="stat-num">${st.grouped || 0}</div><div class="stat-lbl">已分组</div></div>
    <div class="stat-cell"><div class="stat-num">${st.ungrouped || 0}</div><div class="stat-lbl">未分组</div></div>`;
  $('#hubAddr').textContent = '127.0.0.1:' + (S.server.port || S.settings.hub_port || 8787);
  $('#lastCheck').textContent = 'LocalFavorites · 本地收藏夹';
}

function favSorted(list) {
  return [...list].sort((a, b) => (b.pinned - a.pinned) || (a.sort_order - b.sort_order) || (a.id - b.id));
}

function groupCardHTML(g) {
  return `<div class="card group-card" style="--card-accent:${favAccent(g)}" data-gid="${g.id}">
    <div class="card-top">
      <div class="site-ico">${iconOf(g)}</div>
      <div class="site-meta">
        <div class="site-name"><span class="status-dot local"></span><span title="${esc(g.name)}">${esc(g.name)}</span></div>
        <div class="site-url">${g.count} 个网址收藏</div>
      </div>
    </div>
    <div class="card-badges"><span class="badge-vault">分组</span><span class="card-state local">分组视图</span></div>
    ${g.description ? `<p class="site-desc">${esc(g.description)}</p>` : '<p class="site-desc"></p>'}
    <div class="card-foot">
      ${mini('enter', '进入分组，查看里面的单个网站卡片', '进入', 'enter', 'memo-main', `data-gid="${g.id}"`)}
      ${mini('gedit', '编辑分组', '', 'edit', 'icon-btn', `data-gid="${g.id}"`)}
    </div>
  </div>`;
}
function favCardHTML(i) {
  const acts = [
    mini('memo', '查看 / 编辑账号密码与备忘录', '备忘录', 'memo', 'memo-main'),
    i.url ? mini('open', '打开网址', '打开', 'open') : '',
    mini('edit', '编辑收藏', '', 'edit', 'icon-btn'),
  ].join('');
  return `<div class="card" style="--card-accent:${favAccent(i)}" data-fid="${i.id}">
    <div class="card-top">
      <div class="site-ico">${iconOf(i)}</div>
      <div class="site-meta">
        <div class="site-name"><span class="status-dot local"></span><span title="${esc(i.name)}">${esc(i.name)}</span>${i.pinned ? '<span class="pin">★</span>' : ''}</div>
        <div class="site-url" title="${esc(i.url)}">${esc(i.url ? hostOf(i.resolved_url || i.url) : '未配置网址')}</div>
      </div>
    </div>
    <div class="card-badges"><span class="badge-file">${esc(i.group_name || '未分组')}</span>${i.username ? '<span class="badge-mode">有账号</span>' : ''}${i.memo ? '<span class="badge-mode">有备忘</span>' : ''}<span class="card-state local">${i.visits || 0} 次访问</span></div>
    ${i.description ? `<p class="site-desc">${esc(i.description)}</p>` : '<p class="site-desc"></p>'}
    ${(i.tags && i.tags.length) ? `<div class="tags">${i.tags.map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>` : ''}
    <div class="card-foot">${acts}</div>
  </div>`;
}

function renderFav() {
  renderSideFav();
  const kw = keyword;
  let cards = [], title = '', sub = '';
  if (favCat === 'all') {
    const groups = F.groups.filter(g => !kw || groupMatch(g, kw));
    const loose = favSorted(F.items.filter(i => !i.group_id && (!kw || favMatch(i, kw))));
    // 搜索时额外带出命中的已分组收藏，方便直接找到
    const deep = kw ? favSorted(F.items.filter(i => i.group_id && favMatch(i, kw))) : [];
    cards = [...groups.map(groupCardHTML), ...loose.map(favCardHTML), ...deep.map(favCardHTML)];
    title = '全部收藏';
    sub = `${groups.length} 个分组视图 · ${loose.length} 个未分组收藏${kw ? ` · 另有 ${deep.length} 条分组内命中` : ''}`;
  } else if (favCat === 'grouped') {
    const list = favSorted(F.items.filter(i => i.group_id && (!kw || favMatch(i, kw))));
    cards = list.map(favCardHTML); title = '分组';
    sub = `所有分组内的单个网站卡片 · 共 ${list.length} 条（左侧可点某个分组只看它的收藏）`;
  } else if (favCat === 'ungrouped') {
    const list = favSorted(F.items.filter(i => !i.group_id && (!kw || favMatch(i, kw))));
    cards = list.map(favCardHTML); title = '未分组';
    sub = `不在任何分组内的单独收藏卡片 · 共 ${list.length} 条`;
  } else {
    const gid = +favCat.slice(2);
    const g = F.groups.find(x => x.id === gid);
    const list = favSorted(F.items.filter(i => i.group_id === gid && (!kw || favMatch(i, kw))));
    cards = list.map(favCardHTML); title = g ? g.name : '分组';
    sub = `该分组内的单个网站卡片 · 共 ${list.length} 条${g && g.description ? ' · ' + g.description : ''}`;
  }
  $('#grid').innerHTML = cards.join('');
  $('#empty').classList.toggle('hidden', cards.length > 0);
  $('#emptyTitle').textContent = kw ? '没有匹配的收藏' : '这里还是空的';
  $('#emptyText').textContent = kw ? '换个关键词试试' : '用右上角「新增分组 / 新增收藏」开始整理你的内部网址';
  $('#emptyBtn').textContent = '+ 新增收藏';
  $('#viewTitle').textContent = title;
  $('#viewSub').textContent = sub;
  $('#favCrumb').textContent = favCat.startsWith('g:') ? '分组内视图' : (favCat === 'grouped' ? '全部网站卡片' : '');
  // 分组卡片：整卡可点进入分组
  $$('#grid .group-card').forEach(c => c.onclick = (e) => {
    if (e.target.closest('[data-act]')) return;
    favCat = 'g:' + c.dataset.gid; keyword = ''; $('#search').value = ''; render();
  });
  $$('#grid [data-act]').forEach(btn => btn.onclick = (e) => {
    e.stopPropagation();
    const card = btn.closest('.card');
    favAction(card.dataset.fid ? +card.dataset.fid : null, btn.dataset.act, btn.dataset.gid ? +btn.dataset.gid : null);
  });
}

async function favAction(fid, act, gid) {
  try {
    if (act === 'enter') {
      favCat = 'g:' + gid; keyword = ''; $('#search').value = ''; render();
    } else if (act === 'gedit') {
      openGroupModal(F.groups.find(g => g.id === gid));
    } else if (act === 'memo') {
      await openMemo(F.items.find(i => i.id === fid));
    } else if (act === 'open') {
      const i = F.items.find(x => x.id === fid);
      if (!i || !i.url) return toast('该收藏未配置网址', 'err');
      window.open(normalizeURL(i.url), '_blank');
      api(`/api/fav/items/${fid}/visit`, 'POST', {}).then(r => { i.visits = r.item.visits; });
    } else if (act === 'edit') {
      openFavModal(F.items.find(i => i.id === fid));
    }
  } catch (e) { toast(e.message, 'err'); }
}

/* ---------- 分组编辑 ---------- */
function openGroupModal(g) {
  $('#groupModalTitle').textContent = g ? '编辑分组' : '新增分组';
  $('#g_id').value = g ? g.id : '';
  $('#g_name').value = g ? g.name : '';
  $('#g_icon').value = g ? g.icon : '';
  $('#g_description').value = g ? g.description : '';
  $('#g_color').value = g ? (g.color || '') : '';
  $('#g_colorPicker').value = /^#[0-9a-fA-F]{6}$/.test(g && g.color || '') ? g.color : '#8b5cf6';
  $('#btnDeleteGroup').classList.toggle('hidden', !g);
  $('#groupModal').classList.remove('hidden');
  setTimeout(() => $('#g_name').focus(), 50);
}
$('#g_colorPicker').oninput = (e) => $('#g_color').value = e.target.value;
$('#btnSaveGroup').onclick = async () => {
  const id = $('#g_id').value;
  const payload = {
    name: $('#g_name').value.trim(), icon: $('#g_icon').value.trim(),
    color: $('#g_color').value.trim(), description: $('#g_description').value.trim(),
  };
  if (!payload.name) return toast('请填写分组名称', 'err');
  try {
    await api(id ? `/api/fav/groups/${id}` : '/api/fav/groups', id ? 'PUT' : 'POST', payload);
    closeModals(); toast(id ? '分组已保存' : '分组已创建', 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};
$('#btnDeleteGroup').onclick = async () => {
  const id = $('#g_id').value;
  if (!confirm('删除这个分组？组内收藏会变成「未分组」，不会被删除。')) return;
  try {
    await api(`/api/fav/groups/${id}`, 'DELETE');
    closeModals(); favCat = 'all'; toast('分组已删除', 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};

/* ---------- 收藏编辑 ---------- */
function openFavModal(i) {
  $('#favModalTitle').textContent = i ? '编辑收藏' : '新增收藏';
  $('#v_id').value = i ? i.id : '';
  const defGroup = favCat.startsWith('g:') ? favCat.slice(2) : '';
  $('#v_group').innerHTML = '<option value="">未分组</option>' +
    F.groups.map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join('');
  $('#v_group').value = i ? (i.group_id || '') : defGroup;
  $('#v_name').value = i ? i.name : '';
  $('#v_url').value = i ? i.url : '';
  $('#v_icon').value = i ? i.icon : '';
  $('#v_tags').value = i ? (i.tags || []).join(', ') : '';
  $('#v_description').value = i ? i.description : '';
  $('#v_color').value = i ? (i.color || '') : '';
  $('#v_colorPicker').value = /^#[0-9a-fA-F]{6}$/.test(i && i.color || '') ? i.color : '#2563eb';
  $('#btnDeleteFav').classList.toggle('hidden', !i);
  $('#favModal').classList.remove('hidden');
  setTimeout(() => $('#v_name').focus(), 50);
}
$('#v_colorPicker').oninput = (e) => $('#v_color').value = e.target.value;
$('#btnSaveFav').onclick = async () => {
  const id = $('#v_id').value;
  const payload = {
    name: $('#v_name').value.trim(), url: $('#v_url').value.trim(),
    group_id: $('#v_group').value || null, icon: $('#v_icon').value.trim(),
    color: $('#v_color').value.trim(), description: $('#v_description').value.trim(),
    tags: $('#v_tags').value.split(/[,，]/).map(x => x.trim()).filter(Boolean),
  };
  if (!payload.name) return toast('请填写收藏名称', 'err');
  try {
    await api(id ? `/api/fav/items/${id}` : '/api/fav/items', id ? 'PUT' : 'POST', payload);
    closeModals(); toast(id ? '收藏已保存' : '收藏已添加', 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};
$('#btnDeleteFav').onclick = async () => {
  const id = $('#v_id').value;
  if (!confirm('确定删除这条收藏吗？')) return;
  try { await api(`/api/fav/items/${id}`, 'DELETE'); closeModals(); toast('已删除', 'ok'); await refresh(); }
  catch (e) { toast(e.message, 'err'); }
};

/* ---------- 备忘录：账号密码 + 备忘文本 ---------- */
let memoItem = null;
async function openMemo(i) {
  if (!i) return;
  try {
    const r = await api(`/api/fav/items/${i.id}/memo`);
    const m = r.memo;
    memoItem = i;
    $('#memoTitle').textContent = `备忘录 · ${i.name}`;
    $('#memoLink').innerHTML = m.url
      ? `<span class="memo-link-lbl">网址</span><a href="${esc(normalizeURL(m.url))}" target="_blank" rel="noopener">${esc(m.url)}</a>`
      : '<span class="memo-link-lbl">网址</span><span>未配置网址</span>';
    $('#m_username').value = m.username || '';
    $('#m_password').value = m.password || '';
    $('#m_password').type = 'password'; $('#btnPeekPwd').textContent = '显示';
    $('#m_account_note').value = m.account_note || '';
    $('#m_memo').value = m.memo || '';
    $('#memoTip').textContent = '';
    $('#memoModal').classList.remove('hidden');
  } catch (e) { toast(e.message, 'err'); }
}
$('#btnPeekPwd').onclick = () => {
  const p = $('#m_password');
  const show = p.type === 'password';
  p.type = show ? 'text' : 'password';
  $('#btnPeekPwd').textContent = show ? '隐藏' : '显示';
};
$('#btnCopyPwd').onclick = () => copyText($('#m_password').value, '密码');
$('#memoModal').addEventListener('input', () => { $('#memoTip').textContent = '● 有未保存的修改'; });
$('#btnSaveMemo').onclick = async () => {
  if (!memoItem) return;
  const payload = {
    username: $('#m_username').value, password: $('#m_password').value,
    account_note: $('#m_account_note').value, memo: $('#m_memo').value,
  };
  try {
    await api(`/api/fav/items/${memoItem.id}/memo`, 'PUT', payload);
    $('#memoTip').textContent = '已保存';
    toast('备忘录已保存', 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};

/* ---------- 全局事件 ---------- */
$('#btnAdd').onclick = () => openModal(null);
$('#btnAddGroup').onclick = () => openGroupModal(null);
$('#btnAddFav').onclick = () => openFavModal(null);
$('#emptyBtn').onclick = () => appMode === 'fav' ? openFavModal(null) : openModal(null);
$('#btnSettings').onclick = openSettings;
$('#btnCheckAll').onclick = async () => {
  const b = $('#btnCheckAll'); b.disabled = true; b.querySelector('span').textContent = '检测中…';
  try { const r = await api('/api/check-all', 'POST', {}); toast(`检测完成：${r.stats.online} 在线 / ${r.stats.total} 总数`, 'ok'); await refresh(); }
  catch (e) { toast(e.message, 'err'); }
  finally { b.disabled = false; b.querySelector('span').textContent = '检测'; }
};
$('#btnStopAll').onclick = async () => {
  const n = S.sites.filter(s => s.pid).length;
  if (!n) return toast('当前没有运行中的服务');
  if (!confirm(`确定停止全部 ${n} 个服务吗？前台控制台窗口会一并关闭。`)) return;
  try {
    const r = await api('/api/stop-all', 'POST', {});
    toast(`已停止 ${r.results.length} 个服务`, 'ok'); await refresh();
  } catch (e) { toast(e.message, 'err'); }
};
$('#btnTheme').onclick = () => {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  localStorage.setItem('localhub-theme', next);
  api('/api/settings', 'PUT', { theme: next }).catch(() => {});
};
$('#search').oninput = (e) => { keyword = e.target.value.trim().toLowerCase(); render(); };
$('#sortSel').onchange = (e) => { sortBy = e.target.value; render(); };
$('#onlineOnlyToggle').onclick = (e) => { onlineOnly = !onlineOnly; e.target.classList.toggle('on', onlineOnly); render(); };
$$('[data-close]').forEach(el => el.onclick = closeModals);
$$('.modal-mask,.drawer-mask').forEach(m => m.onclick = (e) => {
  if (e.target === m) { closeModals(); clearInterval(logTimer); }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeModals(); clearInterval(logTimer); }
  if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); $('#search').focus(); }
});

/* 初始化 */
(async () => {
  const theme = localStorage.getItem('localhub-theme') || 'light';
  document.documentElement.dataset.theme = theme;
  const qs = new URLSearchParams(location.search);
  const qp = qs.get('mode');
  if (qp === 'fav' || qp === 'hub') { appMode = qp; localStorage.setItem('localhub-mode', qp); }
  const qc = qs.get('cat');
  if (qc && (['all', 'grouped', 'ungrouped'].includes(qc) || /^g:\d+$/.test(qc))) favCat = qc;
  applyAppMode();
  await refresh();
  setInterval(() => refresh(), 30000);
})();
