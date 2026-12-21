"""English editorial mirrors for Starscope.

The Chinese pages live in site_content.py.  This module renders the real English
counterparts on /en/, using the same frozen data and the same page layout.
Repository descriptions are always presented as quoted original metadata; UI
copy, navigation, dates, structured data and editorial guides are English.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import quote

import site_content as sc
from site_content import esc, num, gain_fmt, short_sentence, repo_url, _CHEVRON, _parse_iso, layout, BJ

CAT_EN = {"ai": "AI & LLMs", "agent": "AI Agents", "selfhost": "Self-hosted", "devtools": "Developer tools / CLI", "frontend": "Frontend & UI", "db": "Databases & storage", "devops": "DevOps / cloud-native", "security": "Security & reversing", "automation": "Automation & productivity", "game": "Games & multimedia", "learn": "Learning / awesome lists"}


def en_project_path(name):
    return "/en" + sc.project_path(name)


def week_label(iso):
    try:
        y, w = str(iso).split("-W")
        return f"Week {int(w)}, {y}"
    except (ValueError, TypeError):
        return str(iso)


def issue_title(iso):
    return f"Starscope Weekly · {week_label(iso)}"


def note_en(note):
    return (note or {}).get("en") or {}


def _local(note):
    n = dict(note or {})
    return note_en(note) or {k: n.get(k) for k in ("standfirst", "summary", "highlights", "audience", "caveat") if k in n}


def render_catalogue(rows, cats, generated, *, css_href, site_url=sc.SITE, adsense="", curation=None, updated=""):
    paths = (curation or {}).get("paths", {})
    cat_links = ""
    for c in (cats or [])[:14]:
        if isinstance(c, dict) and c.get("id") and c.get("id") != "all" and c.get("name"):
            label = CAT_EN.get(c["id"], c["name"])
            cat_links += f'<li><a href="/en/?view=total&amp;cat={esc(c["id"])}">{esc(label)}</a></li>'
    n = len(rows)
    body = ['<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">STARSCOPE DIRECTORY · ALL-TIME STARS</p><h1>The most-starred GitHub projects,<br>in one clear view.</h1>'
            f'<p class="sp-dek">Start with the {n} most-starred projects in our radar. This directory is fully static and works without JavaScript. For daily momentum, topics or your saved projects, head to the interactive radar.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>Snapshot {esc(generated)} (Beijing time)</span><span>Sorted by total stars</span><span>Showing the top {n}</span></div></section>']
    if cat_links:
        body.append('<section class="sp-section" aria-label="Browse by category"><h2 class="sp-section-head">Jump into a category</h2><ul class="sp-cats">' + cat_links + '</ul></section>')
    body.append(f'<section class="sp-section" aria-labelledby="ranking-title"><div class="sp-section-head"><h2 id="ranking-title">All-time Top {n}</h2><p class="sp-kicker">Total stars reflect a project’s history, not necessarily current momentum. Entries marked “Editor’s guide” include an original English guide.</p></div><div class="sp-table-wrap"><table class="sp-table"><caption class="sr-only">Starscope’s top {n} repositories by total stars</caption><thead><tr><th scope="col">#</th><th scope="col">Project</th><th scope="col">Language</th><th scope="col">Total stars</th><th scope="col">Last updated</th></tr></thead><tbody>')
    items_ld = []
    for i, r in enumerate(rows, 1):
        name = str(r.get("n", ""))
        has_guide = name.lower() in paths
        href = en_project_path(name) if has_guide else repo_url(name)
        name_attr = ' target="_blank" rel="noopener noreferrer"' if not has_guide else ""
        desc = short_sentence(r.get("d") or "No repository description provided.", 160)
        updated_txt = str(r.get("p") or r.get("c") or "—")
        ext = f' <a class="sp-repo-ext" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer" aria-label="GitHub repository for {esc(name)}">GitHub ↗</a>' if has_guide else ""
        badge = ' <span class="sp-pill sp-pill--accent">Editor’s guide</span>' if has_guide else ""
        body.append(f'<tr><td class="num">{i}</td><td><a class="sp-repo-name" href="{esc(href)}"{name_attr}>{esc(name)}</a>{ext}{badge}<span class="sp-repo-desc">{esc(desc)}</span></td><td>{esc(r.get("l") or "—")}</td><td class="stars">★ {esc(num(r.get("s")))}</td><td class="num">{esc(updated_txt[:16])}</td></tr>')
        if len(items_ld) < 100:
            item_url = (site_url or "").rstrip("/") + en_project_path(name) if (has_guide and site_url) else repo_url(name)
            items_ld.append({"@type": "ListItem", "position": i, "url": item_url, "name": name})
    body.append('</tbody></table></div><p class="sp-note" style="margin-top:18px"><strong>How is this different from the radar?</strong> This page shows only the 100 repositories with the most total stars, built for fast static browsing and search. The <a href="/en/">interactive radar</a> adds daily gains, weekly and monthly momentum, new entrants, plus language, category and topic filters.</p>')
    body.append('<div class="sp-cta"><p><strong>Want to see what is rising, not just what is already big?</strong> Our weekly reports collect the largest reported star gains, with figures and source descriptions kept separate.</p><a class="sp-btn" href="/en/weekly/">Read the weekly reports ' + _CHEVRON + '</a></div></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "GitHub project directory · Starscope", "description": "A static directory of popular GitHub open-source projects ranked by total stars.", "inLanguage": "en", "url": (site_url or "").rstrip("/") + "/en/catalogue", "mainEntity": {"@type": "ItemList", "name": f"Starscope all-time Top {len(items_ld)}", "numberOfItems": len(items_ld), "itemListElement": items_ld}}
    return layout(body="".join(body), title="Top GitHub projects by stars · All-time Top 100", desc="Explore the 100 most-starred open-source projects in Starscope’s snapshot. A fast, static GitHub directory with language, total stars and recent activity.", path="/en/catalogue", lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="catalogue", modified=updated)


def render_tag_hub(topics, generated, *, css_href, site_url=sc.SITE, adsense="", topic_slugs=None, curation=None):
    slugs = topic_slugs or {}
    items = []
    for tag, count, _slug in topics:
        slug = slugs.get(tag)
        if slug:
            items.append(f'<li><a href="/en/tags/{esc(slug)}/">#{esc(tag)}<span>{int(count):,} projects</span></a></li>')
    lead = "Browse Starscope’s repositories by technology, use case and community signal. Topics are aggregated from repository metadata and the current rankings. Selected projects have an original English guide; the rest show the repository’s own description."
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">TOPIC INDEX · FIND YOUR NEXT PROJECT</p><h1>Follow a topic.<br>Find a project worth your time.</h1>'
            f'<p class="sp-dek">{lead}</p><div class="sp-meta"><span><i class="sp-dot"></i>{len(items)} topics</span><span>Snapshot {esc(generated)} (Beijing time)</span></div></section>'
            '<section class="sp-section" aria-labelledby="all-topics"><div class="sp-section-head"><h2 id="all-topics">All topics</h2><p class="sp-kicker">Counts show currently indexed projects. Each topic page highlights the most-starred repositories.</p></div>'
            f'<ul class="sp-topics">{"".join(items)}</ul></section>'
            '<div class="sp-cta"><p><strong>Not in a browsing mood?</strong> See which projects are gaining the most stars today, or start with the all-time Top 100.</p><span class="sp-links"><a class="sp-btn" href="/en/">Open the radar ' + _CHEVRON + '</a><a class="sp-link sp-link--quiet" href="/en/catalogue">Browse the Top 100</a></span></div></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Starscope topic index", "url": (site_url or "").rstrip("/") + "/en/tags/", "description": lead, "inLanguage": "en"}
    return layout(body=body, title="Topics · Browse open-source projects by category", desc="Explore popular GitHub repositories by topic: AI, agents, frontend, Rust, CLI, self-hosting and more. Selected projects include original English guides.", path="/en/tags/", lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="tags", modified=generated[:10] if generated else "")


def render_tag_page(tag, rows, generated, *, slug, related, css_href, site_url=sc.SITE, adsense="", curation=None, total=None):
    cur = curation or {}
    paths = cur.get("paths", {})
    shown = rows[:30]
    total = total if total is not None else len(rows)
    path = f"/en/tags/{slug}/"
    rel_html = "".join(f'<li><a href="/en/tags/{esc(s)}/">#{esc(t)}<span>{int(c):,} projects</span></a></li>' for t, c, s in related)
    body = ['<div class="sp-wrap"><nav aria-label="Breadcrumb"><ol class="sp-crumbs"><li><a href="/en/">Radar</a></li><li><a href="/en/tags/">Topics</a></li><li aria-current="page">#' + esc(tag) + '</li></ol></nav>',
            '<section class="sp-hero"><p class="sp-eyebrow">TOPIC · ' + esc(tag) + '</p><h1>#' + esc(tag) + '</h1>'
            f'<p class="sp-dek">GitHub projects related to “{esc(tag)}”. Starscope currently indexes <strong>{int(total):,}</strong> repositories with this topic and shows the {len(shown):,} most-starred below. Entries with an “Editor’s guide” badge include a closer look at what the project does, who it is for and what to check first.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>Snapshot {esc(generated)} (Beijing time)</span><span>Sorted by total stars</span></div></section>']
    body.append('<section class="sp-section" aria-labelledby="topic-list"><div class="sp-section-head"><h2 id="topic-list">Most-starred #' + esc(tag) + ' projects</h2><p class="sp-kicker">Stars are cumulative. Compare with the <a class="sp-link" href="/en/">radar’s recent momentum</a> to judge current interest.</p></div><div class="sp-board">')
    ld_items = []
    has_internal_guide = False
    for i, r in enumerate(shown, 1):
        name = str(r.get("n", ""))
        internal = paths.get(name.lower())
        has_guide = bool(internal)
        has_internal_guide = has_internal_guide or has_guide
        href = en_project_path(name) if has_guide else repo_url(name)
        attrs = "" if has_guide else ' target="_blank" rel="noopener noreferrer"'
        desc = short_sentence(r.get("d") or "No repository description provided.", 170)
        tags = "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("t") or [])[:3])
        language = f'<span class="sp-pill">{esc(r.get("l"))}</span>' if r.get("l") else ""
        body.append(f'<article class="sp-board-row"><div class="sp-board-rank" aria-hidden="true">{i:02d}</div><div class="sp-board-main"><a class="sp-board-name" href="{esc(href)}"{attrs}>{esc(name)}</a>' + (' <span class="sp-pill sp-pill--accent">Editor’s guide</span>' if has_guide else "") + f'<p class="sp-board-desc">{esc(desc)}</p><div class="sp-board-tags">{language}{tags}</div></div><div class="sp-board-gain"><strong>★ {esc(num(r.get("s")))}</strong><small>total stars</small></div></article>')
        ld_items.append({"@type": "ListItem", "position": i, "url": (site_url or "").rstrip("/") + en_project_path(name) if (has_guide and site_url) else repo_url(name), "name": name})
    body.append('</div></section>')
    if rel_html:
        body.append('<section class="sp-section" aria-labelledby="related-topics"><div class="sp-section-head"><h2 id="related-topics">Related topics</h2></div><ul class="sp-topics">' + rel_html + '</ul></section>')
    if not has_internal_guide:
        guide_cards = []
        for gname, gnote in cur.get("projects", {}).items():
            if not isinstance(gnote, dict) or not gnote.get("summary"):
                continue
            en = note_en(gnote)
            if not en.get("summary"):
                continue
            title = en.get("standfirst") or short_sentence(en.get("summary") or "", 100)
            guide_cards.append(f'<a href="{esc(en_project_path(gname))}"><strong>{esc(gname)}</strong><span>{esc(short_sentence(title, 110))}</span></a>')
        if guide_cards:
            body.append('<section class="sp-section" aria-labelledby="editorial-picks"><div class="sp-section-head"><h2 id="editorial-picks">Editor’s picks · project guides</h2><p class="sp-kicker">General editorial picks, not limited to this topic. Follow your interests.</p></div><div class="sp-related">' + "".join(guide_cards) + '</div></section>')
    body.append('<div class="sp-cta"><p><strong>Prefer to set your own filters?</strong> Combine language, category, time window and momentum in the radar, then save the projects you will actually use.</p><a class="sp-btn" href="/en/">Open the radar ' + _CHEVRON + '</a></div></div>')
    desc = f"Popular GitHub projects tagged #{tag}, ranked by total stars. Explore {len(shown)} repositories with their original descriptions, primary language and selected English guides."
    graph = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": f"#{tag} open-source projects · Starscope", "description": desc, "inLanguage": "en", "url": (site_url or "").rstrip("/") + path, "mainEntity": {"@type": "ItemList", "numberOfItems": len(ld_items), "itemListElement": ld_items}}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": (site_url or "").rstrip("/") + "/en/"}, {"@type": "ListItem", "position": 2, "name": "Topics", "item": (site_url or "").rstrip("/") + "/en/tags/"}, {"@type": "ListItem", "position": 3, "name": "#" + tag}]}]
    return layout(body="".join(body), title=f"#{tag} GitHub projects · rankings and guides", desc=desc, path=path, lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="tags", modified=generated[:10] if generated else "")


def render_weekly_index(issues, *, css_href, site_url=sc.SITE, adsense="", curation=None):
    cards = []
    for d in sorted(issues, key=lambda x: x.get("published_at", ""), reverse=True):
        pub = sc.weekly_public(d)
        items = pub["items"]
        if not items:
            continue
        top = items[0]
        iso = str(d.get("issue", ""))
        try:
            year, _, wk = iso.partition("-W")
            mon = datetime.fromisocalendar(int(year), int(wk), 1).date()
            span = f"{mon.isoformat()} — {(mon + timedelta(days=6)).isoformat()}"
        except ValueError:
            span = iso
        cards.append(f'<a href="/en/weekly/{esc(iso)}/"><time datetime="{esc(iso)}">{esc(span)} · ISSUE {esc(iso)}</time><strong>{esc(issue_title(iso))}</strong><span>Top project: {esc(top.get("n"))}, up {esc(gain_fmt(top.get("gain")))} stars this week · {len(items)} projects</span></a>')
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">STARSCOPE WEEKLY · MOMENTUM NOTES</p><h1>The projects the open-source world was watching this week.</h1>'
            '<p class="sp-dek">Every issue freezes a weekly momentum snapshot: the projects with the largest reported star gains on GitHub Trending for that week. Growth figures, original repository descriptions and editorial notes are labelled separately. Entries without an editorial note link straight to the source and repository.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>{len(cards)} issue{"s" if len(cards) != 1 else ""} published</span><span>Archived by ISO week</span><a href="/en/rss.xml">RSS feed ' + _CHEVRON + '</a></div></section>'
            '<section class="sp-section" aria-labelledby="issues"><div class="sp-section-head"><h2 id="issues">Latest and past issues</h2><p class="sp-kicker">Frozen on the first build of each ISO week; every issue keeps a stable URL</p></div><div class="sp-archive">' + ("".join(cards) or '<p class="sp-note">The first issue is on its way. Check back soon.</p>') + '</div></section>'
            '<section class="sp-section"><div class="sp-note"><strong>How to read the numbers:</strong> weekly star gains come from the public increases reported on the relevant GitHub Trending weekly chart. They are a snapshot of attention during that week, not investment advice or a certification of code quality, licence or security. Starscope does not rewrite or delete a published issue; later corrections are labelled explicitly.</div></section></div>')
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Starscope Weekly", "description": "Weekly snapshots of GitHub projects with the largest reported star gains, with source descriptions, transparent methodology and selected English editorial guides.", "inLanguage": "en", "url": (site_url or "").rstrip("/") + "/en/weekly/"}
    return layout(body=body, title="Weekly GitHub trends · Starscope Weekly", desc="Which GitHub projects gained the most stars this week? Weekly snapshots from GitHub Trending, frozen under stable URLs with data notes, original descriptions and selected editorial guides.", path="/en/weekly/", lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="weekly", modified=datetime.now(BJ).date().isoformat())


def render_weekly(digest, *, css_href, site_url=sc.SITE, adsense="", curation=None):
    cur = curation or {}
    paths = cur.get("paths", {})
    notes = cur.get("projects", {})
    pub = sc.weekly_public(digest)
    items, published = pub["items"], pub["published"]
    if not items:
        raise ValueError("weekly issue has no publishable items")
    iso = str(digest.get("issue", ""))
    path = f"/en/weekly/{iso}/"
    total_gain, top, top_lang = pub["total_gain"], items[0], pub["top_lang"]
    generated = esc(digest.get("generated") or "—")

    def item_href(r):
        name = str(r.get("n", ""))
        internal = paths.get(name.lower())
        return (en_project_path(name), False) if internal else (repo_url(name), True)

    def ext_attr(new):
        return ' target="_blank" rel="noopener noreferrer"' if new else ""

    date_txt = ""
    try:
        year, _, wk = iso.partition("-W")
        mon = datetime.fromisocalendar(int(year), int(wk), 1).date()
        date_txt = f"{mon.isoformat()} — {(mon + timedelta(days=6)).isoformat()}"
    except ValueError:
        pass
    top_href = item_href(top)[0]
    intro = (f"This issue is archived as ISO week {esc(iso)}. The actual data snapshot was taken at {generated} (Beijing time) from the GitHub Trending weekly chart available then. It is not a prediction or a closing tally for the full week ({date_txt or iso}). "
             f"From the {int(digest.get('sample_size') or len(items)):,} repositories on that weekly chart, Starscope lists the top {len(items)} by reported star gain. "
             f"<a class='sp-link' href='{esc(top_href)}'>{esc(top.get('n'))}</a> leads with <strong>+{esc(num(top.get('gain')))}</strong> stars this week; the {len(items)} entries together added approximately <strong>{esc(num(total_gain))}</strong> stars.")
    if top_lang:
        intro += f" {esc(top_lang)} is the most represented primary language, with {pub['top_lang_count']} projects."
    intro += " The source descriptions below are repository metadata, quoted as provided."
    top3 = []
    for rank, r in enumerate(items[:3], 1):
        name = str(r.get("n", ""))
        href, newtab = item_href(r)
        note = notes.get(name.lower()) or {}
        en = note_en(note)
        raw = r.get("d") or "No repository description provided."
        desc = short_sentence(raw, 220)
        gain_note = f"Up {gain_fmt(r.get('gain'))} stars this week"
        if r.get("ratio") is not None:
            gain_note += f" · about {num(r.get('ratio'), 2)}% of current stars"
        chips = f'<span class="sp-pill sp-pill--accent">{esc(r.get("l") or "Language n/a")}</span>'
        chips += "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("l_topics") or r.get("t") or [])[:2])
        editorial = en.get("weekly_note") or (en.get("summary") if en else "")
        editor_html = f'<p class="sp-editor-note">{esc(editorial)}</p>' if editorial else ""
        primary_label = "Read the editor’s guide" if not newtab else "Open the GitHub repository"
        extra = f'<a class="sp-link sp-link--quiet" href="{esc(en_project_path(name))}">Full project guide</a>' if (not newtab and en.get("summary") and en.get("weekly_note")) else ""
        desc_lang = ' lang="zh-CN"' if any("\u3400" <= ch <= "\u9fff" for ch in raw[:120]) else ""
        top3.append(f'<article class="sp-pick"><div class="sp-pick__top"><span class="sp-rank">TOP {rank:02d}</span>{chips}<span class="sp-gain">{esc(gain_note)}</span></div><h2><a href="{esc(href)}"{ext_attr(newtab)}>{esc(name)}</a></h2><p class="sp-original"><span>Original repository description:</span>{esc(desc)}</p>{editor_html}<div class="sp-pick__links"><a class="sp-link" href="{esc(href)}"{ext_attr(newtab)}>{primary_label} {_CHEVRON}</a>{extra}<a class="sp-link sp-link--quiet" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer">Open original on GitHub ↗</a></div></article>')
    rows_html = []
    for i, r in enumerate(items, 1):
        name = str(r.get("n", ""))
        href, newtab = item_href(r)
        tags = f'<span class="sp-pill">{esc(r.get("l"))}</span>' if r.get("l") else ""
        tags += "".join(f'<span class="sp-pill">{esc(t)}</span>' for t in (r.get("t") or [])[:2])
        has_guide = not newtab
        ratio = f"≈ {num(r.get('ratio'), 2)}% of total" if r.get("ratio") is not None else "weekly gain"
        desc = short_sentence(r.get("d") or "No repository description provided.", 180)
        rows_html.append(f'<div class="sp-board-row"><div class="sp-board-rank" aria-hidden="true">{i:02d}</div><div class="sp-board-main"><a class="sp-board-name" href="{esc(href)}"{ext_attr(newtab)}>{esc(name)}</a>' + (' <span class="sp-pill sp-pill--accent">Editor’s guide</span>' if has_guide else "") + f'<p class="sp-board-desc">{esc(desc)}</p><div class="sp-board-tags">{tags}</div></div><div class="sp-board-gain"><strong>{esc(gain_fmt(r.get("gain")))}</strong><small>{esc(ratio)}</small></div></div>')
    issue_heading = esc(issue_title(iso).split(" · ", 1)[0]) + '<span class="sp-title-sub">' + esc(issue_title(iso).split(" · ", 1)[1]) + '</span>'
    body = [f'<div class="sp-wrap"><nav aria-label="Breadcrumb"><ol class="sp-crumbs"><li><a href="/en/">Radar</a></li><li><a href="/en/weekly/">Weekly</a></li><li aria-current="page">{esc(iso)}</li></ol></nav>',
            f'<article><header class="sp-hero"><p class="sp-eyebrow">STARSCOPE WEEKLY · ISSUE {esc(iso)}</p><h1 class="sp-title-long">{issue_heading}</h1>'
            f'<p class="sp-dek">Which projects gained the most stars on GitHub this week? This issue ranks the top {len(items)} by the growth reported on the weekly chart. Entries with an editor’s note are highlighted.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>Archived {esc(iso)} · {esc(date_txt or iso)}</span><span>Snapshot {generated} (Beijing time)</span><a href="/en/weekly/">All issues</a></div></header>',
            '<div class="sp-stats" aria-label="Key figures for this issue">'
            f'<div class="sp-stat"><p class="sp-stat__label">Largest weekly gain</p><p class="sp-stat__value">{esc(gain_fmt(top.get("gain")))}</p><p class="sp-stat__note">{esc(top.get("n"))}</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Projects in this issue</p><p class="sp-stat__value">{len(items)}</p><p class="sp-stat__note">Top {len(items)} by reported weekly star gain</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Combined weekly gain</p><p class="sp-stat__value">{esc(num(total_gain))}</p><p class="sp-stat__note">Sum of the projects listed on this page</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Most common language</p><p class="sp-stat__value">{esc(top_lang or "—")}</p><p class="sp-stat__note">{pub["top_lang_count"]} projects · by primary repository language</p></div></div>',
            '<section class="sp-section" aria-labelledby="brief"><div class="sp-section-head"><h2 id="brief">The week in numbers</h2><p class="sp-kicker">A quick read of what moved</p></div><p class="sp-intro">' + intro + '</p></section>',
            '<section class="sp-section" aria-labelledby="top3"><div class="sp-section-head"><h2 id="top3">The three biggest risers</h2><p class="sp-kicker">Sorted by reported weekly gain; editorial notes appear below the original description</p></div><div class="sp-picks">' + "".join(top3) + '</div></section>',
            f'<section class="sp-section" aria-labelledby="board"><div class="sp-section-head"><h2 id="board">Weekly star-gain Top {len(items)}</h2><p class="sp-kicker">Sorted by the increase reported on GitHub Trending</p></div><div class="sp-board">' + "".join(rows_html) + '</div></section>',
            f'<section class="sp-section" aria-labelledby="methodology"><div class="sp-section-head"><h2 id="methodology">Methodology and how to use this issue</h2></div><div class="sp-note"><p style="margin-top:0"><strong>What “weekly gain” means:</strong> it is the increase reported on this issue’s GitHub Trending weekly chart. It reflects attention expressed through stars — not downloads, paying users, revenue or production adoption. The percentage of total stars is estimated from this snapshot and is only a rough guide to the scale of growth.</p><p><strong>Data versus editorial:</strong> rankings, statistics and original repository descriptions come from the snapshot; descriptions may be English or another language as supplied upstream. Personal names and software descriptions are shown as metadata. Anything marked “Editor’s note” or “Editor’s guide” was prepared by Starscope from public repository information. It is not official documentation and does not imply line-by-line verification of code. Check the repository for current features, licence, dependencies and security.</p><p style="margin-bottom:0"><strong>Sharing and corrections:</strong> this is the frozen {esc(iso)} edition and its stable URL can be shared directly. Rankings and summaries are assembled automatically from data; if you spot a factual error, open an issue via the contact link in the footer of the <a href="/en/about/">about page</a>.</p></div></section>',
            f'<div class="sp-cta"><p><strong>Want the next issue?</strong> Add Starscope Weekly to your RSS reader, or head back to the radar and set your own filters.</p><span class="sp-links"><a class="sp-btn" href="/en/rss.xml">Subscribe via RSS</a><a class="sp-btn" href="/en/">Open the radar {_CHEVRON}</a></span></div></article></div>']
    title = issue_title(iso)
    desc = f"Starscope Weekly, {week_label(iso)}: the top {len(items)} GitHub projects by reported weekly star gain. {top.get('n')} leads with +{gain_fmt(top.get('gain'))} stars, with data notes, original descriptions and source links."
    base = (site_url or "").rstrip("/")
    graph = [{"@context": "https://schema.org", "@type": "Article", "headline": title, "description": desc, "inLanguage": "en", "datePublished": digest.get("published_at"), "dateModified": digest.get("published_at"), "mainEntityOfPage": base + path, "author": {"@type": "Organization", "name": "Starscope"}, "publisher": {"@type": "Organization", "name": "Starscope"}}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": base + "/en/"}, {"@type": "ListItem", "position": 2, "name": "Weekly", "item": base + "/en/weekly/"}, {"@type": "ListItem", "position": 3, "name": iso}]}]
    return layout(body="".join(body), title=title, desc=desc, path=path, lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="weekly", og_type="article", published=digest.get("published_at", ""), modified=digest.get("published_at", ""))


def render_project(repo, note, *, signals, related, generated, css_href, site_url=sc.SITE, adsense="", curation=None, topic_links=None, modified=""):
    name = str(repo.get("n", ""))
    path = en_project_path(name)
    en = note_en(note)
    if not en.get("summary"):
        raise ValueError(f"English guide missing for {name}")
    raw = repo.get("d") or "No repository description provided."
    raw_desc = short_sentence(raw, 300)
    raw_lang = ' lang="zh-CN"' if any("\u3400" <= ch <= "\u9fff" for ch in raw[:120]) else ""
    language = repo.get("l") or "Not specified"
    stars = num(repo.get("s"))
    summary = esc(en.get("summary") or "")
    highlights = en.get("highlights") or []
    audience = en.get("audience") or ""
    caveat = en.get("caveat") or ""
    tagline = "".join(f'<a href="/en/tags/{esc(slug)}/">#{esc(t)}</a>' for t, slug in (topic_links or []))
    updated = str(repo.get("p") or repo.get("c") or "—")[:10]
    body = [f'<div class="sp-wrap"><nav aria-label="Breadcrumb"><ol class="sp-crumbs"><li><a href="/en/">Radar</a></li><li><a href="/en/catalogue">Top 100</a></li><li aria-current="page">{esc(name)}</li></ol></nav>',
            f'<article><header class="sp-hero"><p class="sp-eyebrow">PROJECT GUIDE · ORIGINAL ENGLISH ANALYSIS</p><h1 class="sp-title-long">{esc(name)}</h1>' + (f'<div class="sp-tagline">{tagline}</div>' if tagline else "") +
            f'<p class="sp-dek">{esc(en.get("standfirst") or short_sentence(raw_desc, 160))}</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>★ {esc(stars)} total stars</span><span>{esc(language)}</span><span>Editor’s guide · not official documentation</span></div></header>',
            '<div class="sp-stats" aria-label="Project snapshot">'
            f'<div class="sp-stat"><p class="sp-stat__label">Total stars</p><p class="sp-stat__value">★ {esc(stars)}</p><p class="sp-stat__note">Lifetime GitHub count, not recent momentum</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Primary language</p><p class="sp-stat__value">{esc(language)}</p><p class="sp-stat__note">As reported by GitHub for this repository</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Last code update</p><p class="sp-stat__value" style="font-size:1.25rem">{esc(updated)}</p><p class="sp-stat__note">From this public data snapshot</p></div>'
            f'<div class="sp-stat"><p class="sp-stat__label">Licence</p><p class="sp-stat__value" style="font-size:1.25rem">{esc(repo.get("lic") or "Not detected")}</p><p class="sp-stat__note">Check the repository for current terms before use</p></div></div>',
            '<section class="sp-section"><div class="sp-article-grid"><div>'
            '<div class="sp-article-block"><p class="sp-eyebrow">01 · WHAT IT IS</p><h2>Understand the project in one paragraph</h2><p>' + summary + '</p></div>']
    if highlights:
        body.append('<div class="sp-article-block"><h2>What it gives you</h2><ul class="sp-list">' + "".join(f"<li>{esc(x)}</li>" for x in highlights) + '</ul></div>')
    if audience:
        body.append('<div class="sp-article-block"><h2>Who it is for — and what problem it solves</h2><div class="sp-audience">' + esc(audience) + '</div></div>')
    if caveat:
        body.append('<div class="sp-article-block"><h2>Before you start</h2><p>' + esc(caveat) + '</p></div>')
    body.append('<div class="sp-article-block"><h2>Original repository information</h2><p class="sp-original"' + raw_lang + '>' + esc(raw_desc) + '</p>'
                f'<div class="sp-links" style="margin-top:16px"><a class="sp-btn" href="{esc(repo_url(name))}" target="_blank" rel="noopener noreferrer">Read the source and documentation on GitHub ↗</a></div>'
                '<p class="sp-kicker" style="margin-top:12px">This guide was written by Starscope from public repository information to help you decide whether the project deserves a closer look. It is not a line-by-line code audit. Use the repository for current installation steps, versions, licence and security details.</p></div></div>'
                '<div class="sp-article-side"><div class="sp-facts">'
                f'<div><dt>Repository</dt><dd>{esc(name)}</dd></div><div><dt>Primary language</dt><dd>{esc(language)}</dd></div>'
                f'<div><dt>Total stars</dt><dd>★ {esc(stars)}</dd></div><div><dt>Last updated</dt><dd>{esc(updated)}</dd></div></div>'
                '<div class="sp-pick"><h3 style="font-size:1.1rem">About these figures</h3><p class="sp-original">Numbers on this page come from Starscope’s public data snapshot and may change. Stars are a signal of attention, not a guarantee of security, licensing or ongoing maintenance.</p></div></div></div></section>')
    if signals:
        body.append('<section class="sp-section" aria-labelledby="signals"><div class="sp-section-head"><h2 id="signals">Recent momentum signals</h2><p class="sp-kicker">Based on the current ranking windows, not a complete historical star curve</p></div><div class="sp-facts">' + "".join(f'<div><dt>{esc(label)}</dt><dd>{esc(val)}</dd></div>' for label, val in signals) + '</div></section>')
    if related:
        cards = []
        for r in related[:3]:
            rn = str(r.get("n", ""))
            n2 = (curation or {}).get("projects", {}).get(rn.lower()) or {}
            ren = note_en(n2)
            rh = en_project_path(rn) if ren.get("summary") else repo_url(rn)
            desc = short_sentence(ren.get("standfirst") or ren.get("summary") or r.get("d") or "No description provided.", 120)
            cards.append(f'<a href="{esc(rh)}"><strong>{esc(rn)}</strong><span>{esc(desc)}</span></a>')
        body.append('<section class="sp-section" aria-labelledby="related"><div class="sp-section-head"><h2 id="related">Similar projects — or ones often compared</h2><p class="sp-kicker">Grouped by shared topics and categories; not a ranking or recommendation</p></div><div class="sp-related">' + "".join(cards) + '</div></section>')
    body.append('<div class="sp-cta"><p><strong>Want to search on your own terms?</strong> Open the radar and combine topics, languages and time windows.</p><a class="sp-btn" href="/en/">Open the radar ' + _CHEVRON + '</a></div></article></div>')
    desc = short_sentence(en.get("standfirst") or en.get("summary") or raw_desc, 155)
    base = (site_url or "").rstrip("/")
    graph = [{"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": name, "description": en.get("summary") or raw_desc, "inLanguage": "en", "codeRepository": repo_url(name), "url": base + path, "programmingLanguage": repo.get("l") or "", "license": repo.get("lic") or "", "dateModified": modified or None}, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Starscope", "item": base + "/en/"}, {"@type": "ListItem", "position": 2, "name": "Top 100", "item": base + "/en/catalogue"}, {"@type": "ListItem", "position": 3, "name": name}]}]
    graph[0] = {k: v for k, v in graph[0].items() if v not in (None, "")}
    return layout(body="".join(body), title=f"{name}: what it does, who it is for and alternatives", desc=desc, path=path, lang="en", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=graph, current="", og_type="article", modified=modified)


def render_about(en, *, css_href, site_url=sc.SITE, adsense="", generated="", **kwargs):
    """Explain the fully English edition without sending readers back to Chinese."""
    stats = en.get("stats", {})
    def stat(label, value, note):
        return f'<div class="sp-stat"><p class="sp-stat__label">{esc(label)}</p><p class="sp-stat__value">{esc(value)}</p><p class="sp-stat__note">{esc(note)}</p></div>'
    body = ('<div class="sp-wrap"><section class="sp-hero"><p class="sp-eyebrow">ABOUT STARSCOPE · OPEN-SOURCE SIGNAL</p><h1>Separate lasting popularity<br>from fresh momentum.</h1>'
            f'<p class="sp-dek">Starscope is an independent English-language view of open-source projects gaining attention on GitHub. Before a repository becomes famous, it is simply a project someone found useful. We put signals side by side so you can decide which deserves a closer look.</p>'
            f'<div class="sp-meta"><span><i class="sp-dot"></i>Snapshot {esc(generated or "latest")} (UTC+8)</span><span>Refreshed every six hours</span><a href="/en/rss.xml">Weekly RSS feed {_CHEVRON}</a></div>'
            f'<div class="sp-links" style="margin-top:24px"><a class="sp-btn" href="/en/#explore">Explore the radar {_CHEVRON}</a><a class="sp-link sp-link--quiet" href="/en/weekly/">Read Starscope Weekly</a></div></section>'
            '<div class="sp-stats">' + stat("Tracked projects", num(stats.get("projects")), "Public GitHub repositories") + stat("Total stars", "★ " + num(stats.get("stars")), "Cumulative stars in this snapshot") + stat("Topic tags", num(stats.get("tags")), "Across repositories") + stat("Scheduled refresh", "Every 6 hours", "Beijing time (UTC+8)") + '</div>'
            '<div class="sp-article-grid" style="margin-top:clamp(2rem,5vw,3.75rem)"><div>'
            '<section class="sp-article-block"><h2>What Starscope is for</h2><p>GitHub shows what is already popular; daily and weekly changes show where attention is moving now. Starscope keeps those views separate. Use the radar to explore by growth window, language, category or topic, then read the repository and its documentation before deciding whether a project fits your work.</p></section>'
            '<section class="sp-article-block"><h2>Three ways into the data</h2><ul class="sp-list"><li><strong><a href="/en/">Open the live radar.</a></strong> Compare cumulative stars, daily gains, weekly and monthly momentum, and new entrants. The interface, filters, saved projects and project details are available in English.</li><li><strong><a href="/en/catalogue">Browse the all-time Top 100.</a></strong> A static directory that works without JavaScript, ranked by total stars.</li><li><strong><a href="/en/weekly/">Read Starscope Weekly.</a></strong> One frozen report per ISO week: the largest reported gains on GitHub Trending, original source descriptions and clearly labelled editorial notes. Every issue has a stable URL and <a href="/en/rss.xml">its own RSS feed</a>.</li></ul></section>'
            '<section class="sp-article-block"><h2>Popularity is not the same as momentum</h2><p>A project with 200,000 stars is established; a project adding thousands of stars in a week may signal a launch, a major release, a new maintainer or a surge in interest. That is a reason to investigate, not a reason to trust automatically.</p><p>Stars measure attention, not downloads, production adoption, security or code quality. Always check the repository, release notes, licence and security posture before adopting a dependency.</p></section>'
            '<section class="sp-article-block"><h2>Methodology and editorial boundaries</h2><p>Snapshots are compiled from public GitHub data. Growth figures come from the changes reported on the relevant GitHub Trending windows. Totals and dates describe the snapshot shown here and can lag GitHub in real time. See <a href="/en/#method">how we read the numbers</a>.</p><p>Editorial guides are labelled as Starscope analysis and kept separate from repository descriptions. Nothing here is paid placement or a security certification. Read the <a href="/en/privacy">privacy notice</a> for details on hosting, diagnostics and advertising. <a href="/?lang=zh" lang="zh-CN" hreflang="zh-CN">中文版</a> is available for Chinese readers.</p></section></div>'
            '<aside class="sp-article-side"><div class="sp-note"><strong>A genuinely English edition.</strong><br>The homepage logic, navigation, filters, project details, directory, topic pages, weekly reports and the editorial guides linked from the Top 100 are available in English. Repository descriptions are quoted in their original language; a few third-party links may lead to non-English material.</div><div class="sp-note"><strong>Prefer a different language?</strong><br>Use <a href="/?lang=zh" lang="zh-CN" hreflang="zh-CN">中文</a> for the complete Chinese edition. You can also switch from the language control in the radar; your choice is kept as a preference on this device.</div></aside></div></div>')
    data = {"@context": "https://schema.org", "@type": "AboutPage", "name": "About Starscope", "description": "Why Starscope separates cumulative popularity from momentum, and how its English edition and data work.", "inLanguage": "en", "url": (site_url or "").rstrip("/") + "/en/about/", "isPartOf": {"@type": "WebSite", "name": "Starscope", "url": (site_url or "").rstrip("/") + "/en/"}}
    return layout(body=body, lang="en", title="About Starscope · How we read open-source momentum", desc="Why Starscope tracks GitHub projects by total stars and recent momentum, how the six-hourly snapshot works, and what the English edition includes.", path="/en/about/", css_href=css_href, site_url=site_url, adsense=adsense, jsonld=data, current="en", modified=generated[:10] if generated else "", alternates=False, alternate_href="/")


def render_privacy(*, css_href, site_url=sc.SITE):
    body = ('<div class="sp-wrap sp-privacy"><p class="sp-eyebrow">STARSCOPE · PRIVACY NOTICE</p><h1>Privacy Policy</h1>'
            '<p class="sp-meta"><span>Last updated: December 22, 2026</span><span>Applies to starscope.top</span></p>'
            '<section class="sp-article-block"><h2>Overview</h2><p>Starscope is an independent GitHub project discovery tool and is not affiliated with, authorized by, or endorsed by GitHub, Inc. This policy explains how we handle information when you visit, and the choices available to you.</p></section>'
            '<section class="sp-article-block"><h2>Information we process</h2><ul class="sp-list"><li><strong>Local storage.</strong> We have no accounts. Your theme, interface language, and favourites stay in your browser’s localStorage and are not sent to our servers.</li>'
            '<li><strong>Diagnostics.</strong> If a script error or data-chunk failure occurs, the error type, message, page path, active view, and browser user-agent are sent to this site’s same-origin <code>/api/errors</code> endpoint solely to diagnose faults. These requests include no cookies, credentials, or account data. The offline single-file build disables reporting.</li>'
            '<li><strong>Aggregate usage signals.</strong> When you click a GitHub project link or an on-site RSS subscription link, the interactive radar sends one event name (“GitHub outbound click” or “RSS link click”) to this site’s same-origin <code>/api/events</code> endpoint. The server only increments those two click totals by UTC date and keeps them for 35 days. For this purpose it does not store cookies, credentials, accounts, IP addresses, page paths, referrers, or browser identifiers. The offline build sends no such signals.</li>'
            '<li><strong>Topic exploration.</strong> When you explore topics, your browser makes anonymous requests directly to the public GitHub API. We do not receive or store those requests or any credentials. GitHub may process them under its own privacy policy.</li>'
            '<li><strong>Hosting logs.</strong> This site is hosted on Cloudflare Pages. Cloudflare and we may keep access logs such as IP address, user-agent, time, requested URL, and referrer for security, troubleshooting, and traffic statistics.</li></ul></section>'
            '<section class="sp-article-block"><h2>Advertising and third-party cookies</h2><p>We use Google AdSense to display ads. Google and its partners, as third-party advertising vendors, may use cookies or similar technologies to serve ads based on your prior visits to this site and/or other websites.</p><ul class="sp-list"><li>Learn <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">how Google uses information from sites or apps that use its services</a>.</li><li>Opt out of personalized advertising in <a href="https://www.google.com/settings/ads" target="_blank" rel="noopener">Google Ads Settings</a> or at <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info/choices</a>.</li><li>Read Google’s <a href="https://policies.google.com/privacy" target="_blank" rel="noopener">Privacy Policy</a>.</li></ul><p>You can manage or delete cookies through your browser settings. Ads may still be shown, non-personalized, after you opt out. Some advertising partners may use other third-party cookies.</p></section>'
            '<section class="sp-article-block"><h2>Third-party links, children, and your choices</h2><p>Project links point to GitHub and other external sites whose privacy practices are governed by their own policies; we do not control them. Starscope is a developer tool not directed to children under 14 and does not knowingly collect their personal information.</p><p>You can clear local storage and cookies at any time or control personalized ads through the links above. For questions about this policy or data from error reports, open an issue at <a href="https://github.com/baishan-35/starscope/issues" target="_blank" rel="noopener">github.com/baishan-35/starscope/issues</a>.</p></section>'
            '<section class="sp-article-block"><h2>Policy updates</h2><p>We may update this policy from time to time. The revised version will appear on this page with a new update date. For the Chinese edition, see <a href="/privacy" lang="zh-CN">隐私政策</a>.</p></section></div>')
    return layout(body=body, lang="en", title="Privacy Policy", desc="Starscope privacy notice: local storage, fault diagnostics, aggregate clicks, topic requests, Cloudflare hosting logs and Google AdSense cookies.", path="/en/privacy", css_href=css_href, site_url=site_url, adsense="", current="", alternates=False, alternate_href="/privacy")
