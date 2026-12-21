/* Content-layer contracts for Starscope's static editorial pages.
 * No browser or network needed: every assertion reads built artifacts.
 *   node tests/content-check.js
 */
const fs = require('fs');
const path = require('path');
const root = path.dirname(__dirname);
const site = p => path.join(root, 'site', p);
const read = p => fs.readFileSync(p.startsWith('site/') ? site(p.slice(5)) : path.join(root, p), 'utf8');
const ok = [], fail = [];
const check = (cond, label) => (cond ? ok : fail).push(label);
const walk = dir => fs.existsSync(dir) ? fs.readdirSync(dir, { withFileTypes: true }).flatMap(e =>
  e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]) : [];
const htmlFiles = walk(site('')).filter(f => f.endsWith('.html'));
const relSite = f => path.relative(site(''), f).replace(/\\/g, '/');

const build = JSON.parse(read('site/build.json'));
const curation = JSON.parse(read('curation.json'));
const dataBase = build.data_base;
const source = dataBase + 'snapshot.js';
const meta = JSON.parse(read('site/' + source).replace(/^window\.SNAPSHOT = /, '').trim().replace(/;$/, ''));
const publicRepos = [];
for (const f of fs.readdirSync(site(dataBase)).filter(f => /^repos-\d+\.js$/.test(f))) {
  const src = read('site/' + dataBase + f);
  const start = src.indexOf('[', src.indexOf('=', src.lastIndexOf('REPOS_CHUNKS[')));
  publicRepos.push(...JSON.parse(src.slice(start).trim().replace(/;$/, '')));
}

/* ---- Cache/version integrity ---- */
check(htmlFiles.length > 0, 'built HTML exists');
check(/^data\/[a-f0-9]{12}\/$/.test(dataBase) && build.data_base === dataBase, 'versioned data directory');
check(build.build_id && /^[a-f0-9]+$/.test(build.build_id), 'build id is content-derived');
for (const [key, value] of Object.entries(build.assets)) {
  check(/^assets\/.+\.[a-f0-9]{10}\.[a-z]+$/.test(value), `fingerprinted ${key}: ${value}`);
  check(fs.existsSync(site(value)), `fingerprinted ${key} exists in output`);
}
check(!fs.existsSync(site('assets/app.js')) && !fs.existsSync(site('assets/app.css')),
  'legacy unversioned entry points are not shipped');
check(!fs.existsSync(site('data/snapshot.js')) && !fs.existsSync(site('data/momentum.js')),
  'legacy unversioned data paths are not shipped');
check(fs.readdirSync(site('data')).length === 1 && 'data/' + fs.readdirSync(site('data'))[0] + '/' === dataBase,
  'one data version per deploy; stale data generations are removed');
const home = read('site/index.html');
check(home.includes('name="starscope-build" content="' + build.build_id + '"'), 'homepage carries build id');
check(home.includes('href="/assets/' + build.assets.css.replace('assets/', '') + '"'), 'homepage uses fingerprinted CSS');
check(home.includes(dataBase + 'snapshot.js') && home.includes(dataBase + 'momentum.js') && home.includes(dataBase + 'repos-0.js'),
  'homepage preloads only pinned data');
check(/DATA_BASE/.test(read('src/app.js')) && /s\.src = DATA_BASE \+ 'repos-'/.test(read('src/app.js')),
  'lazy chunk loader follows the pinned data directory');
const headers = read('site/_headers');
check(/\/assets\/\*[\s\S]*?immutable/.test(headers) && /\/data\/\*[\s\S]*?immutable/.test(headers),
  'assets and data are both immutable; HTML never caches their names by accident');
check(/\/build\.json[\s\S]*?no-store/.test(headers), 'build manifest is not cached');
const routes = JSON.parse(read('site/_routes.json'));
for (const p of ['/weekly', '/weekly/*', '/p/*', '/api/*', '/tags/*']) {
  check(routes.include.includes(p), `Functions route: ${p}`);
}
check(routes.exclude.includes('/assets/*') && routes.exclude.includes('/data/*'), 'static assets bypass Functions');
// Wrangler rejects this at deploy time, not at request time: a /* rule
// overlaps every more specific rule under the same prefix in its own list.
const hasSplatOverlap = rules => rules.some((rule, i) => rule.endsWith('/*')
  && rules.some((other, j) => i !== j && other.startsWith(rule.slice(0, -1))));
check(!hasSplatOverlap(routes.include) && !hasSplatOverlap(routes.exclude),
  'Functions routes contain no overlapping splat and explicit rules');

/* ---- Public data screening ---- */
const bad = /(?<![a-z0-9])(?:hentai|nsfw|porn(?:ography)?|xxx|nude|nudes|nsfl|onlyfans|fansly|erotic|lewd|fetish|escort|sex|sexual|adult|r-?18|18\+|rule34|e-?hentai|milf)(?![a-z0-9])/i;
const benignMetadata = /^stevenblack\/hosts$/i; // ad/tracker blocklist mentions adult filters in its own tags
check(publicRepos.length === meta.idx.total && publicRepos.length === build.counts.projects,
  `public chunk count matches metadata and build.json (${publicRepos.length})`);
check(publicRepos.every(r => benignMetadata.test(r.n) || !bad.test([r.n, r.d, (r.t || []).join(' ')].join(' '))), 'no clearly adult names/descriptions in public chunks');
check(!bad.test(fs.readFileSync(site(dataBase + 'momentum.js'), 'utf8')), 'momentum payload passed the same screen');
const single = read('github-explorer.html');
const singleData = JSON.parse(single.match(/<script id="repo-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const singleRows = [...singleData.repos, ...Object.values(singleData.trending || {}).flat(), ...Object.values(singleData.newstars || {}).flat()];
check(singleRows.length > 0 && singleRows.every(r => benignMetadata.test(r.n) || !bad.test([r.n, r.d, (r.t || []).join(' ')].join(' '))),
  'inline single-file distribution passed the same record-level screen');
check(build.counts.filtered_entries > 0, `screen actually removed entries (${build.counts.filtered_entries})`);
check(publicRepos.every(r => r.n && r.s >= 0 && r.ct !== undefined), 'screened rows keep app schema');

/* ---- Static pages: no dead templates, canonical, shared CSS, metadata ---- */
for (const f of htmlFiles) {
  const html = fs.readFileSync(f, 'utf8');
  const rel = relSite(f);
  // The home routes (/ and /en/) are JS applications whose static template
  // intentionally uses the visitor's saved theme; editorial pages are static.
  const editorial = !['404.html', 'index.html', 'privacy.html', 'en/index.html'].includes(rel);
  if (editorial) {
    check(!/\{(?:esc|name|stars|lang|repo|iso|issue|tag)\b/.test(html.replace(/<script[\s\S]*?<\/script>/g, '').replace(/<style[\s\S]*?<\/style>/g, '')),
      `${rel}: no leaked f-string expressions`);
    check(!/href="__|src="__|>undefined<|>None</.test(html), `${rel}: no undefined/template placeholders`);
    check(/rel="canonical" href="https:\/\/starscope\.top\//.test(html), `${rel}: canonical`);
    check(/property="og:image" content="https:\/\/starscope\.top\/assets\/og-image\.[a-f0-9]{10}\.png"/.test(html), `${rel}: hashed OG image`);
    check(/href="\/assets\/app\.[a-f0-9]{10}\.css"/.test(html), `${rel}: shared tokens+app+pages stylesheet`);
    check(/<meta name="color-scheme" content="dark">/.test(html), `${rel}: explicit dark scheme`);
    check(/<h1[\s>]/.test(html), `${rel}: has one page heading`);
  }
}
check(/noindex/.test(read('site/404.html')) && /\/tags\//.test(read('site/404.html')) && /\/weekly\//.test(read('site/404.html')),
  '404 page offers recovery links and stays noindex');

/* ---- Topics ---- */
const hub = read('site/tags/index.html');
const topicLinks = [...hub.matchAll(/href="\/tags\/([a-z0-9-]+)\/"/g)].map(m => m[1]);
const uniqueSlugs = [...new Set(topicLinks)];
check(uniqueSlugs.length >= 20 && build.counts.topic_pages === uniqueSlugs.length,
  `topic hub and build manifest agree (${uniqueSlugs.length} pages)`);
for (const slug of uniqueSlugs) {
  const p = 'tags/' + slug + '/index.html';
  check(fs.existsSync(site(p)), `topic exists: ${slug}`);
  const html = read('site/' + p);
  check(/CollectionPage/.test(html) && /BreadcrumbList/.test(html), `${slug}: collection + breadcrumb schema`);
  check(/<h1[\s>]/.test(html), `${slug}: has a page heading`);
  check(/href="\/p\/[a-z0-9_.-]+\/[a-z0-9_.-]+\/"/.test(html), `${slug}: at least one internal guide link`);
}

/* ---- Curated guides ---- */
const curated = Object.entries(curation.projects).filter(([, n]) => n && n.summary && n.summary.trim());
check(curated.length >= 6, `editorial layer has real guides (${curated.length})`);
check(build.counts.project_guides === curated.length, 'every curated guide was built against the screened snapshot');
const byName = new Map(publicRepos.map(r => [r.n.toLowerCase(), r]));
for (const [name, note] of curated) {
  const lower = name.toLowerCase();
  const p = 'p/' + lower + '/index.html';
  check(byName.has(lower), `${name}: present in public snapshot`);
  if (!byName.has(lower)) continue;
  check(fs.existsSync(site(p)), `${name}: guide exists at ${p}`);
  const html = read('site/' + p);
  check(html.includes('PROJECT GUIDE'), `${name}: project-guide template`);
  check(html.includes('SoftwareSourceCode') && html.includes('"codeRepository":"https://github.com/' + name + '"'), `${name}: source schema`);
  check(html.includes('仓库原始信息'), `${name}: separates editorial summary from raw GitHub description`);
  check(html.includes(note.summary.slice(0, 24)), `${name}: renders the editor-written summary`);
  check(html.includes('href="https://github.com/' + name + '"'), `${name}: official repository CTA`);
  check(/href="\/tags\/[a-z0-9-]+\/"/.test(html), `${name}: links back into topic graph`);
  check(html.includes('rel="alternate" hreflang="zh-CN"'), `${name}: declares zh-CN canonical`);
}
check(read('site/catalogue.html').includes('中文导读'), 'static catalogue surfaces editorially covered projects');
const excludedNames = [...single.matchAll(/"n":"([^"]+)"/g)].map(m => m[1]);
check(!excludedNames.some(n => /hentai|nsfw/i.test(n)), 'known adult repositories absent from inline app payload');

/* ---- Weekly archive ---- */
const frozen = fs.readdirSync(path.join(root, 'weekly')).filter(f => /^\d{4}-W\d{2}\.json$/.test(f));
check(frozen.length >= 1, `at least one weekly issue is frozen in git (${frozen.join(', ')})`);
check(build.counts.weekly_issues === frozen.length, 'every frozen issue is in this build');
let latestTitle = '', latestIssue = '';
for (const fn of frozen) {
  const d = JSON.parse(read('weekly/' + fn));
  latestIssue = d.issue;
  latestTitle = d.title;
  const p = 'weekly/' + d.issue + '/index.html';
  check(fs.existsSync(site(p)), `${d.issue}: permalink page exists`);
  const html = read('site/' + p);
  check(html.includes('ISSUE ' + d.issue), `${d.issue}: issue id on page`);
  check(html.includes('datePublished') && html.includes(d.published_at), `${d.issue}: publication date in schema`);
  check(html.includes('href="/rss.xml"'), `${d.issue}: offers RSS`);
  check((html.match(/class="sp-board-row"/g) || []).length === Math.min(20, d.items.length), `${d.issue}: leaderboard renders the frozen rows`);
  check(d.items.every(r => html.includes(r.n)), `${d.issue}: every frozen repository name is rendered`);
  check(/id="methodology"/.test(html) && /不是/.test(html), `${d.issue}: methodology and limitations disclosed`);
}
check(read('site/weekly/index.html').includes('/weekly/' + latestIssue + '/'), 'archive links latest issue');
check(latestIssue && fs.readdirSync(path.join(root, 'weekly'), { withFileTypes: true }).length > 0, 'weekly archive is nonempty');
const rss = read('site/rss.xml');
check((rss.match(/<item>/g) || []).length === frozen.length, 'RSS has exactly one item per frozen issue');
const rssItems = [...rss.matchAll(/<item>([\s\S]*?)<\/item>/g)].map(m => m[1]);
for (const fn of frozen) {
  const d = JSON.parse(read('weekly/' + fn));
  check(rss.includes('<link>https://starscope.top/weekly/' + d.issue + '/</link>'), `RSS links onsite: ${d.issue}`);
  const entry = rssItems.find(x => x.includes('/weekly/' + d.issue + '/')) || '';
  const stamp = (entry.match(/<pubDate>([^<]+)<\/pubDate>/) || [])[1] || '';
  check(stamp && Math.abs(Date.parse(stamp) - Date.parse(d.published_at)) < 1000, `RSS pubDate equals frozen issue date: ${d.issue}`);
  check(entry.includes('<guid isPermaLink="true">https://starscope.top/weekly/' + d.issue + '/</guid>'), `RSS guid is stable: ${d.issue}`);
}
check(!/<link>https:\/\/github\.com\//.test(rss), 'RSS items no longer send readers straight off-site');
check(/\/api\//.test(read('site/robots.txt').split('Disallow:')[1] || ''), 'crawl directives keep API noise out of indexing');

/* ---- Sitemap & English ---- */
const sm = read('site/sitemap.xml');
const locs = [...sm.matchAll(/<loc>https:\/\/starscope\.top([^<]*)<\/loc>/g)].map(m => m[1]);
check(new Set(locs).size === locs.length, 'sitemap URLs are unique');
check(locs.includes('/weekly/') && locs.includes('/weekly/' + latestIssue + '/'), 'sitemap lists weekly archive and issue');
for (const [name] of curated) check(locs.includes('/p/' + name.toLowerCase() + '/'), `sitemap lists guide: ${name}`);
for (const slug of uniqueSlugs) check(locs.includes('/tags/' + slug + '/'), `sitemap lists topic: ${slug}`);
check(locs.length >= 1 + 1 + 1 + 1 + uniqueSlugs.length + 1 + frozen.length + curated.length, `sitemap covers all published families (${locs.length} URLs)`);
const en = read('site/en/index.html');
check(/<html lang="en"[^>]*data-locale="en"/.test(en) && /<title>Starscope · GitHub project radar<\/title>/.test(en), 'English radar ships with English document metadata');
check(new RegExp('rel="canonical" href="https://starscope\\.top/en/"').test(en)
  && /hreflang="zh-CN" href="https:\/\/starscope\.top\/"/.test(en)
  && /hreflang="en" href="https:\/\/starscope\.top\/en\/"/.test(en)
  && /hreflang="x-default" href="https:\/\/starscope\.top\/en\/"/.test(en), 'English radar alternates point to the correct pair');
check(/src="\/assets\/i18n\.[a-f0-9]{10}\.js"/.test(en) && /src="\/assets\/app\.[a-f0-9]{10}\.js"/.test(en)
  && /src="\/data\/[a-f0-9]{12}\/snapshot\.js"/.test(en) && /property="og:locale" content="en_US"/.test(en),
  'English radar loads the same fingerprinted runtime and data using root-absolute URLs');
check(en.includes('name="starscope-data-base" content="/' + dataBase + '"')
  && read('src/app.js').includes('/^\\/?data\\/[a-f0-9]{12}\\/$/'),
  'English radar lazy-loaded shards resolve from the site root, not beneath /en/');
check(!/[\u3400-\u9fff]/.test(en)
  && en.includes('Skip to main content') && en.includes('id="heroExplore">Start exploring')
  && en.includes('aria-label="Bar chart of today’s top 24 projects by new stars"')
  && en.includes('data-locale="en"') && en.includes('href="/en/rss.xml"'),
  'English radar ships an English first-paint skeleton, not a Chinese document awaiting JavaScript');
const about = read('site/en/about/index.html');
check(/rel="canonical" href="https:\/\/starscope\.top\/en\/about\/"/.test(about)
  && !/rel="alternate" hreflang=/.test(about.match(/<head>[\s\S]*?<\/head>/)[0]) && /href="\/\?lang=zh"/.test(about)
  && /href="\/en\/catalogue"/.test(about) && /href="\/en\/weekly\/"/.test(about), 'English about page links only to English mirrors and has no false translation alternate');
const enCatalogue = read('site/en/catalogue.html');
check(/<html lang="en"/.test(enCatalogue) && /The most-starred GitHub projects/.test(enCatalogue)
  && /href="\/en\/\?view=total&amp;cat=ai"/.test(enCatalogue)
  && /hreflang="zh-CN" href="https:\/\/starscope\.top\/catalogue"/.test(enCatalogue)
  && !/>[^<]*(?:查看|项目导读|筛选)[^<]*</.test(enCatalogue.replace(/lang="zh-CN"[\s\S]*?<\/[^>]+>/g, '')), 'English Top 100 directory is English and links to the English radar');
check(/href="\/en\/p\//.test(enCatalogue) && /Editor’s guide/.test(enCatalogue), 'English catalogue links English project guides');
const enWeekly = read('site/en/weekly/2026-W52/index.html');
check(/<html lang="en"/.test(enWeekly) && /Starscope Weekly · Week 52, 2026/.test(enWeekly)
  && /class="sp-board-row"/.test(enWeekly) && /href="\/en\/rss\.xml"/.test(enWeekly)
  && /href="\/en\/weekly\/"/.test(enWeekly), 'English weekly report is built in English with archive and RSS links');
const enRss = read('site/en/rss.xml');
check(enRss.includes('<language>en</language>') && enRss.includes('<link>https://starscope.top/en/weekly/2026-W52/</link>')
  && enRss.includes('<guid isPermaLink="true">https://starscope.top/en/weekly/2026-W52/</guid>')
  && !/<title>[^<]*[\u4e00-\u9fff]/.test(enRss), 'English RSS has its own language, titles and on-site links');
for (const name of Object.keys(curation.projects)) {
  const g = read('site/en/p/' + name.toLowerCase() + '/index.html');
  const n = JSON.parse(read('curation_en.json'))[name];
  check(/<html lang="en"/.test(g) && /PROJECT GUIDE/.test(g) && g.includes(n.summary.slice(0, 36))
    && /hreflang="zh-CN" href="https:\/\/starscope\.top\/p\//.test(g) && /href="\/en\/rss\.xml"/.test(g),
    `${name}: English guide is real English content with mirrored alternates and RSS`);
}
for (const slug of uniqueSlugs) {
  check(fs.existsSync(site('en/tags/' + slug + '/index.html'))
    && fs.readFileSync(site('en/tags/' + slug + '/index.html'), 'utf8').includes('href="https://starscope.top/en/tags/' + slug + '/"'),
    `English topic mirror exists: ${slug}`);
}
for (const loc of locs.filter(x => x.startsWith('/en/'))) {
  const rel = loc.slice(1).replace(/\/$/, '/index.html');
  const candidates = /\.[a-z]+$/.test(rel) ? [rel] : [rel + '/index.html', rel + '.html'];
  check(candidates.some(candidate => fs.existsSync(site(candidate))), `sitemap English URL has a built page: ${loc}`);
}
check(locs.includes('/en/catalogue') && locs.includes('/en/tags/') && locs.includes('/en/weekly/2026-W52/')
  && locs.includes('/en/p/' + Object.keys(curation.projects)[0].toLowerCase() + '/'), 'sitemap lists the English directory, topics, weekly issue and guides');
const enPrivacy = read('site/en/privacy.html');
check(/<html lang="en"/.test(enPrivacy) && /Privacy Policy/.test(enPrivacy) && /35 days/.test(enPrivacy)
  && !/[\u4e00-\u9fff]{8}/.test(enPrivacy.replace(/<script[\s\S]*?<\/script>/g, '')), 'English privacy policy is complete and standalone');
check(!/"\s*>\s*—\s*</.test(home), 'no em-dash placeholder in static homepage');

console.log(`PASS (${ok.length})`);
if (fail.length) {
  console.log(`FAIL (${fail.length})`);
  fail.forEach(x => console.log('  !!  ' + x));
  process.exit(1);
}
console.log('All content checks passed.');
