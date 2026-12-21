# -*- coding: utf-8 -*-
"""GitHub Explorer - data pipeline + single-file build.

Project layout
    src/index.template.html   page skeleton
    src/tokens.css            design tokens (website-ui-designer)
    src/app.css               styles
    src/app.js                client logic
    src/favicon.svg           brand mark
    build_github_explorer.py  this file: fetch GitHub data, inject, emit
    site/                     generated standalone tool site (publishable)
                              incl. catalogue.html (crawlable static index),
                              privacy.html, ads.txt and sitemap.xml (when
                              SITE_URL is configured)
    github-explorer.html      generated self-contained single file
    repos_cache.json          local data cache
    tests/                    smoke + contrast checks

Four catalogue lenses (no view-level Top-N truncation any more):
    total    cumulative stars, 11 topic-based categories, up to TOP_N each
    rising   star gains over daily/weekly/monthly windows, ALL merged rows
             (16 GitHub Trending pages, deduplicated)
    new      recently created repos ranked by stars/day, up to TOP_N each
    tags     tag cloud + live GitHub API discovery (client side)

The client renders every collected row progressively; "all" means all rows in
this snapshot, not all of GitHub (Search API caps a query at 1000 results).

Usage
    python build_github_explorer.py             # reuse cache when fresh
    python build_github_explorer.py --force    # re-pull everything
    python build_github_explorer.py --force --ci   # strict: fail instead of
                                    publishing a partial/empty snapshot

Env
    WB_PROXY        optional proxy URL; empty (default) or "-" = direct
    GITHUB_TOKEN    optional PAT, supplied via CI secrets. Never written to HTML.
    CI              set by GitHub Actions; enables strict validation
    SITE_URL        optional public origin, e.g. https://example.com (no slash).
                    Enables canonical URLs, og:url and sitemap.xml. Leave unset
                    for local builds / share links so no wrong canonical leaks.
"""
import html as html_lib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from email.utils import format_datetime

import site_content as sc
import site_content_en as sce

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
SITE = os.path.join(HERE, "site")
OUT_HTML = os.path.join(HERE, "github-explorer.html")
CACHE = os.path.join(HERE, "repos_cache.json")
HISTORY = os.path.join(HERE, "stars_history.json")
HISTORY_MAX_DAYS = 35
CACHE_VERSION = 5
BASE_TTL = 7 * 86400
DYN_TTL = 3 * 3600
TOP_N = 200
SEARCH_PAGE = 100
FORCE = "--force" in sys.argv
CI = ("--ci" in sys.argv) or bool(os.environ.get("CI"))
PROXY = os.environ.get("WB_PROXY", "").strip()
SITE_URL = os.environ.get("SITE_URL", "").strip().rstrip("/")
CURL = shutil.which("curl") or r"C:\Windows\System32\curl.exe"
SEO_TITLE = "Starscope · GitHub 项目雷达"
SEO_DESC = ("按分类与标签浏览 GitHub 项目，已收录项目按星标与增量从高到低完整列出，"
            "顺着标签发现目录之外的工具。")
# AdSense publisher: the site-ownership snippet and ads.txt share one id.
ADSENSE_PUB_ID = "pub-7360508186906393"
ADSENSE_CLIENT = "ca-" + ADSENSE_PUB_ID
# Emitted into the deployable site pages (index + catalogue) only. The offline
# single-file build stays ad-free: it runs without a public origin.
ADSENSE_SNIPPET = (
    '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='
    + ADSENSE_CLIENT + '" crossorigin="anonymous"></script>'
)

CATS = [
    {"id": "all",        "name": "全部项目 · 总榜",   "q": "stars:>70000 archived:false"},
    {"id": "ai",         "name": "AI 与大模型",       "q": "topic:llm stars:>1500 archived:false"},
    {"id": "agent",      "name": "AI Agent",          "q": "topic:ai-agent stars:>300 archived:false"},
    {"id": "selfhost",   "name": "自部署 / 自建服务",  "q": "topic:self-hosted stars:>800 archived:false"},
    {"id": "devtools",   "name": "开发者工具 / CLI",   "q": "topic:developer-tools stars:>1500 archived:false"},
    {"id": "frontend",   "name": "前端与 UI",         "q": "topic:frontend stars:>1500 archived:false"},
    {"id": "db",         "name": "数据库与存储",       "q": "topic:database stars:>1500 archived:false"},
    {"id": "devops",     "name": "DevOps / 云原生",    "q": "topic:kubernetes stars:>1000 archived:false"},
    {"id": "security",   "name": "安全与逆向",         "q": "topic:security stars:>1500 archived:false"},
    {"id": "automation", "name": "自动化与效率",       "q": "topic:automation stars:>800 archived:false"},
    {"id": "game",       "name": "游戏与多媒体",       "q": "topic:game-engine stars:>800 archived:false"},
    {"id": "learn",      "name": "学习资源 / Awesome", "q": "awesome in:name stars:>8000 archived:false"},
]

# Keyword rules let trending/new/online rows be filtered by the SAME category
# tree as the cumulative ranking. Shipped to the client for live API rows.
# Tier C rework: the engine now matches WORDS, not substrings. Two lists —
#   w  word/phrase keywords: matched on token boundaries and tolerant of
#      "-" vs " " separators ("self hosted" also matches "self-hosted")
#   k  substring keywords: raw substring on name+desc+topics, for stems
#      ("fine-tun") and CJK terms ("自建")
# This kills the old class of misclassification where "ai " matched "chai ",
# "model" matched every data-model, "learning" pulled all ML repos into the
# 学习资源 category, and "engine" made search engines into games.
RULES = [
    {"id": "ai", "w": ["ai", "llm", "gpt", "rag", "mcp", "transformer", "diffusion",
                       "pytorch", "huggingface", "hugging face", "embedding", "inference",
                       "ollama", "openai", "anthropic", "llama", "mistral", "deepseek",
                       "machine learning", "deep learning", "generative ai",
                       "text to image", "text to speech", "stable diffusion",
                       "large language model", "vision language model", "vllm"],
     "k": ["fine-tun", "neural", "chatgpt", "generative", "机器学习", "大模型"]},
    {"id": "agent", "w": ["agent", "agents", "agentic", "autonomous", "copilot",
                          "assistant", "tool use", "browser use", "workflow engine"],
     "k": ["ai-agent", "ai agent", "智能体"]},
    {"id": "selfhost", "w": ["selfhost", "self hosted", "homelab", "nas",
                             "private cloud", "single binary", "docker compose",
                             "docker-compose"],
     "k": ["self-host", "self host", "自建", "自部署", "私有化部署"]},
    {"id": "devtools", "w": ["cli", "tui", "terminal", "editor", "debugger", "ide",
                             "sdk", "shell", "devtool", "linter", "formatter",
                             "plugin", "developer tools", "toolkit",
                             "command line", "commandline", "commandline tool"],
     "k": ["dev-tool", "dev tool"]},
    {"id": "frontend", "w": ["frontend", "front end", "react", "vue", "svelte",
                             "angular", "tailwind", "css", "ui", "webapp",
                             "web app", "chart", "charts", "component",
                             "component library", "design system", "webgl",
                             "webgpu"],
     "k": []},
    {"id": "db", "w": ["sql", "postgres", "postgresql", "mysql", "redis", "sqlite",
                       "nosql", "database", "orm", "storage", "query engine",
                       "data warehouse", "vector database", "vector db",
                       "clickhouse", "duckdb", "mongodb", "opensearch"],
     "k": ["vector-db", "data-lake", "数据库"]},
    {"id": "devops", "w": ["kubernetes", "docker", "terraform", "helm", "devops",
                           "observability", "cloud native", "monitoring",
                           "container", "k8s", "deployment", "infrastructure as code",
                           "gitops", "serverless", "k3s"],
     "k": ["ci/cd", "云原生"]},
    {"id": "security", "w": ["security", "pentest", "exploit", "scanner",
                             "forensics", "ctf", "malware", "privacy",
                             "encryption", "cryptography", "vulnerability",
                             "reverse engineering", "osint", "red team",
                             "漏洞", "安全"],
     "k": ["vulnerab", "逆向"]},
    {"id": "automation", "w": ["automation", "workflow", "cron", "rpa", "bot",
                               "scraper", "scraping", "n8n", "zapier",
                               "no code", "low code", "productivity"],
     "k": ["自动化"]},
    {"id": "game", "w": ["game", "games", "gaming", "unity", "godot", "unreal",
                         "bevy", "emulator", "renderer", "rendering",
                         "graphics", "shader", "ffmpeg", "video", "audio",
                         "multimedia", "3d", "game engine", "voxel"],
     "k": ["多媒体"]},
    {"id": "learn", "w": ["awesome", "tutorial", "tutorials", "roadmap",
                          "interview", "course", "courses", "handbook",
                          "guide", "guides", "cheatsheet", "cheat sheet",
                          "curriculum", "study"],
     "k": ["cheat-sheet", "教程", "学习"]},
]

# Tokenizer shared by the word-boundary matcher (mirrored in src/app.js).
_SEP_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


def _tokens(text):
    return " " + _SEP_RE.sub(" ", (text or "").lower()).strip() + " "


def classify(rec):
    """Token-aware category matching. Must stay in sync with src/app.js."""
    raw = ((rec.get("n") or "") + " " + (rec.get("d") or "") + " "
           + " ".join(rec.get("t") or [])).lower()
    hay = _tokens(raw)
    out = []
    for rule in RULES:
        if any(k in raw for k in rule.get("k", [])):
            out.append(rule["id"])
            continue
        if any(_tokens(k) in hay for k in rule.get("w", [])):
            out.append(rule["id"])
    return out

PERIODS = [
    {"id": "daily",   "name": "今日涨势", "label": "今日"},
    {"id": "weekly",  "name": "本周涨势", "label": "本周"},
    {"id": "monthly", "name": "本月涨势", "label": "本月"},
]
PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
WINDOWS = [
    {"id": "90d",  "name": "近 90 天新建", "days": 90,  "minStars": 300},
    {"id": "365d", "name": "近 1 年新建",  "days": 365, "minStars": 1000},
]
# Overall Trending only exposes ~25 rows. Merge language pages to reach top 50.
TRENDING_PATHS = ["", "python", "javascript", "typescript", "rust", "go", "java", "c++",
                  "shell", "swift", "kotlin", "dart", "jupyter-notebook", "vue", "html", "php"]


def get_token():
    """CI supplies the PAT as a secret. Never auto-harvest a local login."""
    return (os.environ.get("GITHUB_TOKEN") or "").strip()


TOKEN = get_token()
PAUSE = 2.3 if TOKEN else 7.0


def curl_get(url, accept=None, post_json=None):
    cmd = [CURL, "-sS", "--max-time", "35", "-H", "User-Agent: workbuddy-explorer"]
    if PROXY and PROXY != "-":
        cmd += ["-x", PROXY]
    if TOKEN:
        cmd += ["-H", "Authorization: Bearer " + TOKEN]
    if accept:
        cmd += ["-H", "Accept: " + accept]
    if post_json is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps({"query": post_json}, ensure_ascii=False)]
    cmd.append(url)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=45)
        return proc.stdout or ""
    except Exception as exc:
        print("    curl error: %s" % exc, flush=True)
        return ""


def fetch_search(q, want=TOP_N, sort="stars"):
    """Paginate Search API: 100 per page, 1000 results per query (official cap)."""
    out, seen = [], set()
    pages = max(1, min(10, (want + SEARCH_PAGE - 1) // SEARCH_PAGE))
    for page in range(1, pages + 1):
        url = ("https://api.github.com/search/repositories?q=" + quote(q, safe="")
               + "&sort=" + sort + "&order=desc&per_page=" + str(SEARCH_PAGE)
               + "&page=" + str(page))
        items = []
        for attempt in range(1, 5):
            try:
                data = json.loads(curl_get(url, "application/vnd.github+json"))
            except Exception as exc:
                print("    parse error: %s" % exc, flush=True)
                data = {}
            if isinstance(data, dict) and "items" in data:
                items = data["items"]
                break
            msg = data.get("message", "bad response") if isinstance(data, dict) else "bad response"
            print("    attempt %d (page %d): %s -> waiting" % (
                attempt, page, str(msg)[:90]), flush=True)
            time.sleep(20 if TOKEN else 35)
        fresh = 0
        for it in items:
            name = it.get("full_name")
            if name and name not in seen:
                seen.add(name)
                out.append(it)
                fresh += 1
        if len(items) < SEARCH_PAGE or len(out) >= want or not fresh:
            break
        if page < pages:
            time.sleep(1.2 if TOKEN else 7.0)
    return out[:want]


def clean(text):
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip()


def to_int(text):
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def parse_trending_page(page, period):
    rows = []
    for block in re.findall(r'<article class="Box-row">(.*?)</article>', page, re.S):
        m = re.search(r'<h2[^>]*>.*?<a[^>]*href="/([^"?]+)"', block, re.S)
        if not m:
            continue
        flat = clean(block)
        gain_m = re.search(r"([\d,]+)\s+stars?\s+(?:today|this week|this month)", flat)
        if not gain_m:
            continue
        name = m.group(1).strip().strip("/")
        desc = re.search(r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>', block, re.S)
        lang = re.search(r'itemprop="programmingLanguage">\s*([^<]+)', block)
        st = re.search(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', block, re.S)
        fk = re.search(r'href="/[^"]+/forks"[^>]*>(.*?)</a>', block, re.S)
        total = to_int(clean(st.group(1))) if st else 0
        gain = to_int(gain_m.group(1))
        rows.append({
            "n": name,
            "d": clean(desc.group(1))[:240] if desc else "",
            "s": total,
            "f": to_int(clean(fk.group(1))) if fk else 0,
            "l": lang.group(1).strip() if lang else "",
            "gain": gain,
            "ratio": round(gain / total * 100, 1) if total else 0,
            "u": "https://github.com/" + name,
            "t": [], "p": "", "c": "", "lic": "", "i": 0, "cats": [],
        })
    return rows


def graphql_enrich(names):
    """Batch-fetch topics + metadata for trending repos (25 aliases per call)."""
    out = {}
    if not TOKEN:
        print("  (no token: skipping topic enrichment)", flush=True)
        return out
    for start in range(0, len(names), 25):
        chunk = names[start:start + 25]
        parts = []
        for i, full in enumerate(chunk):
            if "/" not in full:
                continue
            owner, repo = full.split("/", 1)
            parts.append(
                'r%d: repository(owner:"%s",name:"%s"){ nameWithOwner description '
                'stargazerCount forkCount primaryLanguage{name} licenseInfo{spdxId} '
                'repositoryTopics(first:8){nodes{topic{name}}} pushedAt createdAt }'
                % (i, owner.replace('"', ''), repo.replace('"', ''))
            )
        if not parts:
            continue
        raw = curl_get("https://api.github.com/graphql", "application/json",
                       post_json="query { " + " ".join(parts) + " }")
        try:
            data = json.loads(raw).get("data") or {}
        except Exception:
            data = {}
        for value in data.values():
            if not value:
                continue
            topics = [n["topic"]["name"] for n in
                      (value.get("repositoryTopics") or {}).get("nodes", []) if n.get("topic")]
            lang = (value.get("primaryLanguage") or {}).get("name") or ""
            lic = (value.get("licenseInfo") or {}).get("spdxId") or ""
            out[value["nameWithOwner"].lower()] = {
                "d": (value.get("description") or "")[:240], "t": topics[:8],
                "l": lang, "lic": lic,
                "p": (value.get("pushedAt") or "")[:10], "c": (value.get("createdAt") or "")[:10],
                "s": value.get("stargazerCount") or 0, "f": value.get("forkCount") or 0,
            }
        print("    enriched %d/%d" % (min(start + 25, len(names)), len(names)), flush=True)
        time.sleep(0.4)
    return out


def normalize(item):
    return {
        "n": item.get("full_name") or "",
        "d": (item.get("description") or "")[:240],
        "s": item.get("stargazers_count") or 0,
        "f": item.get("forks_count") or 0,
        "l": item.get("language") or "",
        "t": (item.get("topics") or [])[:8],
        "p": (item.get("pushed_at") or "")[:10],
        "c": (item.get("created_at") or "")[:10],
        "lic": ((item.get("license") or {}).get("spdx_id") or ""),
        "i": item.get("open_issues_count") or 0,
        "u": item.get("html_url") or ("https://github.com/" + (item.get("full_name") or "")),
        "cats": [],
    }


def age_days(created):
    try:
        d = datetime.strptime(created, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return max(1, (datetime.now(timezone.utc) - d).days)
    except Exception:
        return 0


def build_base():
    repos = {}
    for idx, cat in enumerate(CATS):
        print("  [%d/%d] %s" % (idx + 1, len(CATS), cat["name"]), flush=True)
        items = fetch_search(cat["q"], want=TOP_N)
        print("      %d repos" % len(items), flush=True)
        for it in items:
            name = it.get("full_name") or ""
            if not name:
                continue
            rec = repos.get(name)
            if rec is None:
                rec = normalize(it)
                repos[name] = rec
            if cat["id"] != "all" and cat["id"] not in rec["cats"]:
                rec["cats"].append(cat["id"])
        if idx < len(CATS) - 1:
            time.sleep(PAUSE)
    return sorted(repos.values(), key=lambda r: -r["s"])


def build_newstars():
    result = {}
    now = datetime.now(timezone.utc)
    for win in WINDOWS:
        since = (now - timedelta(days=win["days"])).strftime("%Y-%m-%d")
        q = "created:>%s stars:>%d archived:false" % (since, win["minStars"])
        print("  new stars %s" % win["name"], flush=True)
        rows = []
        for it in fetch_search(q, want=TOP_N):
            rec = normalize(it)
            age = age_days(rec["c"])
            rec["age"] = age
            rec["spd"] = round(rec["s"] / age, 1) if age else 0
            rec["cats"] = classify(rec)
            rows.append(rec)
        result[win["id"]] = sorted(rows, key=lambda r: -r["spd"])
        print("      %d repos" % len(result[win["id"]]), flush=True)
        time.sleep(PAUSE)
    return result


def build_trending(index):
    result = {}
    for period in PERIODS:
        merged = {}
        for path in TRENDING_PATHS:
            url = "https://github.com/trending" + ("/" + path if path else "") + "?since=" + period["id"]
            # The HTML Trending pages occasionally rate-limit a burst of
            # requests (empty response). Retry before treating a page as empty;
            # the smoke check requires enough merged rows per window.
            rows = []
            for attempt in range(3):
                rows = parse_trending_page(curl_get(url, "text/html"), period["id"])
                if rows:
                    break
                time.sleep(2.0 * (attempt + 1))
            for rec in rows:
                old = merged.get(rec["n"])
                if old is None or rec["gain"] > old["gain"]:
                    merged[rec["n"]] = rec
            time.sleep(0.4)
        # Trending can expose "0 stars today"; those rows carry no signal.
        rows = sorted((r for r in merged.values() if r["gain"] > 0),
                      key=lambda r: -r["gain"])
        result[period["id"]] = rows
        print("  trending %-8s %3d unique -> keeping all %d with real gain" % (
            period["id"], len(merged), len(rows)), flush=True)

    names = sorted({r["n"] for rows in result.values() for r in rows})
    print("  enriching %d unique trending repos" % len(names), flush=True)
    meta = graphql_enrich(names)
    for rows in result.values():
        for rec in rows:
            extra = meta.get(rec["n"].lower()) or {}
            for key in ("d", "t", "p", "c", "lic", "l"):
                if not rec.get(key) and extra.get(key):
                    rec[key] = extra[key]
            base = index.get(rec["n"])
            if base:
                for key in ("t", "p", "c", "lic", "i", "l"):
                    if not rec.get(key) and base.get(key):
                        rec[key] = base[key]
                if base.get("cats"):
                    rec["cats"] = base["cats"][:]
            if not rec.get("cats"):
                rec["cats"] = classify(rec)
            if not rec["d"]:
                rec["d"] = extra.get("d", "")
    return result


def build_topics(base, trending, newstars):
    counter = Counter()
    seen = set()
    for rec in base:
        seen.add(rec["n"])
    for rec in [r for rows in list(trending.values()) + list(newstars.values()) for r in rows]:
        seen.add(rec["n"])
    for rec in base:
        for t in rec["t"]:
            counter[str(t).lower()] += 1
    for rows in list(trending.values()) + list(newstars.values()):
        for rec in rows:
            for t in rec["t"]:
                counter[str(t).lower()] += 1
    return [{"t": t, "n": n} for t, n in counter.most_common(160) if n >= 2]


def validate_data(base, trending, newstars):
    """Refuse to publish a partial/empty snapshot over a healthy live site."""
    problems = []
    if len(base) < 300:
        problems.append("cumulative catalogue has only %d rows (<300)" % len(base))
    for p in PERIODS:
        n = len(trending.get(p["id"], []))
        if n < 30:
            problems.append("trending %s has only %d rows (<30)" % (p["id"], n))
    for w in WINDOWS:
        n = len(newstars.get(w["id"], []))
        if n < 30:
            problems.append("new %s has only %d rows (<30)" % (w["id"], n))
    if base and not all(r.get("n") and isinstance(r.get("s"), int) for r in base[:50]):
        problems.append("malformed repository records")
    return problems


def load_cache():
    try:
        with open(CACHE, encoding="utf-8") as fh:
            c = json.load(fh)
        if c.get("v") == CACHE_VERSION and c.get("base"):
            return c
    except Exception:
        pass
    return {"v": CACHE_VERSION, "base_ts": 0, "dyn_ts": 0, "base": [], "trending": {}, "newstars": {}}


# ---- star-count history: snapshot deltas instead of scraped text ----
# Every build records (timestamp, stars) per known repo. Trending gains are
# then computed as stars_now - stars_N_days_ago whenever history covers the
# window, which is reproducible and immune to GitHub Trending's markup. The
# scraped "N stars today" text stays as a fallback for repos with no history.
# The history file persists locally and, in CI, via an actions/cache entry,
# so the delta path takes over as snapshots accumulate.

def load_history():
    try:
        with open(HISTORY, encoding="utf-8") as fh:
            h = json.load(fh)
        if isinstance(h.get("repos"), dict):
            return h
    except Exception:
        pass
    return {"v": 1, "repos": {}}


def _point_near_days_old(pts, days, tolerance_days, slack_hours=8):
    """Daily sample closest to `days` ago, or None when history can't cover it.

    History keeps one point per Beijing calendar day (the day's first build).
    A strict `ts <= now - days` test fails whenever today's build runs a few
    hours earlier than yesterday's, so allow a bounded slack on the recent
    side while keeping the older tolerance. Recent points are still excluded:
    e.g. daily requires a sample at least ~16h old, never last build's point.
    """
    target = time.time() - days * 86400
    lo = target - tolerance_days * 86400
    hi = target + slack_hours * 3600
    best = None
    for ts, stars in pts:
        if lo <= ts <= hi and (best is None or abs(ts - target) < abs(best[0] - target)):
            best = [ts, stars]
    return best


def _baseline_tolerance(days):
    """Max age (in days) beyond the advertised window for a valid baseline.

    The old `max(1.5, days * 0.5)` let a 15-day-old sample stand in for a
    30-day baseline — accurate to "sometime in the last six weeks", not
    "the last 30 days". Keep the baseline close to the label so the UI copy
    stays honest. The recent-side slack lives in _point_near_days_old.
    """
    if days <= 1:
        return 0.5
    if days >= 30:
        return 2.0
    return 1.0


def delta_gain(history, name, stars, days):
    """stars_now - stars_N_days_ago, or None if history doesn't cover it."""
    pts = (history.get("repos") or {}).get(name) or []
    if not pts or not stars:
        return None
    point = _point_near_days_old(pts, days, _baseline_tolerance(days))
    if not point:
        return None
    return max(0, stars - point[1])


def net_growth(history, name, stars, days):
    """Same as delta_gain but reported as a signed net change."""
    pts = (history.get("repos") or {}).get(name) or []
    if not pts or not stars:
        return None
    point = _point_near_days_old(pts, days, _baseline_tolerance(days))
    if not point:
        return None
    return stars - point[1]


def record_history(history, base, trending, newstars, now_ts):
    repos = history.setdefault("repos", {})

    def day_bucket(ts):
        """Beijing-time (UTC+8) calendar day — one stable sample per day."""
        return int((ts + 8 * 3600) // 86400)

    def add(name, stars):
        if not name or not stars:
            return
        pts = repos.setdefault(name, [])
        bucket = day_bucket(now_ts)
        # Keep the FIRST sample of each day. Refreshing today's point on every
        # build (CI runs every 6h) used to collapse the whole history into a
        # single "today" point, which made snapshot deltas impossible forever.
        # Skipping same-day updates also keeps delta baselines stable.
        if pts and day_bucket(pts[-1][0]) == bucket:
            return
        pts.append([now_ts, stars])
        cutoff = now_ts - HISTORY_MAX_DAYS * 86400
        if len(pts) > 40:
            del pts[:-40]
        repos[name] = [p for p in pts if p[0] >= cutoff]

    for r in base:
        add(r["n"], r.get("s") or 0)
    for rows in list(trending.values()) + list(newstars.values()):
        for r in rows:
            add(r["n"], r.get("s") or 0)
    history["v"] = 1
    return history


def main():
    print("proxy: %s | token: %s | curl: %s | ci: %s" % (
        PROXY or "direct", "yes" if TOKEN else "no", CURL, CI), flush=True)
    for f in ("index.template.html", "tokens.css", "app.css", "pages.css", "app.js", "monitor.js", "i18n.js", "favicon.svg", "favicon.ico", "og-image.png"):
        if not os.path.exists(os.path.join(SRC, f)):
            raise SystemExit("Missing source file: src/" + f)

    cache = load_cache()
    now_ts = time.time()
    base_fresh = not FORCE and cache.get("base") and now_ts - cache.get("base_ts", 0) < BASE_TTL
    dyn_fresh = not FORCE and cache.get("trending") and now_ts - cache.get("dyn_ts", 0) < DYN_TTL

    if base_fresh:
        base = cache["base"]
        print("Cumulative: reuse cache (%d repos, --force to re-pull)" % len(base), flush=True)
    else:
        print("Cumulative: pulling %d categories x %d" % (len(CATS), TOP_N), flush=True)
        base = build_base()
        cache["base"] = base
        cache["base_ts"] = now_ts
        print("  total %d unique repos" % len(base), flush=True)

    index = {r["n"]: r for r in base}
    if dyn_fresh:
        trending, newstars = cache["trending"], cache["newstars"]
        print("Momentum/new: reuse cache (--force to re-pull)", flush=True)
    else:
        print("Momentum: merging %d Trending pages x %d windows" % (
            len(TRENDING_PATHS), len(PERIODS)), flush=True)
        trending = build_trending(index)
        print("New projects: pulling 2 windows x %d" % TOP_N, flush=True)
        newstars = build_newstars()
        cache["trending"], cache["newstars"], cache["dyn_ts"] = trending, newstars, now_ts
    problems = validate_data(base, trending, newstars)
    if problems:
        print("\nSNAPSHOT VALIDATION FAILED:", flush=True)
        for problem in problems:
            print("  - " + problem, flush=True)
        has_live = (os.path.exists(os.path.join(SITE, "data", "snapshot.js"))
                    and os.path.exists(OUT_HTML))
        if has_live:
            print("  Keeping the previous published snapshot; nothing overwritten.", flush=True)
            sys.exit(2 if CI else 0)
        print("  No previous snapshot exists; building this one anyway.", flush=True)

    # Brand safety before anything is published. The raw fetch stays in the
    # local cache (useful for auditing the filter); every public artifact --
    # payload, history, topics, RSS and static pages -- is built from the
    # screened lists only. Reassigning fresh containers never edits the cache.
    blocked_total = 0

    def public_rows(rows):
        nonlocal blocked_total
        kept = []
        for rec in rows:
            if sc.is_sensitive(rec):
                blocked_total += 1
                print("  content screen: omitted %s" % rec.get("n"), flush=True)
            else:
                kept.append(rec)
        return kept

    base = public_rows(base)
    trending = {key: public_rows(rows) for key, rows in trending.items()}
    newstars = {key: public_rows(rows) for key, rows in newstars.items()}
    print("  content screen: %d entries omitted from public output" % blocked_total, flush=True)
    if not base or not trending.get("weekly"):
        raise SystemExit("Content screen left no publishable snapshot; refusing to build.")

    cache["v"] = CACHE_VERSION
    with open(CACHE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cache, fh, ensure_ascii=False)

    # ---- Tier C: snapshot-delta gains (history-backed, reproducible) ----
    history = load_history()
    gain_src = {}
    for period in PERIODS:
        days = PERIOD_DAYS[period["id"]]
        rows = trending.get(period["id"], [])
        n_delta = 0
        for rec in rows:
            g = delta_gain(history, rec["n"], rec.get("s") or 0, days)
            if g is not None and g > 0:
                rec["gain"] = g
                rec["ratio"] = round(g / (rec.get("s") or 1) * 100, 1)
                rec["gsrc"] = "delta"
                n_delta += 1
            else:
                rec["gsrc"] = "page"
        gain_src[period["id"]] = {"delta": n_delta, "page": len(rows) - n_delta}
    # 30-day net growth where history already covers it (fills in over time).
    for r in base:
        g = net_growth(history, r["n"], r.get("s") or 0, 30)
        if g is not None:
            r["n30"] = g
    n30_covered = sum(1 for r in base if isinstance(r.get("n30"), int))

    record_history(history, base, trending, newstars, now_ts)
    with open(HISTORY, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(history, fh, ensure_ascii=False, separators=(",", ":"))
    print("  gain source: %s | history repos: %d | n30 covered: %d/%d" % (
        " ".join("%s=%dΔ/%dpg" % (p, gain_src[p]["delta"], gain_src[p]["page"]) for p in gain_src),
        len(history.get("repos") or {}), n30_covered, len(base)), flush=True)

    topics = build_topics(base, trending, newstars)
    all_names = {r["n"] for r in base}
    for rows in list(trending.values()) + list(newstars.values()):
        all_names.update(r["n"] for r in rows)
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    payload = {
        "generated": now,
        "cats": [{"id": c["id"], "name": c["name"], "q": c["q"]} for c in CATS],
        "rules": RULES,
        "periods": PERIODS,
        "windows": [{"id": w["id"], "name": w["name"]} for w in WINDOWS],
        "repos": base,
        "trending": trending,
        "newstars": newstars,
        "topics": topics,
        "coverage": {
            "perCategory": TOP_N,
            "searchCap": 1000,
            "unique": len(all_names),
            "rising": {p["id"]: len(trending.get(p["id"], [])) for p in PERIODS},
            "newstars": {w["id"]: len(newstars.get(w["id"], [])) for w in WINDOWS},
            "gainSource": gain_src,
            # n30 coverage: how many catalogue rows carry a real 30-day net
            # growth from snapshot history. Fills in as daily history accrues;
            # audited ~monthly (see the one-shot check scheduled in the ops log).
            "n30": {"covered": n30_covered, "total": len(base)},
        },
    }
    # ---- shard the heavy arrays for progressive / on-demand loading ----
    # The cumulative catalogue (repos) is the bulk of the payload. We split it
    # into chunks so the first screen only downloads/parses the head, and the
    # rest streams in as the user scrolls. Momentum (trending/newstars) is
    # small enough to ship with the first screen but kept in its own file so it
    # can be cached independently. Redundant fields (u, cats) are stripped: the
    # URL is derivable from the full_name and categories are re-derived
    # client-side from the shipped RULES, so nothing is lost.
    CHUNK = 250

    def slim(rec, catalogue=False):
        # Strip the URL (derivable from n). Categories ship as a compact
        # space-joined string 'ct' instead of a JSON array — same information,
        # roughly half the bytes, and the sidebar/filter stay exact without
        # re-running the classifier client-side for catalogue rows.
        out = {k: v for k, v in rec.items() if k not in ('u', 'cats')}
        cats = rec.get('cats') or []
        # Catalogue rows ALWAYS carry ct, even when empty. Otherwise the client
        # falls back to classify() for unclassified rows, so filtering a
        # category returns more rows than idx.counts advertises in the sidebar.
        # Momentum/online rows have no ground-truth cats and must keep using
        # the client classifier, so they only get ct when it is non-empty.
        if catalogue or cats:
            out['ct'] = ' '.join(cats)
        return out

    def slim_list(arr, catalogue=False):
        return [slim(r, catalogue) for r in arr]

    # Classification counts + total, so the sidebar tree is exact without
    # having to load every chunk first.
    idx_counts = {}
    for r in base:
        for cid in (r.get('cats') or []):
            idx_counts[cid] = idx_counts.get(cid, 0) + 1
    # Distinct languages across every lens, so the language filter is complete.
    lang_set = set()
    for rec in base:
        if rec.get('l'):
            lang_set.add(rec['l'])
    for rows in list(trending.values()) + list(newstars.values()):
        for rec in rows:
            if rec.get('l'):
                lang_set.add(rec['l'])
    langs = sorted(lang_set)
    meta_payload = {
        "generated": now,
        "cats": [{"id": c["id"], "name": c["name"], "q": c["q"]} for c in CATS],
        "rules": RULES,
        "periods": PERIODS,
        "windows": [{"id": w["id"], "name": w["name"]} for w in WINDOWS],
        "coverage": payload["coverage"],
        "topics": topics,
        "idx": {"counts": idx_counts, "total": len(base)},
        "langs": langs,
    }
    momentum_payload = {
        "trending": {p: slim_list(v) for p, v in trending.items()},
        "newstars": {w: slim_list(v) for w, v in newstars.items()},
    }
    repo_chunks = [slim_list(base[i:i + CHUNK], True) for i in range(0, len(base), CHUNK)]
    # Single-file build keeps the full payload inline (offline, no chunk fetch).
    full_slim = dict(payload)
    full_slim["repos"] = slim_list(base, True)
    full_slim["trending"] = momentum_payload["trending"]
    full_slim["newstars"] = momentum_payload["newstars"]
    full_slim["idx"] = meta_payload["idx"]
    full_slim["langs"] = langs
    data_json = json.dumps(full_slim, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    def read_src(name):
        with open(os.path.join(SRC, name), encoding="utf-8") as fh:
            return fh.read()

    tpl = read_src("index.template.html")
    # The English shell is generated from the Chinese source and the runtime
    # dictionary (see tools/build-en-template.js). Serving it directly means
    # first paint, no-JS readers and crawlers get English — not a Chinese
    # document that only becomes English after the deferred bundle executes.
    tpl_en = read_src("index.en.template.html")
    tokens = read_src("tokens.css")
    css = tokens + "\n\n" + read_src("app.css") + "\n\n" + read_src("pages.css")
    js = read_src("app.js")
    monitor = read_src("monitor.js")
    i18n = read_src("i18n.js")
    favicon = read_src("favicon.svg")
    fav_data = "data:image/svg+xml," + quote(favicon, safe="")

    def short_hash(data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        return hashlib.sha256(data).hexdigest()[:10]

    # Every immutable response is addressed by its content. An unversioned
    # app.js with max-age=31536000 left returning readers on the old bundle
    # even after a successful deployment; changing the URL makes releases
    # atomic from the browser's and the edge cache's point of view.
    css_name = "app.%s.css" % short_hash(css)
    js_name = "app.%s.js" % short_hash(js)
    monitor_name = "monitor.%s.js" % short_hash(monitor)
    i18n_name = "i18n.%s.js" % short_hash(i18n)
    with open(os.path.join(SRC, "og-image.png"), "rb") as fh:
        og_bytes = fh.read()
    og_name = "og-image.%s.png" % short_hash(og_bytes)
    json_compact = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    data_digest = hashlib.sha256()
    data_digest.update(json_compact(meta_payload).encode("utf-8"))
    data_digest.update(json_compact(momentum_payload).encode("utf-8"))
    for chunk in repo_chunks:
        data_digest.update(json_compact(chunk).encode("utf-8"))
    data_version = data_digest.hexdigest()[:12]
    data_base = "data/%s/" % data_version
    build_id = short_hash("|".join([css_name, js_name, monitor_name, i18n_name, og_name, data_version]))

    # Runtime monitor: shipped linked on the site, inlined in the single file.
    # With SITE_URL configured the site build points the monitor at the
    # same-origin Pages Function /api/errors (functions/api/errors.js, copied
    # into site/functions below). connect-src 'self' already permits it, so
    # the strict CSP stays untouched. The single-file build stays silent — it
    # runs from file:// where no origin and no endpoint exist.
    report_url = "/api/errors" if SITE_URL else ""
    monitor_cfg = '<script>window.__ERROR_REPORT_URL__="%s";</script>' % report_url
    site_monitor = monitor_cfg + '<script src="assets/%s"></script>' % monitor_name
    single_monitor = '<script>window.__ERROR_REPORT_URL__="";</script>' + "<script>\n" + monitor + "\n</script>"

    def esc(value):
        return html_lib.escape(str(value if value is not None else ""), quote=True)

    def seo_meta(include_canonical, english=False):
        """Social/search metadata. A canonical URL is emitted only for a real public origin."""
        seo_title = "Starscope · GitHub project radar" if english else SEO_TITLE
        seo_desc = ("Explore GitHub projects by category, topic, total stars and momentum. A bilingual, six-hourly radar for open-source discovery." if english else SEO_DESC)
        locale = "en_US" if english else "zh_CN"
        lines = [
            '<meta property="og:type" content="website">',
            '<meta property="og:site_name" content="Starscope">',
            '<meta property="og:locale" content="%s">' % locale,
            '<meta property="og:title" content="%s">' % esc(seo_title),
            '<meta property="og:description" content="%s">' % esc(seo_desc),
            ('<meta name="twitter:card" content="summary_large_image">' if SITE_URL
             else '<meta name="twitter:card" content="summary">'),
            '<meta name="twitter:title" content="%s">' % esc(seo_title),
            '<meta name="twitter:description" content="%s">' % esc(seo_desc),
        ]
        if include_canonical:
            lines += [
                '<meta name="starscope-build" content="%s">' % esc(build_id),
                '<meta name="starscope-data-base" content="%s">' % esc(("/" + data_base) if english else data_base),
            ]
        if SITE_URL and include_canonical:
            lines += [
                '<link rel="canonical" href="%s%s">' % (esc(SITE_URL), "/en/" if english else "/"),
                '<meta property="og:url" content="%s%s">' % (esc(SITE_URL), "/en/" if english else "/"),
                '<meta property="og:image" content="%s/assets/%s">' % (esc(SITE_URL), esc(og_name)),
                '<meta property="og:image:width" content="1200">',
                '<meta property="og:image:height" content="630">',
                '<meta property="og:image:alt" content="%s">' % ("Starscope · GitHub project radar" if english else "Starscope · GitHub 项目雷达"),
                '<meta name="twitter:image" content="%s/assets/%s">' % (esc(SITE_URL), esc(og_name)),
                '<link rel="alternate" hreflang="zh-CN" href="%s/">' % esc(SITE_URL),
                '<link rel="alternate" hreflang="en" href="%s/en/">' % esc(SITE_URL),
                '<link rel="alternate" hreflang="x-default" href="%s/en/">' % esc(SITE_URL),
            ]
        ld = {"@context": "https://schema.org", "@type": "WebSite",
              "name": "Starscope", "description": seo_desc, "inLanguage": "en" if english else "zh-CN"}
        if SITE_URL:
            ld["url"] = SITE_URL + ("/en/" if english else "/")
        lines.append('<script type="application/ld+json">'
                     + json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
                     + "</script>")
        return "\n".join(lines)

    def build_catalogue(rows, cats, generated):
        """A crawlable, JS-free page: real project names live in the HTML itself.

        The main app renders its list client-side, which leaves crawlers with an
        empty container. This page gives them (and no-JS users) real content and
        links back into the deep-linked tool.
        """
        top = sorted(rows, key=lambda r: -(r.get("s") or 0))[:100]
        body_rows = "\n".join(
            '<tr><td class="num">%d</td>'
            '<td><a href="%s" rel="noopener noreferrer">%s</a></td>'
            '<td class="num">%s</td><td>%s</td><td class="desc">%s</td></tr>'
            % (i, esc(r.get("u") or "https://github.com/" + r["n"]),
               esc(r["n"]), format(r.get("s") or 0, ","),
               esc(r.get("l") or "—"), esc((r.get("d") or "")[:150]))
            for i, r in enumerate(top, 1)
        )
        cat_links = "\n".join(
            '<li><a href="index.html?view=total&amp;cat=%s">%s</a></li>'
            % (esc(c["id"]), esc(c["name"])) for c in cats
        )
        # Cloudflare Pages 308-redirects /catalogue.html -> /catalogue, so the
        # canonical must point at the extensionless final URL.
        canonical = ('<link rel="canonical" href="%s/catalogue">' % esc(SITE_URL)) if SITE_URL else ""
        page = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GitHub 项目目录 · Starscope 静态索引</title>
<meta name="description" content="__DESC__">
<meta name="robots" content="index,follow">
__CANONICAL__
__ADSENSE__
<link rel="stylesheet" href="assets/app.css">
<link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
<style>
  body { font-family: var(--font-body); background: var(--bg); color: var(--text); }
  .wrap { max-width: 1100px; margin: 0 auto; padding: var(--space-10) var(--space-5) var(--space-20); }
  .topbar { display: flex; justify-content: space-between; align-items: center; gap: var(--space-4); flex-wrap: wrap; border-bottom: 1px solid var(--border); padding-bottom: var(--space-4); margin-bottom: var(--space-8); }
  .brand { font-weight: 700; font-size: 1.05rem; letter-spacing: -0.02em; }
  h1 { font-size: clamp(1.6rem, 3.5vw, 2.3rem); line-height: 1.2; margin: 0 0 var(--space-3); }
  h2 { font-size: 1.15rem; margin: var(--space-10) 0 var(--space-3); }
  p { color: var(--text-muted); line-height: 1.7; }
  a { color: var(--accent); }
  a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .meta { font-size: .9rem; }
  .cats { columns: 2; padding-left: var(--space-5); line-height: 1.9; }
  table { width: 100%; border-collapse: collapse; font-size: .92rem; }
  th, td { text-align: left; padding: var(--space-3) var(--space-2); border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--text-muted); font-weight: 600; font-size: .82rem; }
  .num { font-family: var(--font-mono); font-variant-numeric: tabular-nums; white-space: nowrap; width: 1%; }
  .desc { color: var(--text-muted); }
  .foot { margin-top: var(--space-12); padding-top: var(--space-6); border-top: 1px solid var(--border); font-size: .88rem; }
  @media (max-width: 600px) { .cats { columns: 1; } .desc { display: none; } }
  @media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>
</head>
<body>
<main class="wrap">
  <div class="topbar"><span class="brand">Starscope</span><a href="index.html">← 打开完整项目浏览器</a></div>
  <h1>GitHub 项目目录 · 静态索引</h1>
  <p>这一页不依赖 JavaScript，直接列出本快照中累计星标最高的 100 个项目。完整目录共收录 <strong>__TOTAL__</strong> 个项目，支持按分类、语言、星标、更新时间筛选，以及涨势、新星与标签探索视角，请<a href="index.html">回到主站</a>使用。</p>
  <p class="meta">数据快照：__TIME__（北京时间） · 星标数据以 GitHub 实时页面为准</p>

  <h2>按分类浏览</h2>
  <ul class="cats">__CATS__</ul>

  <h2>累计星标前 100</h2>
  <table>
    <thead><tr><th>#</th><th>项目</th><th>星标</th><th>语言</th><th class="desc">简介</th></tr></thead>
    <tbody>
__ROWS__
    </tbody>
  </table>

  <div class="foot">
    <p><strong>数据来源与边界：</strong>累计与新星数据来自 GitHub Search API，每类最多收录 200 条（官方单次查询上限 1000 条）；涨势数据来自 GitHub Trending 页面解析。「全部」指本快照已收录的全部项目，不是 GitHub 全量仓库。涨得快不等于质量好。</p>
    <p><strong>非官方、非隶属：</strong>Starscope 是独立第三方工具，与 GitHub, Inc. 无隶属、授权或背书关系。GitHub 是 GitHub, Inc. 的商标。详见主站<a href="index.html#legal">数据来源、边界与声明</a>。</p>
    <p><strong>隐私政策：</strong>本站使用 Google AdSense 展示广告，广告与 Cookie 的说明见<a href="privacy.html">隐私政策</a>。</p>
  </div>
</main>
</body>
</html>
"""
        return (page.replace("__DESC__", esc(SEO_DESC))
                    .replace("__CANONICAL__", canonical)
                    .replace("__ADSENSE__", ADSENSE_SNIPPET)
                    .replace("__TIME__", esc(generated))
                    .replace("__TOTAL__", str(len(rows)))
                    .replace("__ROWS__", body_rows)
                    .replace("__CATS__", cat_links))

    def page_style():
        return """<style>
  body { font-family: var(--font-body); background: var(--bg); color: var(--text); }
  .wrap { max-width: 1100px; margin: 0 auto; padding: var(--space-10) var(--space-5) var(--space-20); }
  .topbar { display: flex; justify-content: space-between; align-items: center; gap: var(--space-4); flex-wrap: wrap; border-bottom: 1px solid var(--border); padding-bottom: var(--space-4); margin-bottom: var(--space-8); }
  .brand { font-weight: 700; font-size: 1.05rem; letter-spacing: -0.02em; }
  h1 { font-size: clamp(1.6rem, 3.5vw, 2.3rem); line-height: 1.2; margin: 0 0 var(--space-3); }
  h2 { font-size: 1.15rem; margin: var(--space-10) 0 var(--space-3); }
  p { color: var(--text-muted); line-height: 1.7; }
  a { color: var(--accent); }
  a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .meta { font-size: .9rem; }
  .cats { columns: 3; padding-left: var(--space-5); line-height: 2; }
  table { width: 100%; border-collapse: collapse; font-size: .92rem; }
  th, td { text-align: left; padding: var(--space-3) var(--space-2); border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--text-muted); font-weight: 600; font-size: .82rem; }
  .num { font-family: var(--font-mono); font-variant-numeric: tabular-nums; white-space: nowrap; width: 1%; }
  .desc { color: var(--text-muted); }
  .foot { margin-top: var(--space-12); padding-top: var(--space-6); border-top: 1px solid var(--border); font-size: .88rem; }
  .lede { font-size: 1.1rem; max-width: 62ch; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: var(--space-5); }
  .card { border: 1px solid var(--border); border-radius: 12px; padding: var(--space-5); }
  @media (max-width: 600px) { .cats { columns: 1; } .desc { display: none; } }
  @media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>"""

    def build_tag_hub(topics, generated, slug_map):
        """Crawlable topic hub: real tag links, no JavaScript required."""
        items = "\n".join(
            '<li><a href="%s/">%s</a> <span class="meta">%d 个项目</span></li>'
            % (esc(slug_map[t["t"]]), esc("#" + t["t"]), t["n"])
            for t in topics
        )
        canonical = ('<link rel="canonical" href="%s/tags/">' % esc(SITE_URL)) if SITE_URL else ""
        page = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>标签索引 · Starscope GitHub 项目雷达</title>
<meta name="description" content="按 topic 标签浏览 GitHub 项目：从 star、ai、tool 等标签出发，查看每个标签下的项目清单与涨势。">
<meta name="robots" content="index,follow">
__CANONICAL__
__ADSENSE__
<link rel="stylesheet" href="../assets/app.css">
<link rel="icon" type="image/svg+xml" href="../assets/favicon.svg">
__STYLE__
</head>
<body>
<main class="wrap">
  <div class="topbar"><span class="brand">Starscope</span><a href="../index.html">← 打开完整项目浏览器</a></div>
  <h1>标签索引</h1>
  <p class="lede">每个标签页都直接列出快照中带该 topic 的项目与星标数，不需要 JavaScript。点标签进入静态清单，或用主站的标签探索实时向 GitHub 查询目录之外的项目。</p>
  <p class="meta">数据快照：__TIME__（北京时间） · 星标数据以 GitHub 实时页面为准</p>
  <h2>全部标签（按收录项目数）</h2>
  <ul class="cats">__ITEMS__</ul>
  <div class="foot"><p><strong>边界：</strong>这里只统计本站快照已收录的项目，不是 GitHub 全量仓库；「全部」指已收录项目。</p></div>
</main>
</body>
</html>
"""
        return (page.replace("__CANONICAL__", canonical)
                    .replace("__ADSENSE__", ADSENSE_SNIPPET)
                    .replace("__STYLE__", page_style())
                    .replace("__TIME__", esc(generated))
                    .replace("__ITEMS__", items))

    def build_tag_page(topic, rows, generated, canonical_path):
        """One static, indexable page per popular topic."""
        top = sorted(rows, key=lambda r: -(r.get("s") or 0))[:30]
        body_rows = "\n".join(
            '<tr><td class="num">%d</td>'
            '<td><a href="%s" rel="noopener noreferrer">%s</a></td>'
            '<td class="num">%s</td><td>%s</td><td class="desc">%s</td></tr>'
            % (i, esc(r.get("u") or "https://github.com/" + r["n"]),
               esc(r["n"]), format(r.get("s") or 0, ","),
               esc(r.get("l") or "—"), esc((r.get("d") or "")[:150]))
            for i, r in enumerate(top, 1)
        )
        canonical = ('<link rel="canonical" href="%s%s">' % (esc(SITE_URL), esc(canonical_path))) if SITE_URL else ""
        live = "index.html?view=tags&amp;tag=" + quote(topic, safe="")
        page = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>#__TOPIC__ GitHub 项目 · Starscope</title>
<meta name="description" content="Starscope 收录的 __TOPIC__ 标签 GitHub 项目，按累计星标从高到低列出前 30 个，并附涨势与标签探索入口。">
<meta name="robots" content="index,follow">
__CANONICAL__
__ADSENSE__
<link rel="stylesheet" href="../../assets/app.css">
<link rel="icon" type="image/svg+xml" href="../../assets/favicon.svg">
__STYLE__
</head>
<body>
<main class="wrap">
  <div class="topbar"><span class="brand">Starscope</span><a href="../../index.html">← 打开完整项目浏览器</a></div>
  <h1>#__TOPIC__ 项目</h1>
  <p class="lede">本页列出快照中带 <code>__TOPIC__</code> 标签、累计星标最高的 30 个项目。__TOTAL__ 个已收录项目带这个标签；想看实时结果（包括本站未收录的项目），请用<a href="../../__LIVE__">主站的标签探索</a>。</p>
  <p class="meta">数据快照：__TIME__（北京时间） · 星标数据以 GitHub 实时页面为准</p>
  <table>
    <thead><tr><th>#</th><th>项目</th><th>星标</th><th>语言</th><th class="desc">简介</th></tr></thead>
    <tbody>__ROWS__</tbody>
  </table>
  <div class="foot"><p><strong>边界：</strong>这里只统计本站快照已收录的项目，不是 GitHub 全量仓库；涨得快不等于质量好。</p>
  <p><a href="../index.html">← 返回标签索引</a> · <a href="../../catalogue">累计目录</a></p></div>
</main>
</body>
</html>
"""
        return (page.replace("__TOPIC__", esc(topic))
                    .replace("__TOTAL__", str(len(rows)))
                    .replace("__LIVE__", live)
                    .replace("__CANONICAL__", canonical)
                    .replace("__ADSENSE__", ADSENSE_SNIPPET)
                    .replace("__STYLE__", page_style())
                    .replace("__TIME__", esc(generated))
                    .replace("__ROWS__", body_rows))

    def build_english(generated):
        """A crawlable English landing page; the app itself stays runtime-i18n."""
        canonical = ('<link rel="canonical" href="%s/en/">' % esc(SITE_URL)) if SITE_URL else ""
        alt = ""
        image = ""
        if SITE_URL:
            alt = ("\n".join([
                '<link rel="alternate" hreflang="en" href="%s/en/">' % esc(SITE_URL),
                '<link rel="alternate" hreflang="zh-CN" href="%s/">' % esc(SITE_URL),
                '<link rel="alternate" hreflang="x-default" href="%s/">' % esc(SITE_URL),
                '<meta property="og:url" content="%s/en/">' % esc(SITE_URL),
                '<meta property="og:locale" content="en_US">',
                '<meta property="og:image" content="%s/assets/og-image.png">' % esc(SITE_URL),
            ]))
            image = ""
        page = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Starscope · GitHub project radar</title>
<meta name="description" content="Browse GitHub projects by category and topic, with complete star rankings, momentum windows and a live topic graph. No login required.">
<meta name="robots" content="index,follow">
__CANONICAL__
__ALT__
__ADSENSE__
<link rel="stylesheet" href="../assets/app.css">
<link rel="icon" type="image/svg+xml" href="../assets/favicon.svg">
__STYLE__
</head>
<body>
<main class="wrap">
  <div class="topbar"><span class="brand">Starscope</span><a href="../index.html?lang=en">中文版 / Chinese version →</a></div>
  <h1>Don't let good projects hide in old rankings.</h1>
  <p class="lede">Starscope is an independent GitHub discovery tool. Browse every recorded project from highest to lowest score — no top-N truncation — and see what is actually growing right now.</p>
  <p class="meta">Snapshot: __TIME__ (Beijing time) · Star counts follow GitHub's live pages</p>
  <div class="grid">
    <section class="card"><h2>Stock</h2><p>Cumulative stars from GitHub Search API, grouped by category, up to 200 results per category. Good for mature infrastructure — older projects have a head start.</p></section>
    <section class="card"><h2>Flow</h2><p>Daily, weekly and monthly star deltas merged from 16 GitHub Trending pages, ranked by real gained stars and backed by our own daily snapshots when available.</p></section>
    <section class="card"><h2>Graph</h2><p>Start from any topic, query other repositories under that tag, then follow related topics to find projects outside our snapshot.</p></section>
  </div>
  <h2>Start exploring</h2>
  <p><a href="../index.html?lang=en">Open the full browser in English</a> · <a href="../catalogue">Static project catalogue</a> · <a href="../tags/">Topic index</a></p>
  <div class="foot"><p><strong>Scope:</strong> "All" means every project in our snapshot, not all GitHub repositories. Trending data is only the head slice of GitHub Trending; fast growth does not guarantee quality.</p>
  <p><strong>Independent:</strong> Starscope is not affiliated with or endorsed by GitHub, Inc. GitHub is a trademark of GitHub, Inc.</p></div>
</main>
</body>
</html>
"""
        return (page.replace("__CANONICAL__", canonical)
                    .replace("__ALT__", alt)
                    .replace("__ADSENSE__", ADSENSE_SNIPPET)
                    .replace("__STYLE__", page_style())
                    .replace("__TIME__", esc(generated)))

    def build_rss(issues, generated, english=False):
        """One feed item per frozen weekly issue, linking to its own on-site
        report. Rebuilding the home page never re-dates old issues."""
        if not SITE_URL:
            return ""
        root = SITE_URL.rstrip("/")
        entries, latest = [], ""
        for issue in issues:
            public = sc.weekly_public(issue)
            if not public["items"]:
                continue
            iso = issue["issue"]
            link = "%s%s/weekly/%s/" % (root, "/en" if english else "", iso)
            pub = format_datetime(datetime.fromisoformat(issue["published_at"]))
            latest = max(latest, pub)
            entries += [
                "    <item>",
                "      <title>%s</title>" % esc((sce.issue_title(iso) if english else issue.get("title")) or "Starscope Weekly"),
                "      <link>%s</link>" % esc(link),
                '      <guid isPermaLink="true">%s</guid>' % esc(link),
                "      <description>%s</description>" % esc((issue.get("summary_en") if english else issue.get("summary")) or (issue.get("title") if english else "") or ""),
                "      <pubDate>%s</pubDate>" % pub,
                "      <category>%s</category>" % ("GitHub Weekly" if english else "GitHub 周报"),
                "    </item>",
            ]
        return "\n".join([
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
            "  <channel>",
            "    <title>%s</title>" % ("Starscope Weekly · Open-source momentum" if english else "Starscope · 每周涨势观察"),
            "    <link>%s/weekly/</link>" % esc(root + ("/en" if english else "")),
            "    <description>%s</description>" % esc("A weekly snapshot of the open-source projects gaining attention on GitHub, with reported gains, original descriptions and editorial notes." if english else "每周一期：从 GitHub 周增星标信号里，挑出值得开发者进一步了解的开源项目。"),
            "    <language>%s</language>" % ("en" if english else "zh-CN"),
            "    <ttl>360</ttl>",
            "    <lastBuildDate>%s</lastBuildDate>" % (latest or format_datetime(datetime.fromisoformat(generated))),
            '    <atom:link href="%s/rss.xml" rel="self" type="application/rss+xml"/>' % esc(root + ("/en" if english else "")),
        ] + entries + ["  </channel>", "</rss>"]) + "\n"

    def fill(style_block, data_block, app_block, icon_block, seo, monitor_block, rss_link="", adsense_block="", english=False):
        return ((tpl_en if english else tpl).replace("__STYLE_BLOCK__", style_block)
                   .replace("__DATA_BLOCK__", data_block)
                   .replace("__APP_SCRIPT__", app_block)
                   .replace("__FAVICON_BLOCK__", icon_block)
                   .replace("__SEO_BLOCK__", seo)
                   .replace("__MONITOR_BLOCK__", monitor_block)
                   .replace("__ADSENSE_BLOCK__", adsense_block)
                   .replace("__RSS_LINK__", rss_link)
                   .replace("__TIME__", now))

    # 1) Standalone tool site. Every generated directory is rebuilt from
    # scratch so an interrupted build can never leave a half-old asset set.
    sc.OG_IMAGE_NAME = og_name
    for sub in ("assets", "data"):
        sub_dir = os.path.join(SITE, sub)
        if os.path.isdir(sub_dir):
            shutil.rmtree(sub_dir)
        os.makedirs(sub_dir)
    with open(os.path.join(SITE, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")
    rss_link = ('<li data-i18n="footer.rss"><a href="rss.xml" target="_blank" rel="noopener">RSS 订阅 · 每周涨势观察</a></li>'
                if SITE_URL else "")
    rss_link_en = ('<li data-i18n="footer.rss"><a href="/en/rss.xml" target="_blank" rel="noopener">RSS feed · weekly momentum watch</a></li>'
                   if SITE_URL else "")
    def app_fill(english=False):
        prefix = "/" if english else ""
        data_prefix = "/" + data_base if english else data_base
        return fill(
            '<link rel="stylesheet" href="/assets/%s">' % css_name,
            '<script defer src="%ssnapshot.js"></script>' % data_prefix
            + '<script defer src="%smomentum.js"></script>' % data_prefix
            + '<script defer src="%srepos-0.js"></script>' % data_prefix,
            '<script defer src="%sassets/%s"></script>' % (prefix, i18n_name)
            + '<script defer src="%sassets/%s"></script>' % (prefix, js_name),
            '<link rel="icon" href="%sfavicon.ico" sizes="any">' % prefix
            + '<link rel="icon" type="image/svg+xml" href="%sassets/favicon.svg">' % prefix,
            seo_meta(True, english=english),
            site_monitor.replace('src="assets/', 'src="%sassets/' % prefix),
            rss_link_en if english else rss_link,
            adsense_block=ADSENSE_SNIPPET,
            english=english,
        )

    # `/` is the fixed Chinese root; `/en/` is the fixed English root. The
    # edge worker chooses between them by country / saved preference. Neither
    # document lets an old localStorage value override its served language.
    site_index = app_fill(False).replace(
        '<html lang="zh-CN" data-theme="dark">',
        '<html lang="zh-CN" data-theme="dark" data-locale="zh">', 1)
    # The English edition is the same application hydrated over an English
    # static shell, with English document metadata and canonical URL.
    site_index_en = app_fill(True)
    en_title = "Starscope · GitHub project radar"
    en_desc = "Explore GitHub projects by category, topic, total stars and momentum. A bilingual, six-hourly radar for open-source discovery."
    site_index_en = re.sub(r"<html\b[^>]*>", '<html lang="en" data-theme="dark" data-locale="en">', site_index_en, count=1)
    site_index_en = site_index_en.replace("<title>%s</title>" % html_lib.escape(SEO_TITLE), "<title>%s</title>" % html_lib.escape(en_title))
    site_index_en = site_index_en.replace('content="%s"' % html_lib.escape(SEO_DESC, quote=True), 'content="%s"' % html_lib.escape(en_desc, quote=True))
    site_index_en = site_index_en.replace('href="rss.xml"', 'href="/en/rss.xml"')
    # Real first-paint values for no-JS readers and crawlers. The app
    # replaces these same nodes with identical snapshot-derived values.
    daily_gains = [r.get("gain") or 0 for r in trending.get("daily", [])[:24]]
    peak_gain = max(daily_gains + [1])
    initial_values = {
        "heroPeak": "峰值 +%s / 今日" % format(peak_gain, ","),
        "kpiRepos": format(len(base), ","),
        "kpiTrending": format(sum(len(v) for v in trending.values()), ","),
        "kpiTopics": format(len(topics), ","),
        "kpiCats": format(len([c for c in payload["cats"] if c.get("id") != "all"]), ","),
        "caveatCount": format(len(base), ","),
    }
    for element_id, text in initial_values.items():
        pattern = r'(id="%s">)—(<)' % re.escape(element_id)
        site_index = re.sub(pattern, lambda m, value=text: m.group(1) + value + m.group(2), site_index)
        en_text = ("Peak +%s today" % format(peak_gain, ",")) if element_id == "heroPeak" else text
        site_index_en = re.sub(pattern, lambda m, value=en_text: m.group(1) + value + m.group(2), site_index_en)
    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(site_index)

    curation = sc.load_curation(HERE)
    now_dt = datetime.now(timezone(timedelta(hours=8)))
    site_kw = dict(css_href="/assets/%s" % css_name, site_url=SITE_URL,
                   adsense=ADSENSE_SNIPPET, curation=curation)
    en_dir = os.path.join(SITE, "en")
    if os.path.isdir(en_dir):
        shutil.rmtree(en_dir)
    os.makedirs(en_dir)
    with open(os.path.join(en_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(site_index_en)

    # --- Weekly reports. The first build of an ISO week freezes one digest;
    # later builds re-render that same digest under the same URL. Never
    # regenerate an existing issue from newer numbers.
    weekly_dir = os.path.join(HERE, "weekly")
    os.makedirs(weekly_dir, exist_ok=True)
    issue_id, _week_num = sc.week_identifier(now_dt)
    issue_file = os.path.join(weekly_dir, issue_id + ".json")
    if not os.path.exists(issue_file):
        digest = sc.make_weekly_digest(trending.get("weekly", []), now,
                                        now_dt.replace(microsecond=0).isoformat(),
                                        limit=20, sample_size=len(trending.get("weekly", [])))
        with open(issue_file, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(digest, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("  weekly: froze %s (%d items)" % (issue_id, len(digest["items"])), flush=True)
    issues = []
    for fn in sorted(os.listdir(weekly_dir)):
        if re.fullmatch(r"\d{4}-W\d{2}\.json", fn):
            item = sc.load_json(os.path.join(weekly_dir, fn), None)
            if item and item.get("items"):
                issues.append(item)
    if not issues:
        raise SystemExit("No published weekly issue available; refusing to build.")
    issues.sort(key=lambda d: d.get("published_at", ""), reverse=True)
    weekly_dir_out = os.path.join(SITE, "weekly")
    if os.path.isdir(weekly_dir_out):
        shutil.rmtree(weekly_dir_out)
    os.makedirs(weekly_dir_out)
    weekly_urls = [("/weekly/", "weekly", "0.8")]
    en_weekly_dir = os.path.join(en_dir, "weekly")
    os.makedirs(en_weekly_dir)
    en_weekly_urls = [("/en/weekly/", "weekly", "0.8")]
    for digest in issues:
        iso = digest["issue"]
        page_dir = os.path.join(weekly_dir_out, iso)
        os.makedirs(page_dir, exist_ok=True)
        public = sc.weekly_public(digest)
        if not public["items"]:
            continue
        with open(os.path.join(page_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(sc.render_weekly(digest, **site_kw))
        weekly_urls.append(("/weekly/%s/" % iso, "never", "0.7"))
        en_page_dir = os.path.join(en_weekly_dir, iso)
        os.makedirs(en_page_dir, exist_ok=True)
        with open(os.path.join(en_page_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(sce.render_weekly(digest, **site_kw))
        en_weekly_urls.append(("/en/weekly/%s/" % iso, "never", "0.7"))
    with open(os.path.join(weekly_dir_out, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sc.render_weekly_index(issues, **site_kw))
    with open(os.path.join(en_weekly_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sce.render_weekly_index(issues, **site_kw))

    # --- Static Top-100 directory, topic hub/pages and a real English page.
    with open(os.path.join(SITE, "catalogue.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sc.render_catalogue(sorted(base, key=lambda r: -(r.get("s") or 0))[:100],
                                     payload["cats"], now, updated=now_dt.isoformat(timespec="seconds"), **site_kw))
    # Like the Chinese catalogue, this is a .html leaf so Pages serves the
    # canonical /en/catalogue URL directly rather than 308-redirecting to a
    # directory URL with a trailing slash.
    with open(os.path.join(en_dir, "catalogue.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sce.render_catalogue(sorted(base, key=lambda r: -(r.get("s") or 0))[:100],
                                     payload["cats"], now, updated=now_dt.isoformat(timespec="seconds"), **site_kw))
    top_topics = list(topics[:40])
    # Curated guides must not be orphaned from the topic graph. If a guide's
    # tags do not overlap the 40 largest topics, add its strongest matching
    # topic so readers can move both ways: topic -> guide and guide -> topic.
    covered_topic = {item["t"].lower() for item in top_topics}
    topic_rank = {str(item["t"]).lower(): i for i, item in enumerate(topics)}
    by_lower = {r["n"].lower(): r for r in base}
    for guide_name in curation["projects"]:
        guide_repo = by_lower.get(guide_name)
        if not guide_repo:
            continue
        guide_tags = {str(t).lower() for t in (guide_repo.get("t") or [])}
        if guide_tags & covered_topic:
            continue
        candidates = [topic_rank[t] for t in guide_tags if t in topic_rank]
        if candidates:
            extra = topics[min(candidates)]
            top_topics.append(extra)
            covered_topic.add(extra["t"].lower())
    tag_dir = os.path.join(SITE, "tags")
    if os.path.isdir(tag_dir):
        shutil.rmtree(tag_dir)
    os.makedirs(tag_dir)
    en_tag_dir = os.path.join(en_dir, "tags")
    os.makedirs(en_tag_dir)
    topic_slugs, used_slugs, tag_urls = {}, set(), []
    en_tag_urls = []
    for item in top_topics:
        topic = item["t"]
        slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") or "topic"
        if slug in used_slugs:
            continue
        used_slugs.add(slug)
        topic_slugs[topic] = slug
    topic_lower = {t.lower(): (t, s) for t, s in topic_slugs.items()}
    with open(os.path.join(tag_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sc.render_tag_hub([(item["t"], item["n"], topic_slugs[item["t"]])
                                    for item in top_topics if item["t"] in topic_slugs],
                                   now, topic_slugs=topic_slugs, **site_kw))
    with open(os.path.join(en_tag_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sce.render_tag_hub([(item["t"], item["n"], topic_slugs[item["t"]])
                                    for item in top_topics if item["t"] in topic_slugs],
                                   now, topic_slugs=topic_slugs, **site_kw))
    for topic, slug in topic_slugs.items():
        needle = topic.lower()
        rows = [r for r in base if needle in [str(t).lower() for t in (r.get("t") or [])]]
        if not rows:
            continue
        page_dir = os.path.join(tag_dir, slug)
        os.makedirs(page_dir, exist_ok=True)
        overlap = Counter()
        for r in rows:
            for tt in set(str(t).lower() for t in (r.get("t") or [])):
                if tt != needle and tt in topic_lower:
                    overlap[topic_lower[tt][0]] += 1
        related = [(name, count, topic_slugs[name]) for name, count in overlap.most_common(6)]
        with open(os.path.join(page_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(sc.render_tag_page(topic, rows, now, slug=slug, related=related,
                                         total=len(rows), **site_kw))
        tag_urls.append(("/tags/%s/" % slug, "weekly", "0.6"))
        en_page_dir = os.path.join(en_tag_dir, slug)
        os.makedirs(en_page_dir, exist_ok=True)
        with open(os.path.join(en_page_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(sce.render_tag_page(topic, rows, now, slug=slug, related=related,
                                         total=len(rows), **site_kw))
        en_tag_urls.append(("/en/tags/%s/" % slug, "weekly", "0.6"))
    en_stats = {"projects": len(base), "stars": sum(r.get("s") or 0 for r in base), "tags": len(topics)}
    os.makedirs(os.path.join(en_dir, "about"), exist_ok=True)
    with open(os.path.join(en_dir, "about", "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sce.render_about({"stats": en_stats}, generated=now, **site_kw))

    # --- Curated Chinese project guides. Only projects with an editor-written
    # summary are published: no auto-translated thin pages for the other 2000.
    project_dir = os.path.join(SITE, "p")
    if os.path.isdir(project_dir):
        shutil.rmtree(project_dir)
    project_urls = []
    for name_lower, note in curation["projects"].items():
        if not str((note or {}).get("summary", "")).strip():
            continue
        repo = by_lower.get(name_lower)
        if not repo:
            print("  curation: skipped %s (not in screened snapshot)" % name_lower, flush=True)
            continue
        name = repo["n"]
        signals = []
        signals_en = []
        period_en = {"daily": ("Today’s momentum", "today"), "weekly": ("This week’s momentum", "this week"), "monthly": ("This month’s momentum", "this month")}
        for period in PERIODS:
            hit = next((r for r in trending.get(period["id"], []) if r["n"] == name), None)
            if hit and hit.get("gain") is not None:
                ratio_txt = (" · 约为当前星标 %.2f%%" % hit["ratio"]) if hit.get("ratio") is not None else ""
                signals.append((period["name"], "+%s 星%s" % (format(hit["gain"], ","), ratio_txt)))
                en_label, en_when = period_en.get(period["id"], (period["name"], ""))
                en_ratio = (" · ≈ %.2f%% of current stars" % hit["ratio"]) if hit.get("ratio") is not None else ""
                signals_en.append((en_label, "+%s stars %s%s" % (format(hit["gain"], ","), en_when, en_ratio)))
        if isinstance(repo.get("n30"), int):
            signals.append(("近 30 天净增（Starscope 历史差分）", "%+d 星" % repo["n30"]))
            signals_en.append(("Net change over 30 days (Starscope history diff)", "%+d stars" % repo["n30"]))
        my_tags = set(str(t).lower() for t in (repo.get("t") or []))
        my_cats = set(repo.get("cats") or [])
        scored = []
        for other in base:
            if other["n"] == name:
                continue
            other_tags = set(str(t).lower() for t in (other.get("t") or []))
            shared = len(my_tags & other_tags)
            if not shared:
                continue
            score = shared * 3 + len(my_cats & set(other.get("cats") or []))
            scored.append((score, other.get("s") or 0, other))
        scored.sort(key=lambda z: (z[0], z[1]), reverse=True)
        related = [z[2] for z in scored[:3]]
        topic_links = [topic_lower[t][1] for t in my_tags if t in topic_lower]
        # topic_links pairs are (repo-tag, slug), renderer looks up by visible tag.
        visible_links = [(next((str(x) for x in (repo.get("t") or []) if str(x).lower() == t), t), slug)
                         for t in my_tags if t in topic_lower for slug in [topic_lower[t][1]]]
        page_html = sc.render_project(repo, note, signals=signals, related=related,
                                      generated=now, topic_links=visible_links,
                                      modified=now_dt.isoformat(timespec="seconds"), **site_kw)
        page_path = sc.project_path(name)
        # project_path already includes the /p/ prefix; SITE is its root.
        page_dir = os.path.join(SITE, *[part for part in page_path.strip("/").split("/")])
        os.makedirs(page_dir, exist_ok=True)
        with open(os.path.join(page_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(page_html)
        project_urls.append((page_path, "weekly", "0.7"))
        en_project_dir = os.path.join(en_dir, *[part for part in page_path.strip("/").split("/")])
        os.makedirs(en_project_dir, exist_ok=True)
        with open(os.path.join(en_project_dir, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(sce.render_project(repo, note, signals=signals_en, related=related,
                                        generated=now, topic_links=visible_links,
                                        modified=now_dt.isoformat(timespec="seconds"), **site_kw))
        project_urls.append(("/en" + page_path, "weekly", "0.7"))
    shutil.copyfile(os.path.join(SRC, "og-image.png"), os.path.join(SITE, "assets", og_name))
    # Without a 404.html, Cloudflare Pages falls back to SPA behaviour and
    # answers unknown URLs with 200 + the homepage (a soft 404). Shipping one
    # makes Pages return a real 404 status for those URLs.
    not_found = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>页面不存在 · Starscope</title>
<link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
<style>
:root{color-scheme:dark light}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;
 background:#0d1117;color:#e6edf3;font:16px/1.7 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:520px;text-align:center}
.code{font:700 4rem/1 ui-monospace,SFMono-Regular,monospace;color:#58a6ff;margin:0 0 16px}
h1{font-size:1.5rem;margin:0 0 12px}
p{color:#8b949e;margin:0 0 28px}
a{display:inline-block;padding:10px 20px;border-radius:8px;background:#58a6ff;color:#0d1117;
 font-weight:600;text-decoration:none}
a:hover{background:#79c0ff}
a:focus-visible{outline:2px solid #79c0ff;outline-offset:3px}
@media (prefers-color-scheme:light){body{background:#fafafb;color:#111827}p{color:#6b7280}
 a{background:#2563eb;color:#fff}a:hover{background:#1d4ed8}}
</style>
</head>
<body>
<main>
<p class="code">404</p>
<h1>这个页面不存在</h1>
<p>链接可能已失效，或地址拼写有误。回到首页继续浏览 GitHub 项目目录。</p>
<a href="/">返回 Starscope 首页 →</a>
</main>
</body>
</html>
"""
    with open(os.path.join(SITE, "404.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sc.render_404(css_href="/assets/%s" % css_name, adsense=ADSENSE_SNIPPET))

    # Static privacy policy: AdSense review expects cookie/ad disclosures on a
    # page that is reachable from the site. Linked from the footer on the
    # interactive and catalogue pages; bilingual so both UI languages are served.
    privacy_canonical = ('<link rel="canonical" href="%s/privacy">' % esc(SITE_URL)) if SITE_URL else ""
    privacy = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>隐私政策 · Starscope</title>
<meta name="description" content="Starscope 隐私政策：本地存储、故障诊断、标签查询、Cloudflare 托管日志与 Google AdSense 广告 Cookie 说明。">
<meta name="robots" content="index,follow">
__PRIVACY_CANONICAL__
<link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
<style>
:root{color-scheme:dark light}
body{margin:0;background:#0d1117;color:#e6edf3;font:16px/1.8 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:780px;margin:0 auto;padding:32px 20px 56px}
.topbar{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;border-bottom:1px solid #30363d;padding-bottom:16px;margin-bottom:28px}
.brand{font-weight:700}
h1{font-size:1.9rem;line-height:1.25;margin:0 0 8px}
h2{font-size:1.25rem;margin:2rem 0 .6rem}
h3{font-size:1.05rem;margin:1.4rem 0 .4rem}
p,li{color:#c9d1d9}
a{color:#58a6ff}
.meta{color:#8b949e;font-size:.92rem}
.code{font-family:ui-monospace,SFMono-Regular,monospace}
hr{border:0;border-top:1px solid #30363d;margin:2.4rem 0}
.en{border-top:1px solid #30363d;margin-top:2.4rem;padding-top:.8rem}
ul{padding-left:1.4rem}
@media (prefers-color-scheme:light){body{background:#fafafb;color:#111827}p,li{color:#374151}a{color:#2563eb}.topbar,hr,.en{border-color:#e5e7eb}.meta{color:#6b7280}}
</style>
</head>
<body>
<main>
  <div class="topbar"><span class="brand">Starscope</span><a href="/">← 返回 Starscope 首页</a></div>
  <h1>隐私政策</h1>
  <p class="meta">更新日期：2026 年 12 月 22 日 · 适用网站：<a href="https://starscope.top/">starscope.top</a></p>

  <h2>概述</h2>
  <p>Starscope（下称“本站”或“我们”）是一个独立的 GitHub 项目发现工具，与 GitHub, Inc. 无隶属、授权或背书关系。本政策说明你访问本站时，我们如何处理与你有关的信息，以及你可以如何控制这些信息。</p>

  <h2>我们收集和使用的信息</h2>
  <p><strong>本地存储。</strong>本站没有账号体系。主题、界面语言与收藏列表只保存在你浏览器的 localStorage 中，不会发送到本站服务器。</p>
  <p><strong>故障诊断。</strong>当页面发生脚本异常或数据分块加载失败时，本站会把错误类型、错误消息、页面路径、当前视角与浏览器标识（User-Agent）发送到本站同源的 <span class="code">/api/errors</span>，仅用于排查故障。这些请求不包含 Cookie、访问凭据或账号信息；单文件离线版不启用该上报。</p>
  <p><strong>匿名使用统计。</strong>为了了解哪些内容被实际使用，交互式雷达会在你点击 GitHub 项目链接或站内 RSS 订阅链接时，向本站同源的 <span class="code">/api/events</span> 发送一个事件名称（“GitHub 外链点击”或“RSS 链接点击”）。服务端只按 UTC 日期累加这两类点击次数，保留 35 天；不存储 Cookie、访问凭据、账号信息、IP 地址、页面路径、来源页或浏览器标识。单文件离线版不发送此类统计。</p>
  <p><strong>标签探索。</strong>标签探索由你的浏览器直接向 GitHub 公开 API 发起匿名请求，本站不接收、不存储这些请求的内容或凭据。GitHub 可能按其自身隐私政策处理这些请求。</p>
  <p><strong>服务日志。</strong>本站托管在 Cloudflare Pages。Cloudflare 及本站可能记录访问日志（例如 IP 地址、浏览器标识、访问时间、请求网址与来源页），用于安全防护、故障排查和流量统计。</p>

  <h2>广告与第三方 Cookie</h2>
  <p>本站使用 Google AdSense 展示广告。Google 及其合作伙伴作为第三方广告供应商，可能使用 Cookie 或类似技术，根据你过去访问本站和／或其他网站的情况来展示广告。</p>
  <ul>
    <li>了解 Google 如何使用来自使用其服务的网站或应用的信息：<a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">policies.google.com/technologies/partner-sites</a></li>
    <li>停用个性化广告：<a href="https://www.google.com/settings/ads" target="_blank" rel="noopener">Google 广告设置</a> 或 <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info/choices</a></li>
    <li>Google 隐私权政策：<a href="https://policies.google.com/privacy" target="_blank" rel="noopener">policies.google.com/privacy</a></li>
  </ul>
  <p>你可以通过浏览器设置管理或删除 Cookie，并在支持的浏览器中使用“拒绝跟踪”偏好。部分广告供应商还可能使用其他第三方 Cookie；停用 Cookie 后，你仍可能看到非个性化广告。</p>

  <h2>第三方链接</h2>
  <p>本站列出的项目会链接到 GitHub 及其他外部网站。这些网站的信息处理规则由其各自的隐私政策规定，本站无法控制。</p>

  <h2>未成年人</h2>
  <p>本站是面向开发者的开源项目发现工具，不面向未满 14 周岁的儿童，也不会故意收集儿童的个人信息。</p>

  <h2>你的选择与联系方式</h2>
  <p>你可以随时清除浏览器的本地存储与 Cookie，也可以通过上述 Google 广告设置控制个性化广告。如对本站的隐私处理有疑问，或希望了解、删除与故障上报有关的记录，请通过 GitHub 仓库提交 issue：<a href="https://github.com/baishan-35/starscope/issues" target="_blank" rel="noopener">github.com/baishan-35/starscope/issues</a>。</p>

  <h2>政策更新</h2>
  <p>我们可能不时更新本政策。更新后的版本会发布在本页面，并标注更新日期。</p>

  <div class="en" lang="en">
    <h2>Privacy Policy (English)</h2>
    <p>Last updated: December 22, 2026. This policy explains how Starscope (starscope.top) handles information when you visit. Starscope is an independent GitHub project discovery tool and is not affiliated with, authorized by, or endorsed by GitHub, Inc.</p>
    <h3>Information we process</h3>
    <p><strong>Local storage.</strong> We have no accounts. Your theme, interface language and favourites stay in your browser's localStorage and are not sent to our servers.</p>
    <p><strong>Diagnostics.</strong> If a script error or data-chunk failure occurs, the error type, message, page path, active view and browser user-agent are sent to this site's same-origin /api/errors endpoint solely to diagnose faults; no cookies, credentials or account data are included. The offline single-file build disables reporting.</p>
    <p><strong>Aggregate usage signals.</strong> To learn which content is actually used, the interactive radar sends one event name ("GitHub outbound click" or "RSS link click") to this site's same-origin /api/events endpoint when you click a GitHub project link or the on-site RSS subscription link. The server only increments those two click totals by UTC date and keeps them for 35 days; it does not store cookies, credentials, accounts, IP addresses, page paths, referrers or browser identifiers for this purpose. The offline single-file build sends no such signals.</p>
    <p><strong>Tag exploration.</strong> Tag exploration sends anonymous requests straight from your browser to the public GitHub API. We do not receive or store those requests or any credentials; GitHub may process them under its own privacy policy.</p>
    <p><strong>Hosting logs.</strong> This site is hosted on Cloudflare Pages. Cloudflare and we may keep access logs (such as IP address, user-agent, time, requested URL and referrer) for security, troubleshooting and traffic statistics.</p>
    <h3>Advertising and third-party cookies</h3>
    <p>We use Google AdSense to display ads. Google and its partners, as third-party advertising vendors, may use cookies or similar technologies to serve ads based on your prior visits to this site and/or other websites. Learn <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">how Google uses information from sites that use its services</a>. You can opt out of personalised advertising in <a href="https://www.google.com/settings/ads" target="_blank" rel="noopener">Google Ads Settings</a> or at <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info/choices</a>. See Google's <a href="https://policies.google.com/privacy" target="_blank" rel="noopener">Privacy Policy</a>. You can manage or delete cookies through your browser settings; ads may still be shown, non-personalised, after you opt out.</p>
    <h3>Third-party links, children, your choices and contact</h3>
    <p>Project links point to GitHub and other external sites whose privacy practices are governed by their own policies. This site is a developer tool not directed to children under 14 and does not knowingly collect their personal information. You can clear local storage and cookies at any time or control personalised ads via the links above. For questions about this policy or data from error reports, open an issue at <a href="https://github.com/baishan-35/starscope/issues" target="_blank" rel="noopener">github.com/baishan-35/starscope/issues</a>. We may update this policy; the updated version will appear on this page with a new date.</p>
  </div>
</main>
</body>
</html>
"""
    privacy = privacy.replace("__PRIVACY_CANONICAL__", privacy_canonical)
    with open(os.path.join(SITE, "privacy.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(privacy)
    with open(os.path.join(en_dir, "privacy.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sce.render_privacy(css_href="/assets/%s" % css_name, site_url=SITE_URL))

    # ads.txt authorizes the AdSense publisher for this domain.
    with open(os.path.join(SITE, "ads.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("google.com, %s, DIRECT, f08c47fec0942fa0\n" % ADSENSE_PUB_ID)

    # Only HTML pages and the API invoke Pages Functions. The HTML routes go
    # through functions/_middleware.js, which adds a per-request nonce CSP for
    # AdSense; static assets stay on the CDN without a Function invocation.
    # Pages rejects a splat rule that also matches an explicit rule in the
    # same list (for example both /tags/* and /tags/index.html). Keep only
    # the non-overlapping forms; the splat already covers directory indexes.
    routes = {
        "version": 1,
        "include": ["/", "/index.html", "/catalogue", "/catalogue.html",
                    "/privacy", "/privacy.html", "/en", "/en/*",
                    "/tags", "/tags/*", "/api/*",
                    "/weekly", "/weekly/*", "/p/*"],
        # Content-addressed bundles never need a Function invocation.
        "exclude": ["/assets/*", "/data/*", "/favicon.ico", "/og-image.png",
                    "/rss.xml", "/robots.txt", "/sitemap.xml"],
    }
    with open(os.path.join(SITE, "_routes.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(routes, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    rss_xml = build_rss(issues, now)
    if rss_xml:
        with open(os.path.join(SITE, "rss.xml"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(rss_xml)
        rss_en = build_rss(issues, now, english=True)
        os.makedirs(en_dir, exist_ok=True)
        with open(os.path.join(en_dir, "rss.xml"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(rss_en)
    else:
        stale = os.path.join(SITE, "rss.xml")
        if os.path.exists(stale):
            os.remove(stale)   # never ship an rss pointing at a stale origin
    robots = "User-agent: *\nAllow: /\nDisallow: /api/\n"
    if SITE_URL:
        robots += "Sitemap: %s/sitemap.xml\n" % SITE_URL
        today = now_dt.strftime("%Y-%m-%d")
        urls = [("/", "daily", "1.0"), ("/catalogue", "daily", "0.8"), ("/tags/", "weekly", "0.7"),
                ("/en/", "daily", "0.9"), ("/en/catalogue", "daily", "0.8"),
                ("/en/tags/", "weekly", "0.7"), ("/en/weekly/", "daily", "0.8"),
                ("/en/about/", "monthly", "0.5")] + tag_urls + en_tag_urls + weekly_urls + en_weekly_urls + project_urls
        sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
                   '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        seen_locs = set()
        for path, freq, prio in urls:
            if path in seen_locs:
                continue
            seen_locs.add(path)
            sitemap += ["  <url>", "    <loc>%s%s</loc>" % (esc(SITE_URL), path),
                        "    <lastmod>%s</lastmod>" % today,
                        "    <changefreq>%s</changefreq>" % freq,
                        "    <priority>%s</priority>" % prio, "  </url>"]
        sitemap.append("</urlset>")
        with open(os.path.join(SITE, "sitemap.xml"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(sitemap) + "\n")
    else:
        # Never leave a stale sitemap pointing at a previously configured origin.
        stale = os.path.join(SITE, "sitemap.xml")
        if os.path.exists(stale):
            os.remove(stale)
    with open(os.path.join(SITE, "robots.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(robots)
    for asset_name, asset_body in ((css_name, css), (js_name, js), (monitor_name, monitor), (i18n_name, i18n)):
        with open(os.path.join(SITE, "assets", asset_name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(asset_body)
    # Pages Function: same-origin error-report sink. Copied verbatim into
    # site/functions so `wrangler pages deploy site` picks it up as a route
    # (POST/GET /api/errors). Regenerated from source on every build.
    site_functions = os.path.join(SITE, "functions")
    functions_src = os.path.join(HERE, "functions")
    if os.path.isdir(site_functions):
        shutil.rmtree(site_functions)
    if os.path.isdir(functions_src):
        for root, _dirs, files in os.walk(functions_src):
            rel = os.path.relpath(root, functions_src)
            dst_dir = site_functions if rel == "." else os.path.join(site_functions, rel)
            os.makedirs(dst_dir, exist_ok=True)
            for fn in files:
                shutil.copyfile(os.path.join(root, fn), os.path.join(dst_dir, fn))
    with open(os.path.join(SITE, "assets", "favicon.svg"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(favicon)
    # Browsers request /favicon.ico at the site root even when an SVG icon is
    # declared; ship a real ICO so it never produces a 404.
    shutil.copyfile(os.path.join(SRC, "favicon.ico"), os.path.join(SITE, "favicon.ico"))
    versioned_data = os.path.join(SITE, "data", data_version)
    os.makedirs(versioned_data, exist_ok=True)
    with open(os.path.join(versioned_data, "snapshot.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("window.SNAPSHOT = " + json_compact(meta_payload) + ";\n")
    with open(os.path.join(versioned_data, "momentum.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("window.SNAPSHOT_MOMENTUM = " + json_compact(momentum_payload) + ";\n")
    for i, chunk in enumerate(repo_chunks):
        with open(os.path.join(versioned_data, "repos-%d.js" % i), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("window.REPOS_CHUNKS=window.REPOS_CHUNKS||[];window.REPOS_CHUNKS[%d]=" % i
                     + json_compact(chunk) + ";\n")
    build_meta = {"build_id": build_id, "built_at": now, "data_base": data_base, "data_version": data_version,
                  "assets": {"css": "assets/" + css_name, "js": "assets/" + js_name, "i18n": "assets/" + i18n_name,
                             "monitor": "assets/" + monitor_name, "og": "assets/" + og_name},
                  "counts": {"projects": len(base), "tags": len(topics), "chunks": len(repo_chunks),
                            "weekly_issues": len(issues),
                            "project_guides": sum(1 for path, _, _ in project_urls if path.startswith("/p/")),
                            "english_project_guides": sum(1 for path, _, _ in project_urls if path.startswith("/en/p/")),
                             "topic_pages": len(tag_urls), "filtered_entries": blocked_total}}
    with open(os.path.join(SITE, "build.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(build_meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    # Cloudflare Pages response headers for static assets. HTML pages get their
    # Content-Security-Policy per request from functions/_middleware.js: the
    # AdSense script needs a nonce-based 'strict-dynamic' policy (Google's
    # current CSP guidance), which a static header cannot carry. The remaining
    # headers cover static security defaults and cache lifetimes.
    headers = (
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  Permissions-Policy: geolocation=(), microphone=(), camera=(), payment=()\n"
        "\n"
        "/assets/*\n"
        "  Cache-Control: public, max-age=31536000, immutable\n"
        "\n"
        "/data/*\n"
        "  Cache-Control: public, max-age=31536000, immutable\n"
        "\n"
        "/api/*\n"
        "  Cache-Control: no-store\n"
        "\n"
        "/build.json\n"
        "  Cache-Control: no-store\n"
        "\n"
        "/rss.xml\n"
        "  Cache-Control: public, max-age=300\n"
    )
    with open(os.path.join(SITE, "_headers"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(headers)

    # 2) Self-contained single file: same sources, everything inlined.
    out = fill(
        "<style>\n" + css + "\n</style>",
        '<script id="repo-data" type="application/json">' + data_json + "</script>",
        "<script>\n" + i18n + "\n</script>\n<script>\n" + js + "\n</script>",
        '<link rel="icon" type="image/svg+xml" href="' + fav_data + '">',
        seo_meta(False),
        single_monitor,
    )
    with open(OUT_HTML, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(out)

    print("\nBuilt:", flush=True)
    print("  site/index.html + catalogue.html + assets/ + data/  (standalone tool site)", flush=True)
    print("    snapshot.js(meta) + momentum.js + repos-*.js (%d chunks x %d)" % (len(repo_chunks), CHUNK), flush=True)
    print("  canonical/sitemap: %s" % (SITE_URL or "disabled (set SITE_URL to enable)"), flush=True)
    print("  error reporting: %s" % ("POST /api/errors (Pages Function + KV)" if SITE_URL
                                     else "off (set SITE_URL to enable the /api/errors sink)"), flush=True)
    print("  github-explorer.html                (single file, %.1f KB)" % (len(out.encode("utf-8")) / 1024), flush=True)
    print("  cumulative %d | rising %s | new %s | topics %d" % (
        len(base),
        "/".join(str(len(trending.get(p["id"], []))) for p in PERIODS),
        "/".join(str(len(newstars.get(w["id"], []))) for w in WINDOWS),
        len(topics)), flush=True)
    print("\nWeekly momentum, highest gain ratio:", flush=True)
    for r in sorted(trending.get("weekly", []), key=lambda x: -x["ratio"])[:6]:
        print("  %-48s total %7d  +%6d  %5.1f%%" % (
            r["n"], r["s"], r["gain"], r["ratio"]), flush=True)


if __name__ == "__main__":
    main()
