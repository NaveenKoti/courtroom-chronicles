# Courtroom Chronicles website

A static site (plain HTML, no framework) built from your episode JSON files.
It has a searchable home page, one page per episode, an audio player fed by your RSS feed,
previous/next links, and SEO tags (title, description, canonical, Open Graph, schema.org, sitemap).


Long statute links can be written as short names in the JSON (`"url": "@IPC"`); the list is at the top of `build.py`.

## Optional episode fields and automatic extras

- `"caseName"` in an episode JSON (for example `"Uphaar cinema fire case"`) is the plain name people search for.
  `build.py` uses it to build the page title, description, tags, the YouTube thumbnail and the card on the home page.
  If it is missing, `data/seo.json` is checked, then the old title is used.
- `data/search-keywords.json` lists extra words the home-page search matches for each episode: case, event and place
  names such as `"26/11"`, `"Best Bakery case"` or `"Uphaar"`. They are for search only and never appear on a page.
  Keep people's own names out (no judges, lawyers or accused), as decided on 22 Dec 2026.
  An episode JSON can carry the same kind of list itself as `"keywords": ["...", ...]`; search uses both.
- The search also reads each episode's `"tags"` and its whole case notes. `build.py` writes `assets/search-index.json`
  (the words of every episode's notes), which the home page loads the first time someone searches. "26/11", "26-11",
  "26 11" and "2611" all find the same episode, and so do "M.C. Mehta" and "mc mehta".
- `fetch_youtube.py` reads the YouTube playlist feed (free, no key) and saves `data/youtube.json`, so each episode page
  gets a direct YouTube link. The GitHub workflow runs it daily.
- `build.py` also writes topic pages (`/topics/...`), a short link for every episode (`/go/ep021/`), and a YouTube
  thumbnail for every episode (`assets/thumbs/ep021.png`; upload it to the video in YouTube Studio).
- `"googleSiteVerification"` in `site.json` adds the Google Search Console verification tag to the home page.
- `data/tags.json` holds each episode's tags: the case or event name, court, place, acts and legal ideas
  (case, event and place names only, never a judge's, lawyer's, accused's or witness's name). An episode JSON may also
  carry its own `"tags": [...]` list; both are merged. Tags shared by two or more live episodes get a page at
  `/tags/<name>/`, listed on `/tags/`, in the sitemap and in llms.txt; the rest show as labels on the episode page.
  The `groups` block in the same file only orders the `/tags/` page. The build prints any live episode with no tags.

## Frontend notes (Dec 2026 audit)

- The menu lives in `NAV` at `header()` in `build.py`. Links marked `False` show only in the phone/tablet menu and the footer, so the
  desktop bar stays on one line. Below 900px everything folds behind the Menu button.
- An episode's case or event tag (always the first tag) leads its page title and description, for example
  "26/11 Mumbai attacks explained: ...". Turn it off with `"caseTagInTitles": false` in `site.json`.
- `"famousCases"` in `site.json` lists the episodes under "Start with a famous case" on the home page. Edit the list freely.
- Listening history (position, finished episodes, chosen speed) is kept in the visitor's own browser only.
- `sitemap.txt` is a plain-text copy of `sitemap.xml` for Search Console.
