/* Starscope i18n — gettext-style runtime dictionary.
 *
 * Chinese remains the source of truth in the app: UI copy is written as the
 * Chinese key and window.t(key) resolves it to English when the active
 * locale is English. Sentences with runtime values use window.tf(key, vars)
 * with {placeholder} slots, so the whole sentence is translated rather than
 * pieces being concatenated in two different grammars.
 *
 * Locale priority at boot:
 *   1. <html data-locale="en|zh"> (set by the static build for / and /en/)
 *   2. ?lang=en|zh (local preview / legacy links)
 *   3. localStorage['starscope-lang'] (legacy preference)
 *   4. zh
 *
 * A build-fixed data-locale is never overwritten in storage by STASCOPE_I18N.set,
 * and the header language button navigates to the mirrored URL instead of
 * mutating a page that was rendered and indexed in the other language.
 */
(function () {
  'use strict';
  var STORE_KEY = 'starscope-lang';
  var dict = {
    /* tabs / view names */
    '累计目录': 'Catalogue', '涨势目录': 'Rising', '新星目录': 'New', '标签探索': 'Tags',
    '按星标': 'by stars', '按增量': 'by star gain', '按起速': 'by pace', '找更多': 'discover',
    '目录视角': 'Catalogue views',
    /* sorts */
    '星标总数': 'Total stars', '最近更新': 'Last updated', 'Fork 数': 'Forks',
    '创建时间': 'Created', '新增星标': 'Star gain', '涨幅': 'Gain ratio',
    '日均涨星': 'Stars per day', '默认': 'Default',
    /* subbar */
    '时间窗口': 'Time window', '创建窗口': 'Created within',
    '清空标签': 'Clear tag', '清除分类': 'Clear category', '当前分类：': 'Current category: ',
    '全部项目': 'All projects',
    '在下方标签云点一个标签，或输入标签后回车': 'Pick a tag from the cloud below, or type one and press Enter',
    '分类在左侧，切换视角不会消失': 'Categories stay in the left rail across views',
    '切换视角不会丢失分类': 'Categories stay across views',
    /* rail */
    '按分类浏览': 'Browse by category', '热门标签': 'Popular tags', '点击探索': 'click to explore',
    '没找到想要的？': 'Nothing fits?', '打开标签探索 →': 'Open tag explorer →',
    '累计目录：把已收录项目按星标从高到低完整列出，不截断。老项目有先发优势，涨得快的新项目通常排在后面。':
      'Catalogue: every indexed project in descending order of total stars, with nothing cut off. Older projects start with a head start, so fast-growing newcomers often rank further down.',
    '涨势目录：按时间窗口内的新增星标从高到低完整列出已收录项目。涨幅 = 新增 ÷ 总星标，小基数高增长会浮到前面。':
      'Rising: every indexed project in descending order of new stars within the selected time window. Gain ratio = new stars ÷ total stars, so rapid growth from a small base rises to the top.',
    '新星目录：只看近期新建且已起量的项目，按「日均涨星」完整列出，用来找还没长成巨头但跑得很快的工具。':
      'New: recently created projects that are already building momentum, listed in full by average stars per day — a way to spot fast-moving tools before they become giants.',
    '标签探索：点项目上的 #标签、从标签云选一个，或直接输入标签。先给快照内的项目，再实时向 GitHub API 查询该标签下的其他项目。':
      'Tag explorer: click a #tag on a project, choose one from the tag cloud, or enter your own. Start with matches from the snapshot, then query the GitHub API live for other projects under that tag.',
    /* toolbar / fields */
    '全部语言': 'All languages', '关键词 · 按 / 聚焦': 'Keyword · press / to focus',
    '语言': 'Language', '最低星标': 'Min stars', '排序': 'Sort',
    '不限': 'Any', '近 1 个月': 'Past month', '近半年': 'Past 6 months', '近 1 年': 'Past year',
    '搜索项目名、简介、标签…': 'Search names, descriptions, topics…',
    '在当前标签结果中筛选名称、简介…': 'Filter these tag results by name or description…',
    /* filter bar */
    '生效筛选': 'Active filters', '清空全部': 'Clear all',
    '在线补充结果': 'Online extras', '更新时限': 'Updated within',
    '分类：': 'Category: ', '关键词：': 'Keyword: ', '语言：': 'Language: ',
    '标签：#': 'Tag: #', ' 星': ' stars',
    '近 1 个月更新': 'Updated in the past month', '近半年更新': 'Updated in the past 6 months',
    '近 1 年更新': 'Updated in the past year',
    /* summary / result info */
    '已全部显示': 'all shown', '没找到？用标签探索 →': 'Nothing here? Try the tag explorer →',
    '已显示 {shown} / 共 {total} 个 · 滚动到底自动继续加载': 'Showing {shown} of {total} projects · auto-loads on scroll',
    ' · 本快照共收录 {unique} 个项目': ' · snapshot covers {unique} projects',
    '显示全部 {n} 个': 'Show all {n}',
    '显示全部': 'Show all',
    '共 {n} 条真实增星数据': '{n} projects with verified star gains',
    '<b>{view}</b> · 共 <b>{total}</b> 个项目{shown} · 排序：<b>{sort}</b>{category}{coverage}{loading}':
      '<b>{view}</b> · <b>{total}</b> projects{shown} · sorted by <b>{sort}</b>{category}{coverage}{loading}',
    '，已显示 <b>{shown}</b> 个': ', showing <b>{shown}</b>',
    '，已全部显示': ', all shown',
    ' · 分类 <b>{category}</b>': ' · Category: <b>{category}</b>',
    ' · 快照收录 {n} 个': ' · {n} in snapshot',
    ' · 正在加载完整目录…': ' · Loading full catalogue…',
    /* load more */
    '继续加载': 'Load more',
    /* empty states */
    '没有符合条件的项目': 'No projects match the filters',
    '可以放宽筛选条件、切换目录视角，或者顺着标签去 GitHub 找更多同类项目。':
      'Loosen the filters, switch views, or follow tags to find more on GitHub.',
    '当前生效：': 'Active: ', '清空筛选': 'Clear filters',
    '从标签出发，找目录之外的项目': 'Start from a tag to reach beyond the snapshot',
    '点任意项目卡片上的 #标签，或在上方标签云里选一个；也可以直接输入标签，例如 rss、self-hosted、cli。':
      'Click a #tag on any project card, or pick one from the tag cloud above. You can also enter a tag yourself — try rss, self-hosted or cli.',
    '查看全部标签': 'Show all tags',
    /* rows / badges / stats */
    '更新 ': 'updated ', '创建 ': 'created ', '星/天': ' stars/day',
    '{rate}星/天': '{rate} stars/day',
    '涨幅 ': 'gain ratio ', '涨幅 {ratio}%': '{ratio}% gain',
    '{age} 天 · 创建 {date}': '{age}d old · created {date}',
    '创建 {age} 天': 'created {age}d ago',
    '30天 {delta}': '{delta} in 30d',
    '第 {n} 条': 'Rank {n}',
    '在线发现': 'Found online', '快照': 'Snapshot', '在线补充': 'Online extra',
    '收藏该项目': 'Favourite', '取消收藏': 'Unfavourite',
    '收藏 ': 'Favourite ', '取消收藏 ': 'Unfavourite ',
    /* nav / shell */
    '项目浏览': 'Browse', '数据口径': 'Methodology', '关于': 'About',
    '开始探索 ↓': 'Start exploring ↓', '打开标签探索': 'Open tag explorer',
    '直接看涨势目录': 'See the rising view',
    '复制当前视图链接': 'Copy view link', '数据说明与更新': 'Data notes & refresh',
    '切换到中文': 'Switch to Chinese',
    '切换到英文 / Switch to English': 'Switch to English',
    '切换到中文 / Switch to Chinese': 'Switch to Chinese',
    '切换语言 / Switch language': 'Switch language',
    'EN · 切换语言 / Switch language': 'EN · Switch language',
    '筛选': 'Filters', '筛选条件': 'Filters', '完成': 'Done',
    '口径说明': 'About these numbers', '详细数据': 'Detailed stats',
    '数据口径与局限': 'Methodology & limits', '数据来源与声明': 'Data sources & notices',
    '更多链接与声明': 'More links & notices',
    '切换到浅色主题': 'Switch to light theme', '切换到深色主题': 'Switch to dark theme',
    '切换明暗主题': 'Toggle light or dark theme',
    '关闭菜单': 'Close menu', '打开菜单': 'Open menu',
    '主导航': 'Main navigation', '数据快照时间': 'Data snapshot time',
    'Starscope 首页': 'Starscope home', '分类与热门标签': 'Categories and popular tags',
    'Starscope · GitHub 项目雷达': 'Starscope · GitHub project radar',
    '按分类与标签浏览 GitHub 项目，已收录项目按星标与增量从高到低完整列出，顺着标签发现目录之外的工具。':
      'Browse GitHub projects by category and tag. Every indexed project is listed in full, highest stars or gain first, and tags lead you to tools beyond the catalogue.',
    '数据规模': 'Data at a glance', '开始使用': 'Get started',
    '当前生效的筛选条件': 'Active filters', '标签或关键词': 'Tag or keyword',
    '查询方式': 'Search by', '读取中': 'Loading…',
    '今日新增星标最高的 24 个项目对比条形图': 'Bar chart of today’s top 24 projects by new stars',
    /* category names (payload data, stable) */
    '全部项目 · 总榜': 'All projects', 'AI 与大模型': 'AI & LLMs', 'AI Agent': 'AI Agents',
    '自部署 / 自建服务': 'Self-hosted', '开发者工具 / CLI': 'Dev tools / CLI',
    '前端与 UI': 'Frontend & UI', '数据库与存储': 'Databases & storage',
    'DevOps / 云原生': 'DevOps & cloud-native', '安全与逆向': 'Security & reversing',
    '自动化与效率': 'Automation & productivity', '游戏与多媒体': 'Games & multimedia',
    '学习资源 / Awesome': 'Learning / awesome lists',
    '快照只收录有限项目，用标签顺着找 GitHub 上更多同类项目。':
      'The snapshot is finite — follow tags to reach more of GitHub.',
    ' 项': ' items',
    /* favourites chrome */
    '只看收藏': 'Favourites only', '复制收藏列表': 'Copy favourites', '清空收藏': 'Clear favourites',
    '收藏 {n} · 点此显示全部': 'Favourites {n} · show all',
    '☆ 只看收藏': '☆ Favourites only',
    '收藏夹还是空的：点项目标题左侧的 ☆ 收藏它': 'No favourites yet — click ☆ next to a project name to save one.',
    /* detail sheet */
    '项目详情': 'Project details', '星标': 'Stars', '开放 issue': 'Open issues',
    '主语言': 'Primary language', '许可证': 'License', '创建于': 'Created',
    '近 30 天净增长': '30-day net growth', '在 GitHub 查看 ↗': 'View on GitHub ↗',
    '该项目没有填写简介。': 'This repository has no description.',
    '（快照差分）': ' (snapshot delta)', '关闭详情（Esc）': 'Close details (Esc)',
    /* tag panel */
    '按标签发现项目': 'Discover projects by tag',
    '输入标签，如 rss、self-hosted、cli…': 'Type a tag, e.g. rss, self-hosted, cli…',
    '按 topic 标签': 'By topic tag', '按名称/简介关键词': 'By name or description keyword',
    '按 README 全文': 'By full README text', '搜索项目': 'Search',
    '相关标签': 'Related tags', '继续从 GitHub 加载同类项目': 'Load more similar projects from GitHub',
    '标签云 · 来自快照内 {n} 个标签{filter}，点击即搜索': 'Tag cloud · {n} tags from this snapshot{filter} · click any tag to search',
    '（按「{kw}」过滤）': ' (filtered by “{kw}”)',
    '没有匹配的标签，可以直接回车按输入的词搜索 GitHub。': 'No matching tags. Type a tag above and press Enter to search GitHub.',
    /* online tag search statuses */
    '正在向 GitHub 查询更多「{tag}」项目…': 'Searching GitHub for more matches for “{tag}”…',
    ' · 触发匿名限流（约 10 次/分钟），约 {when} 恢复，稍后重试即可': ' · anonymous rate limit reached (~10 requests/min); resets around {when}. Try again shortly.',
    '稍后': 'later',
    'GitHub 返回累计 {total} 个项目，其中 {fresh} 个是快照之外的项目': 'GitHub returned {total} projects in total, including {fresh} not yet in the snapshot',
    ' · 本次剩余配额 {remaining}': ' · {remaining} requests left in this quota window',
    ' · 可继续加载下一页': ' · load the next page to see more',
    ' · 已到本次查询上限': ' · reached the limit for this query',
    '在线查询失败：{error}；快照内的结果仍可正常浏览。': 'Online query failed: {error}. Results from the snapshot are still available.',
    '上一视角的筛选条件仍生效，结果较少；点上方筛选标签或「清空全部」可放宽':
      'Filters from the previous view are still active, so there are few results. Remove a filter above or choose “Clear all” to broaden the search.',
    /* online catalogue refresh / actions */
    '正在从 GitHub 查询「{category}」…': 'Querying GitHub for “{category}”…',
    '（匿名限流约 10 次/分钟，稍后再试）': ' (anonymous rate limit is about 10 requests/min; try again later)',
    '已在线补充 {n} 个项目，仅本次会话有效，切换视角即清除': 'Added {n} projects from GitHub. They last for this session only and clear when you switch views.',
    '在线补充失败：{error}，内嵌快照不受影响。': 'Online refresh failed: {error}. The built-in snapshot is unaffected.',
    '先选一个标签再查询。': 'Choose a tag before searching.',
    '链接已复制，可直接分享这个视图': 'Link copied — share this view directly.',
    '当前环境不支持自动复制，地址栏里的链接已包含视图参数': 'Automatic copying is not available here. The link in your address bar already includes the current view.',
    '已复制 {n} 个收藏项目的链接': 'Copied {n} favourite project links.',
    '当前环境不支持自动复制；收藏已保存在本浏览器 localStorage': 'Automatic copying is not available here. Favourites are saved in this browser’s localStorage.',
    '确定清空全部 {n} 个收藏？此操作不可撤销。': 'Clear all {n} favourites? This cannot be undone.',
    /* monitor.js toasts (owned by runtime monitor; localized here for en) */
    '提示与错误': 'Alerts and errors', '关闭提示': 'Dismiss alert',
    '部分数据分块加载失败，已显示已加载的部分。刷新可重试。': 'Some data chunks failed to load. Showing what is available — refresh to try again.',
    '页面遇到一个问题：{error}（已记录，不影响其余功能）': 'Something went wrong on this page: {error} (logged; everything else keeps working)',
    '未知错误': 'Unknown error', '网络已恢复。': 'You’re back online.',
    /* today/this week/this month labels (payload periods) */
    '今日': 'today', '本周': 'this week', '本月': 'this month',
    /* period / window names (payload) */
    '今日涨势': 'Daily', '本周涨势': 'Weekly', '本月涨势': 'Monthly',
    '近 90 天新建': 'Created < 90d', '近 1 年新建': 'Created < 1y',
    /* misc chrome */
    '用标签探索 →': 'Try tags →', '在线补充此分类': 'Refresh this category online',
    '查看数据来源': 'Data sources', '重新查询该标签': 'Re-query this tag', '移除 ': 'Remove ',
    /* editorial copy: shell, hero, method, CTA, legal, footer */
    '跳到主内容': 'Skip to main content',
    'GitHub 项目雷达': 'GitHub project radar',
    '按分类浏览、按标签筛选，已收录项目从高到低完整列出，不做「前 N 名」截断。累计星标只记录过去，涨势目录给你现在正在发生的事。':
      'Browse by category, filter by tag — every indexed project in rank order, with no “top N” cutoffs. Total stars record the past; the rising view shows what is happening right now.',
    'Trending 多语言聚合': 'Trending merged across 16 languages',
    '已收录项目完整列出': 'every indexed repo listed in full',
    '今日新增星标 · 头部 24 项': 'New stars today · top 24',
    '数据源 GitHub Trending': 'Source: GitHub Trending',
    '累计目录去重项目': 'unique repos in the catalogue',
    '日 / 周 / 月窗口合计': 'daily + weekly + monthly combined',
    '可继续探索的标签': 'topics to explore',
    '贯穿所有视角的分类': 'categories across every view',
    '项目浏览器': 'Project browser',
    '已收录项目按分数从高到低完整列出，筛选条件随时可见、一键可清。':
      'Every indexed repo in rank order, with no cutoffs. Filters stay visible and clear in one click.',
    '快照只收录有限项目。点项目上的 #标签、从标签云选一个，或直接输入标签，即可实时向 GitHub 查询同类项目，把目录之外的项目也找出来。':
      'The snapshot is finite. Click a #tag on a project, pick one from the cloud, or enter your own — the tag explorer queries GitHub live for similar projects beyond the catalogue.',
    '在线查询由浏览器直接匿名请求 GitHub 公开 API，本站不接收、不存储任何凭据。匿名额度约 10 次/分钟，繁忙时稍后重试即可。':
      'Online queries go straight from your browser to GitHub’s public API — this site neither receives nor stores any credentials. The anonymous quota is about 10 requests per minute; if it is busy, try again shortly.',
    '筛选标签云': 'Filter the tag cloud',
    '例如 rust': 'e.g. rust',
    '三种指标，别只看一种': 'Three metrics — never rely on just one',
    '累计目录回答「谁攒得多」，涨势目录回答「现在谁在涨」，标签探索负责快照没收录到的长尾。三者都从高到低完整列出。':
      'The catalogue answers “who has built up the most stars”, the rising view answers “who is growing now”, and the tag explorer covers the long tail the snapshot misses. All three list everything they have in full, highest first.',
    '按分类从 GitHub Search API 取回项目，每类最多 200 条，按星标从高到低完整列出，不做榜单式截断。适合找成熟、可长期依赖的基础设施，代价是老项目有先发优势。':
      'Projects are fetched per category from the GitHub Search API (up to 200 each) and listed in full, highest stars first, with no leaderboard cutoffs. This is ideal for finding mature infrastructure you can depend on — though older projects start with a head advantage.',
    '窗口增量': 'Window gains',
    '合并 16 张 GitHub Trending 页面，保留日 / 周 / 月全部带真实增量的项目并按新增星标降序完整列出。增量数字优先取自本站快照差分（可复现），无历史时回退 Trending 页面数字；差分基准取最接近 1 / 7 / 30 天前的每日快照采样，与自然日边界可能有偏差，历史不足时取最接近的可用采样，每条数据的口径在详情面板单独标注。「涨幅 = 新增 ÷ 总量」让小基数高增长浮上来。':
      'Sixteen GitHub Trending pages are merged into daily / weekly / monthly lists that keep every project with a real star gain and list them in full, highest gain first. Gains prefer this site’s reproducible snapshot deltas and fall back to the Trending page numbers while history is missing. The baseline is the daily snapshot closest to 1 / 7 / 30 days ago, so it can differ from calendar-day boundaries; when history is thin, the closest available sample is used and each row’s source is noted separately in the details panel. “Gain ratio = new stars ÷ total stars” lets fast growth from a small base surface.',
    '标签扩散': 'Tag diffusion',
    '从任意项目的 topic 出发，实时查询该标签下的其他仓库，再顺着「相关标签」继续挖，把快照之外的项目也纳入结果。':
      'Start from any project’s topics, query other repositories under that tag live, then follow related tags to dig further — bringing projects from beyond the snapshot into the results.',
    '目录里没找到？': 'Not in the catalogue?',
    '换一条路径：从标签出发，实时拉取 GitHub 上同类但本站还没收录的项目。':
      'Try another route: start from a tag and pull similar projects live from GitHub — including ones this site has not indexed yet.',
    '回到分类浏览': 'Back to browsing',
    '数据来源、边界与声明': 'Data sources, scope & disclosures',
    '把「全部」说清楚：这里完整列出的是本站已收录的项目，不是 GitHub 全量仓库。':
      'Let’s be clear about “everything”: these full lists cover the projects this site has indexed — not every repository on GitHub.',
    '非官方、非隶属': 'Unofficial & unaffiliated',
    '数据来源与覆盖': 'Data sources & coverage',
    '隐私与凭据': 'Privacy & credentials',
    '准确性与局限': 'Accuracy & limits',
    '本站无账号体系。主题、界面语言与收藏列表只保存在你的浏览器本地。页面发生脚本异常或数据分块加载失败时，会把错误类型、错误消息、页面路径、当前视角与浏览器标识上报到本站同源的 /api/errors，仅用于排查故障；不含 Cookie、访问凭据或账号信息，单文件版不启用上报。标签探索由浏览器直接向 GitHub 公开 API 发起匿名请求，不收集、不传输任何访问凭据。匿名额度约 10 次/分钟，超限稍后重试即可。本站使用 Google AdSense 展示广告，Google 及其合作伙伴可能使用 Cookie 根据你的访问记录展示广告；详见隐私政策。':
      'There are no accounts. Your theme, interface language and favourites are stored only in your browser. If a script error or data-chunk load failure occurs, the error type, error message, page path, active view and browser user-agent are reported to this site’s same-origin /api/errors endpoint solely to diagnose faults; no cookies, credentials or account information are included, and reporting is disabled in the single-file build. Tag exploration sends anonymous requests directly from your browser to GitHub’s public API; no access credentials are collected or transmitted. The anonymous quota is about 10 requests per minute; if you exceed it, try again later. This site uses Google AdSense to display ads, and Google and its partners may use cookies to serve ads based on your visits. See the privacy policy for details.',
    '涨势数据只是 Trending 的头部切片，涨得快不等于质量好；新星目录的「日均涨星」是创建至今的平均值。「近 30 天净增长」依赖本站逐日快照历史，需累积约 30 天后才会出现，此前不做估算。所有数字以 GitHub 实时页面为准，本站不对数据的完整性或时效性作保证。':
      'Rising data is only the top slice of Trending — growing fast does not mean a project is good. A new project’s “stars per day” is its lifetime average. “30-day net growth” depends on this site’s daily snapshot history and only appears after roughly 30 days have accumulated; no estimates are shown before then. All numbers defer to GitHub’s live pages, and this site does not guarantee completeness or timeliness.',
    '累计与新星数据来自 GitHub Search API，涨势数据来自 GitHub Trending 页面的日 / 周 / 月新增星标。本次快照 {time}（北京时间）生成，共收录 {unique} 个去重项目；每类最多收录 {perCategory} 条，官方单次查询上限 {searchCap} 条结果。':
      'Catalogue and new-project data come from the GitHub Search API; rising data comes from daily / weekly / monthly star gains on GitHub Trending. This snapshot was generated on {time} (Beijing time) and contains {unique} unique repositories. Coverage is capped at {perCategory} per category, and GitHub’s official search limit is {searchCap} results per query.',
    '浏览': 'Browse',
    '数据源': 'Data sources',
    '数据来源与声明': 'Data sources & notices',
    '指标口径与局限': 'Metrics & limits',
    '隐私政策': 'Privacy policy',
    '累计星标': 'Cumulative stars',
    '给中文开发者的 GitHub 项目发现工具。数据本地生成，页面无需登录。':
      'A GitHub project discovery tool for Chinese-speaking developers. Data is generated locally, and no sign-in is required.',
    '快照 ': 'snapshot ', '快照 {time}': 'Snapshot {time}',
    '峰值 +{n} / 今日': 'Peak +{n} today'
  };

  function attrLocale() {
    try {
      var root = document.documentElement;
      var v = root && root.getAttribute ? root.getAttribute('data-locale') : '';
      return (v === 'en' || v === 'zh') ? v : '';
    } catch (e) { return ''; }
  }

  function queryLocale() {
    try {
      var v = new URLSearchParams(window.location.search).get('lang');
      return (v === 'en' || v === 'zh') ? v : '';
    } catch (e) { return ''; }
  }

  function storedLocale() {
    try {
      var v = localStorage.getItem(STORE_KEY);
      return (v === 'en' || v === 'zh') ? v : '';
    } catch (e) { return ''; }
  }

  var fixedLocale = attrLocale();
  var lang = fixedLocale || queryLocale() || storedLocale() || 'zh';

  /* Editorial blocks that carry inner HTML (links, <em>, dynamic spans)
   * cannot go through textContent swaps. The template marks them with
   * data-i18n="<key>"; the zh original is cached from the DOM on the first
   * pass and restored when switching back. {time} resolves to the snapshot
   * generation timestamp at runtime. All links here are root-absolute so
   * the overlay works on /en/ and on a local preview served from another path. */
  var EN_HTML = {
    'hero.eyebrow': 'GitHub discovery · snapshot {time}',
    'hero.title': 'Don\u2019t let <em>great projects</em> sink into yesterday\u2019s rankings.',
    'method.caveat': '<strong>What \u201ceverything\u201d covers:</strong> the complete lists are the repos this site has indexed (<span id="caveatCount">\u2014</span>), not all of GitHub \u2014 official search returns at most 1000 results per query and the snapshot refreshes on a schedule. Momentum data is still only the top slice of Trending: rising fast \u2260 being good. The new-repos \u201cstars per day\u201d is a lifetime average, not last-30-day net growth.',
    'legal.notice': 'Starscope is an independent third-party tool with no affiliation with, endorsement by, or authorization from GitHub, Inc. GitHub is a trademark of GitHub, Inc.; repository names and descriptions belong to their respective owners. This site uses public data under GitHub\u2019s <a href="https://docs.github.com/en/site-policy/github-terms/github-terms-of-service" target="_blank" rel="noopener">Terms of Service</a>, <a href="https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies" target="_blank" rel="noopener">Acceptable Use Policies</a> and <a href="https://github.com/logos" target="_blank" rel="noopener">brand guidance</a>; those terms were verified on 2026-11-14 and the official texts prevail. This English page is a courtesy translation \u2014 for compliance wording, the Chinese original together with GitHub\u2019s official terms govern.',
    'footer.snapshot': 'Snapshot {time}, auto-generated',
    'footer.tags': '<a href="/en/tags/">Topic index</a>',
    'footer.weekly': '<a href="/en/weekly/">Weekly reports</a>',
    'footer.zh': '<a href="/?lang=zh" lang="zh-CN">Chinese</a>',
    'footer.privacy': '<a href="/en/privacy">Privacy policy</a>',
    'footer.legal.time': 'Snapshot {time} (Beijing time) · refreshed on a schedule',
    'footer.legal.note': '<a href="/en/#legal">Not affiliated with GitHub · privacy &amp; notices</a> · star counts defer to the live GitHub page',
    'footer.rss': '<a href="/en/rss.xml" target="_blank" rel="noopener">RSS feed · weekly momentum watch</a>'
  };

  function fillTime(html) {
    var gen = '';
    try { gen = (window.SNAPSHOT && window.SNAPSHOT.generated) || ''; } catch (e) {}
    return html.replace(/\{time\}/g, gen);
  }

  window.STASCOPE_I18N = {
    lang: lang,
    fixed: !!fixedLocale,
    set: function (l) {
      lang = (l === 'en') ? 'en' : 'zh';
      this.lang = lang;
      /* A build-fixed locale (/ or /en/) wins over any historical preference;
       * only free previews with no data-locale remember an explicit set(). */
      if (!fixedLocale) {
        try { localStorage.setItem(STORE_KEY, lang); } catch (e) {}
      }
    },
    /* Swap every [data-i18n] block between its cached zh original and the
     * English overlay. Call after changing language and once at boot. */
    applyStatic: function () {
      var en = lang === 'en';
      var blocks = document.querySelectorAll('[data-i18n]');
      for (var i = 0; i < blocks.length; i++) {
        var el = blocks[i];
        if (el.__zhHtml === undefined) el.__zhHtml = el.innerHTML;
        var entry = EN_HTML[el.getAttribute('data-i18n')];
        el.innerHTML = (en && entry != null) ? fillTime(entry) : el.__zhHtml;
      }
    }
  };

  window.t = function (s) {
    if (lang !== 'en' || s == null) return s;
    return Object.prototype.hasOwnProperty.call(dict, s) ? dict[s] : s;
  };

  /* Translate one full sentence and fill its {named} placeholders. Unknown
   * placeholders are left untouched, which makes missing data visible in
   * development without throwing in production. */
  window.tf = function (s, vars) {
    var out = window.t(s);
    if (out == null) return '';
    if (vars) {
      for (var k in vars) {
        if (Object.prototype.hasOwnProperty.call(vars, k)) {
          var val = vars[k] == null ? '' : String(vars[k]);
          out = out.split('{' + k + '}').join(val);
        }
      }
    }
    return out;
  };
})();
