import { icon } from './icons.js';

const $ = selector => document.querySelector(selector);
const modal = $('#modal');
const promptBox = $('#prompt');
const key = 'posekit.draft.v1';
const maxDeckSize = 160;
const numberOrder = new Intl.Collator('en', { numeric: true });
const compareCode = (a, b) => numberOrder.compare(a.display_code, b.display_code);
const compareTitle = (a, b) => a.title.localeCompare(b.title, 'zh-CN');
const blank = () => ({ id: null, title: '人像摆姿速查卡', per_page: 12, codes: [] });
let draft = blank();
let poses = [], categories = [], decks = [], visible = [];
let byCode = new Map(), groups = new Map();
let filter = 'all', display = 'grid', dragCode, toastTimer;
let upload, uploadUrl, previewUrl, previewPage, previewToken = 0;

const esc = text => String(text ?? '').replace(/[&<>"']/g, ch => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[ch]);
const image = (p, thumb = true) => `/api/poses/${p.code}/image?thumb=${thumb}&v=${p.version}`;
const pages = () => Math.ceil(draft.codes.length / draft.per_page);
const selected = code => draft.codes.includes(code);
const button = (action, label, glyph, value = '', cls = '') =>
  `<button type="button" data-action="${action}" data-value="${value}" class="icon-button ${cls}"
    title="${esc(label)}" aria-label="${esc(label)}">${icon(glyph)}</button>`;
const heading = title => `<div class="dialog-header"><h2 id="modal-title">${title}</h2>
  ${button('close', '关闭', 'close')}</div>`;

document.querySelectorAll('[data-icon]').forEach(el => el.outerHTML = icon(el.dataset.icon));

function toast(message, error = false) {
  clearTimeout(toastTimer);
  $('#toast').textContent = message;
  $('#toast').className = `show${error ? ' error' : ''}`;
  (promptBox.open ? promptBox : modal.open ? modal : document.body).append($('#toast'));
  toastTimer = setTimeout(() => $('#toast').className = '', error ? 4200 : 2400);
}

async function request(path, method = 'GET', body) {
  const headers = { 'X-PoseKit': '1' };
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  const response = await fetch(`/api/${path}`, { method, headers, body });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || '操作失败，请确认本地服务正常运行');
  }
  if (response.status === 204) return;
  return path.startsWith('render/') ? response.blob() : response.json();
}

async function refresh(first = false) {
  ({ poses, categories, decks } = await request('library'));
  if (!categories[0]?.prefix) {
    // An already running server can serve new JS before its database upgrade.
    document.querySelectorAll('button, input, select').forEach(el => el.disabled = true);
    $('#poses').innerHTML = `<div class="empty"><h3>请重启工坊以启用分类编号</h3>
      在原服务的终端按 Control+C，重新双击 start.command，再刷新此页。<br>原有卡组和草稿会保留。</div>`;
    return;
  }
  byCode = new Map(poses.map(p => [p.code, p]));
  groups = new Map(categories.map(c => [c.id, c]));
  if (first) {
    const starter = decks.find(d => d.id === 2);
    if (starter) draft = structuredClone(starter);
    try {
      const saved = JSON.parse(localStorage.getItem(key));
      if (saved && Array.isArray(saved.codes) && [6, 9, 12].includes(saved.per_page)) draft = saved;
    } catch { /* Private browsing may disable local storage. */ }
  }
  draft.codes = draft.codes.filter(code => byCode.has(code));
  if (!decks.some(d => d.id === draft.id)) draft.id = null;
  renderCategories();
  renderDraft();
}

function persist() {
  try { localStorage.setItem(key, JSON.stringify(draft)); } catch { /* Saving to the library still works. */ }
}

function renderCategories() {
  const item = (id, label, count, marker) => `<button data-action="filter" data-value="${id}"
      aria-pressed="${filter === id}" class="category ${filter === id ? 'active' : ''}">
    ${marker}<span>${label}</span><small>${count}</small></button>`;
  $('#categories').innerHTML = `
    ${item('all', '全部姿势', poses.length, icon('grid', 19))}
    ${item('favorites', '我的收藏', poses.filter(p => p.favorite).length, icon('heart', 19))}
    <h3>姿势分类</h3>
    ${categories.map(c => item(c.id, c.name, poses.filter(p => p.category === c.id).length,
      `<b class="prefix" style="color:${c.color}">${c.prefix}</b>`)).join('')}`;
}

function favoriteButton(p) {
  return button('favorite', (p.favorite ? '取消收藏' : '收藏') + p.title, 'heart', p.code,
    'favorite' + (p.favorite ? ' on' : ''));
}

function poseCard(p) {
  const group = groups.get(p.category);
  const added = selected(p.code);
  return `<article class="pose ${added ? 'added' : ''}" data-code="${p.code}">
    <button class="pose-open" data-action="detail" data-value="${p.code}" aria-label="查看${esc(p.title)}">
      <span class="code">${p.display_code}</span>
      <span class="art"><img src="${image(p)}" loading="lazy" alt="${esc(p.title)}"></span>
      <span class="caption"><b>${esc(p.title)}</b><span class="tag" style="--dot:${group.color}">${group.name}</span></span>
      ${display === 'list' ? `<span class="action-text">${esc([p.step1, p.step2, p.step3].join('，'))}</span>` : ''}
    </button>
    ${favoriteButton(p)}
    ${button('toggle', (added ? '移除' : '加入') + p.title, added ? 'check' : 'plus', p.code, 'toggle')}
  </article>`;
}

function renderPoses() {
  const query = $('#search').value.toLowerCase().trim();
  visible = poses.filter(p => {
    const match = filter === 'all' || (filter === 'favorites' ? p.favorite : filter === p.category);
    return match && [p.display_code, p.title, p.step1, p.step2, p.step3, p.eyes, p.camera, groups.get(p.category).name]
      .join(' ').toLowerCase().includes(query);
  });
  if ($('#sort').value === 'code') visible.sort(compareCode);
  if ($('#sort').value === 'new') visible.reverse();
  if ($('#sort').value === 'title') visible.sort(compareTitle);
  $('#heading').textContent = groups.get(filter)?.name || (filter === 'all' ? '全部姿势' : '我的收藏');
  $('#total').textContent = visible.length;
  const all = $('[data-action="all"]');
  all.disabled = !visible.some(p => !selected(p.code));
  all.title = '将筛选结果按当前顺序加入速查卡';
  $('#poses').className = display;
  $('#poses').innerHTML = visible.map(poseCard).join('') || `<div class="empty">
    ${icon(query ? 'search' : filter === 'favorites' ? 'heart' : 'stack', 36)}
    <h3>${query ? '没有匹配的姿势' : filter === 'favorites' ? '还没有收藏的姿势' : '此分类还没有姿势'}</h3>
    ${query ? '<button class="secondary" data-action="reset">清除搜索</button>' :
      filter === 'favorites' ? '点击姿势右上角的爱心即可收藏' :
      `<button class="secondary" data-action="add">${icon('plus')}添加姿势</button>`}
    </div>`;
}

function layouts() {
  return [6, 9, 12].map(n => {
    const cols = n === 6 ? 2 : 3;
    const cells = `<span class="cells" style="--cols:${cols}">${'<i></i>'.repeat(n)}</span>`;
    return `<button data-action="layout" data-value="${n}" aria-pressed="${n === draft.per_page}"
      class="${n === draft.per_page ? 'active' : ''}">${cells}${n} 式</button>`;
  }).join('');
}

function renderDraft(redraw = true) {
  persist();
  if (redraw) renderPoses();
  $('#title').value = draft.title;
  $('#layouts').innerHTML = layouts();
  const count = draft.codes.length;
  $('#count').textContent = $('#mobile-count').textContent = count;
  $('#selection-sort').disabled = count < 2;
  $('#summary').textContent = `A4 竖版 · 共 ${pages()} 页`;
  for (const action of ['save', 'preview', 'clear']) $(`.builder [data-action="${action}"]`).disabled = !count;
  $('#selected').innerHTML = draft.codes.map((code, i) => {
    const p = byCode.get(code);
    return `<li draggable="true" data-code="${code}">
      <span class="handle" draggable="true" title="拖动排序">${icon('grip', 16)}</span>
      <button data-action="detail" data-value="${code}" draggable="true" class="mini">
        <img alt="" draggable="false" src="${image(p)}">
        <span><b>${esc(p.title)}</b><small>${p.display_code} · ${groups.get(p.category).name}</small></span>
      </button>
      <div class="move">
        ${i ? button('move-up', '上移' + p.title, 'up', code) : ''}
        ${i < count - 1 ? button('move-down', '下移' + p.title, 'down', code) : ''}
      </div>
      ${button('toggle', '从卡中移除' + p.title, 'close', code, 'remove')}
    </li>`;
  }).join('') || `<li class="empty">${icon('cards', 36)}<h3>从资产库加入姿势</h3>点击姿势卡片上的 ＋ 开始编排</li>`;
}

function toggle(code) {
  if (selected(code)) draft.codes = draft.codes.filter(c => c !== code);
  else {
    if (draft.codes.length >= maxDeckSize) throw new Error(`一套速查卡最多加入 ${maxDeckSize} 个姿势`);
    draft.codes.push(code);
  }
  renderDraft();
  if (modal.open && modal.className === 'detail') detail(code);
}

function move(code, target) {
  const current = draft.codes.indexOf(code);
  if (target < 0 || target >= draft.codes.length || current < 0 || current === target) return;
  draft.codes.splice(current, 1);
  draft.codes.splice(target, 0, code);
  renderDraft(false);
  $(`#selected [data-code="${code}"]`).scrollIntoView({ block: 'nearest' });
}

$('#selection-sort').onchange = e => {
  const menu = e.target;
  const [field, direction] = menu.value.split('-');
  if (field === 'reverse') {
    draft.codes.reverse();
  } else {
    const compare = field === 'code' ? compareCode : compareTitle;
    const sign = direction === 'desc' ? -1 : 1;
    draft.codes.sort((a, b) => sign * compare(byCode.get(a), byCode.get(b)));
  }
  toast(field === 'reverse' ? '已反转当前顺序' : `已按${menu.selectedOptions[0].text}排列`);
  menu.value = '';
  renderDraft(false);
  $('#selected').scrollTop = 0;
};

$('#selected').addEventListener('dragstart', e => {
  const row = e.target.closest('[data-code]');
  if (!row) return;
  dragCode = row.dataset.code;
  e.dataTransfer.setData('text/plain', dragCode);
  e.dataTransfer.effectAllowed = 'move';
  row.classList.add('dragging');
});
$('#selected').addEventListener('dragover', e => {
  if (!dragCode) return;
  e.preventDefault();
  $('#selected .over')?.classList.remove('over');
  e.target.closest('[data-code]')?.classList.add('over');
});
function endDrag() {
  dragCode = null;
  $('#selected .dragging')?.classList.remove('dragging');
  $('#selected .over')?.classList.remove('over');
}
$('#selected').addEventListener('dragend', endDrag);
$('#selected').addEventListener('drop', e => {
  e.preventDefault();
  const target = e.target.closest('[data-code]')?.dataset.code;
  if (dragCode && target) move(dragCode, draft.codes.indexOf(target));
  endDrag();
});

function releaseUrls() {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  if (uploadUrl) URL.revokeObjectURL(uploadUrl);
  previewUrl = uploadUrl = upload = null;
  previewToken++;
}

function show(type, html) {
  releaseUrls();
  document.body.append($('#toast'));
  modal.className = type;
  modal.innerHTML = html;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}

modal.addEventListener('close', () => {
  releaseUrls();
  document.body.append($('#toast'));
  $('nav .active')?.classList.remove('active');
  $('nav [data-action="library"]').classList.add('active');
});

function ask(title, content, confirm, danger = false, alternative = '') {
  document.body.append($('#toast'));
  promptBox.innerHTML = `<form method="dialog">
    <h2 id="prompt-title">${title}</h2>${content}
    <div class="dialog-footer">
      <button class="secondary" value="cancel" formnovalidate>取消</button>
      ${alternative ? `<button value="copy" class="secondary">${alternative}</button>` : ''}
      <button value="yes" class="${danger ? 'danger' : 'primary'}">${confirm}</button>
    </div></form>`;
  promptBox.returnValue = 'cancel';
  promptBox.showModal();
  return new Promise(resolve => promptBox.addEventListener('close', () => {
    document.body.append($('#toast'));
    resolve(promptBox.returnValue);
  }, { once: true }));
}

function detail(code) {
  const p = byCode.get(code);
  const category = groups.get(p.category);
  show('detail', `${heading('姿势详情')}
    <div class="detail-body">
      <div class="detail-art"><img src="${image(p, false)}" alt="${esc(p.title)}">${favoriteButton(p)}</div>
      <section>
        <div class="row"><span class="code">${p.display_code}</span><span class="tag" style="--dot:${category.color}">${category.name}</span></div>
        <h1>${esc(p.title)}</h1>
        <h3>动作口令</h3>
        <ol>${[p.step1, p.step2, p.step3].map(s => `<li>${esc(s)}</li>`).join('')}</ol>
        <p>${icon('eye')}视线<span>${esc(p.eyes)}</span></p>
        <p>${icon('camera')}机位<span>${esc(p.camera)}</span></p>
        <small>原图 ${p.width} × ${p.height} px</small>
      </section>
    </div>
    <div class="dialog-footer">
      <button class="quiet red" data-action="delete" data-value="${code}">${icon('trash')}删除</button><span class="spacer"></span>
      <button class="secondary" data-action="edit" data-value="${code}">${icon('edit')}编辑</button>
      <button class="primary" data-action="toggle" data-value="${code}">${selected(code) ? icon('check') + '已加入 · 移除' : icon('plus') + '加入速查卡'}</button>
    </div>`);
}

function edit(code) {
  const p = byCode.get(code);
  const chosen = p?.category || (groups.has(filter) ? filter : '');
  const field = (name, label, placeholder, limit = 10) =>
    `<label>${label}<input name="${name}" maxlength="${limit}" value="${esc(p?.[name])}" required
      placeholder="${placeholder}" pattern=".*\\S.*" title="请填写有效内容"></label>`;
  show('editor', `${heading(p ? `编辑姿势 · ${p.display_code}` : '添加姿势')}
    <form id="pose-form">
      <div class="edit-body">
        <div class="upload-pane">
          <label class="drop-zone" id="drop">
            <input type="file" id="upload" accept="image/png,image/jpeg,image/webp">
            <img id="uploaded" alt="" ${p ? `src="${image(p, false)}"` : 'hidden'}>
            <span>${icon('upload')}<b id="upload-label">${p ? '更换图片' : '点击或拖入图片'}</b></span>
          </label>
          <small>PNG、JPG、WebP · 最大 20 MB<br>建议使用白底高清全身图</small>
        </div>
        <div class="fields">
          <div class="pair">
            ${field('title', '姿势名称', '如：交叉点地')}
            <label>分类<select name="category" required>
              <option value="" disabled ${chosen ? '' : 'selected'}>选择分类</option>
              ${categories.map(c => `<option value="${c.id}" ${c.id === chosen ? 'selected' : ''}>${c.prefix} · ${c.name}</option>`).join('')}
            </select></label>
          </div>
          ${field('step1', '动作口令 1', '如：右手插兜', 12)}
          ${field('step2', '动作口令 2', '如：右脚跨到左脚前', 12)}
          ${field('step3', '动作口令 3', '如：脚尖点地', 12)}
          <div class="pair">${field('eyes', '视线', '看镜头浅笑')}${field('camera', '机位', '正面腰高平拍')}</div>
        </div>
      </div>
      <div class="dialog-footer"><button type="button" data-action="close" class="secondary">取消</button>
        <button type="submit" class="primary">${p ? '保存修改' : '添加到资产库'}</button></div>
    </form>`);
  function choose(file) {
    if (!file) return;
    if (file.size > 20 * 1024 * 1024 || !['image/png','image/jpeg','image/webp'].includes(file.type)) {
      return toast('请选择 20 MB 以内的 PNG、JPG 或 WebP 图片', true);
    }
    if (uploadUrl) URL.revokeObjectURL(uploadUrl);
    upload = file;
    uploadUrl = URL.createObjectURL(file);
    $('#uploaded').src = uploadUrl;
    $('#uploaded').hidden = false;
    $('#upload-label').textContent = '更换图片';
  }
  $('#upload').onchange = e => choose(e.target.files[0]);
  $('#drop').ondragover = e => { e.preventDefault(); $('#drop').classList.add('over'); };
  $('#drop').ondragleave = () => $('#drop').classList.remove('over');
  $('#drop').ondrop = e => {
    e.preventDefault();
    $('#drop').classList.remove('over');
    choose(e.dataTransfer.files[0]);
  };
  $('#pose-form').onsubmit = async e => {
    e.preventDefault();
    if (!p && !upload) return toast('请先选择姿势图片', true);
    const body = new FormData();
    body.set('fields', JSON.stringify(Object.fromEntries(new FormData(e.target))));
    if (upload) body.set('image', upload);
    const submit = e.submitter || e.target.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const result = await request(p ? `poses/${code}` : 'poses', p ? 'PUT' : 'POST', body);
      if (!p) {
        $('#search').value = '';
        $('#sort').value = 'new';
        filter = 'all';
        $('main').scrollTop = 0;
      }
      await refresh();
      modal.close();
      const number = byCode.get(result.code).display_code;
      if (p && p.display_code !== number) toast(`编号已从 ${p.display_code} 改为 ${number}，关联的速查卡已同步`);
      else toast(p ? '已更新姿势，关联的速查卡已同步' : `${number} 已加入资产库`);
    } catch (err) { toast(err.message, true); }
    finally { submit.disabled = false; }
  };
}

async function deletePose(code) {
  const used = decks.filter(d => d.codes.includes(code));
  const empty = used.filter(d => d.codes.length === 1).length;
  const message = `删除后无法撤销。${used.length ? `此姿势也会从 ${used.length} 套速查卡中移除。` : ''}
    ${empty ? `其中 ${empty} 套会因不再包含姿势而一并删除。` : ''}`;
  if (await ask(`删除「${esc(byCode.get(code).title)}」？`, `<p>${message}</p>`, '删除', true) !== 'yes') return;
  await request(`poses/${code}`, 'DELETE');
  await refresh();
  modal.close();
  toast('已删除姿势');
}

function payload() {
  const { title, per_page, codes } = draft;
  if (!title.trim()) throw new Error('请先输入速查卡标题');
  return { title: title.trim(), per_page, codes };
}

async function save() {
  const existing = decks.find(d => d.id === draft.id);
  const choice = await ask('保存速查卡', `<label>速查卡标题<input id="save-title" required maxlength="28"
    pattern=".*\\S.*" value="${esc(draft.title)}"></label>
    <p>${draft.codes.length} 式 · 每页 ${draft.per_page} 式 · A4 共 ${pages()} 页</p>`,
    existing ? '更新原卡' : '保存', false, existing ? '另存为新卡' : '');
  if (choice === 'cancel') return;
  draft.title = $('#save-title').value.trim();
  $('#title').value = draft.title;
  const update = existing && choice === 'yes';
  const result = await request(update ? `decks/${draft.id}` : 'decks', update ? 'PUT' : 'POST', payload());
  draft.id = result.id;
  await refresh();
  toast('已保存到「我的速查卡」');
}

function savedCards() {
  $('nav [data-action="library"]').classList.remove('active');
  $('nav [data-action="decks"]').classList.add('active');
  show('saved', `${heading('我的速查卡')}
    <div class="decks">
      <button class="create-deck" data-action="new">${icon('plus', 26)}新建速查卡</button>
      ${decks.map(d => `<article class="deck">
        <button data-action="open" data-value="${d.id}" title="打开并编排">
          <span class="cover">${d.codes.slice(0, 3).map(c => `<img src="${image(byCode.get(c))}" alt="">`).join('')}</span>
          <b>${esc(d.title)}</b>
          <small>${d.codes.length} 式 · 每页 ${d.per_page} 式 · ${Math.ceil(d.codes.length / d.per_page)} 页</small>
        </button>
        ${button('drop-deck', `删除${d.title}`, 'trash', d.id, 'delete-deck')}
      </article>`).join('')}
    </div>`);
}

async function switchDraft(id) {
  const current = decks.find(d => d.id === draft.id);
  const changed = !current || draft.title !== current.title || draft.per_page !== current.per_page ||
    draft.codes.join() !== current.codes.join();
  if (draft.codes.length && changed && await ask('放弃当前编排？', '<p>尚未保存的编排会被替换，资产库和已保存的卡片不受影响。</p>', '继续') !== 'yes') return;
  draft = id ? structuredClone(decks.find(d => d.id === id)) : blank();
  modal.close();
  document.body.dataset.panel = '';
  renderDraft();
  $('#selected').scrollTop = 0;
  if (id && matchMedia('(max-width: 960px)').matches) document.body.dataset.panel = 'builder';
  toast(id ? '已载入速查卡' : '已新建空白速查卡');
}

async function renderPage(page) {
  const token = ++previewToken;
  previewPage = page;
  $('#page').textContent = `${page} / ${pages()}`;
  $('[data-action="prev"]').disabled = page === 1;
  $('[data-action="next"]').disabled = page === pages();
  $('#paper').innerHTML = '<span class="loading">正在排版…</span>';
  try {
    const blob = await request(`render/preview?page=${page}`, 'POST', payload());
    if (token !== previewToken) return;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(blob);
    $('#paper').innerHTML = `<button data-action="zoom" aria-label="切换预览大小"><img src="${previewUrl}" alt="打印预览第 ${page} 页"></button>`;
  } catch (err) {
    if (token === previewToken) $('#paper').textContent = err.message;
  }
}

function preview() {
  payload();
  const low = draft.codes.map(code => byCode.get(code)).filter(p => {
    const [l, t, r, b] = p.box;
    const width = draft.per_page === 6 ? 44.6 : 28.6;
    const height = draft.per_page === 12 ? 57.8 : 80.3;
    return Math.max((r - l) / width, (b - t) / height) * 25.4 < 300;
  }).map(p => p.display_code);
  show('preview', `${heading('打印预览')}
    <div class="preview-body">
      <div class="proof">
        <div id="paper"></div>
        <div class="pager">${button('prev', '上一页', 'left')}<span id="page"></span>
          ${button('next', '下一页', 'right')}${button('zoom', '切换预览大小', 'zoom')}</div>
      </div>
      <section>
        <h2>${esc(draft.title)}</h2>
        <p>${draft.codes.length} 式 · 每页 ${draft.per_page} 式 · 共 ${pages()} 页</p>
        <h3>A4 竖版 · 210 × 297 mm</h3>
        <p>打印时选择实际大小（100%）。${pages() > 1 ? '双面打印请选择长边翻转。' : ''}</p>
        ${low.length ? `<p class="warning">以下原图在当前排版下低于 300 PPI：${low.join('、')}</p>` : ''}
        <div class="export-actions">
          <button class="primary" data-action="export" data-value="pdf">${icon('download')}下载 PDF</button>
          <small>嵌入字体 · 矢量文字与高清配图</small>
          <button class="secondary" data-action="export" data-value="png">${icon('download')}下载 PNG${pages() > 1 ? '（ZIP）' : ''}</button>
          <small>300 DPI · ${pages() > 1 ? '每页一张，打包下载' : '高清整页图片'}</small>
        </div>
      </section>
    </div>`);
  renderPage(1);
}

async function download(kind, target) {
  const data = payload();
  const label = target.innerHTML;
  target.disabled = true;
  target.textContent = '正在生成…';
  try {
    const file = await request(`render/${kind}`, 'POST', data);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(file);
    const ext = file.type === 'application/zip' ? 'zip' : kind;
    a.download = `${data.title}-${data.codes.length}式.${ext}`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  } finally {
    target.disabled = false;
    target.innerHTML = label;
  }
}

function guide() {
  show('guide-dialog', `${heading('使用指南')}<section>
    <h3>01　管理姿势</h3><p>点击插画查看口令、编辑分类或更换图片。编号由分类字母和序号组成，例如 A01 是站姿。修改分类会自动换号，关联的速查卡同步更新。改回原分类可恢复原编号。</p>
    <h3>02　编排速查卡</h3><p>点 ＋ 加入，点 ✓ 移除。「全部加入」会按当前筛选顺序追加。点「已选姿势」旁的「排序」可按编号或名称排列，也可反转当前顺序。拖动或用上下箭头微调。选择每页 6、9 或 12 式，自动分页。</p>
    <h3>03　保存与打印</h3><p>标题可直接修改。保存到「我的速查卡」后可以继续编辑或另存。预览时点击纸张放大，导出 PDF 或 300 DPI PNG。</p>
    <h3>本地存储</h3><p>草稿保留在当前浏览器。资产和已保存的速查卡存放在本机，备份时请保留项目中的 data 和 assets 文件夹。</p>
    </section>`);
}

async function act(target) {
  const { action, value } = target.dataset;
  switch (action) {
    case 'library': case 'dismiss': document.body.dataset.panel = ''; break;
    case 'categories': case 'builder': document.body.dataset.panel = action; break;
    case 'guide': guide(); break;
    case 'close': modal.close(); break;
    case 'filter':
      filter = value;
      document.body.dataset.panel = '';
      renderCategories();
      $('#search').value = '';
      renderPoses();
      $('main').scrollTop = 0;
      break;
    case 'reset': $('#search').value = ''; renderPoses(); break;
    case 'grid': case 'list':
      $('.views .active').classList.remove('active');
      target.classList.add('active');
      display = action;
      renderPoses();
      break;
    case 'favorite': {
      const p = byCode.get(value);
      const result = await request(`poses/${value}/favorite?value=${!p.favorite}`, 'PUT');
      p.favorite = result.favorite;
      renderCategories();
      renderPoses();
      if (modal.open) detail(value);
      break;
    }
    case 'all': {
      const codes = [...new Set([...draft.codes, ...visible.map(p => p.code)])];
      if (codes.length > maxDeckSize) throw new Error(`一套最多 ${maxDeckSize} 式，请缩小筛选范围`);
      toast(`已加入 ${codes.length - draft.codes.length} 个姿势`);
      draft.codes = codes;
      renderDraft();
      break;
    }
    case 'toggle': toggle(value); break;
    case 'move-up': case 'move-down': move(value, draft.codes.indexOf(value) + (action === 'move-up' ? -1 : 1)); break;
    case 'layout': draft.per_page = Number(value); renderDraft(false); break;
    case 'clear':
      if (await ask('清空已选姿势？', '<p>只清空当前编排，不删除资产或已保存的速查卡。</p>', '清空') === 'yes') {
        draft.codes = [];
        renderDraft();
      }
      break;
    case 'add': case 'edit': edit(value); break;
    case 'detail': detail(value); break;
    case 'delete': await deletePose(value); break;
    case 'save': await save(); break;
    case 'decks': savedCards(); break;
    case 'new': case 'open': await switchDraft(Number(value)); break;
    case 'drop-deck':
      if (await ask('删除这套速查卡？', '<p>删除后无法撤销，原有姿势资产将保留。</p>', '删除', true) === 'yes') {
        await request(`decks/${value}`, 'DELETE');
        await refresh();
        savedCards();
      }
      break;
    case 'preview': preview(); break;
    case 'prev': case 'next': renderPage(previewPage + (action === 'prev' ? -1 : 1)); break;
    case 'zoom': $('#paper').classList.toggle('zoom'); break;
    case 'export': await download(value, target); break;
  }
}

document.addEventListener('click', e => {
  const target = e.target.closest('[data-action]');
  if (target) act(target).catch(err => toast(err.message, true));
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !modal.open && !promptBox.open) document.body.dataset.panel = '';
});
$('#title').oninput = e => { draft.title = e.target.value; persist(); };
$('#search').oninput = $('#sort').onchange = () => { renderPoses(); $('main').scrollTop = 0; };
refresh(true).catch(err => toast('无法载入资产库：' + err.message, true));
