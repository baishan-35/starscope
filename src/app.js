/* Starscope — application logic. Works both as a linked static site and as
 * an inlined single-file page. Data comes from window.SNAPSHOT (site build)
 * or the #repo-data JSON script (single-file build). */
const DATA = window.SNAPSHOT || JSON.parse(document.getElementById('repo-data').textContent);
/* Progressive loading: the cumulative catalogue is sharded into data/repos-N.js
 * chunks. The first chunk is linked synchronously in the page; further chunks
 * stream in on scroll / "show all". The single-file build inlines the full
 * payload and never sets window.REPOS_CHUNKS, so it stays in classic mode.
 * Momentum (trending/newstars) ships in its own momentum.js, also linked up
 * front, so switching to those views is instant. */
const SHARDED = !!window.REPOS_CHUNKS;
if (SHARDED) {
  DATA.repos = (window.REPOS_CHUNKS || []).filter(Boolean).flat();
  if (window.SNAPSHOT_MOMENTUM) {
    DATA.trending = window.SNAPSHOT_MOMENTUM.trending || {};
    DATA.newstars = window.SNAPSHOT_MOMENTUM.newstars || {};
  }
}
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => n >= 1000 ? (n/1000).toFixed(1).replace(/\.0$/,'') + 'k' : String(n);
const int = n => Number(n||0).toLocaleString('en-US');
const uniq = a => [...new Set(a)];
/* i18n scaffold (src/i18n.js): t() maps Chinese source strings to English
 * when the UI language is en; Chinese is the fallback and the source of truth. */
const EN = () => !!(window.STASCOPE_I18N && window.STASCOPE_I18N.lang === 'en');

const PAGE_SIZE = 60;
const ONLINE_PAGE_SIZE = 100;
const ONLINE_MAX_PAGES = 10;

const SORTS = {
  total:[['stars','星标总数'],['pushed','最近更新'],['forks','Fork 数'],['created','创建时间']],
  rising:[['gain','新增星标'],['ratio','涨幅'],['stars','星标总数'],['created','创建时间']],
  new:[['spd','日均涨星'],['stars','星标总数'],['created','创建时间']],
  tags:[['stars','星标总数'],['updated','最近更新'],['created','创建时间']]
};
const HINTS = {
  total:'累计目录：把已收录项目按星标从高到低完整列出，不截断。老项目有先发优势，涨得快的新项目通常排在后面。',
  rising:'涨势目录：按时间窗口内的新增星标从高到低完整列出已收录项目。涨幅 = 新增 ÷ 总星标，小基数高增长会浮到前面。',
  new:'新星目录：只看近期新建且已起量的项目，按「日均涨星」完整列出，用来找还没长成巨头但跑得很快的工具。',
  tags:'标签探索：点项目上的 #标签、从标签云选一个，或直接输入标签。先给快照内的项目，再实时向 GitHub API 查询该标签下的其他项目。'
};
const SUBDEFAULT = {total:'all', rising:'daily', new:'90d', tags:''};
const VIEWNAME = {total:'累计目录', rising:'涨势目录', new:'新星目录', tags:'标签探索'};
const SINCE_LABEL = {30:'近 1 个月更新', 180:'近半年更新', 365:'近 1 年更新'};
const LANG_COLOR = {JavaScript:'#f1e05a',TypeScript:'#3178c6',Python:'#3572A5',Rust:'#dea584',Go:'#00ADD8',Java:'#b07219','C++':'#f34b7d',C:'#555555','C#':'#178600',Ruby:'#701516',PHP:'#4F5D95',Swift:'#F05138',Kotlin:'#A97BFF',Dart:'#00B4AB',Shell:'#89e051',HTML:'#e34c26',CSS:'#563d7c',Vue:'#41b883',Lua:'#000080',Scala:'#c22d40',Zig:'#ec915c',Markdown:'#083fa1',Jupyter:'#DA5B0B'};

const state = {
  view:'total', sub:'all', cat:'all',
  q:'', lang:'', minStars:0, since:0, sort:'stars',
  visible:PAGE_SIZE,
  tag:'', tagMode:'topic', onlineRows:[], onlineStatus:'', onlineClass:'info',
  onlinePage:1, hasMoreOnline:false, busy:false,
  refreshRows:[], favOnly:false
};
let searchSeq = 0;
let searchAbort = null;
let qTimer = null;

/* ---------- data helpers ---------- */
function allRows(){
  const map = new Map();
  const push = arr => (arr||[]).forEach(r => { if(r && r.n && !map.has(r.n)) map.set(r.n, r); });
  push(DATA.repos);
  Object.values(DATA.trending||{}).forEach(push);
  Object.values(DATA.newstars||{}).forEach(push);
  return [...map.values()];
}
let ALLROWS = allRows();

/* Token-aware classifier, mirrored from build_github_explorer.py (Tier C):
 * rules carry w = word/phrase keywords (boundary-exact, "-"/" " equivalent)
 * and k = substring keywords (stems + CJK). Kills the old substring class of
 * misclassification ("ai " hit "chai ", "learning" pulled ML repos into 学习资源). */
function normTokens(s){
  return ' ' + String(s||'').toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/g, ' ').trim() + ' ';
}
function classify(r){
  const raw = ((r.n||'')+' '+(r.d||'')+' '+(r.t||[]).join(' ')).toLowerCase();
  const hay = normTokens(raw);
  return (DATA.rules||[]).filter(rule =>
    (rule.k||[]).some(k => raw.indexOf(k) >= 0) ||
    (rule.w||[]).some(k => hay.indexOf(normTokens(k)) >= 0)
  ).map(rule => rule.id);
}
/* Catalogue rows ship the build-time categories as a compact 'ct' string
 * (search-topic ground truth); momentum/online rows fall back to classify(). */
function catsOf(r){
  if(typeof r.ct === 'string') return r.ct.length ? r.ct.split(' ') : [];
  return (r.cats && r.cats.length) ? r.cats : classify(r);
}

/* ---------- favourites (localStorage only — no backend, no account) ---------- */
function loadFavs(){
  try{ return JSON.parse(localStorage.getItem('starscope-favs') || '[]'); }catch(e){ return []; }
}
let FAVS = loadFavs();
function saveFavs(){
  try{ localStorage.setItem('starscope-favs', JSON.stringify(FAVS.slice(0, 500))); }catch(e){}
}
function isFav(n){ return FAVS.indexOf(n) >= 0; }
function favBtnHtml(n){
  const on = isFav(n);
  return '<button class="favbtn'+(on ? ' is-on' : '')+'" type="button" data-fav="'+esc(n)+'"'
    + ' aria-pressed="'+on+'" aria-label="'+t(on ? '取消收藏 ' : '收藏 ')+esc(n)+'"'
    + ' title="'+t(on ? '取消收藏' : '收藏该项目')+'">'+(on ? '★' : '☆')+'</button>';
}
function syncFavButtons(n){
  const safe = (window.CSS && CSS.escape) ? CSS.escape(n) : n;
  document.querySelectorAll('[data-fav="'+safe+'"]').forEach(b => {
    const on = isFav(n);
    b.classList.toggle('is-on', on);
    b.setAttribute('aria-pressed', String(on));
    b.textContent = on ? '★' : '☆';
    b.setAttribute('aria-label', t(on ? '取消收藏 ' : '收藏 ') + n);
  });
}
function toggleFav(n){
  const i = FAVS.indexOf(n);
  if(i >= 0) FAVS.splice(i, 1); else FAVS.push(n);
  saveFavs();
  syncFavButtons(n);
  renderFavChrome();
  if(state.favOnly) render();
}
function renderFavChrome(){
  const tgl = $('favToggle');
  if(!tgl) return;
  tgl.hidden = false;
  tgl.setAttribute('aria-pressed', String(state.favOnly));
  tgl.textContent = state.favOnly
    ? '★ '+(EN() ? 'Favourites '+FAVS.length+' · show all' : '收藏 '+FAVS.length+' · 点此显示全部')
    : '☆ '+(EN() ? 'Favourites only' : '只看收藏')+(FAVS.length ? '（'+FAVS.length+'）' : '');
  $('favExport').hidden = !(state.favOnly && FAVS.length);
  $('favClear').hidden = !(state.favOnly && FAVS.length);
}
function catName(id){ const c = DATA.cats.find(x => x.id === id); return c ? t(c.name) : id; }

/* ---------- progressive chunk loading (sharded builds only) ---------- */
const CHUNK_SIZE = 250;
// The HTML pins a content-addressed data directory. Falling back to the
// legacy unversioned path also serves single-file builds (which never load chunks).
const DATA_BASE = (() => {
  const m = document.querySelector('meta[name="starscope-data-base"]');
  return m && /^data\/[a-f0-9]{12}\/$/.test(m.content) ? m.content : 'data/';
})();
function loadedChunkCount(){ return (window.REPOS_CHUNKS || []).filter(Boolean).length; }
function ensureChunk(i){
  return new Promise(resolve => {
    if (!SHARDED || i < loadedChunkCount()){ resolve(); return; }
    const s = document.createElement('script');
    s.src = DATA_BASE + 'repos-' + i + '.js';
    s.onload = () => {
      DATA.repos = (window.REPOS_CHUNKS || []).filter(Boolean).flat();
      ALLROWS = allRows();
      resolve();
    };
    s.onerror = () => {
      console.warn('Starscope: chunk load failed', i);
      if (window.STASCOPE_REPORT) window.STASCOPE_REPORT('chunk-load-failed', {index: i});
      resolve();
    };
    document.head.appendChild(s);
  });
}
async function ensureReposThrough(index){
  if (!SHARDED) return;
  const need = Math.floor(index / CHUNK_SIZE) + 1;
  for (let i = loadedChunkCount(); i < need; i++) await ensureChunk(i);
}
async function ensureAllChunks(){
  let guard = 0;
  while (guard++ < 64){
    const i = loadedChunkCount();
    const prev = window.REPOS_CHUNKS[i - 1];
    if (prev && prev.length < CHUNK_SIZE) break;   // previous chunk was partial -> end of data
    await ensureChunk(i);
    if (i >= loadedChunkCount()) break;            // nothing new loaded (e.g. error) -> stop
  }
}
/* A filtered view must see the WHOLE catalogue, not just the first chunk:
 * sidebar counts (DATA.idx) are exact over all rows, and searching for a repo
 * that lives in chunk 5 has to find it. Load the remaining shards on demand,
 * once, as soon as the user narrows the list. The default "all by stars"
 * first paint still costs exactly one chunk. */
let fullCataloguePromise = null;
function ensureFullCatalogue(){
  if(!SHARDED || fullCataloguePromise) return;
  const narrowing = state.q.trim() || state.cat !== 'all' || state.lang ||
                    state.minStars || state.since || state.favOnly ||
                    state.refreshRows.length;
  if(!narrowing) return;
  const total = (DATA.idx && DATA.idx.total) || DATA.repos.length;
  if(loadedChunkCount() * CHUNK_SIZE >= total) return;
  fullCataloguePromise = ensureAllChunks().then(() => {
    fullCataloguePromise = null;
    render(false);   // keep the user's current scroll/visible range
  });
}
function matchLocalTag(r){
  const t = state.tag.trim().toLowerCase();
  if(!t) return false;
  if(state.tagMode === 'topic') return (r.t||[]).some(x => String(x).toLowerCase() === t);
  return ((r.n||'')+' '+(r.d||'')+' '+(r.t||[]).join(' ')).toLowerCase().indexOf(t) >= 0;
}
function tagResults(){
  if(!state.tag) return [];
  const map = new Map();
  ALLROWS.filter(matchLocalTag).forEach(r => map.set(r.n, Object.assign({}, r, {_src:'local'})));
  (state.onlineRows||[]).forEach(r => { if(!map.has(r.n)) map.set(r.n, Object.assign({}, r, {_src:'online'})); });
  return [...map.values()];
}
function currentRows(){
  if(state.view === 'tags') return tagResults();
  if(state.view === 'rising') return DATA.trending[state.sub] || [];
  if(state.view === 'new') return DATA.newstars[state.sub] || [];
  if(!state.refreshRows.length) return DATA.repos;
  const merged = new Map();
  DATA.repos.forEach(r => merged.set(r.n, r));
  state.refreshRows.forEach(r => { if(!merged.has(r.n)) merged.set(r.n, r); });
  return [...merged.values()];
}
function daysAgo(n){ return new Date(Date.now() - n*86400000).toISOString().slice(0,10); }
function sortKey(){ return state.sort === 'updated' ? 'pushed' : state.sort; }
function filtered(){
  const kw = state.q.trim().toLowerCase();
  const sinceDate = state.since ? daysAgo(state.since) : '';
  let arr = currentRows().slice();
  if(state.favOnly) arr = arr.filter(r => isFav(r.n));
  if(state.cat !== 'all') arr = arr.filter(r => catsOf(r).indexOf(state.cat) >= 0);
  arr = arr.filter(r => {
    if(state.lang && r.l !== state.lang) return false;
    if(state.minStars && (r.s||0) < state.minStars) return false;
    if(sinceDate && (r.p||'') < sinceDate) return false;
    if(kw && ((r.n||'')+' '+(r.d||'')+' '+(r.t||[]).join(' ')).toLowerCase().indexOf(kw) < 0) return false;
    return true;
  });
  const k = sortKey();
  arr.sort((a,b) => (k === 'pushed' || k === 'created')
    ? String(b[k]||'').localeCompare(String(a[k]||''))
    : (Number(b[k])||0) - (Number(a[k])||0));
  return arr;
}
function activeFilters(){
  const out = [];
  if(state.cat !== 'all') out.push({k:'cat', label:t('分类：')+catName(state.cat)});
  if(state.q.trim()) out.push({k:'q', label:t('关键词：')+state.q.trim()});
  if(state.lang) out.push({k:'lang', label:t('语言：')+state.lang});
  if(state.minStars) out.push({k:'minStars', label:'≥ '+num(state.minStars)+t(' 星')});
  if(state.since) out.push({k:'since', label:t(SINCE_LABEL[state.since] || '更新时限')});
  if(state.view === 'tags' && state.tag) out.push({k:'tag', label:t('标签：#')+state.tag});
  if(state.refreshRows.length) out.push({k:'refresh', label:t('在线补充结果')});
  return out;
}

/* ---------- sidebar (present in every view) ---------- */
function buildRail(){
  const active = document.activeElement;
  const focusCat = active && active.dataset ? active.dataset.cat : null;
  const focusTag = active && active.dataset ? active.dataset.tag : null;
  const rows = currentRows();
  const counts = {};
  DATA.cats.forEach(c => { if(c.id !== 'all') counts[c.id] = 0; });
  if(state.view === 'total' && DATA.idx && DATA.idx.counts){
    DATA.cats.forEach(c => { if(c.id !== 'all') counts[c.id] = DATA.idx.counts[c.id] || 0; });
  } else {
    rows.forEach(r => catsOf(r).forEach(id => { if(id in counts) counts[id] += 1; }));
  }
  const allN = (state.view === 'total' && DATA.idx) ? (DATA.idx.total || rows.length) : rows.length;
  const items = [{id:'all', name:'全部项目', n:allN}]
    .concat(DATA.cats.filter(c => c.id !== 'all').map(c => ({id:c.id, name:c.name, n:counts[c.id]||0})));
  const list = items.map(x =>
    '<button class="side-item'+(x.n===0?' is-zero':'')+'" type="button" data-cat="'+esc(x.id)+'" aria-pressed="'+(x.id===state.cat)+'">'
    +'<span>'+esc(x.name)+'</span><span class="side-item__count">'+x.n+'</span></button>').join('');
  const mini = (DATA.topics||[]).slice(0,18).map(t =>
    '<button class="chip" type="button" data-tag="'+esc(t.t)+'">#'+esc(t.t)+'</button>').join('');
  $('rail').innerHTML =
    '<div class="rail__title"><span>'+t('按分类浏览')+'</span><span>'+rows.length+t(' 项')+'</span></div>'
    + '<div class="rail__list">'+list+'</div>'
    + '<div class="rail__divider"></div>'
    + '<div class="rail__title"><span>'+t('热门标签')+'</span><span>'+t('点击探索')+'</span></div>'
    + '<div class="rail__tags">'+mini+'</div>'
    + '<div class="rail__cta"><b>'+t('没找到想要的？')+'</b><p>'+t('快照只收录有限项目，用标签顺着找 GitHub 上更多同类项目。')+'</p>'
    + '<button class="btn btn--ghost btn--sm" type="button" data-act="tags">'+t('打开标签探索 →')+'</button></div>';
  $('rail').querySelectorAll('[data-cat]').forEach(el => el.onclick = () => {
    state.cat = el.dataset.cat; writeUrl(); updateRailActive(); buildSub(); render();
  });
  $('rail').querySelectorAll('[data-tag]').forEach(el => el.onclick = () => openTag(el.dataset.tag));
  $('rail').querySelectorAll('[data-act]').forEach(el => el.onclick = () => { if(el.dataset.act === 'tags') showView('tags', true); });
  if(focusCat || focusTag){
    const selector = focusCat ? '[data-cat="'+focusCat+'"]' : '[data-tag="'+focusTag+'"]';
    const again = $('rail').querySelector(selector);
    if(again && again.focus) again.focus({preventScroll:true});
  }
}
function updateRailActive(){
  $('rail').querySelectorAll('[data-cat]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.cat === state.cat)));
}

/* ---------- sub selector / toolbar ---------- */
function buildSub(){
  let h = '';
  if(state.view === 'rising'){
    h = '<span class="subbar__label">'+t('时间窗口')+'</span>' + DATA.periods.map(p =>
      '<button class="seg" type="button" data-sub="'+esc(p.id)+'" aria-pressed="'+(p.id===state.sub)+'">'+esc(t(p.name))+'</button>').join('')
      + '<span class="subbar__label">'+(EN() ? 'real star-gain rows: ' : '共 ')+(DATA.trending[state.sub]||[]).length+(EN() ? '' : ' 条真实增星数据')+'</span>';
  } else if(state.view === 'new'){
    h = '<span class="subbar__label">'+t('创建窗口')+'</span>' + DATA.windows.map(w =>
      '<button class="seg" type="button" data-sub="'+esc(w.id)+'" aria-pressed="'+(w.id===state.sub)+'">'+esc(t(w.name))+'</button>').join('');
  } else if(state.view === 'tags'){
    h = '<span class="subbar__label">'+t('标签探索')+'</span>' + (state.tag
      ? '<button class="seg" type="button" data-act="tagchip" aria-pressed="true">#'+esc(state.tag)+'</button>'
        + '<button class="seg" type="button" data-act="tagclear">'+t('清空标签')+'</button>'
      : '<span class="subbar__label">'+t('在下方标签云点一个标签，或输入标签后回车')+'</span>');
  } else {
    h = '<span class="subbar__label">'+t('当前分类：')+(state.cat==='all'?t('全部项目'):esc(catName(state.cat)))+'</span>'
      + (state.cat!=='all' ? '<button class="seg" type="button" data-act="catclear">'+t('清除分类')+'</button>' : '')
      + '<span class="subbar__label">'+t('分类在左侧，切换视角不会消失')+'</span>';
  }
  $('subbar').innerHTML = h;
  $('subbar').querySelectorAll('[data-sub]').forEach(el => el.onclick = () => {
    state.sub = el.dataset.sub; writeUrl(true); buildSub(); buildRail(); render();
  });
  $('subbar').querySelectorAll('[data-act]').forEach(el => el.onclick = () => {
    if(el.dataset.act === 'catclear'){ clearFilter('cat'); }
    if(el.dataset.act === 'tagclear') clearTag();
  });
}
function buildSort(){
  $('sort').innerHTML = SORTS[state.view].map(o => '<option value="'+o[0]+'">'+t(o[1])+'</option>').join('');
  $('sort').value = state.sort;
}
function buildLangs(){
  const langs = (DATA.langs && DATA.langs.length)
    ? DATA.langs.slice()
    : uniq(ALLROWS.concat(state.refreshRows).map(r => r.l).filter(Boolean)).sort();
  $('lang').innerHTML = '<option value="">全部语言</option>'
    + langs.map(l => '<option value="'+esc(l)+'">'+esc(l)+'</option>').join('');
  $('lang').value = state.lang;
}
function syncChrome(){
  document.querySelectorAll('#tabs [role="tab"]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.view === state.view)));
  $('hint').textContent = t(HINTS[state.view]);
  $('tagpanel').hidden = state.view !== 'tags';
  $('q').placeholder = t(state.view === 'tags' ? '在当前标签结果中筛选名称、简介…' : '搜索项目名、简介、标签…');
  $('refreshBtn').textContent = t({
    total:'在线补充此分类', rising:'查看数据来源', new:'查看数据来源', tags:'重新查询该标签'
  }[state.view]);
  document.title = t(VIEWNAME[state.view]) + ' · Starscope';
}

/* ---------- rendering ---------- */
function periodLabel(id){ const p = DATA.periods.find(x => x.id === id); return p ? p.label : ''; }
function badges(r){
  const out = [];
  if(r.lic && r.lic !== 'NOASSERTION') out.push('<span class="badge badge--lic">'+esc(r.lic)+'</span>');
  if(state.view === 'rising') out.push('<span class="badge badge--gain">+'+int(r.gain)+' '+esc(t(periodLabel(state.sub)))+'</span>',
    '<span class="badge badge--ratio">'+t('涨幅 ')+(r.ratio||0)+'%</span>');
  if(state.view === 'new') out.push('<span class="badge badge--gain">+'+r.spd+t('星/天')+'</span>',
    '<span class="badge badge--age">'+(r.age||0)+t(' 天 · 创建 ')+esc(r.c)+'</span>');
  if(state.view === 'tags') out.push(r._src === 'online'
    ? '<span class="badge badge--online">'+t('在线发现')+'</span>'
    : '<span class="badge badge--local">'+t('快照')+'</span>');
  if(r._src === 'online' && state.view === 'total') out.push('<span class="badge badge--online">'+t('在线补充')+'</span>');
  return out.join('');
}
function chipsHtml(r){
  const cats = catsOf(r).slice(0,2).map(c => '<button class="chip chip--cat" type="button" data-cat="'+esc(c)+'">'+esc(catName(c))+'</button>').join('');
  const tags = (r.t||[]).slice(0,6).map(t => '<button class="chip" type="button" data-tag="'+esc(t)+'">#'+esc(t)+'</button>').join('');
  return cats || tags ? '<div class="repo__chips">'+cats+tags+'</div>' : '';
}
function rowHtml(r, i){
  const stats = [];
  if(r.l) stats.push('<span><i class="lang-dot" style="background:'+(LANG_COLOR[r.l]||'#8b949e')+'" aria-hidden="true"></i>'+esc(r.l)+'</span>');
  stats.push('<span>★ '+num(r.s)+'</span>');
  if(r.f) stats.push('<span>Fork '+num(r.f)+'</span>');
  if(r.p) stats.push('<span>'+t('更新 ')+esc(r.p)+'</span>');
  if(r.c && state.view !== 'new') stats.push('<span>'+t('创建 ')+esc(r.c)+'</span>');
  if(r.i) stats.push('<span>issue '+num(r.i)+'</span>');
  if(typeof r.n30 === 'number') stats.push('<span>'+(EN() ? '30d ' : '30天 ')+(r.n30 >= 0 ? '+' : '')+int(r.n30)+'</span>');
  return '<article class="repo" data-name="'+esc(r.n)+'">'
    + '<div class="repo__rank" aria-label="第 '+(i+1)+' 条">'+(i+1)+'</div>'
    + '<div class="repo__body"><h3 class="repo__title">'+favBtnHtml(r.n)
    + '<a href="'+esc(r.u || ('https://github.com/' + r.n))+'" target="_blank" rel="noopener">'+esc(r.n)+'</a>'+badges(r)+'</h3>'
    + (r.d ? '<p class="repo__desc">'+esc(r.d)+'</p>' : '')
    + chipsHtml(r)
    + '<div class="repo__stats">'+stats.map(s => s).join('')+'</div></div></article>';
}
function emptyHtml(msg){
  const f = activeFilters();
  return '<div class="empty"><p class="empty__title">'+esc(t(msg))+'</p>'
    + '<p class="empty__body">'+t('可以放宽筛选条件、切换目录视角，或者顺着标签去 GitHub 找更多同类项目。')+'</p>'
    + (f.length ? '<p class="empty__body">'+t('当前生效：')+esc(f.map(x => x.label).join(' · '))+'</p>' : '')
    + '<div class="empty__actions"><button class="btn btn--ghost btn--sm" type="button" data-act="reset">'+t('清空筛选')+'</button>'
    + '<button class="btn btn--primary btn--sm" type="button" data-act="tags">'+t('用标签探索 →')+'</button></div></div>';
}
function renderFilterbar(){
  const f = activeFilters();
  $('filterbar').innerHTML = f.length
    ? '<span class="filterbar__label">'+t('生效筛选')+'</span>'
      + f.map(x => '<span class="filter-chip">'+esc(x.label)
          + '<button type="button" data-clear="'+esc(x.k)+'" aria-label="'+(t('移除 ')+esc(x.label))+'">×</button></span>').join('')
      + '<button class="filterbar__clear" type="button" data-clear="all">'+t('清空全部')+'</button>'
    : '';
}
function renderLoadmore(total, shown){
  const box = $('loadmore');
  if(shown >= total){ box.hidden = true; return; }
  box.hidden = false;
  const cov = DATA.coverage || {};
  $('loadmoreInfo').textContent = EN()
    ? 'Showing '+shown+' of '+total+' projects · auto-loads on scroll'
      + (cov.unique ? ' · snapshot covers '+int(cov.unique)+' projects' : '')
    : '已显示 ' + shown + ' / 共 ' + total
      + ' 个 · 滚动到底自动继续加载' + (cov.unique ? ' · 本快照共收录 ' + int(cov.unique) + ' 个项目' : '');
  $('showAllBtn').textContent = (EN() ? 'Show all ' : '显示全部 ') + total + (EN() ? '' : ' 个');
}
function render(resetVisible){
  ensureFullCatalogue();
  const loadingFull = !!(SHARDED && fullCataloguePromise);
  if(resetVisible !== false) state.visible = PAGE_SIZE;
  updateRailActive();
  if(state.view === 'tags') renderTagPanel();
  renderFilterbar();
  const arr = filtered();
  const sortText = ($('sort').selectedOptions[0] || {}).text || '默认';
  const cov = DATA.coverage || {};
  const shown = arr.slice(0, state.visible);
  $('resultInfo').innerHTML = EN()
    ? '<b>'+esc(t(VIEWNAME[state.view]))+'</b> · <b>'+arr.length+'</b> projects'
      + (shown.length < arr.length ? ' · showing <b>'+shown.length+'</b>' : ' · all shown')
      + ' · sort: <b>'+esc(sortText)+'</b>'
      + (state.cat !== 'all' ? ' · category <b>'+esc(catName(state.cat))+'</b>' : '')
      + (cov.unique ? ' · snapshot covers '+int(cov.unique) : '')
      + (loadingFull ? ' · loading the full catalogue…' : '')
    : '<b>'+esc(VIEWNAME[state.view])+'</b> · 共 <b>'+arr.length+'</b> 个项目'
      + (shown.length < arr.length ? '，已显示 <b>'+shown.length+'</b> 个' : '，已全部显示')
      + ' · 排序：<b>'+esc(sortText)+'</b>'
      + (state.cat !== 'all' ? ' · 分类 <b>'+esc(catName(state.cat))+'</b>' : '')
      + (cov.unique ? ' · 快照收录 '+int(cov.unique)+' 个' : '')
      + (loadingFull ? ' · 正在加载完整目录…' : '');
  if(state.view === 'tags' && !state.tag){
    $('list').innerHTML = '<div class="empty"><p class="empty__title">从标签出发，找目录之外的项目</p>'
      + '<p class="empty__body">点任意项目卡片上的 #标签，或在上方标签云里选一个；也可以直接输入标签，例如 rss、self-hosted、cli。</p>'
      + '<div class="empty__actions"><button class="btn btn--ghost btn--sm" type="button" data-act="showcloud">查看全部标签</button></div></div>';
    $('loadmore').hidden = true;
    return;
  }
  $('list').innerHTML = shown.length ? shown.map(rowHtml).join('')
    : emptyHtml(state.favOnly && !FAVS.length ? '收藏夹还是空的：点项目标题左侧的 ☆ 收藏它' : '没有符合条件的项目');
  renderLoadmore(arr.length, shown.length);
}
function appendNow(extra){
  const arr = filtered();
  const from = state.visible;
  const to = extra === Infinity ? arr.length : Math.min(arr.length, from + extra);
  if(to <= from) return;
  state.visible = to;
  $('list').insertAdjacentHTML('beforeend', arr.slice(from, to).map((r,i) => rowHtml(r, from+i)).join(''));
  renderLoadmore(arr.length, to);
}
function appendRows(extra){
  const arr = filtered();
  const to = extra === Infinity ? arr.length : Math.min(arr.length, state.visible + extra);
  if(to <= state.visible) return;
  // Load any chunk the new range needs first; otherwise append synchronously so
  // immediate clicks stay responsive (and headless checks stay synchronous).
  if(SHARDED && to - 1 >= loadedChunkCount() * CHUNK_SIZE){
    ensureReposThrough(to - 1).then(() => appendNow(extra));
    return;
  }
  appendNow(extra);
}
function showAll(){
  const finish = () => {
    if(state.visible >= filtered().length) return;
    appendNow(200);
    if(typeof requestAnimationFrame === 'function') requestAnimationFrame(finish);
    else setTimeout(finish, 0);
  };
  if(SHARDED) ensureAllChunks().then(finish);
  else finish();
}
function setupSentinel(){
  if(!('IntersectionObserver' in window)) return;
  const io = new IntersectionObserver(entries => {
    if(entries.some(e => e.isIntersecting) && !$('loadmore').hidden) appendRows(PAGE_SIZE);
  }, {rootMargin:'400px'});
  io.observe($('listSentinel'));
}

/* ---------- project detail sheet (dialog, keyboard reachable) ---------- */
let detailReturn = null;
function findRowEverywhere(name){
  const local = ALLROWS.find(x => x.n === name);
  if(local) return local;
  return (state.onlineRows || []).find(x => x.n === name)
      || (state.refreshRows || []).find(x => x.n === name)
      || null;
}
function momentumBits(r){
  const out = [];
  (DATA.periods || []).forEach(p => {
    const row = ((DATA.trending || {})[p.id] || []).find(x => x.n === r.n);
    if(row && row.gain) out.push('+' + int(row.gain) + ' ' + esc(t(p.label)) + (row.gsrc === 'delta' ? t('（快照差分）') : ''));
  });
  return out;
}
function detailHtml(r){
  const url = r.u || ('https://github.com/' + r.n);
  const stats = [];
  stats.push([t('星标'), '★ ' + int(r.s || 0)]);
  if(r.f) stats.push(['Fork', int(r.f)]);
  if(r.i) stats.push([t('开放 issue'), int(r.i)]);
  if(r.l) stats.push([t('主语言'), esc(r.l)]);
  if(r.lic && r.lic !== 'NOASSERTION') stats.push([t('许可证'), esc(r.lic)]);
  if(r.c) stats.push([t('创建于'), esc(r.c)]);
  if(r.p) stats.push([t('最近更新'), esc(r.p)]);
  if(typeof r.n30 === 'number') stats.push([t('近 30 天净增长'), (r.n30 >= 0 ? '+' : '') + int(r.n30)]);
  const gains = momentumBits(r);
  const age = r.age ? '<span class="badge badge--age">'+(EN() ? 'created ' : '创建 ')+r.age+(EN() ? ' days ago' : ' 天')+'</span>' : '';
  const catChips = catsOf(r).map(c => '<button class="chip chip--cat" type="button" data-cat="'+esc(c)+'">'+esc(catName(c))+'</button>').join('');
  const tagChips = (r.t || []).map(tt => '<button class="chip" type="button" data-tag="'+esc(tt)+'">#'+esc(tt)+'</button>').join('');
  return '<a class="detail__link" href="'+esc(url)+'" target="_blank" rel="noopener">'+esc(r.n)+'<span aria-hidden="true"> ↗</span></a>'
    + ((gains.length || age) ? '<p class="detail__gains">'+gains.map(g => '<span class="badge badge--gain">'+g+'</span>').join('')+age+'</p>' : '')
    + (r.d ? '<p class="detail__desc">'+esc(r.d)+'</p>' : '<p class="detail__desc text-muted">'+t('该项目没有填写简介。')+'</p>')
    + '<div class="detail__actions">'+favBtnHtml(r.n)
    + '<a class="btn btn--ghost btn--sm" href="'+esc(url)+'" target="_blank" rel="noopener">'+t('在 GitHub 查看 ↗')+'</a></div>'
    + ((catChips || tagChips) ? '<div class="repo__chips">'+catChips+tagChips+'</div>' : '')
    + '<dl class="detail__stats">'+stats.map(x => '<div><dt>'+x[0]+'</dt><dd>'+x[1]+'</dd></div>').join('')+'</dl>';
}
function openDetail(name){
  const r = findRowEverywhere(name);
  if(!r) return;
  detailReturn = document.activeElement;
  $('detailBody').innerHTML = detailHtml(r);
  $('detailTitle').textContent = r.n;
  $('detail').hidden = false;
  const fb = $('detailBody').querySelector('[data-fav]');
  if(fb) fb.onclick = () => toggleFav(r.n);
  $('detailBody').querySelectorAll('[data-cat]').forEach(el => el.onclick = () => {
    closeDetail();
    state.cat = el.dataset.cat; writeUrl(); updateRailActive(); buildSub(); render();
  });
  $('detailBody').querySelectorAll('[data-tag]').forEach(el => el.onclick = () => {
    closeDetail(); openTag(el.dataset.tag);
  });
  $('detailClose').focus();
}
function closeDetail(){
  if($('detail').hidden) return;
  $('detail').hidden = true;
  if(detailReturn && detailReturn.focus) detailReturn.focus({preventScroll:true});
  detailReturn = null;
}

/* ---------- tag explorer ---------- */
function renderTagPanel(){
  $('tagMode').value = state.tagMode;
  const kw = ($('cloudFilter').value || '').trim().toLowerCase();
  const list = (DATA.topics||[]).filter(x => !kw || x.t.indexOf(kw) >= 0).slice(0,60);
  const max = list.length ? list[0].n : 1;
  $('cloud').innerHTML = '<p class="cloud__hint">标签云 · 来自快照内 '+(DATA.topics||[]).length+' 个标签'
    + (kw ? '（按「'+esc(kw)+'」过滤）' : '') + '，点击即搜索</p>'
    + (list.length ? list.map(x => {
        const size = (11.5 + 3 * Math.sqrt(x.n / max)).toFixed(1);
        return '<button type="button" data-tag="'+esc(x.t)+'" style="font-size:'+size+'px" aria-pressed="'+(state.tag===x.t)+'">#'
          + esc(x.t) + ' <span>'+x.n+'</span></button>';
      }).join('') : '<p class="cloud__hint">没有匹配的标签，可以直接回车按输入的词搜索 GitHub。</p>');
  $('cloud').querySelectorAll('[data-tag]').forEach(el => el.onclick = () => openTag(el.dataset.tag));

  const counts = {};
  tagResults().forEach(r => (r.t||[]).forEach(t => {
    const k = String(t).toLowerCase();
    if(k !== state.tag.toLowerCase()) counts[k] = (counts[k]||0) + 1;
  }));
  const rel = Object.entries(counts).sort((a,b) => b[1]-a[1]).slice(0,16);
  $('related').innerHTML = rel.length
    ? '<span class="related__label">相关标签</span>' + rel.map(([t,n]) => '<button class="chip" type="button" data-tag="'+esc(t)+'">#'+esc(t)+' '+n+'</button>').join('')
    : '';
  $('related').querySelectorAll('[data-tag]').forEach(el => el.onclick = () => openTag(el.dataset.tag));

  $('tagStatus').className = 'status status--' + state.onlineClass;
  $('tagStatus').hidden = !state.onlineStatus;
  $('tagStatus').textContent = state.onlineStatus;
  $('moreOnlineBtn').hidden = !(state.tag && state.hasMoreOnline && !state.busy);
}
function clearTag(){
  state.tag = ''; state.onlineRows = []; state.onlineStatus = ''; state.hasMoreOnline = false;
  state.onlinePage = 1;
  $('tagInput').value = ''; writeUrl();
  buildRail(); buildSub(); render();
}
function buildQuery(){
  const t = state.tag.trim();
  let q;
  if(state.tagMode === 'topic') q = 'topic:' + t + ' archived:false';
  else if(state.tagMode === 'keyword') q = t + ' in:name,description archived:false';
  else q = t + ' in:readme archived:false';
  if(state.minStars) q += ' stars:>' + state.minStars;
  return q;
}
function normalizeOnline(it){
  return {
    n:it.full_name, d:(it.description||'').slice(0,240), s:it.stargazers_count||0,
    f:it.forks_count||0, l:it.language||'', t:(it.topics||[]).slice(0,8),
    p:(it.pushed_at||'').slice(0,10), c:(it.created_at||'').slice(0,10),
    lic:((it.license||{}).spdx_id||''), i:it.open_issues_count||0,
    u:it.html_url || ('https://github.com/'+it.full_name), cats:[]
  };
}
async function onlineSearch(silent, page){
  if(!state.tag) return;
  const seq = ++searchSeq;
  if(searchAbort){ try{ searchAbort.abort(); }catch(e){} }
  const ctrl = new AbortController();
  searchAbort = ctrl;
  const p = page || 1;
  const apiSort = {stars:'stars', updated:'updated', created:'created'}[state.sort] || 'stars';
  const url = 'https://api.github.com/search/repositories?q=' + encodeURIComponent(buildQuery())
    + '&sort=' + apiSort + '&order=desc&per_page=' + ONLINE_PAGE_SIZE + '&page=' + p;
  state.busy = true;
  if(!silent){
    state.onlineStatus = '正在向 GitHub 查询更多「'+state.tag+'」项目…';
    state.onlineClass = 'info'; renderTagPanel();
  }
  try{
    const res = await fetch(url, {headers:{'Accept':'application/vnd.github+json'}, signal:ctrl.signal});
    if(seq !== searchSeq) return;
    const remain = res.headers.get('X-RateLimit-Remaining');
    if(!res.ok){
      let why = 'HTTP ' + res.status;
      if(res.status === 403 || res.status === 429){
        const reset = res.headers.get('X-RateLimit-Reset');
        const when = reset ? new Date(Number(reset)*1000).toLocaleTimeString('zh-CN') : '稍后';
        why += ' · 触发匿名限流（约 10 次/分钟），约 '+when+' 恢复，稍后重试即可';
      }
      throw new Error(why);
    }
    const d = await res.json();
    const rows = (d.items||[]).filter(x => x && x.full_name).map(normalizeOnline);
    if(p > 1){
      const seen = new Set(state.onlineRows.map(r => r.n));
      rows.forEach(r => { if(!seen.has(r.n)){ state.onlineRows.push(r); seen.add(r.n); } });
      state.visible += rows.length;
    } else {
      state.onlineRows = rows;
    }
    state.onlinePage = p;
    state.hasMoreOnline = rows.length === ONLINE_PAGE_SIZE && p < ONLINE_MAX_PAGES;
    const fresh = state.onlineRows.filter(r => !ALLROWS.some(a => a.n === r.n)).length;
    state.onlineStatus = 'GitHub 返回累计 '+state.onlineRows.length+' 个项目，其中 '+fresh
      + ' 个是快照之外的项目' + (remain ? ' · 本次剩余配额 '+remain : '')
      + (state.hasMoreOnline ? ' · 可继续加载下一页' : ' · 已到本次查询上限');
    state.onlineClass = 'info';
  }catch(e){
    if(e.name === 'AbortError' || seq !== searchSeq) return;
    state.onlineStatus = '在线查询失败：' + e.message + '；快照内的结果仍可正常浏览。';
    state.onlineClass = 'err';
    if (window.STASCOPE_REPORT) window.STASCOPE_REPORT('tag-api-error', {tag: state.tag, message: e.message});
  }finally{
    if(seq === searchSeq){
      state.busy = false;
      if(searchAbort === ctrl) searchAbort = null;
      buildRail(); render(p > 1 ? false : true);
    }
  }
}
function openTag(tag){
  if(state.view !== 'tags') switchView('tags');
  state.tag = String(tag).toLowerCase().slice(0,64);
  state.onlineRows = []; state.onlineStatus = ''; state.hasMoreOnline = false; state.onlinePage = 1;
  $('tagInput').value = state.tag;
  writeUrl(true);
  buildRail(); buildSub(); render();
  if($('tagInput').focus) $('tagInput').focus({preventScroll:true});
  onlineSearch();
}
function runTagSearch(){
  const v = $('tagInput').value.trim();
  if(!v){ clearTag(); return; }
  state.tagMode = $('tagMode').value;
  openTag(v);
}
function switchView(v){
  state.view = v;
  state.sub = SUBDEFAULT[v];
  state.sort = SORTS[v][0][0];
  if(v !== 'tags'){ state.tag = ''; state.onlineRows = []; state.onlineStatus = ''; state.hasMoreOnline = false; }
  state.refreshRows = [];
  $('onlineMsg').textContent = '';
  writeUrl(true);
  syncChrome(); buildSub(); buildSort(); buildLangs(); buildRail(); render();
  const carried = activeFilters().filter(x => x.k !== 'cat').length;
  if(carried && filtered().length < 20){
    $('onlineMsg').textContent = '上一视角的筛选条件仍生效，结果较少；点上方筛选标签或「清空全部」可放宽';
  }
}
function showView(v, scroll){
  switchView(v);
  if(scroll){
    const el = $('explore');
    if(el && el.scrollIntoView) el.scrollIntoView({behavior:'smooth', block:'start'});
  }
}

/* ---------- data actions / share ---------- */
async function refreshCatalogue(){
  const cat = DATA.cats.find(c => c.id === state.cat) || DATA.cats[0];
  const url = 'https://api.github.com/search/repositories?q=' + encodeURIComponent(cat.q)
    + '&sort=stars&order=desc&per_page=' + ONLINE_PAGE_SIZE;
  const btn = $('refreshBtn'); btn.disabled = true;
  $('onlineMsg').textContent = '正在从 GitHub 查询「'+cat.name+'」…';
  try{
    const res = await fetch(url, {headers:{'Accept':'application/vnd.github+json'}});
    if(!res.ok) throw new Error('HTTP '+res.status+(res.status===403 ? '（匿名限流约 10 次/分钟，稍后再试）' : ''));
    const d = await res.json();
    state.refreshRows = (d.items||[]).filter(x => x && x.full_name)
      .map(x => Object.assign(normalizeOnline(x), {_src:'online'}));
    $('onlineMsg').textContent = '已在线补充 '+state.refreshRows.length+' 个项目，仅本次会话有效，切换视角即清除';
    buildLangs(); buildRail(); render();
  }catch(e){ $('onlineMsg').textContent = '在线补充失败：'+e.message+'，内嵌快照不受影响。'; }
  finally{ btn.disabled = false; }
}
function openDataAction(){
  if(state.view === 'tags'){
    if(state.tag) onlineSearch(); else $('onlineMsg').textContent = '先选一个标签再查询。';
    return;
  }
  if(state.view === 'total'){ refreshCatalogue(); return; }
  const el = $('legal');
  if(el && el.scrollIntoView) el.scrollIntoView({behavior:'smooth', block:'start'});
}
async function copyLink(){
  writeUrl();
  try{
    await navigator.clipboard.writeText(location.href);
    $('onlineMsg').textContent = '链接已复制，可直接分享这个视图';
  }catch(e){
    $('onlineMsg').textContent = '当前环境不支持自动复制，地址栏里的链接已包含视图参数';
  }
}

/* ---------- chrome: theme, menu, hero, routing, language ---------- */
function applyTheme(t){
  document.documentElement.dataset.theme = t;
  // Keep the native UI (scrollbars, form controls) in sync with the override.
  const meta = document.querySelector('meta[name="color-scheme"]');
  if(meta) meta.content = t === 'dark' ? 'dark' : 'light';
  $('themeToggle').textContent = t === 'dark' ? '◐' : '◑';
  $('themeToggle').setAttribute('aria-label', t === 'dark' ? '切换到浅色主题' : '切换到深色主题');
  try{ localStorage.setItem('starscope-theme', t); }catch(e){}
}
function setupTheme(){
  let saved = 'dark';
  try{ saved = localStorage.getItem('starscope-theme') || 'dark'; }catch(e){}
  applyTheme(saved);
  $('themeToggle').onclick = () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
}
/* i18n scaffold: translate the template's static chrome (tabs, field labels,
 * nav, buttons). Dynamic strings already route through t() at render time. */
function tplT(el){
  if(!el) return;
  if(el.dataset.zh === undefined) el.dataset.zh = el.textContent;
  el.textContent = t(el.dataset.zh);
}
/* Like tplT, but swaps only the trailing text node — safe for elements
 * that also contain child elements (icons, links) the app must not destroy. */
function tplTextNode(el){
  if(!el) return;
  const nodes = Array.from(el.childNodes).filter(n => n.nodeType === 3 && n.nodeValue.trim());
  if(!nodes.length) return;
  const last = nodes[nodes.length - 1];
  if(el.dataset.zhT === undefined) el.dataset.zhT = last.nodeValue;
  last.nodeValue = t(el.dataset.zhT);
}
/* Editorial selectors: pure-text chrome in the shell (hero, KPI notes,
 * methodology / legal cards, CTA band, footer). Rich blocks with inner HTML
 * use data-i18n + STASCOPE_I18N.applyStatic() instead. */
const EDITORIAL_SEL = [
  '.skip-link', '.nav__sub',
  '.hero__sub', '.hero__visual-head strong', '.hero__visual-foot span:not(#heroPeak)',
  '.kpis .kpi__note',
  '#explore .section-head h2', '#explore .section-head p',
  '#tagPanelTitle', '.tagpanel__sub', '.tag-form__note',
  'label[for="cloudFilter"] span',
  '#method .section-head h2', '#method .section-head p',
  '#method .card h3', '#method .card p:not(.card__index)',
  '.cta-band h2', '.cta-band > p', '.cta-band .cluster a',
  '#legal .section-head h2', '#legal .section-head p',
  '#legal .card h3', '#legal .card p:not(.card__index):not([data-i18n]):not(#legalCoverage)',
  '.site-footer h4', '.site-footer a', '.site-footer p.text-muted',
  '#detailTitle'
];
function applyLangChrome(){
  document.documentElement.lang = EN() ? 'en' : 'zh-CN';
  const btn = $('langToggle');
  if(btn){
    btn.textContent = EN() ? '中' : 'EN';
    btn.setAttribute('aria-label', EN() ? '切换到中文 / Switch to Chinese' : '切换语言 / Switch language');
  }
  document.querySelectorAll('#tabs [role="tab"]').forEach(b => {
    const node = b.childNodes[0];
    if(node && node.nodeType === 3){
      if(b.dataset.zhTab === undefined) b.dataset.zhTab = node.nodeValue;
      node.nodeValue = t(b.dataset.zhTab);
    }
    const badge = b.querySelector('.tab__badge');
    if(badge) tplT(badge);
  });
  ['label[for="q"] span', 'label[for="lang"] span', 'label[for="minStars"] span',
   'label[for="since"] span', 'label[for="sort"] span'].forEach(sel =>
    tplT(document.querySelector(sel)));
  ['since', 'minStars'].forEach(id => {
    const sel = $(id);
    if(sel) sel.querySelectorAll('option').forEach(o => tplT(o));
  });
  document.querySelectorAll('#tagMode option').forEach(o => tplT(o));
  document.querySelectorAll('.nav__links a, .mobile-menu a').forEach(a => tplT(a));
  document.querySelectorAll('.hero__proof > span').forEach(s => tplTextNode(s));
  EDITORIAL_SEL.forEach(sel => document.querySelectorAll(sel).forEach(el => tplT(el)));
  ['findMore', 'loadmoreBtn', 'tagGo', 'moreOnlineBtn', 'navTags', 'heroExplore',
   'heroRising', 'copyLinkBtn', 'ctaTags', 'detailTitle'].forEach(id => {
    const el = $(id);
    if(el && el.tagName === 'BUTTON' && id !== 'detailClose') tplT(el);
  });
  const ph = (id, zh, en) => { const el = $(id); if(el) el.setAttribute('placeholder', EN() ? en : zh); };
  ph('tagInput', '输入标签，如 rss、self-hosted、cli…', 'Type a tag, e.g. rss, self-hosted, cli…');
  ph('cloudFilter', '例如 rust', 'e.g. rust');
  const dc = $('detailClose');
  if(dc) dc.setAttribute('aria-label', t('关闭详情（Esc）'));
  /* Rich editorial blocks (data-i18n), then refresh the JS-generated hero
   * strings — applyStatic rebuilds nodes such as #caveatCount. */
  if(window.STASCOPE_I18N && window.STASCOPE_I18N.applyStatic) window.STASCOPE_I18N.applyStatic();
  updateHeroDynamic();
}
function setupLang(){
  applyLangChrome();
  const btn = $('langToggle');
  if(btn) btn.onclick = () => {
    window.STASCOPE_I18N.set(EN() ? 'zh' : 'en');
    applyLangChrome();
    syncChrome(); buildSub(); buildSort(); buildLangs(); buildRail(); render(); renderFavChrome();
  };
}
function setupMenu(){
  const toggle = $('navToggle'), menu = $('navMenu');
  const setOpen = open => {
    menu.dataset.open = String(open);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? '关闭菜单' : '打开菜单');
  };
  toggle.onclick = () => setOpen(menu.dataset.open !== 'true');
  menu.querySelectorAll('a').forEach(a => a.onclick = () => setOpen(false));
  document.addEventListener('keydown', e => { if(e.key === 'Escape' && menu.dataset.open === 'true'){ setOpen(false); toggle.focus(); } });
  document.querySelectorAll('.nav__links a, .mobile-menu a').forEach(a => {
    a.addEventListener('click', () => document.querySelectorAll('.nav__links a').forEach(x => x.removeAttribute('aria-current')));
  });
}
function setupHeader(){
  const header = $('siteHeader');
  const onScroll = () => { header.dataset.scrolled = String(window.scrollY > 8); };
  window.addEventListener('scroll', onScroll, {passive:true});
  onScroll();
}
function setupHero(){
  $('kpiRepos').textContent = int((DATA.idx && DATA.idx.total) || DATA.repos.length);
  $('kpiTrending').textContent = int(Object.values(DATA.trending||{}).reduce((a,rows) => a + rows.length, 0));
  $('kpiTopics').textContent = int((DATA.topics||[]).length);
  $('kpiCats').textContent = int(DATA.cats.filter(c => c.id !== 'all').length);
  const gains = (DATA.trending.daily||[]).slice(0,24).map(r => r.gain);
  const peak = Math.max.apply(null, gains.concat([1]));
  $('heroBarcode').innerHTML = gains.map(g =>
    '<span style="--h:'+Math.max(6, Math.round(g/peak*100))+'%"></span>').join('');
  updateHeroDynamic();
}
/* JS-generated hero/legal strings, separated so a language switch can
 * re-run them after applyStatic() rebuilds their nodes. */
function updateHeroDynamic(){
  $('snapshotStatus').textContent = t('快照 ') + DATA.generated;
  const gains = (DATA.trending.daily||[]).slice(0,24).map(r => r.gain);
  const peak = Math.max.apply(null, gains.concat([1]));
  $('heroPeak').textContent = EN()
    ? 'peak +' + int(peak) + ' / today'
    : '峰值 +' + int(peak) + ' / 今日';
  const cov = DATA.coverage || {};
  const unique = cov.unique || ALLROWS.length;
  if($('caveatCount')) $('caveatCount').textContent = int(unique);
  if($('legalCoverage')){
    if(EN()){
      $('legalCoverage').textContent =
        'Catalogue and new-repo data come from the GitHub Search API; momentum data from GitHub Trending (daily / weekly / monthly star gains). '
        + 'Snapshot generated ' + DATA.generated + ' (Beijing time), covering ' + int(unique) + ' unique repos; '
        + 'at most ' + int(cov.perCategory || 200) + ' per category, official search caps at ' + int(cov.searchCap || 1000) + ' results per query.';
    }else{
      $('legalCoverage').textContent =
        '累计与新星数据来自 GitHub Search API，涨势数据来自 GitHub Trending 页面的日 / 周 / 月新增星标。'
        + '本次快照 ' + DATA.generated + '（北京时间）生成，共收录 ' + int(unique) + ' 个去重项目；'
        + '每类最多收录 ' + int(cov.perCategory || 200) + ' 条，官方单次查询上限 ' + int(cov.searchCap || 1000) + ' 条结果。';
    }
  }
}
function readUrl(){
  try{
    const p = new URLSearchParams(location.search);
    const v = p.get('view');
    if(v && VIEWNAME[v]){ state.view = v; state.sub = SUBDEFAULT[v]; state.sort = SORTS[v][0][0]; }
    const sub = p.get('sub');
    if(sub){
      const allowed = state.view === 'rising' ? (DATA.periods||[]).map(x => x.id)
                    : state.view === 'new' ? (DATA.windows||[]).map(x => x.id) : [];
      if(allowed.indexOf(sub) >= 0) state.sub = sub;
    }
    const cat = p.get('cat');
    if(cat && DATA.cats.some(c => c.id === cat)) state.cat = cat;
    const tag = p.get('tag');
    if(tag) state.tag = String(tag).toLowerCase().slice(0,64);
    if(p.get('fav') === '1') state.favOnly = true;
  }catch(e){}
}
function writeUrl(push){
  try{
    const p = new URLSearchParams();
    p.set('view', state.view);
    if(state.sub && state.view !== 'total') p.set('sub', state.sub);
    if(state.cat !== 'all') p.set('cat', state.cat);
    if(state.view === 'tags' && state.tag) p.set('tag', state.tag);
    if(state.favOnly) p.set('fav', '1');
    const url = location.pathname + '?' + p.toString() + location.hash;
    if(url === location.pathname + location.search + location.hash) return;
    if(push && history.pushState) history.pushState(null, '', url);
    else history.replaceState(null, '', url);
  }catch(e){}
}
function applyUrl(){
  state.view = 'total'; state.sub = SUBDEFAULT.total; state.sort = SORTS.total[0][0];
  state.cat = 'all'; state.tag = ''; state.refreshRows = []; state.favOnly = false;
  state.onlineRows = []; state.onlineStatus = ''; state.hasMoreOnline = false; state.onlinePage = 1;
  readUrl();
  $('tagInput').value = state.tag;
  $('onlineMsg').textContent = '';
  syncChrome(); buildSub(); buildSort(); buildLangs(); buildRail(); render();
  if(state.view === 'tags' && state.tag) onlineSearch();
}
function setupShortcuts(){
  document.addEventListener('keydown', e => {
    const tag = (e.target && e.target.tagName || '').toLowerCase();
    if((e.key === '/' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k'))
       && tag !== 'input' && tag !== 'textarea' && tag !== 'select'){
      e.preventDefault(); $('q').focus();
    }
  });
  $('tabs').addEventListener('keydown', e => {
    if(e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const views = ['total','rising','new','tags'];
    const i = views.indexOf(state.view);
    const next = views[(i + (e.key === 'ArrowRight' ? 1 : views.length - 1)) % views.length];
    e.preventDefault(); switchView(next);
    const tab = document.querySelector('#tabs [data-view="'+next+'"]');
    if(tab && tab.focus) tab.focus();
  });
}
function clearFilter(k){
  if(k === 'all'){ resetFilters(); return; }
  if(k === 'cat') state.cat = 'all';
  else if(k === 'q'){ state.q = ''; $('q').value = ''; }
  else if(k === 'lang'){ state.lang = ''; $('lang').value = ''; }
  else if(k === 'minStars'){ state.minStars = 0; $('minStars').value = '0'; }
  else if(k === 'since'){ state.since = 0; $('since').value = '0'; }
  else if(k === 'tag'){ clearTag(); return; }
  else if(k === 'refresh') state.refreshRows = [];
  writeUrl(); updateRailActive(); buildSub(); buildLangs(); render();
}
function resetFilters(){
  clearTimeout(qTimer);
  state.q = ''; state.lang = ''; state.minStars = 0; state.since = 0;
  state.cat = 'all'; state.refreshRows = [];
  $('q').value = ''; $('lang').value = ''; $('minStars').value = '0'; $('since').value = '0';
  writeUrl(); updateRailActive(); buildSub(); buildLangs(); render();
}

/* ---------- wiring ---------- */
$('q').oninput = e => {
  clearTimeout(qTimer);
  const v = e.target.value;
  qTimer = setTimeout(() => { state.q = v; render(); }, 120);
};
$('lang').onchange = e => { state.lang = e.target.value; render(); };
$('minStars').onchange = e => { state.minStars = +e.target.value; render(); };
$('since').onchange = e => { state.since = +e.target.value; render(); };
$('sort').onchange = e => {
  state.sort = e.target.value; render();
  if(state.view === 'tags' && state.tag) onlineSearch(true);
};
$('filterbar').addEventListener('click', e => {
  const b = e.target.closest('[data-clear]');
  if(b) clearFilter(b.dataset.clear);
});
$('loadmoreBtn').onclick = () => appendRows(PAGE_SIZE);
$('showAllBtn').onclick = showAll;
$('moreOnlineBtn').onclick = () => onlineSearch(true, state.onlinePage + 1);
$('refreshBtn').onclick = openDataAction;
$('copyLinkBtn').onclick = copyLink;
$('findMore').onclick = () => showView('tags', true);
$('favToggle').onclick = () => {
  state.favOnly = !state.favOnly;
  writeUrl(); renderFavChrome(); render();
};
$('favExport').onclick = async () => {
  try{
    await navigator.clipboard.writeText(FAVS.map(n => 'https://github.com/' + n).join('\n'));
    $('onlineMsg').textContent = '已复制 ' + FAVS.length + ' 个收藏项目的链接';
  }catch(e){
    $('onlineMsg').textContent = '当前环境不支持自动复制；收藏已保存在本浏览器 localStorage';
  }
};
$('favClear').onclick = () => {
  if(!window.confirm('确定清空全部 ' + FAVS.length + ' 个收藏？此操作不可撤销。')) return;
  FAVS = []; saveFavs();
  document.querySelectorAll('#list [data-fav]').forEach(b => {
    b.classList.remove('is-on'); b.setAttribute('aria-pressed', 'false'); b.textContent = '☆';
  });
  renderFavChrome(); render();
};
$('detailClose').onclick = closeDetail;
$('detailBackdrop').onclick = closeDetail;
document.addEventListener('keydown', e => { if(e.key === 'Escape' && !$('detail').hidden) closeDetail(); });
$('detail').addEventListener('keydown', e => {
  if(e.key !== 'Tab') return;
  const f = $('detail').querySelectorAll('a[href], button:not([disabled])');
  if(!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if(e.shiftKey && document.activeElement === first){ e.preventDefault(); last.focus(); }
  else if(!e.shiftKey && document.activeElement === last){ e.preventDefault(); first.focus(); }
});
$('navTags').onclick = () => showView('tags', true);
$('ctaTags').onclick = () => showView('tags', true);
$('heroRising').onclick = () => showView('rising', true);
$('heroExplore').onclick = () => { const el = $('explore'); if(el && el.scrollIntoView) el.scrollIntoView({behavior:'smooth'}); };
$('tagGo').onclick = runTagSearch;
$('tagInput').onkeydown = e => {
  if(e.key !== 'Enter') return;
  // Enter confirms an IME candidate for CJK input; don't fire the search then.
  // keyCode 229 covers Safari's out-of-order compositionend/keydown delivery.
  if(e.isComposing || e.keyCode === 229) return;
  e.preventDefault();
  runTagSearch();
};
$('cloudFilter').oninput = () => renderTagPanel();
$('tagMode').onchange = e => { state.tagMode = e.target.value; if(state.tag) openTag(state.tag); };
document.querySelectorAll('#tabs [role="tab"]').forEach(b => b.onclick = () => switchView(b.dataset.view));
document.querySelectorAll('[data-view]').forEach(el => {
  if(el.closest('#tabs')) return;
  el.addEventListener('click', () => switchView(el.dataset.view));
});
$('list').addEventListener('click', e => {
  const fav = e.target.closest('[data-fav]');
  if(fav){ toggleFav(fav.dataset.fav); return; }
  const t = e.target.closest('[data-tag]');
  if(t){ openTag(t.dataset.tag); return; }
  const c = e.target.closest('[data-cat]');
  if(c){ state.cat = c.dataset.cat; writeUrl(); updateRailActive(); buildSub(); render(); return; }
  const a = e.target.closest('[data-act]');
  if(a){
    const act = a.dataset.act;
    if(act === 'reset') resetFilters();
    if(act === 'tags') showView('tags', true);
    if(act === 'showcloud') $('cloudFilter').focus();
    return;
  }
  const card = e.target.closest('.repo');
  if(card && card.dataset.name) openDetail(card.dataset.name);
});
window.addEventListener('popstate', applyUrl);

/* ---------- boot ---------- */
readUrl();
// The English landing page deep-links here with ?lang=en so crawlers get a
// static English page while visitors still land in the translated app.
const bootLang = new URLSearchParams(location.search).get('lang');
if((bootLang === 'en' || bootLang === 'zh') && window.STASCOPE_I18N){
  window.STASCOPE_I18N.set(bootLang);
}
setupTheme();
setupLang();
setupMenu();
setupHeader();
setupHero();
setupShortcuts();
setupSentinel();
$('tagInput').value = state.tag;
syncChrome(); buildSub(); buildSort(); buildLangs(); buildRail(); render();
renderFavChrome();
if(state.view === 'tags' && state.tag) onlineSearch();
