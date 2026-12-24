#!/usr/bin/env python3
"""UI-only rebuild from src/ into site/ and the single-file bundle.

Refreshes CSS/JS/templates without re-pulling the GitHub snapshot, so a
mobile UI change never mutates published data or its content hash. Run the
normal `python build_github_explorer.py` for a full data + UI build.
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
SITE = os.path.join(ROOT, "site")
SINGLE = os.path.join(ROOT, "github-explorer.html")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def short_hash(data):
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:10]


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise SystemExit("Expected one occurrence of %s, found %d" % (label, n))
    return text.replace(old, new, 1)


def replace_optional(text, old, new, label):
    """Idempotent shell patch: apply the old->new diff, or confirm it is already applied."""
    if old in text:
        return replace_once(text, old, new, label)
    if new not in text:
        raise SystemExit("Neither old nor new %s present" % label)
    return text


def patch_sections(html, lang):
    """Apply the collapsible-disclosure shell to built HTML (same as src templates)."""
    labels = {
        "zh": ("分类：", "全部项目", "口径说明", "数据口径与局限", "数据来源与声明", "更多链接与声明"),
        "en": ("Category: ", "All projects", "About these numbers", "Methodology & limits", "Data sources & notices", "More links & notices"),
    }[lang]
    cat_label, all_label, hint_label, method_label, legal_label, footer_label = labels
    if 'class="rail-wrap"' not in html:
        html, n = re.subn(
            r'(<aside class="rail" id="rail"[^>]*></aside>)',
            lambda m: ('<div class="rail-wrap">\n'
                       '          <button class="rail-toggle" id="railToggle" type="button" '
                       'aria-expanded="false" aria-controls="rail"><span>' + cat_label +
                       '<b id="railCurrent">' + all_label + '</b></span><i aria-hidden="true">▾</i></button>\n'
                       '          ' + m.group(1) + '\n'
                       '        </div>'),
            html, count=1)
        if n != 1:
            raise SystemExit("%s rail anchor not found" % lang)
    if 'id="hintDetails"' not in html:
        html, n = re.subn(
            r'(<p class="hint" id="hint"></p>)',
            '<details class="hint-details" id="hintDetails" open><summary>'
            + hint_label + '</summary>' + r'\1</details>',
            html, count=1)
        if n != 1:
            raise SystemExit("%s hint anchor not found" % lang)
    for sec, fold_id, label in (("method", "methodFold", method_label),
                                ("legal", "legalFold", legal_label)):
        if fold_id in html:
            continue
        start = html.find('<section class="' + sec + '" id="' + sec + '"')
        if start < 0:
            raise SystemExit("%s section %s not found" % (lang, sec))
        end = html.find('\n  </section>', start)
        if end < 0 or not html[start:end].endswith('    </div>'):
            raise SystemExit("%s section %s layout unexpected" % (lang, sec))
        block = html[start:end]
        block = block.replace('<div class="container">',
                              '<div class="container">\n'
                              '      <details class="fold" id="' + fold_id + '" open><summary>'
                              + label + '</summary>', 1)
        block = block[:-len('    </div>')] + '      </details>\n    </div>'
        html = html[:start] + block + html[end:]
    if 'id="footerFold"' not in html:
        grid_start = html.find('    <div class="footer-grid">')
        grid_end = html.find('\n    </div>\n    <div class="footer-legal">', grid_start)
        if grid_start < 0 or grid_end < 0:
            raise SystemExit("%s footer layout unexpected" % lang)
        html = (html[:grid_start]
                + '    <details class="footer-fold" id="footerFold" open><summary>'
                + footer_label + '</summary>\n'
                + html[grid_start:grid_end]
                + '\n    </details>'
                + html[grid_end:])
    return html


tokens = read(os.path.join(SRC, "tokens.css"))
app_css = read(os.path.join(SRC, "app.css"))
pages_css = read(os.path.join(SRC, "pages.css"))
css = tokens + "\n\n" + app_css + "\n\n" + pages_css
js = read(os.path.join(SRC, "app.js"))
i18n = read(os.path.join(SRC, "i18n.js"))

css_name = "app.%s.css" % short_hash(css)
js_name = "app.%s.js" % short_hash(js)
i18n_name = "i18n.%s.js" % short_hash(i18n)

write(os.path.join(SITE, "assets", css_name), css)
write(os.path.join(SITE, "assets", js_name), js)
write(os.path.join(SITE, "assets", i18n_name), i18n)

meta = read(os.path.join(SITE, "build.json"))
build = json.loads(meta)
old = dict(build["assets"])
data_version = build["data_version"]
build["assets"]["css"] = "assets/" + css_name
build["assets"]["js"] = "assets/" + js_name
build["assets"]["i18n"] = "assets/" + i18n_name
monitor_name = old["monitor"].split("/")[-1]
og_name = old["og"].split("/")[-1]
build["build_id"] = short_hash("|".join([css_name, js_name, monitor_name, i18n_name, og_name, data_version]))
BUILD_META_RE = re.compile(r'(<meta name="starscope-build" content=")[a-f0-9]{10}(")')

# --- Patch the two index shells in site/ ---
ZH_LANG_OLD = 'id="langToggle" type="button" aria-label="切换语言 / Switch language" title="切换语言 / Switch language">EN'
ZH_LANG_NEW = 'id="langToggle" type="button" aria-label="EN · 切换语言 / Switch language" title="EN · 切换语言 / Switch language">EN'
EN_LANG_OLD = 'id="langToggle" type="button" aria-label="Switch language" title="Switch language">EN'
EN_LANG_NEW = 'id="langToggle" type="button" aria-label="EN · Switch language" title="EN · Switch language">EN'

TOOLBAR_ZH_OLD = '''<div class="toolbar" id="toolbar">
            <label class="field field--wide" for="q"><span>关键词 · 按 / 聚焦</span><input id="q" type="search" placeholder="搜索项目名、简介、标签…" autocomplete="off"></label>
            <label class="field" for="lang"><span>语言</span><select id="lang"><option value="">全部语言</option></select></label>
            <label class="field" for="minStars"><span>最低星标</span><select id="minStars"><option value="0">不限</option><option value="500">≥ 500</option><option value="1000">≥ 1k</option><option value="5000">≥ 5k</option><option value="10000">≥ 10k</option><option value="50000">≥ 50k</option></select></label>
            <label class="field" for="since"><span>最近更新</span><select id="since"><option value="0">不限</option><option value="30">近 1 个月</option><option value="180">近半年</option><option value="365">近 1 年</option></select></label>
            <label class="field" for="sort"><span>排序</span><select id="sort"></select></label>
          </div>'''
TOOLBAR_ZH_NEW = '''<div class="toolbar" id="toolbar">
            <label class="field field--wide" for="q"><span>关键词 · 按 / 聚焦</span><input id="q" type="search" placeholder="搜索项目名、简介、标签…" autocomplete="off"></label>
            <button class="btn btn--ghost btn--sm" id="filterToggle" type="button" aria-expanded="false" aria-controls="toolbarMore">筛选</button>
            <div class="toolbar__more" id="toolbarMore">
              <div class="toolbar__sheet-head"><strong>筛选条件</strong><button class="btn btn--ghost btn--sm" id="filterDone" type="button">完成</button></div>
              <label class="field" for="lang"><span>语言</span><select id="lang"><option value="">全部语言</option></select></label>
              <label class="field" for="minStars"><span>最低星标</span><select id="minStars"><option value="0">不限</option><option value="500">≥ 500</option><option value="1000">≥ 1k</option><option value="5000">≥ 5k</option><option value="10000">≥ 10k</option><option value="50000">≥ 50k</option></select></label>
              <label class="field" for="since"><span>最近更新</span><select id="since"><option value="0">不限</option><option value="30">近 1 个月</option><option value="180">近半年</option><option value="365">近 1 年</option></select></label>
              <label class="field" for="sort"><span>排序</span><select id="sort"></select></label>
            </div>
          </div>
          <div class="sheet-backdrop" id="filterBackdrop" hidden></div>'''

TOOLBAR_EN_OLD = '''<div class="toolbar" id="toolbar">
            <label class="field field--wide" for="q"><span>Keyword · press / to focus</span><input id="q" type="search" placeholder="Search names, descriptions, topics…" autocomplete="off"></label>
            <label class="field" for="lang"><span>Language</span><select id="lang"><option value="">All languages</option></select></label>
            <label class="field" for="minStars"><span>Min stars</span><select id="minStars"><option value="0">Any</option><option value="500">≥ 500</option><option value="1000">≥ 1k</option><option value="5000">≥ 5k</option><option value="10000">≥ 10k</option><option value="50000">≥ 50k</option></select></label>
            <label class="field" for="since"><span>Last updated</span><select id="since"><option value="0">Any</option><option value="30">Past month</option><option value="180">Past 6 months</option><option value="365">Past year</option></select></label>
            <label class="field" for="sort"><span>Sort</span><select id="sort"></select></label>
          </div>'''
TOOLBAR_EN_NEW = '''<div class="toolbar" id="toolbar">
            <label class="field field--wide" for="q"><span>Keyword · press / to focus</span><input id="q" type="search" placeholder="Search names, descriptions, topics…" autocomplete="off"></label>
            <button class="btn btn--ghost btn--sm" id="filterToggle" type="button" aria-expanded="false" aria-controls="toolbarMore">Filters</button>
            <div class="toolbar__more" id="toolbarMore">
              <div class="toolbar__sheet-head"><strong>Filters</strong><button class="btn btn--ghost btn--sm" id="filterDone" type="button">Done</button></div>
              <label class="field" for="lang"><span>Language</span><select id="lang"><option value="">All languages</option></select></label>
              <label class="field" for="minStars"><span>Min stars</span><select id="minStars"><option value="0">Any</option><option value="500">≥ 500</option><option value="1000">≥ 1k</option><option value="5000">≥ 5k</option><option value="10000">≥ 10k</option><option value="50000">≥ 50k</option></select></label>
              <label class="field" for="since"><span>Last updated</span><select id="since"><option value="0">Any</option><option value="30">Past month</option><option value="180">Past 6 months</option><option value="365">Past year</option></select></label>
              <label class="field" for="sort"><span>Sort</span><select id="sort"></select></label>
            </div>
          </div>
          <div class="sheet-backdrop" id="filterBackdrop" hidden></div>'''

index_zh = read(os.path.join(SITE, "index.html"))
index_zh = replace_optional(index_zh, ZH_LANG_OLD, ZH_LANG_NEW, "zh langToggle")
index_zh = replace_optional(index_zh, TOOLBAR_ZH_OLD, TOOLBAR_ZH_NEW, "zh toolbar")
index_zh = patch_sections(index_zh, "zh")
index_zh = replace_once(index_zh, "/" + old["css"], "/" + build["assets"]["css"], "zh css")
index_zh = replace_once(index_zh, old["js"], build["assets"]["js"], "zh js")
index_zh = replace_once(index_zh, old["i18n"], build["assets"]["i18n"], "zh i18n")
index_zh, n = BUILD_META_RE.subn(lambda m: m.group(1) + build["build_id"] + m.group(2), index_zh)
if n != 1:
    raise SystemExit("zh build id meta not found")
write(os.path.join(SITE, "index.html"), index_zh)

index_en = read(os.path.join(SITE, "en", "index.html"))
index_en = re.sub(r'id="langToggle" type="button" aria-label="[^"]*" title="[^"]*">EN', EN_LANG_NEW, index_en, count=1)
index_en = replace_optional(index_en, TOOLBAR_EN_OLD, TOOLBAR_EN_NEW, "en toolbar")
index_en = patch_sections(index_en, "en")
en_old_css = "/" + old["css"]
en_new_css = "/" + build["assets"]["css"]
if en_old_css not in index_en:
    raise SystemExit("en css reference not found")
index_en = index_en.replace(en_old_css, en_new_css)
index_en = replace_once(index_en, "/" + old["js"], "/" + build["assets"]["js"], "en js")
index_en = replace_once(index_en, "/" + old["i18n"], "/" + build["assets"]["i18n"], "en i18n")
index_en, n = BUILD_META_RE.subn(lambda m: m.group(1) + build["build_id"] + m.group(2), index_en)
if n != 1:
    raise SystemExit("en build id meta not found")
write(os.path.join(SITE, "en", "index.html"), index_en)

# Other static pages reference only the CSS bundle.
for dirpath, _, filenames in os.walk(SITE):
    for name in filenames:
        if not name.endswith(".html") or name == "index.html":
            continue
        p = os.path.join(dirpath, name)
        s = read(p)
        if old["css"] in s:
            s = s.replace(old["css"], build["assets"]["css"])
            write(p, s)

# Single-file offline bundle: replace the three inlined blocks.
single = read(SINGLE)
single = replace_optional(single, ZH_LANG_OLD, ZH_LANG_NEW, "single langToggle")
single = replace_optional(single, TOOLBAR_ZH_OLD, TOOLBAR_ZH_NEW, "single toolbar")
single = patch_sections(single, "zh")
style_start = single.index("<style>")
style_end = single.index("</style>", style_start)
single = single[:style_start] + "<style>" + css + "\n" + single[style_end:]
i18n_marker = '<script>\n' + i18n.split("\n")[0]
i18n_start = single.find(i18n_marker)
if i18n_start < 0:
    raise SystemExit("single-file i18n block not found")
i18n_end = single.index("</script>", i18n_start)
single = single[:i18n_start] + "<script>\n" + i18n + "\n" + single[i18n_end:]
js_marker = '<script>\n' + js.split("\n")[0]
js_start = single.find(js_marker)
if js_start < 0:
    raise SystemExit("single-file app.js block not found")
js_end = single.index("</script>", js_start)
single = single[:js_start] + "<script>\n" + js + "\n" + single[js_end:]
write(SINGLE, single)

write(os.path.join(SITE, "build.json"), json.dumps(build, ensure_ascii=False, indent=2) + "\n")

# Remove the superseded fingerprinted bundles.
for key in ("css", "js", "i18n"):
    old_path = os.path.join(SITE, old[key])
    if os.path.exists(old_path) and old[key] != build["assets"][key]:
        os.remove(old_path)

print("UI rebuilt: build=%s css=%s js=%s i18n=%s" % (
    build["build_id"], css_name, js_name, i18n_name))
