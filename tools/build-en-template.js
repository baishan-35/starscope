// Maintenance tool: regenerate the English first-paint skeleton after changing
// the Chinese shell or UI copy. Usage: node tools/build-en-template.js
// Optional check: node tools/build-en-template.js --check
// The runtime dictionary stays the single source of truth for translated copy.
// The generated file is checked in; the deploy build does not need this tool.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = path.resolve(__dirname, '..');
const checkOnly = process.argv.includes('--check');
let src = fs.readFileSync(path.join(root, 'src/i18n.js'), 'utf8');
const marker = '  window.STASCOPE_I18N = {';
if (!src.includes(marker)) throw new Error('i18n export marker moved');
src = src.replace(marker, marker + '\n    translations: dict, overlays: EN_HTML,');
const box = { window: {} };
vm.runInNewContext(src, box);
const { translations: dict, overlays } = box.window.STASCOPE_I18N;
let html = fs.readFileSync(path.join(root, 'src/index.template.html'), 'utf8');
const cjk = /[\u3400-\u9fff]/;
const missing = new Map();
// The template has a fixed timestamp marker here; at runtime this paragraph
// is rendered with additional snapshot-derived counts instead.
const special = {
  '累计与新星数据来自 GitHub Search API，涨势数据来自 GitHub Trending 页面的日 / 周 / 月新增星标。快照 __TIME__（北京时间）自动生成。每类最多收录 200 条，官方单次查询上限 1000 条结果。': 'Catalogue and new-project data come from the GitHub Search API; rising data comes from daily / weekly / monthly star gains on GitHub Trending. Snapshot generated __TIME__ (Beijing time). Coverage is capped at 200 repositories per category, and GitHub’s official search limit is 1000 results per query.'
};
function tr(text, kind) {
  if (!cjk.test(text)) return text;
  const lead = text.match(/^\s*/)[0], tail = text.match(/\s*$/)[0], key = text.trim();
  if (Object.prototype.hasOwnProperty.call(special, key)) return lead + special[key] + tail;
  if (Object.prototype.hasOwnProperty.call(dict, key)) return lead + dict[key] + tail;
  missing.set(kind + ': ' + key, (missing.get(kind + ': ' + key) || 0) + 1);
  return text;
}
// Whole editorial blocks use the same HTML overlays as the runtime.
for (const [key, value] of Object.entries(overlays)) {
  const re = new RegExp('(<([a-zA-Z0-9]+)\\b[^>]*\\bdata-i18n="' + key.replace(/[.]/g, '\\.') + '"[^>]*>)([\\s\\S]*?)(</\\2>)');
  const match = html.match(re);
  if (!match) { if (key === 'footer.rss') continue; throw new Error('Overlay anchor not found in template: ' + key); }
  html = html.replace(re, (_, open, tag, inner, close) => open + value.replace(/\{time\}/g, '__TIME__') + close);
}
// Remaining text nodes and human-facing attributes are exact dictionary keys.
html = html.replace(/<!--[\s\S]*?-->|<[^>]+>|[^<]+/g, token => {
  if (token.startsWith('<!--')) return token;
  if (token.startsWith('<')) {
    return token.replace(/\b(title|aria-label|placeholder|alt)="([^"]*)"/g, (_, name, val) => name + '="' + tr(val, 'attribute') + '"');
  }
  return tr(token, 'text');
});
if (missing.size) {
  console.error([...missing.keys()].join('\n'));
  process.exit(1);
}
const target = path.join(root, 'src/index.en.template.html');
if (checkOnly) {
  if (!fs.existsSync(target) || fs.readFileSync(target, 'utf8') !== html) {
    console.error('English template is out of date; run node tools/build-en-template.js');
    process.exit(1);
  }
  console.log('English skeleton matches the source template and UI dictionary.');
} else {
  fs.writeFileSync(target, html);
  console.log('Wrote src/index.en.template.html; no untranslated shell strings.');
}
