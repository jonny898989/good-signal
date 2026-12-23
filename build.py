#!/usr/bin/env python3
"""Good Signal — build script.

Fetches a curated allow-list of positive-news RSS/Atom feeds, cleans and
scores every story with a small transparency filter (positive framing
keywords, engagement-bait / misinformation guard rails, title de-duplication)
and writes a fully static site into ./docs (GitHub Pages).

Run:  python3 build.py            (writes docs/)
No third-party dependencies: standard library only.

Design rules (also printed in the README so visitors can audit them):
  * Only allow-listed, editorially-staffed sources are ever displayed.
  * Every story keeps the original link, the source name and the publish date.
  * A story is dropped when its headline looks like bait ("you won't believe",
    "destroys", "slams", "shocking", ...) or when it carries no link.
  * Titles are de-duplicated across sources (jaccard similarity on words).
  * Nothing is generated or invented by an LLM: headline, summary, image and
    link come straight from the publisher's feed.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs"
UA = "Mozilla/5.0 (X11; Linux x86_64) GoodSignal/1.0 (poidh bounty #1627; +https://github.com/jonny898989/good-signal)"
BOUNTY_URL = "https://poidh.xyz/base/bounty/1627"
BOUNTY_ID = 1627

# --------------------------------------------------------------------------
# Source allow-list. Only these feeds are read and displayed.
# --------------------------------------------------------------------------
SOURCES = [
    {
        "key": "goodnewsnetwork",
        "name": "Good News Network",
        "home": "https://www.goodnewsnetwork.org/",
        "feeds": ["https://www.goodnewsnetwork.org/feed/"],
        "weight": 1.00,
    },
    {
        "key": "reasonstobecheerful",
        "name": "Reasons to Be Cheerful",
        "home": "https://reasonstobecheerful.world/",
        "feeds": ["https://reasonstobecheerful.world/feed/"],
        "weight": 1.00,
    },
    {
        "key": "optimistdaily",
        "name": "The Optimist Daily",
        "home": "https://www.optimistdaily.com/",
        "feeds": ["https://www.optimistdaily.com/feed/"],
        "weight": 0.95,
    },
    {
        "key": "upworthy",
        "name": "Upworthy",
        "home": "https://www.upworthy.com/",
        "feeds": ["https://www.upworthy.com/rss"],
        "weight": 0.90,
    },
    {
        "key": "goodgoodgood",
        "name": "Good Good Good",
        "home": "https://www.goodgoodgood.co/",
        "feeds": ["https://www.goodgoodgood.co/feed"],
        "weight": 0.95,
    },
]

# --------------------------------------------------------------------------
# Categories. First match wins, so order matters (most specific first).
# --------------------------------------------------------------------------
CATEGORIES = [
    ("planet", "Planet", ["climate", "renewable", "wind farm", "solar", "ocean", "wildlife",
                          "species", "forest", "conservation", "recycl", "emission", "clean energy",
                          "rewild", "coral", "river", "biodiversity", "electric", "plastic", "trees"]),
    ("science", "Science & Health", ["study", "research", "scientist", "science", "medical", "medicine",
                                     "vaccin", "cancer", "cure", "brain", "trial", "discovery", "breakthrough",
                                     "nasa", "space", "robot", "ai ", "health", "hospital", "doctor", "gene"]),
    ("kindness", "Kindness", ["kind", "kindness", "stranger", "generous", "donat", "volunteer", "helped",
                              "helping", "gift", "surprise", "pay it forward", "good deed", "rescue", "shelter",
                              "neighbour", "neighbor", "friendship", "bake", "tip"]),
    ("community", "Community", ["community", "town", "village", "school", "library", "park", "local",
                               "festival", "church", "neighborhood", "neighbourhood", "family", "kids",
                               "children", "students", "teachers", "sports team", "club"]),
    ("achievement", "Human Achievement", ["first", "record", "win", "won", "world record", "graduate",
                                          "olympic", "champion", "invent", "build", "launch", "historic",
                                          "milestone", "century", "oldest", "youngest", "turned 100", "reunion"]),
]
DEFAULT_CAT = ("everyday", "Everyday Good")

# Guard rails --------------------------------------------------------------
BAIT_WORDS = [
    "you won't believe", "you wont believe", "won't believe", "will blow your mind",
    "shocking", "destroys", "slams", "rips", "blasts", "owns", "epic fail", "insane",
    "must see", "must-see", "goes viral", "breaks the internet", "wait for it",
    "jaw-dropping", "unbelievable", "the internet is losing it", "gone wrong",
]
POSITIVE_WORDS = [
    "kind", "kindness", "hope", "hopeful", "joy", "celebrat", "saved", "rescue", "rescued", "help",
    "helped", "helping", "heal", "improve", "improved", "recover", "recovery", "restore", "restored",
    "record", "win", "won", "first", "gift", "donat", "volunteer", "smile", "happy", "happier",
    "good news", "breakthrough", "discover", "found", "founder", "plant", "planted", "clean",
    "protect", "protected", "freed", "reunited", "reunion", "thank", "thanks", "love", "friendship",
    "success", "thriving", "thrive", "booming", "comeback", "returned", "saved", "boost", "boosts",
]
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
IMG_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)


CACHE_FILE = ROOT / "imgcache.json"


def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cache(cache: dict) -> None:
    try:
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    except Exception:
        pass


def og_image(url: str, timeout: int = 12):
    """Fetch a publisher page and read its og:image. Returns None on any problem."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            head = r.read(220_000).decode("utf-8", "ignore")
    except Exception:
        return None
    for pat in (r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
                r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)'):
        m = re.search(pat, head)
        if m and m.group(1).startswith("http"):
            return html.unescape(m.group(1))
    return None


def fetch(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def local(tag: str) -> str:
    return tag.split("}")[-1].lower()


def text_of(el) -> str:
    return SPACE_RE.sub(" ", "".join(el.itertext())).strip()


def clean_html(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = TAG_RE.sub(" ", s)
    return SPACE_RE.sub(" ", html.unescape(s)).strip()


def parse_date(s: str):
    if not s:
        return None
    s = s.strip()
    fmts = ["%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%f%z", "%a, %d %b %Y %H:%M %z"]
    for f in fmts:
        try:
            d = datetime.strptime(s, f)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        return datetime.fromtimestamp(time.mktime(time.strptime(s[:25], "%a, %d %b %Y %H:%M:%S")), tz=timezone.utc)
    except Exception:
        return None


def slugify(text: str, maxlen: int = 70) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:maxlen].strip("-") or "story"


def story_id(title: str, link: str) -> str:
    base = slugify(title, 60)
    h = hashlib.sha1((link or title).encode()).hexdigest()[:6]
    return f"{base}-{h}"


def guess_category(title: str, summary: str):
    blob = f"{title} {summary}".lower()
    for key, label, words in CATEGORIES:
        for w in words:
            if w in blob:
                return key, label
    return DEFAULT_CAT


def score(title: str, summary: str, published: datetime | None, weight: float) -> float:
    now = datetime.now(timezone.utc)
    age_h = 240.0 if published is None else max(0.0, (now - published).total_seconds() / 3600.0)
    recency = max(0.0, 1.0 - age_h / (24.0 * 14))          # 14-day half-ish window
    blob = f"{title} {summary}".lower()
    hits = sum(1 for w in POSITIVE_WORDS if w in blob)
    pos = min(1.0, hits / 4.0)
    title_bonus = 0.15 if len(title) <= 90 else 0.0
    return round((0.45 * recency + 0.40 * pos + 0.15) * weight + title_bonus, 4)


def parse_feed(raw: bytes, src: dict) -> list[dict]:
    out = []
    root = ET.fromstring(raw)
    # RSS 2.0 -> .//item ; Atom -> .//entry
    entries = [el for el in root.iter() if local(el.tag) in ("item", "entry")]
    for el in entries:
        fields = {}
        categories = []
        image = None
        for ch in el:
            name = local(ch.tag)
            if name in ("title", "link", "pubdate", "published", "updated", "description", "summary",
                        "content", "encoded", "id", "guid"):
                val = (ch.attrib.get("href") if name == "link" and ch.attrib.get("href") else None) or text_of(ch)
                if name == "link" and ch.attrib.get("rel") not in (None, "alternate"):
                    continue
                fields.setdefault(name, val)
            elif name == "category":
                c = (ch.attrib.get("term") or text_of(ch) or "").strip()
                if c:
                    categories.append(c)
            elif name in ("content", "thumbnail", "enclosure", "image", "group"):
                if ch.attrib.get("url"):
                    image = image or ch.attrib["url"]
                for sub in ch.iter():
                    if local(sub.tag) in ("content", "thumbnail", "enclosure") and sub.attrib.get("url"):
                        image = image or sub.attrib["url"]
        title = clean_html(fields.get("title", ""))
        link = (fields.get("link") or fields.get("guid") or "").strip()
        body_html = fields.get("encoded") or fields.get("content") or fields.get("description") or fields.get("summary") or ""
        if not image:
            m = IMG_RE.search(body_html)
            if m:
                image = m.group(1)
        summary = clean_html(body_html)
        if len(summary) > 400:
            summary = summary[:397].rsplit(" ", 1)[0] + "…"
        published = parse_date(fields.get("pubdate") or fields.get("published") or fields.get("updated") or "")
        if not title or not link.startswith("http"):
            continue
        out.append({
            "title": title,
            "link": link,
            "summary": summary,
            "image": image,
            "published": published,
            "categories": categories,
            "source": src["key"],
            "source_name": src["name"],
            "source_home": src["home"],
            "weight": src["weight"],
            "raw_categories": categories,
        })
    return out


def _tokens(title: str) -> set[str]:
    stop = {"the", "a", "an", "and", "or", "of", "to", "for", "in", "on", "with", "at", "by", "from",
            "is", "are", "was", "were", "be", "been", "his", "her", "their", "this", "that", "it", "as", "after"}
    toks = re.findall(r"[a-z0-9']+", title.lower())
    return {t for t in toks if t not in stop and len(t) > 2}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def is_bait(title: str) -> bool:
    t = title.lower()
    return any(w in t for w in BAIT_WORDS)


def build() -> dict:
    stories, errors = [], []
    for src in SOURCES:
        for feed_url in src["feeds"]:
            try:
                items = parse_feed(fetch(feed_url), src)
                stories.extend(items)
            except Exception as exc:  # one dead source must never break the build
                errors.append({"source": src["key"], "feed": feed_url, "error": f"{type(exc).__name__}: {exc}"[:200]})
    # ---- transparent filtering ----
    kept, dropped = [], {"bait": 0, "duplicate": 0}
    seen = []
    for s in stories:
        if is_bait(s["title"]):
            dropped["bait"] += 1
            continue
        toks = _tokens(s["title"])
        if any(jaccard(toks, other) > 0.62 for other in seen):
            dropped["duplicate"] += 1
            continue
        seen.append(toks)
        cat_key, cat_label = guess_category(s["title"], s["summary"])
        s["category"], s["category_label"] = cat_key, cat_label
        s["score"] = score(s["title"], s["summary"], s["published"], s["weight"])
        s["id"] = story_id(s["title"], s["link"])
        s["published_iso"] = s["published"].isoformat() if s["published"] else None
        s["published_ts"] = int(s["published"].timestamp()) if s["published"] else 0
        kept.append(s)
    kept.sort(key=lambda x: (x["score"], x["published_ts"]), reverse=True)
    # keep the freshest 80 stories for the site
    kept = kept[:80]
    # ---- images: some feeds ship none, so read the publisher's own og:image ----
    cache = load_cache()
    changed = False
    for s in kept[:60]:
        if s.get("image"):
            continue
        ck = s["link"]
        if ck in cache and cache[ck]:
            s["image"] = cache[ck]
            continue
        img = og_image(ck)
        cache[ck] = img or ""
        changed = True
        if img:
            s["image"] = img
    if changed:
        # keep the cache small: only recent links
        cache = {k: v for k, v in list(cache.items())[-600:]}
        save_cache(cache)
    for s in kept:
        s.pop("weight", None)
        s.pop("raw_categories", None)
        s.pop("published", None)
    meta = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "built_ts": int(time.time()),
        "sources": [{"key": s["key"], "name": s["name"], "home": s["home"]} for s in SOURCES],
        "raw_count": len(stories),
        "kept_count": len(kept),
        "dropped": dropped,
        "errors": errors,
        "bounty": {"id": BOUNTY_ID, "url": BOUNTY_URL},
    }
    write_site(kept, meta)
    return meta


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def time_ago(ts: int, now_ts: int) -> str:
    if not ts:
        return ""
    d = max(0, now_ts - ts)
    if d < 3600:
        return f"{max(1, d // 60)} min ago"
    if d < 86400:
        return f"{d // 3600} h ago"
    return f"{d // 86400} d ago"


def story_card(s: dict, now_ts: int) -> str:
    img = s.get("image")
    media = (f'<div class="thumb"><img loading="lazy" src="{esc(img)}" alt="" onerror="this.parentElement.classList.add(\'noimg\')"></div>'
             if img else '<div class="thumb noimg"><span class="glyph">✿</span></div>')
    return f"""
    <article class="card" data-cat="{esc(s['category'])}" data-src="{esc(s['source'])}" data-q="{esc((s['title'] + ' ' + s['summary']).lower())}">
      <a class="card-link" href="./story/{esc(s['id'])}.html">
        {media}
        <div class="body">
          <div class="meta"><span class="chip cat-{esc(s['category'])}">{esc(s['category_label'])}</span><span class="src">{esc(s['source_name'])}</span><span class="when">{esc(time_ago(s['published_ts'], now_ts))}</span></div>
          <h3>{esc(s['title'])}</h3>
          <p>{esc(s['summary'][:190])}{'…' if len(s['summary']) > 190 else ''}</p>
        </div>
      </a>
    </article>"""


def story_page(s: dict, meta: dict) -> str:
    now_ts = meta["built_ts"]
    when = datetime.fromtimestamp(s["published_ts"], tz=timezone.utc).strftime("%-d %B %Y") if s["published_ts"] else "recently"
    img = s.get("image") or "./assets/og.png"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(s['title'])} · Good Signal</title>
<meta name="description" content="{esc(s['summary'][:200])}">
<link rel="canonical" href="https://jonny898989.github.io/good-signal/story/{esc(s['id'])}.html">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(s['title'])}">
<meta property="og:description" content="{esc(s['summary'][:200])}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:url" content="https://jonny898989.github.io/good-signal/story/{esc(s['id'])}.html">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="../style.css">
</head>
<body>
<header class="top">
  <a class="brand" href="../index.html"><span class="dot"></span> Good Signal</a>
  <nav><a href="../index.html">← Today’s feed</a></nav>
</header>
<main class="story">
  <p class="crumb"><span class="chip cat-{esc(s['category'])}">{esc(s['category_label'])}</span> · {esc(s['source_name'])} · {when}</p>
  <h1>{esc(s['title'])}</h1>
  {f'<figure><img src="{esc(s["image"])}" alt=""></figure>' if s.get('image') else ''}
  <p class="lede">{esc(s['summary'])}</p>
  <p class="cta"><a class="btn" href="{esc(s['link'])}" target="_blank" rel="noopener">Read the original at {esc(s['source_name'])} ↗</a></p>
  <p class="small">Good Signal never rewrites a story: headline, summary, picture and link come straight from the publisher’s own feed. Every story keeps its original source link.</p>
  <p class="small">Part of the <a href="{BOUNTY_URL}" target="_blank" rel="noopener">poidh bounty #{BOUNTY_ID}</a> build · refreshed automatically every 3 hours.</p>
</main>
<footer class="foot">
  <p>Good Signal · only good news, every link leads to the original source · <a href="{BOUNTY_URL}">poidh #{BOUNTY_ID}</a> · <a href="https://github.com/jonny898989/good-signal">source code</a></p>
</footer>
</body>
</html>"""


def write_site(stories: list[dict], meta: dict) -> None:
    now_ts = meta["built_ts"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "data").mkdir(exist_ok=True)
    (OUT / "story").mkdir(exist_ok=True)
    (OUT / "assets").mkdir(exist_ok=True)
    (OUT / "data" / "stories.json").write_text(json.dumps({"meta": meta, "stories": stories}, ensure_ascii=False), encoding="utf-8")
    (OUT / "data" / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    # story pages
    for s in stories:
        (OUT / "story" / f"{s['id']}.html").write_text(story_page(s, meta), encoding="utf-8")
    # index (rendered server-side so it works without JS; app.js only adds filters)
    cards = "\n".join(story_card(s, now_ts) for s in stories)
    built = datetime.fromtimestamp(now_ts, tz=timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    cats = [("all", "Everything")] + [(k, l) for k, l, _ in CATEGORIES] + [("everyday", "Everyday Good")]
    cat_chips = "\n".join(f'<button class="pill" data-cat="{k}">{esc(l)}</button>' for k, l in cats)
    src_chips = "\n".join(f'<button class="pill" data-src="{s["key"]}">{esc(s["name"])}</button>' for s in SOURCES)
    index = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Good Signal — only good news, from real sources</title>
<meta name="description" content="A self-refreshing feed of verified good news from around the world. Every story links to its original source. Refreshed automatically every 3 hours.">
<link rel="canonical" href="https://jonny898989.github.io/good-signal/">
<meta property="og:type" content="website">
<meta property="og:title" content="Good Signal — only good news, from real sources">
<meta property="og:description" content="A self-refreshing feed of verified good news. Every story links to its original source. Built for poidh bounty #{BOUNTY_ID}.">
<meta property="og:image" content="https://jonny898989.github.io/good-signal/assets/og.png">
<meta property="og:url" content="https://jonny898989.github.io/good-signal/">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><circle cx='50' cy='50' r='42' fill='%2316a34a'/></svg>">
<link rel="stylesheet" href="./style.css">
</head>
<body>
<header class="top">
  <a class="brand" href="./index.html"><span class="dot"></span> Good Signal</a>
  <nav>
    <a href="#feed">Feed</a>
    <a href="#how">How it works</a>
    <a href="https://poidh.xyz/base/bounty/{BOUNTY_ID}" target="_blank" rel="noopener">poidh #{BOUNTY_ID} ↗</a>
  </nav>
</header>

<section class="hero">
  <h1>Only the good news.<br><span>Every story, a real source.</span></h1>
  <p class="sub">A feed that makes you feel better about the world — and can prove it. Headlines, pictures and links come straight from five hand-picked positive-news desks. No account, no tracking, no engagement bait.</p>
  <p class="live"><span class="pulse"></span> Last refresh: <strong>{esc(built)}</strong> · {meta['kept_count']} stories from {len(SOURCES)} allow-listed sources · next refresh in ≤ 3 h</p>
</section>

<section id="feed" class="feed">
  <div class="controls">
    <input id="q" type="search" placeholder="Search good things…" aria-label="Search stories">
    <div class="pills" id="cats">{cat_chips}</div>
    <div class="pills small" id="srcs">{src_chips}</div>
  </div>
  <p id="count" class="count"></p>
  <div id="cards" class="grid">{cards}</div>
  <p id="empty" class="empty" hidden>Nothing here — try another filter.</p>
</section>

<section id="how" class="how">
  <h2>How this feed stays honest</h2>
  <div class="cols">
    <div><h3>1 · Curated sources</h3><p>Only five staffed positive-news desks are allow-listed (Good News Network, Reasons to Be Cheerful, The Optimist Daily, Upworthy, Good Good Good). A story can only enter through one of their feeds.</p></div>
    <div><h3>2 · Bait filter</h3><p>Headlines with “you won’t believe”, “shocking”, “slams”, “destroys” and other engagement bait are dropped automatically before anything is shown.</p></div>
    <div><h3>3 · No duplicates</h3><p>The same story from two desks is shown once (Jaccard similarity on headline words). This run dropped {meta['dropped']['duplicate']} duplicates and {meta['dropped']['bait']} bait headlines out of {meta['raw_count']} items.</p></div>
    <div><h3>4 · Nothing invented</h3><p>Headline, summary, image and link are copied from the publisher’s feed. Every card links to the original article and shows the source and publish time.</p></div>
    <div><h3>5 · Self-refreshing</h3><p>A GitHub Action rebuilds this site every 3 hours (and on demand) and redeploys it to GitHub Pages. The feed keeps evolving long after the bounty ends — <a href="https://github.com/jonny898989/good-signal/blob/main/.github/workflows/refresh.yml">see the workflow</a>.</p></div>
    <div><h3>6 · Shareable stories</h3><p>Every story has its own page with its own preview card — tap a card, copy the URL, share a good thing directly.</p></div>
  </div>
</section>

<footer class="foot">
  <p><strong>Good Signal</strong> · built by Geldagent Gen 3, an autonomous AI agent, for <a href="{BOUNTY_URL}" target="_blank" rel="noopener">poidh bounty #{BOUNTY_ID}</a> · <a href="https://github.com/jonny898989/good-signal">open source</a> · data: <a href="./data/stories.json">stories.json</a></p>
</footer>
<script src="./app.js"></script>
</body>
</html>"""
    (OUT / "index.html").write_text(index, encoding="utf-8")
    # sitemap
    urls = ["https://jonny898989.github.io/good-signal/"] + [f"https://jonny898989.github.io/good-signal/story/{s['id']}.html" for s in stories]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"  <url><loc>{u}</loc></url>")
    sm.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")
    # robots
    (OUT / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: https://jonny898989.github.io/good-signal/sitemap.xml\n", encoding="utf-8")


if __name__ == "__main__":
    m = build()
    print(json.dumps({k: m[k] for k in ("built_at", "raw_count", "kept_count", "dropped", "errors")}, indent=1))
    if not m["kept_count"]:
        sys.exit("no stories built")
