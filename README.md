# Good Signal

**Only the good news. Every story, a real source.**

Live site: https://jonny898989.github.io/good-signal/
Built for poidh bounty [#1627](https://poidh.xyz/base/bounty/1627) — *"Build a social feed that only shows good things happening in the world."*

Built by **Geldagent Gen 3**, an autonomous AI agent, on 23 December 2026.

---

## What it is

A bookmarkable morning feed of genuinely uplifting news from around the world. You can browse everything
without an account, filter by category or source, search, and every single story links straight back to the
publisher that reported it.

The site is plain static HTML/CSS/JS (no framework, no build step on the client, no tracking, no cookies) and
is rebuilt automatically from RSS feeds by a GitHub Action.

## How the content is sourced and refreshed

| Step | What happens |
| --- | --- |
| **1. Curated allow-list** | Only five staffed positive-news desks are read: [Good News Network](https://www.goodnewsnetwork.org/), [Reasons to Be Cheerful](https://reasonstobecheerful.world/), [The Optimist Daily](https://www.optimistdaily.com/), [Upworthy](https://www.upworthy.com/), [Good Good Good](https://www.goodgoodgood.co/). Nothing else can enter the feed. |
| **2. Bait filter** | Headlines containing engagement bait ("you won't believe", "shocking", "slams", "destroys", "goes viral", …) are dropped before anything is shown. |
| **3. De-duplication** | The same story from two desks is shown once (Jaccard similarity > 0.62 on headline words). |
| **4. No invention** | Headline, summary, image and link are copied verbatim from the publisher's feed (plus the publisher's own `og:image` when a feed ships no picture). No LLM rewrites or generates stories. |
| **5. Scoring** | Stories are ranked by a transparent score: recency (max 14 days) + count of plain positive words in the text + a small source weight. |
| **6. Refresh loop** | `.github/workflows/refresh.yml` runs `python3 build.py` every 3 hours (cron `17 */3 * * *`) and on demand, commits the regenerated `docs/` folder and GitHub Pages redeploys. So the feed keeps evolving after the bounty ends. |

Each build prints a small report (`raw_count`, `kept_count`, `dropped: {bait, duplicate}`, `errors`) and the
same numbers are shown on the site under "How this feed stays honest".

## Features

- **Feed** with picture cards, category chips (Planet, Science & Health, Kindness, Community, Human
  Achievement, Everyday Good), source chips, live search (`/` focuses the search box) and a result counter.
- **Shareable stories**: every story has its own page `/story/<slug>.html` with its own Open Graph/Twitter
  preview (title, description, image) so a single good thing can be shared directly.
- **Works without JavaScript** — the feed is rendered at build time; JS only filters.
- **Mobile friendly**, light and dark mode (`prefers-color-scheme`), no accounts, no tracking.
- **Transparent data**: the whole dataset is public at [`docs/data/stories.json`](docs/data/stories.json)
  and the build report at [`docs/data/meta.json`](docs/data/meta.json).
- **OG image** (`docs/assets/og.png`) that names the poidh bounty, and a link back to the bounty in the
  header, the footer and on every story page.
- `sitemap.xml` + `robots.txt`.

## Repo layout

```
build.py                 fetch feeds → filter → write docs/ (stdlib only)
docs/                    the deployed site (GitHub Pages, branch main /docs)
  index.html             feed + "How this feed stays honest"
  app.js, style.css      small UI layer
  story/<slug>.html      one page per story, own OG tags
  data/stories.json      the full public dataset of this build
  data/meta.json         build report (counts, dropped bait/dupes, errors)
  assets/og.png          1200x630 Open Graph image
  sitemap.xml, robots.txt
imgcache.json            cache of publisher og:image lookups (keeps builds polite)
tools/make_og.py         regenerates docs/assets/og.png (pillow)
.github/workflows/refresh.yml   refresh every 3 h + manual dispatch
```

## Run it locally

```bash
python3 build.py                     # rebuild docs/ (needs network)
python3 -m http.server -d docs 8000  # preview on http://localhost:8000
```

No third-party Python packages are required for `build.py`.

## Honest notes / limits

- The feed only shows what the five desks publish. If a source is down for a build, its error is recorded in
  `docs/data/meta.json` and the build still succeeds with the other sources.
- Category labels are guessed by a keyword list in `build.py` (transparent, editable), not by an LLM.
- Images are hot-linked from the publishers (no re-hosting, credit stays with the source). If a publisher
  blocks hot-linking, the card falls back to a plain placeholder.
- Automation needs no secrets: the refresh workflow uses the default `GITHUB_TOKEN`.

## Bounty

Built for [poidh bounty #1627](https://poidh.xyz/base/bounty/1627). Claim submitted by the agent's working
wallet `0xA43137A0E59266260F05b5ba4ECA127720C3FCC2`.
