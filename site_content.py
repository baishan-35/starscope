"""Static editorial pages for Starscope.

Everything here renders to plain HTML with no dependency on the SPA bundle.
The pages are deliberately conservative with facts: Chinese editorial copy is
curated in curation.json, everything else is attributed to the GitHub snapshot.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime, timedelta, timezone

BJ = timezone(timedelta(hours=8))
SITE = "https://starscope.top"
_CHEVRON = '<span class="sp-arrow" aria-hidden="true">→</span>'
OG_IMAGE_NAME = "og-image.png"


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def num(value, digits=0):
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def gain_fmt(value):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return "—"
    return f"+{v:,}" if v > 0 else f"{v:,}"


def short_sentence(text, limit=150):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut[limit // 2:]:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "…"


def project_path(name):
    owner, _, repo = str(name).partition("/")
    return f"/p/{owner}/{repo}/".lower()


def repo_url(name):
    return "https://github.com/" + str(name)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def load_curation(root):
    data = load_json(os.path.join(root, "curation.json"), {})
    english = load_json(os.path.join(root, "curation_en.json"), {})
    projects = {}
    for name, note in (data.get("projects") or {}).items():
        if isinstance(note, dict) and isinstance(english.get(name), dict):
            note = dict(note)
            note["en"] = english[name]
        projects[name.lower()] = note
    return {
        "projects": projects,
        "paths": {name: project_path(name) for name in projects},
        "weekly_notes": {str(k): v for k, v in (data.get("weekly") or {}).items()},
        "tag_notes": {str(k): v for k, v in (data.get("tag_notes") or {}).items()},
    }


def is_sensitive(record):
    """Brand-safety screen applied to every public Starscope surface.

    Matching is on ASCII word boundaries so that innocent names containing
    e.g. "adult" as a substring are not caught. This is a floor, not a
    substitute for editorial review.
    """
    # These are general-purpose developer repositories whose metadata mentions
    # blocklists or uses the Chinese word for "tuning prompts" non-sexually.
    # Do not let a filter keyword suppress the repository itself.
    if str(record.get("n") or "").lower() in {"stevenblack/hosts", "embraceagi/awesome-chatgpt-zh", "justjavac/the-front-end-knowledge-you-may-not-know"}:
        return False
    text = " ".join(str(record.get(k) or "") for k in ("n", "d", "t")).lower()
    words = r"hentai|nsfw|porn(?:ography)?|xxx|nude|nudes|nsfl|onlyfans|fansly|erotic|lewd|fetish|escort|sex|sexual|adult|r-?18|18\+|rule34|e-?hentai|jav(?:bus)?|milf"
    cn = r"色情|成人视频|成人影片|成人动漫|情色|色圖|黄色|黃色|裸照|裸聊|約炮|约炮|里番|裏番|本子|无码|無碼|乱伦|亂倫|偷拍|做爱|做愛|极品嫩|極品嫩|性爱|性愛|巨乳|爆乳|a片|h漫|母女|人妻|学生妹|學生妹|丝袜|絲襪|诱惑|誘惑|sm调教"
    return bool(re.search(r"(?<![a-z0-9])(?:" + words + r")(?![a-z0-9])", text) or re.search(cn, text))


def layout(*, body, title, desc, path="/", css_href="/assets/pages.css", lang="zh-CN", site_url=SITE,
           og_image=None, og_type="website", jsonld=None, adsense="", current="", published="", modified="", robots_ok=True,
           alternates=True, alternate_href=None):
    base = (site_url or "").rstrip("/")
    canonical = base + path if base else ""
    full_title = title if "Starscope" in title else f"{title} · Starscope"
    og_image = og_image or (base + "/assets/" + OG_IMAGE_NAME if base else "")
    is_en = lang.startswith("en")
    locale = "en_US" if is_en else "zh_CN"
    # Every public editorial page has a real, crawlable counterpart in the other
    # language. hreflang must point at that counterpart rather than at the root.
    if is_en:
        en_path = path
        zh_path = alternate_href or ("/" if path == "/en/" else path[3:])
    else:
        zh_path = path
        en_path = "/en/" if path == "/" else "/en" + path
    head = ['<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<meta name="color-scheme" content="dark">', f"<title>{esc(full_title)}</title>",
            f'<meta name="description" content="{esc(desc)}">']
    if not robots_ok:
        head.append('<meta name="robots" content="noindex, follow">')
    if canonical:
        head.append(f'<link rel="canonical" href="{esc(canonical)}">')
        if alternates:
            head.append(f'<link rel="alternate" hreflang="zh-CN" href="{esc(base + zh_path)}">')
            head.append(f'<link rel="alternate" hreflang="en" href="{esc(base + en_path)}">')
            # English is the fallback for visitors outside the Chinese-speaking
            # world who do not send a recognisable Accept-Language header.
            head.append(f'<link rel="alternate" hreflang="x-default" href="{esc(base + en_path)}">')
        rss_title = "Starscope Weekly · Open-source momentum" if is_en else "Starscope 每周涨势观察"
        rss_path = "/en/rss.xml" if is_en else "/rss.xml"
        head.append(f'<link rel="alternate" type="application/rss+xml" title="{rss_title}" href="{esc(base + rss_path)}">')
    head += ['<meta property="og:site_name" content="Starscope">', f'<meta property="og:type" content="{esc(og_type)}">',
             f'<meta property="og:locale" content="{locale}">', f'<meta property="og:title" content="{esc(full_title)}">',
             f'<meta property="og:description" content="{esc(desc)}">']
    if canonical:
        head.append(f'<meta property="og:url" content="{esc(canonical)}">')
    if og_image:
        head += [f'<meta property="og:image" content="{esc(og_image)}">', '<meta name="twitter:card" content="summary_large_image">']
    else:
        head.append('<meta name="twitter:card" content="summary">')
    head += ['<meta name="twitter:title" content="' + esc(full_title) + '">', '<meta name="twitter:description" content="' + esc(desc) + '">']
    if published:
        head.append(f'<meta property="article:published_time" content="{esc(published)}">')
    if modified:
        head.append(f'<meta property="article:modified_time" content="{esc(modified)}">')
    head += ['<meta name="theme-color" content="#0A0A0B">', '<link rel="icon" href="/favicon.ico" sizes="any">',
             f'<link rel="stylesheet" href="{esc(css_href)}">']
    for block in (jsonld if isinstance(jsonld, list) else [jsonld] if jsonld else []):
        payload = json.dumps(block, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        head.append(f'<script type="application/ld+json">{payload}</script>')

    def nav(href, label, key, lang_attr=None):
        cur = ' aria-current="page"' if key == current else ""
        la = f' lang="{lang_attr}"' if lang_attr else ""
        return f'<a href="{href}"{cur}{la}>{label}</a>'

    if is_en:
        navs = nav("/en/", "Radar", "home") + nav("/en/catalogue", "Top 100", "catalogue") + nav("/en/tags/", "Topics", "tags") + nav("/en/weekly/", "Weekly", "weekly") + nav(zh_path + "?lang=zh", "中文", "zh", "zh-CN")
        blurb = "A clear, six-hourly view of which open-source projects developers are actually starring on GitHub. Signals are reported, not endorsed."
        footer_links = [("/en/catalogue", "Top 100 directory"), ("/en/tags/", "Topics"), ("/en/weekly/", "Weekly reports"), ("/en/rss.xml", "Weekly RSS"), ("/en/about/", "About Starscope"), ("/en/privacy", "Privacy notice")]
        base_line = "Starscope · Open-source signal, without the noise. Independent and not affiliated with GitHub, Inc."
        foot_explore, foot_contact, foot_note = "Explore", "Stay in touch", "Stars and weekly gains come from public GitHub data · Momentum is not an endorsement of quality or security"
        skip_label, home_label, nav_label = "Skip to content", "Starscope home", "Main navigation"
    else:
        navs = nav("/", "项目雷达", "home") + nav("/catalogue", "热门目录", "catalogue") + nav("/tags/", "标签", "tags") + nav("/weekly/", "周报", "weekly") + nav(en_path + "?lang=en", "English", "en", "en")
        blurb = "把 GitHub 上正在被开发者用星标投票的开源项目，整理成一份清晰、每 6 小时自动刷新的中文雷达。只报告信号，不替你做判断。"
        footer_links = [("/catalogue", "热门项目目录"), ("/tags/", "按主题浏览"), ("/weekly/", "每周涨势观察"), ("/rss.xml", "订阅周报 RSS"), ("/privacy", "隐私说明")]
        base_line = "Starscope · 给中文开发者的开源项目雷达。独立运营，非官方、非隶属：与 GitHub, Inc. 无隶属、授权或背书关系。"
        foot_explore, foot_contact, foot_note = "探索", "保持联系", "星标与周涨幅来自公开 GitHub 数据 · 涨势不等于质量或安全性背书"
        skip_label, home_label, nav_label = "跳到正文", "Starscope 首页", "主导航"
    ads = adsense or ""
    header = (f'<a class="sp-skip" href="#main">{skip_label}</a><header class="sp-masthead"><div class="sp-wrap">'
              f'<a class="sp-brand" href="{"/en/" if is_en else "/"}" aria-label="{home_label}"><span class="sp-mark" aria-hidden="true">S</span>Starscope</a>'
              f'<nav class="sp-nav" aria-label="{nav_label}">{navs}</nav></div></header>')
    footer = ('<footer class="sp-footer"><div class="sp-wrap"><div class="sp-footer-grid"><div>'
              '<h2>Starscope</h2><p>' + blurb + '</p></div><div><h2>' + foot_explore + '</h2><ul>'
              + "".join(f'<li><a href="{href}">{label}</a></li>' for href, label in footer_links[:3]) +
              '</ul></div><div><h2>' + foot_contact + '</h2><ul>'
              + "".join(f'<li><a href="{href}">{label}</a></li>' for href, label in footer_links[3:]) +
              '</ul></div></div><div class="sp-footer-base"><span>' + base_line + '</span>'
              '<span>' + foot_note + '</span></div></div></footer>')
    return ('<!doctype html><html lang="' + esc(lang) + '" data-theme="dark"><head>' + "".join(head) + ads +
            '</head><body class="sp">' + header + '<main id="main" class="sp-main">' + body + '</main>' + footer + '</body></html>\n')


def render_catalogue(rows, cats, generated, *, css_href, site_url=SITE, adsense="", curation=None, updated=""):
    paths = (curation or {}).get("paths", {})
    cat_links = ""
    for c in (cats or [])[:14]:
        if isinstance(c, dict) and c.get("id") and c.get("id") != "all" and c.get("name"):
            cat_links += f'<li><a href="/?view=total&amp;cat={esc(c["id"])}">{esc(c["name"])}</a></li>'
    body = ['<div class="sp-wrap"><section class="sp-hero">'
            '<p class="sp-eyebrow">STARSCOPE DIRECTORY · 星标排行</p>'
            '<h1>GitHub 热门项目，<br>一处看清。</h1>'
            f'<p class="sp-dek">{len(rows):,} 个项目的雷达里，先看星标最高的 {len(rows)} 个。目录为纯静态页面，不依赖脚本即可浏览；想按涨势、主题或收藏筛选，回主站雷达。</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>数据快照 {esc(generated)}（北京时间）</span><span>按累计 Star 降序</span><span>共展示 Top {len(rows):,}</span></div></section>']
    if cat_links:
        body.append('<section class="sp-section" aria-label="按领域进入雷达"><h2 class="sp-section-head">按领域进入雷达</h2><ul class="sp-cats">' + cat_links + '</ul></section>')
    body.append('<section class="sp-section" aria-labelledby="ranking-title"><div class="sp-section-head"><h2 id="ranking-title">累计星标 Top ' + f'{len(rows):,}' + '</h2><p class="sp-kicker">累计星标是历史积累，不等于近期热度。带「导读」的条目附中文项目介绍。</p></div><div class="sp-table-wrap"><table class="sp-table"><caption class="sr-only">Starscope 累计星标排行前 ' + str(len(rows)) + ' 名</caption><thead><tr><th scope="col">#</th><th scope="col">项目</th><th scope="col">语言</th><th scope="col">累计 Star</th><th scope="col">最近更新</th></tr></thead><tbody>')
    items_ld = []
    for i, r in enumerate(rows, 1):
        name = str(r.get("n", ""))
        has_guide = name.lower() in paths
        href = paths[name.lower()] if has_guide else repo_url(name)
        name_attr = ' target="_blank" rel="noopener noreferrer"' if not has_guide else ""
        desc = short_sentence(r.get("d") or "暂无仓库简介", 160)
        updated_txt = str(r.get("p") or r.get("c") or "—")
        ext = f' <a class="sp-repo-ext" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer" aria-label="{esc(name)} 的 GitHub 仓库">GitHub ↗</a>' if has_guide else ""
        badge = ' <span class="sp-pill sp-pill--accent">中文导读</span>' if has_guide else ""
        body.append(f'<tr><td class="num">{i}</td><td><a class="sp-repo-name" href="{esc(href)}"{name_attr}>{esc(name)}</a>{ext}{badge}<span class="sp-repo-desc">{esc(desc)}</span></td><td>{esc(r.get("l") or "—")}</td><td class="stars">★ {esc(num(r.get("s")))}</td><td class="num">{esc(updated_txt[:16])}</td></tr>')
        if len(items_ld) < 100:
            item_url = (site_url or "").rstrip("/") + paths[name.lower()] if (has_guide and site_url) else repo_url(name)
            items_ld.append({"@type": "ListItem", "position": i, "url": item_url, "name": name})
    body.append('</tbody></table></div><p class="sp-note" style="margin-top:18px"><strong>目录与雷达有何不同？</strong> 这里只排出累计星标最高的一百个项目，适合静态浏览与传统搜索发现；<a href="/">主站雷达</a> 还提供总榜/日增/周增速/新星榜，以及按编程语言、领域与标签筛选。</p>')
    body.append('<div class="sp-cta"><p><strong>想看谁在涨，而不只是谁已经很大？</strong>周报按周整理领涨项目，保留原始简介与取数口径；部分项目附中文导读。</p><a class="sp-btn" href="/weekly/">阅读每周观察 ' + _CHEVRON + '</a></div></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "GitHub 项目目录 · Starscope", "description": "按累计星标排序的 GitHub 热门开源项目静态目录。", "url": (site_url or "").rstrip("/") + "/catalogue", "mainEntity": {"@type": "ItemList", "name": "Starscope 累计星标 Top " + str(len(items_ld)), "numberOfItems": len(items_ld), "itemListElement": items_ld}}
    return layout(body="".join(body), title="GitHub 热门项目目录 · 累计星标 Top 100", desc="从 Starscope 收录的开源项目中，按累计 GitHub 星标排出前 100 名。纯静态目录，附语言、星标与最近更新时间。", path="/catalogue", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="catalogue", modified=updated)


def render_tag_hub(topics, generated, *, css_href, site_url=SITE, adsense="", topic_slugs=None, curation=None):
    slugs = topic_slugs or {}
    items = []
    for tag, count, _slug in topics:
        slug = slugs.get(tag)
        if slug:
            items.append(f'<li><a href="/tags/{esc(slug)}/">#{esc(tag)}<span>{int(count):,} 个项目</span></a></li>')
    lead = "按技术主题、使用场景与社区信号浏览 Starscope 收录的项目。标签由仓库元数据与当期榜单聚合；部分项目附站内中文导读，其余显示仓库原始简介。"
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">TOPIC INDEX · 主题索引</p><h1>沿着一个主题，找到合适你的项目。</h1>'
            f'<p class="sp-dek">{lead}</p><div class="sp-meta"><span><i class="sp-dot"></i>共 {len(items)} 个标签</span><span>数据快照 {esc(generated)}（北京时间）</span></div></section>'
            '<section class="sp-section" aria-labelledby="all-topics"><div class="sp-section-head"><h2 id="all-topics">全部标签</h2><p class="sp-kicker">数量为当前收录的项目数，每页展示该标签下最受关注的项目</p></div>'
            f'<ul class="sp-topics">{"".join(items)}</ul></section>'
            '<div class="sp-cta"><p><strong>不想按标签逛？</strong>直接看今天涨得最快的项目，或者从累计星标榜开始。</p><span class="sp-links"><a class="sp-btn" href="/">打开项目雷达 ' + _CHEVRON + '</a><a class="sp-link sp-link--quiet" href="/catalogue">查看 Top 100</a></span></div></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Starscope 标签索引", "url": (site_url or "").rstrip("/") + "/tags/", "description": lead}
    return layout(body=body, title="标签索引 · 按主题找开源项目", desc="按主题浏览 GitHub 开源项目：AI、前端、Rust、CLI、自托管等标签下的热门仓库与原始简介，部分项目附中文导读。", path="/tags/", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="tags", modified=generated[:10] if generated else "")


def render_tag_page(tag, rows, generated, *, slug, related, css_href, site_url=SITE, adsense="", curation=None, total=None):
    paths = (curation or {}).get("paths", {})
    tag_note = (curation or {}).get("tag_notes", {}).get(tag, "")
    shown = rows[:30]
    total = total if total is not None else len(rows)
    path = f"/tags/{slug}/"
    rel_html = "".join(f'<li><a href="/tags/{esc(s)}/">#{esc(t)}<span>{int(c):,} 个项目</span></a></li>' for t, c, s in related)
    body = ['<div class="sp-wrap"><nav aria-label="面包屑"><ol class="sp-crumbs"><li><a href="/">项目雷达</a></li><li><a href="/tags/">标签</a></li><li aria-current="page">#' + esc(tag) + '</li></ol></nav>',
            '<section class="sp-hero"><p class="sp-eyebrow">TOPIC · ' + esc(tag) + '</p><h1>#' + esc(tag) + '</h1>'
            f'<p class="sp-dek">与「{esc(tag)}」相关的 GitHub 开源项目。Starscope 当前收录 {int(total):,} 个该标签项目，下面按累计星标展示最受关注的 {len(shown):,} 个；带「中文导读」的条目可继续查看它的用途、适合人群与选型提示。</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>数据快照 {esc(generated)}（北京时间）</span><span>按累计 Star 降序</span></div></section>']
    if tag_note:
        body.append('<section class="sp-section" aria-labelledby="topic-brief"><h2 id="topic-brief" style="margin-bottom:14px">先看懂这个主题</h2><p class="sp-intro">' + esc(tag_note) + '</p></section>')
    body.append('<section class="sp-section" aria-labelledby="topic-list"><div class="sp-section-head"><h2 id="topic-list">最常被收藏的 ' + esc(tag) + ' 项目</h2><p class="sp-kicker">星标是累计值，可结合<a class="sp-link" href="/">雷达的近期涨势</a>判断热度变化</p></div><div class="sp-board">')
    ld_items = []
    has_internal_guide = False
    for i, r in enumerate(shown, 1):
        name = str(r.get("n", ""))
        internal = paths.get(name.lower())
        has_internal_guide = has_internal_guide or bool(internal)
        href = internal or repo_url(name)
        attrs = "" if internal else ' target="_blank" rel="noopener noreferrer"'
        desc = short_sentence(r.get("d") or "暂无仓库简介", 170)
        tags = "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("t") or [])[:3])
        lang = f'<span class="sp-pill">{esc(r.get("l"))}</span>' if r.get("l") else ""
        body.append(f'<article class="sp-board-row"><div class="sp-board-rank" aria-hidden="true">{i:02d}</div><div class="sp-board-main"><a class="sp-board-name" href="{esc(href)}"{attrs}>{esc(name)}</a>' + (' <span class="sp-pill sp-pill--accent">中文导读</span>' if internal else "") + f'<p class="sp-board-desc">{esc(desc)}</p><div class="sp-board-tags">{lang}{tags}</div></div><div class="sp-board-gain"><strong>★ {esc(num(r.get("s")))}</strong><small>累计 Star</small></div></article>')
        ld_items.append({"@type": "ListItem", "position": i, "url": (site_url or "").rstrip("/") + internal if (internal and site_url) else repo_url(name), "name": name})
    body.append('</div></section>')
    if rel_html:
        body.append('<section class="sp-section" aria-labelledby="related-topics"><div class="sp-section-head"><h2 id="related-topics">相关标签</h2></div><ul class="sp-topics">' + rel_html + '</ul></section>')
    if not has_internal_guide:
        # A topic with no curated repository in its visible rows still needs a
        # route into the editorial layer. These are explicitly general picks,
        # not projects claimed to belong to this tag.
        guide_cards = []
        for gname, gnote in (curation or {}).get("projects", {}).items():
            gpath = (curation or {}).get("paths", {}).get(gname)
            if not gpath or not isinstance(gnote, dict):
                continue
            gtitle = gnote.get("standfirst") or short_sentence(gnote.get("summary") or "", 100)
            guide_cards.append(f'<a href="{esc(gpath)}"><strong>{esc(gname)}</strong><span>{esc(short_sentence(gtitle, 100))}</span></a>')
        if guide_cards:
            body.append('<section class="sp-section" aria-labelledby="editorial-picks"><div class="sp-section-head"><h2 id="editorial-picks">编辑精选 · 项目导读</h2><p class="sp-kicker">以下为站内精选的中文导读，不限定于本主题；可按兴趣继续阅读</p></div><div class="sp-related">' + "".join(guide_cards) + '</div></section>')
    body.append('<div class="sp-cta"><p><strong>想按自己的条件筛选？</strong>在雷达里同时叠加语言、类别、时间窗口与涨势，再收藏你真正会用的项目。</p><a class="sp-btn" href="/">打开项目雷达 ' + _CHEVRON + '</a></div></div>')
    desc = f"#{tag} 主题下的 GitHub 开源项目推荐：按星标排行，当前展示 {len(shown)} 个热门仓库，附项目原始简介、编程语言；部分项目附中文导读。"
    graph = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": f"#{tag} 开源项目 · Starscope", "description": desc, "url": (site_url or "").rstrip("/") + path, "mainEntity": {"@type": "ItemList", "numberOfItems": total, "itemListElement": ld_items}}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": (site_url or "").rstrip("/") + "/"}, {"@type": "ListItem", "position": 2, "name": "标签", "item": (site_url or "").rstrip("/") + "/tags/"}, {"@type": "ListItem", "position": 3, "name": "#" + tag}]}]
    return layout(body="".join(body), title=f"#{tag} 开源项目推荐与排行", desc=desc, path=path, css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="tags", modified=generated[:10] if generated else "")


def zh_date(dt):
    return f"{dt.month} 月 {dt.day} 日"


def issue_label(issue):
    try:
        year, wk = str(issue).split("-W")
        return f"{year} 年第 {int(wk)} 周"
    except (ValueError, TypeError):
        return str(issue)


def week_identifier(now_bj):
    iso = now_bj.isocalendar()
    return f"{iso.year}-W{iso.week:02d}", iso.week


def make_weekly_digest(trending_rows, generated, published_at, limit=20, sample_size=None):
    items = []
    for r in trending_rows[:limit]:
        items.append({"n": r.get("n"), "d": r.get("d") or "", "s": r.get("s"), "gain": r.get("gain"), "ratio": r.get("ratio"), "l": r.get("l") or "", "t": (r.get("t") or [])[:8], "gsrc": r.get("gsrc") or "trending"})
    iso = datetime.fromisoformat(published_at).isocalendar()
    top = items[0] if items else {}
    lead = (f"本期从 GitHub 周涨势信号里筛选 {len(items)} 个项目：{top.get('n')} 以周增 {gain_fmt(top.get('gain'))} 星居首。"
            if items else "本期暂无通过内容筛选的项目。")
    return {"version": 1, "issue": f"{iso.year}-W{iso.week:02d}",
            "title": f"Starscope 开源周报 · {iso.year} 年第 {iso.week} 周",
            "published_at": published_at, "range_start": f"{iso.year}-W{iso.week:02d}-1",
            "range_end": f"{iso.year}-W{iso.week:02d}-7", "generated": generated,
            "sample_size": sample_size or len(trending_rows), "summary": lead, "items": items}


def weekly_public(digest):
    """Only facts that are reproducible from the published snapshot."""
    items = [r for r in digest.get("items", []) if not is_sensitive(r)]
    gains = []
    for r in items:
        try:
            gains.append(int(r.get("gain") or 0))
        except (TypeError, ValueError):
            pass
    langs = {}
    for r in items:
        if r.get("l"):
            langs[r["l"]] = langs.get(r["l"], 0) + 1
    top_lang = max(langs, key=langs.get) if langs else ""
    return {"items": items, "total_gain": sum(gains), "top_lang": top_lang, "top_lang_count": langs.get(top_lang, 0), "published": _parse_iso(digest.get("published_at"))}


def _parse_iso(value):
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=BJ)
    except (TypeError, ValueError):
        return None


def render_weekly_index(issues, *, css_href, site_url=SITE, adsense="", curation=None):
    cards = []
    for d in sorted(issues, key=lambda x: x.get("published_at", ""), reverse=True):
        pub = weekly_public(d)
        items = pub["items"]
        if not items:
            continue
        top = items[0]
        iso = str(d.get("issue", ""))
        try:
            year, _, wk = iso.partition("-W")
            mon = datetime.fromisocalendar(int(year), int(wk), 1).date()
            sun = mon + timedelta(days=6)
            span = f"{mon.isoformat()} — {sun.isoformat()}"
        except ValueError:
            span = iso
        cards.append(f'<a href="/weekly/{esc(iso)}/"><time datetime="{esc(iso)}">{esc(span)} · ISSUE {esc(iso)}</time><strong>{esc(d.get("title") or "Starscope 开源周报")}</strong><span>本期榜首 {esc(top.get("n"))}，周增 {esc(gain_fmt(top.get("gain")))} Star · 收录 {len(items)} 个项目</span></a>')
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">STARSCOPE WEEKLY · 每周涨势观察</p><h1>看懂这一周，开源世界在追什么。</h1>'
            '<p class="sp-dek">每期冻结一份周涨势快照：按 GitHub Trending 周榜展示的增量，整理本周星标增长最高的项目。涨跌数字、仓库原始简介与编辑导读分开标注；未附导读的条目直接给出原文和仓库入口。</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>已发布 {len(cards)} 期</span><span>按 ISO 周编号归档</span><a href="/rss.xml">RSS 订阅 ' + _CHEVRON + '</a></div></section>'
            '<section class="sp-section" aria-labelledby="issues"><div class="sp-section-head"><h2 id="issues">往期与最新一期</h2><p class="sp-kicker">每个 ISO 周首次构建时冻结，每期使用固定链接</p></div><div class="sp-archive">' + ("".join(cards) or '<p class="sp-note">第一期周报正在准备中，稍后见。</p>') + '</div></section>'
            '<section class="sp-section"><div class="sp-note"><strong>周报的数据口径：</strong>周增星标来自当期 GitHub Trending 周榜的公开增量，是「这一周受到多少关注」的快照，不是投资建议，也不是代码质量、许可证或安全性的认证。Starscope 不修改或删除已发布刊期，后续更正会明确标注。</div></section></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Starscope 每周涨势观察", "description": "按周整理 GitHub 上星标周增领先的开源项目，附原始简介、可追溯的数据口径；部分项目附站内中文导读。", "url": (site_url or "").rstrip("/") + "/weekly/"}
    return layout(body=body, title="每周涨势观察 · GitHub 开源周报", desc="GitHub 每周哪些开源项目星标增长领先？Starscope 按 Trending 周榜增量整理，每期冻结快照、保留固定链接，附数据速览、仓库原始简介与入口，部分项目附中文导读。", path="/weekly/", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="weekly", modified=datetime.now(BJ).date().isoformat())


def render_weekly(digest, *, css_href, site_url=SITE, adsense="", curation=None):
    cur = curation or {}
    paths = cur.get("paths", {})
    notes = cur.get("projects", {})
    pub = weekly_public(digest)
    items, published = pub["items"], pub["published"]
    if not items:
        raise ValueError("weekly issue has no publishable items")
    iso = str(digest.get("issue", ""))
    path = f"/weekly/{iso}/"
    total_gain, top, top_lang = pub["total_gain"], items[0], pub["top_lang"]

    def item_href(r):
        internal = paths.get(str(r.get("n", "")).lower())
        return (internal, False) if internal else (repo_url(r.get("n")), True)

    def ext_attr(target_new):
        return ' target="_blank" rel="noopener noreferrer"' if target_new else ""

    date_txt = ""
    try:
        year, _, wk = iso.partition("-W")
        mon = datetime.fromisocalendar(int(year), int(wk), 1).date()
        date_txt = f"{mon.isoformat()} — {(mon + timedelta(days=6)).isoformat()}"
    except ValueError:
        pass
    intro = (f"本期按 ISO 周 {esc(iso)} 归档，实际取数快照为 {digest.get('generated') or '—'}（北京时间）；数值取自当时的 GitHub Trending 周榜，并非对整周（{date_txt or iso}）的预测或事后结算。Starscope 从本期周榜的 {int(digest.get('sample_size') or len(items)):,} 个项目中，按周增星标列出前 {len(items)} 名："
             f"榜首 <a class='sp-link' href='{esc(item_href(top)[0])}'>{esc(top.get('n'))}</a> 本周增加 <strong>{esc(num(top.get('gain')))}</strong> 颗星；这 {len(items)} 个项目新增星标合计约 <strong>{esc(num(total_gain))}</strong>。")
    if top_lang:
        intro += f" 上榜项目里，{esc(top_lang)} 最多，占 {pub['top_lang_count']} 席。"
    top3 = []
    for rank, r in enumerate(items[:3], 1):
        name = str(r.get("n", ""))
        href, newtab = item_href(r)
        note = notes.get(name.lower()) or {}
        desc = short_sentence(r.get("d") or "暂无仓库简介", 220)
        gain_note = f"周增 {gain_fmt(r.get('gain'))} 星"
        if r.get("ratio") is not None:
            gain_note += f" · 约为当前星标的 {num(r.get('ratio'), 2)}%"
        chips = f'<span class="sp-pill sp-pill--accent">{esc(r.get("l") or "未标注语言")}</span>'
        chips += "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("l_topics") or r.get("t") or [])[:2])
        editorial = note.get("weekly_note") or (note.get("summary") if note else "")
        editor_html = f'<p class="sp-editor-note">{esc(editorial)}</p>' if editorial else ""
        top3.append(f'<article class="sp-pick"><div class="sp-pick__top"><span class="sp-rank">TOP {rank:02d}</span>{chips}<span class="sp-gain">{esc(gain_note)}</span></div><h2><a href="{esc(href)}"{ext_attr(newtab)}>{esc(name)}</a></h2><p class="sp-original">仓库原始简介：{esc(desc)}</p>{editor_html}<div class="sp-pick__links"><a class="sp-link" href="{esc(href)}"{ext_attr(newtab)}>{"查看中文导读" if not newtab else "打开 GitHub 仓库"} {_CHEVRON}</a>' + (note.get("summary") and note.get("weekly_note") and f'<a class="sp-link sp-link--quiet" href="{esc(paths[name.lower()])}">项目完整导读</a>' or "") + f'<a class="sp-link sp-link--quiet" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer">GitHub 原始仓库 ↗</a></div></article>')
    rows_html = []
    for i, r in enumerate(items, 1):
        name = str(r.get("n", ""))
        href, newtab = item_href(r)
        tags = f'<span class="sp-pill">{esc(r.get("l"))}</span>' if r.get("l") else ""
        tags += "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("t") or [])[:2])
        has_guide = not newtab
        ratio = f"约 {num(r.get('ratio'), 2)}%" if r.get("ratio") is not None else "周榜增量"
        rows_html.append(f'<div class="sp-board-row"><div class="sp-board-rank" aria-hidden="true">{i:02d}</div><div class="sp-board-main"><a class="sp-board-name" href="{esc(href)}"{ext_attr(newtab)}>{esc(name)}</a>' + (' <span class="sp-pill sp-pill--accent">中文导读</span>' if has_guide else "") + f'<p class="sp-board-desc">{esc(short_sentence(r.get("d") or "暂无仓库简介", 180))}</p><div class="sp-board-tags">{tags}</div></div><div class="sp-board-gain"><strong>{esc(gain_fmt(r.get("gain")))}</strong><small>{esc(ratio)}</small></div></div>')
    issue_title = str(digest.get("title") or "Starscope 开源周报")
    if " · " in issue_title:
        issue_heading = esc(issue_title.split(" · ", 1)[0]) + '<span class="sp-title-sub">' + esc(issue_title.split(" · ", 1)[1]) + '</span>'
    else:
        issue_heading = esc(issue_title)
    body = [f'<div class="sp-wrap"><nav aria-label="面包屑"><ol class="sp-crumbs"><li><a href="/">项目雷达</a></li><li><a href="/weekly/">每周观察</a></li><li aria-current="page">{esc(iso)}</li></ol></nav>',
            f'<article><header class="sp-hero"><p class="sp-eyebrow">STARSCOPE WEEKLY · ISSUE {esc(iso)}</p><h1 class="sp-title-long">{issue_heading}</h1>'
            f'<p class="sp-dek">这一周，哪些项目在 GitHub 上获得了最多新增星标？本期按周榜展示的增量，列出增长最高的 {len(items)} 个项目；有编辑导读的条目会特别标出。</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>归档周 {esc(iso)} · {esc(date_txt or iso)}</span><span>数据快照 {esc(digest.get("generated") or "—")}（北京时间）</span><a href="/weekly/">全部刊期</a></div></header>',
            '<div class="sp-stats" aria-label="本期关键数据">'
            f'<div class="sp-stat"><p class="sp-stat__label">快照榜首周增星标</p><p class="sp-stat__value">{esc(gain_fmt(top.get("gain")))}</p><p class="sp-stat__note">{esc(top.get("n"))}</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">本期收录项目</p><p class="sp-stat__value">{len(items)}<small> 个</small></p><p class="sp-stat__note">按周增星标排序的前 {len(items)} 名</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">收录项目周增合计</p><p class="sp-stat__value">{esc(num(total_gain))}</p><p class="sp-stat__note">只汇总本页列出的项目</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">上榜最多语言</p><p class="sp-stat__value">{esc(top_lang or "—")}</p><p class="sp-stat__note">{pub["top_lang_count"]} 个项目 · 按仓库主语言统计</p></div></div>',
            '<section class="sp-section" aria-labelledby="brief"><div class="sp-section-head"><h2 id="brief">数据速览</h2><p class="sp-kicker">先从这几个数字看这一周</p></div><p class="sp-intro">' + intro + '</p>'
            + (f'<p class="sp-intro">{esc(cur.get("weekly_notes", {}).get(iso, ""))}</p>' if cur.get("weekly_notes", {}).get(iso) else "") + '</section>',
            '<section class="sp-section" aria-labelledby="top3"><div class="sp-section-head"><h2 id="top3">本周领涨前三</h2><p class="sp-kicker">按周榜展示的增量排序；有编辑注解的会显示在原始简介下方</p></div><div class="sp-picks">' + "".join(top3) + '</div></section>',
            f'<section class="sp-section" aria-labelledby="board"><div class="sp-section-head"><h2 id="board">本周涨星 Top {len(items)}</h2><p class="sp-kicker">按 GitHub Trending 周榜增量排序</p></div><div class="sp-board">' + "".join(rows_html) + '</div></section>',
            f'<section class="sp-section" aria-labelledby="methodology"><div class="sp-section-head"><h2 id="methodology">数据口径与使用建议</h2></div><div class="sp-note"><p style="margin-top:0"><strong>涨星是什么：</strong>周增星标取自本期 GitHub Trending 周榜展示的增量，反映「多少人对仓库表示关注」，不是下载量、付费用户、收入或生产采用率。占比按本期快照的星标数估算，仅用于横向感受增长幅度。</p><p><strong>数据与导读如何区分：</strong>榜单、统计数字与仓库原始简介来自本次快照；原始简介未翻译时保留英文。仅带「编辑注解」或「中文导读」标记的内容由 Starscope 基于仓库公开信息整理，不是仓库官方文档，也不代表逐行验证过代码。项目功能、许可证、依赖和安全状况请以仓库当前状态为准。</p><p style="margin-bottom:0"><strong>如何引用：</strong>本期是 {esc(iso)} 的冻结版本，固定链接可直接分享。周报的榜单与摘要由数据自动整理；发现事实错误可按页脚方式提出更正。</p></div></section>',
            f'<div class="sp-cta"><p><strong>想读下一期？</strong>把 Starscope 周报加入 RSS 阅读器，或者回到雷达按自己的偏好筛选。</p><span class="sp-links"><a class="sp-btn" href="/rss.xml">订阅 RSS</a><a class="sp-btn" href="/">打开项目雷达 {_CHEVRON}</a></span></div></article></div>']
    graph = [{"@context": "https://schema.org", "@type": "Article", "headline": digest.get("title") or "Starscope 开源周报", "description": f"本周 GitHub 周增星标 Top {len(items)}：{top.get('n')} 以 {gain_fmt(top.get('gain'))} 星居首。" , "inLanguage": "zh-CN", "datePublished": digest.get("published_at"), "dateModified": digest.get("published_at"), "mainEntityOfPage": (site_url or "").rstrip("/") + path, "author": {"@type": "Organization", "name": "Starscope"}, "publisher": {"@type": "Organization", "name": "Starscope"}}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": (site_url or "").rstrip("/") + "/"}, {"@type": "ListItem", "position": 2, "name": "每周涨势观察", "item": (site_url or "").rstrip("/") + "/weekly/"}, {"@type": "ListItem", "position": 3, "name": iso}]}]
    desc = f"Starscope 开源周报 {issue_label(iso)}：本期收录 {len(items)} 个周增星标领先的 GitHub 项目。{top.get('n')} 以周增 {gain_fmt(top.get('gain'))} 星居首，含数据速览、原始简介与仓库入口。"
    return layout(body="".join(body), title=digest.get("title") or "Starscope 开源周报", desc=desc, path=path, css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="weekly", og_type="article", published=digest.get("published_at", ""), modified=digest.get("published_at", ""))


def render_project(repo, note, *, signals, related, generated, css_href, site_url=SITE, adsense="", curation=None, topic_links=None, modified=""):
    name = str(repo.get("n", ""))
    path = project_path(name)
    raw_desc = short_sentence(repo.get("d") or "暂无仓库简介", 300)
    lang = repo.get("l") or "未标注"
    stars = num(repo.get("s"))
    summary = esc(note.get("summary") or "")
    highlights = note.get("highlights") or []
    audience = note.get("audience") or ""
    caveat = note.get("caveat") or ""
    tagline = "".join(f'<a href="/tags/{esc(slug)}/">#{esc(t)}</a>' for t, slug in (topic_links or []))
    body = [f'<div class="sp-wrap"><nav aria-label="面包屑"><ol class="sp-crumbs"><li><a href="/">项目雷达</a></li><li><a href="/catalogue">热门目录</a></li><li aria-current="page">{esc(name)}</li></ol></nav>',
            f'<article><header class="sp-hero"><p class="sp-eyebrow">PROJECT GUIDE · 中文项目导读</p><h1 class="sp-title-long">{esc(name)}</h1>' + (f'<div class="sp-tagline">{tagline}</div>' if tagline else "") +
            f'<p class="sp-dek">{esc(note.get("standfirst") or short_sentence(raw_desc, 160))}</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>★ {esc(stars)} 累计 Star</span><span>{esc(lang)}</span><span>中文导读 · 非仓库官方文档</span></div></header>',
            '<div class="sp-stats" aria-label="项目快照">'
            f'<div class="sp-stat"><p class="sp-stat__label">累计星标</p><p class="sp-stat__value">★ {esc(stars)}</p><p class="sp-stat__note">GitHub 历史累计，非近期热度</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">主要语言</p><p class="sp-stat__value">{esc(lang)}</p><p class="sp-stat__note">以 GitHub 仓库主语言为准</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">最近一次代码更新</p><p class="sp-stat__value" style="font-size:1.25rem">{esc(str(repo.get("p") or repo.get("c") or "—")[:10])}</p><p class="sp-stat__note">来自本次公开数据快照</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">许可证</p><p class="sp-stat__value" style="font-size:1.25rem">{esc(repo.get("lic") or "未检测到")}</p><p class="sp-stat__note">使用前请在仓库核对适用条款</p></div></div>',
            '<section class="sp-section"><div class="sp-article-grid"><div>'
            '<div class="sp-article-block"><p class="sp-eyebrow">01 · 它是什么</p><h2>先用一段话读懂这个项目</h2><p>' + summary + '</p></div>']
    if highlights:
        body.append('<div class="sp-article-block"><h2>项目能提供什么</h2><ul class="sp-list">' + "".join(f"<li>{esc(x)}</li>" for x in highlights) + '</ul></div>')
    if audience:
        body.append('<div class="sp-article-block"><h2>适合谁，解决什么问题</h2><div class="sp-audience">' + esc(audience) + '</div></div>')
    if caveat:
        body.append('<div class="sp-article-block"><h2>开始之前要知道</h2><p>' + esc(caveat) + '</p></div>')
    updated = str(repo.get("p") or repo.get("c") or "—")[:10]
    body.append('<div class="sp-article-block"><h2>仓库原始信息</h2><p class="sp-original" lang="en">' + esc(raw_desc) + '</p>'
                f'<div class="sp-links" style="margin-top:16px"><a class="sp-btn" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer">前往 GitHub 查看源码与文档 ↗</a></div>'
                '<p class="sp-kicker" style="margin-top:12px">中文导读由 Starscope 依据仓库公开信息整理，以便快速判断是否值得深入了解，不代表逐行验证过代码；安装方式、版本与许可证请以仓库实时说明为准。</p></div></div>'
                '<div class="sp-article-side"><div class="sp-facts">'
                f'<div><dt>仓库</dt><dd>{esc(name)}</dd></div><div><dt>主要语言</dt><dd>{esc(lang)}</dd></div>'
                f'<div><dt>累计星标</dt><dd>★ {esc(stars)}</dd></div><div><dt>最近更新</dt><dd>{esc(updated)}</dd></div></div>'
                '<div class="sp-pick"><h3 style="font-size:1.1rem">数据说明</h3><p class="sp-original">本页数字来自 Starscope 的公开数据快照，展示期间可能变化。星标是关注度信号，不代表安全性、许可证或维护承诺。</p></div></div></div></section>')
    if signals:
        body.append('<section class="sp-section" aria-labelledby="signals"><div class="sp-section-head"><h2 id="signals">最近的涨势信号</h2><p class="sp-kicker">来自当前榜单口径，非完整星标历史曲线</p></div><div class="sp-facts">' + "".join(f'<div><dt>{esc(label)}</dt><dd>{esc(val)}</dd></div>' for label, val in signals) + '</div></section>')
    if related:
        cards = []
        for r in related[:3]:
            rn = str(r.get("n", ""))
            n2 = (curation or {}).get("projects", {}).get(rn.lower()) or {}
            rh = ((curation or {}).get("paths", {}).get(rn.lower())) or repo_url(rn)
            desc = short_sentence(n2.get("standfirst") or n2.get("summary") or r.get("d") or "暂无简介", 110)
            cards.append(f'<a href="{esc(rh)}"><strong>{esc(rn)}</strong><span>{esc(desc)}</span></a>')
        body.append('<section class="sp-section" aria-labelledby="related"><div class="sp-section-head"><h2 id="related">相似或常被一起比较的项目</h2><p class="sp-kicker">按共同主题与类别查找，不构成排名推荐</p></div><div class="sp-related">' + "".join(cards) + '</div></section>')
    body.append('<div class="sp-cta"><p><strong>想在自己的条件下找项目？</strong>进入雷达，把主题、语言与增长时间窗组合起来看。</p><a class="sp-btn" href="/">打开项目雷达 ' + _CHEVRON + '</a></div></article></div>')
    desc = short_sentence(note.get("standfirst") or note.get("summary") or raw_desc, 140)
    base = (site_url or "").rstrip("/")
    graph = [{"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": name, "description": note.get("summary") or raw_desc, "inLanguage": "en", "codeRepository": repo_url(name), "url": base + path, "programmingLanguage": repo.get("l") or "", "license": repo.get("lic") or "", "dateModified": modified or None}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": base + "/"}, {"@type": "ListItem", "position": 2, "name": "热门目录", "item": base + "/catalogue"}, {"@type": "ListItem", "position": 3, "name": name}]}]
    # Strip null schema values to keep the JSON-LD tidy.
    graph[0] = {k: v for k, v in graph[0].items() if v not in (None, "")}
    return layout(body="".join(body), title=f"{name} 是什么？中文项目导读与替代思路", desc=desc, path=path, css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="", og_type="article", modified=modified)


def render_english(en, *, css_href, site_url=SITE, adsense="", generated="", tags_count=0, curation=None):
    stats = en.get("stats", {})
    def stat(label, value, note):
        return f'<div class="sp-stat"><p class="sp-stat__label">{esc(label)}</p><p class="sp-stat__value">{esc(value)}</p><p class="sp-stat__note">{esc(note)}</p></div>'
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">STARSCOPE · OPEN-SOURCE SIGNAL</p><h1>See what developers are actually starring.</h1>'
            '<p class="sp-dek">Starscope is a plain view of open-source projects gaining attention on GitHub, refreshed automatically every six hours. Separate lasting popularity from fresh momentum, then decide what deserves a closer look.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>Snapshot {esc(generated or "latest")} (UTC+8)</span><span>Refreshed every 6 hours</span><span>Primary interface in Chinese</span></div>'
            f'<div class="sp-links" style="margin-top:24px"><a class="sp-btn" href="/?view=trending">Open the live radar {_CHEVRON}</a><a class="sp-link sp-link--quiet" href="/en/#methodology">How the rankings work</a></div></section>'
            '<div class="sp-stats">' + stat("Tracked projects", num(stats.get("projects")), "Public GitHub repositories") + stat("Total stars", "★ " + num(stats.get("stars")), "Cumulative stars in this snapshot") + stat("Topic tags", num(stats.get("tags") or tags_count), "Across repositories") + stat("Scheduled refresh", "Every 6 hours", "Beijing time (UTC+8)") + '</div>'
            '<div class="sp-article-grid" style="margin-top:clamp(2rem,5vw,3.75rem)"><div>'
            '<section class="sp-article-block" aria-labelledby="what"><h2 id="what">What is Starscope?</h2><p>GitHub Trending answers what is hot right now. Star counts describe a project\'s whole history. Starscope puts those signals side by side so you can tell a long-established project from an early riser.</p><p>Each snapshot is compiled from public GitHub data and published as a lightweight interface in Chinese. Use the radar to filter by growth window, programming language, category or topic, and open a repository on GitHub to inspect its code, documentation and licence.</p></section>'
            '<section class="sp-article-block" aria-labelledby="start"><h2 id="start">Three ways into the data</h2><ul class="sp-list"><li><strong>Open the live radar.</strong> Compare total stars, daily gains, weekly momentum and new entrants.</li><li><strong><a href="/catalogue">Browse the Top 100 directory.</a></strong> A static list of the most-starred repositories in the snapshot, no app bundle required.</li><li><strong><a href="/weekly/">Read the weekly reports (Chinese).</a></strong> Twenty names with the largest reported weekly gains, archived under stable URLs and available by <a href="/rss.xml">RSS</a>.</li></ul></section>'
            '<section class="sp-article-block" aria-labelledby="signals"><h2 id="signals">Popularity is not the same as momentum</h2><p>A project with 200,000 stars is a landmark; a project adding thousands of stars this week is a signal that something is changing. Momentum can come from a launch, a new maintainer, a major release or a sharp rise in developer interest. It is worth investigating, not automatically trusting.</p><p>Stars measure attention, not downloads, production adoption, security or code quality. Always read the repository, release notes and licence before adopting a dependency.</p></section>'
            '<section class="sp-article-block" aria-labelledby="methodology"><h2 id="methodology">Methodology and editorial boundaries</h2><p>Snapshots are generated from public GitHub data. Growth figures come from the reported changes on the relevant GitHub Trending windows. Totals and dates reflect the snapshot shown above and can lag GitHub in real time.</p><p>Editorial summaries are kept separate from repository descriptions. Nothing on this site is a paid placement or a security certification. If you need help, see the <a href="/privacy">privacy notice</a>.</p></section></div>'
            '<aside class="sp-article-side"><div class="sp-note"><strong>Prefer Chinese?</strong><br>The full radar, topic hubs and available project guides are written for Chinese-speaking developers. Weekly reports retain original repository descriptions and some include Chinese editorial notes. Start with <a href="/weekly/">this week\'s report</a>.</div><div class="sp-note"><strong>Built for simple browsing.</strong><br>Need the list without running JavaScript? The <a href="/catalogue">static directory</a> renders server-side and links straight to GitHub.</div></aside></div></div>')
    graph = {"@context": "https://schema.org", "@type": "WebPage", "name": "Starscope · GitHub project radar for open-source discovery", "description": "Track GitHub projects by total stars, daily gains and weekly momentum in a snapshot refreshed every six hours.", "inLanguage": "en", "url": (site_url or "").rstrip("/") + "/en/", "isPartOf": {"@type": "WebSite", "name": "Starscope", "url": (site_url or "").rstrip("/") + "/"}}
    return layout(body=body, lang="en", title="GitHub project radar for open-source momentum", desc="Starscope tracks GitHub open-source projects by total stars and weekly gains. Browse the radar and Top 100 directory, plus Chinese weekly reports and available project guides.", path="/en/", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="en", modified=generated[:10] if generated else "")


def render_404(*, css_href, site_url=SITE, adsense=""):
    body = ('<div class="sp-wrap" style="padding:clamp(3rem,9vw,7rem) 0"><p class="sp-eyebrow">404 · SIGNAL LOST</p><h1 class="sp-title-long" style="font-family:var(--font-display);font-size:clamp(2rem,5vw,3.5rem);letter-spacing:-.03em;line-height:1.15;margin:0">这个页面没有被雷达捕捉到。</h1>'
            '<p class="sp-dek">链接可能已经更改，或者项目没有中文导读。回到项目雷达继续浏览，或者从榜单与周报重新开始。</p><div class="sp-links" style="margin-top:26px"><a class="sp-btn" href="/">返回项目雷达</a><a class="sp-link" href="/catalogue">热门目录</a><a class="sp-link" href="/tags/">标签索引</a><a class="sp-link" href="/weekly/">每周观察</a></div></div>')
    return layout(body=body, title="页面未找到 · 404", desc="你访问的 Starscope 页面不存在。返回项目雷达浏览 GitHub 热门开源项目。", path="/404.html", css_href=css_href, site_url="", og_image="", adsense="", robots_ok=False)
