#!/usr/bin/env python3
"""Courtroom Chronicles: build the static site from data/episodes/*.json.

Run:  python3 build.py
Writes (into this folder): index.html, episodes/<slug>/index.html, laws/ (law finder),
assets/og/*.png (share images, needs Pillow), sitemap.xml, robots.txt, 404.html.
assets/style.css and assets/app.js are plain files you can edit.
Optional: data/audio.json (made by fetch_audio.py) supplies audio URLs from your RSS feed.
Standard library only (Pillow is optional, for share images).
"""
import glob, hashlib, html, json, os, re, shutil, sys, unicodedata
from datetime import date
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

# Short names used inside episode JSON ("url": "@IPC") so the same long link is not repeated.
# Any value that does not start with "@" is used as written.
URL_ALIASES = {
    "@IPC": "https://thc.nic.in/Central%20Governmental%20Acts/Indian%20Penal%20Code,%201860%20.pdf",
    "@BNS": "https://uppolice.gov.in/site/writereaddata/siteContent/Three%20New%20Major%20Acts/202406281710564823BNS_IPC_Comparative.pdf",
    "@BSA": "https://thc.nic.in/Central%20Governmental%20Acts/Bharatiya%20Sakshya%20Adhiniyam,%202023.pdf",
    "@BSACMP": "https://uppolice.gov.in/site/writereaddata/siteContent/Three%20New%20Major%20Acts/202407031507276576BSA2023-9-25.pdf",
    "@BNSSCMP": "https://uppolice.gov.in/site/writereaddata/siteContent/Three%20New%20Major%20Acts/202407031502194192BNSS2023-20-45.pdf",
    "@CRPC": "https://cdnbbsr.s3waas.gov.in/s3ec044a11654ad1e1e48352252859ff30/uploads/2023/11/2023110156.pdf",
    "@CONST": "https://cdnbbsr.s3waas.gov.in/s380537a945c7aaa788ccfcdf1b99b5d8f/uploads/2024/07/20240716890312078.pdf",
}

# Wording your Master Standard asks you to verify before publishing. Build only warns.
WATCH = re.compile(
    r"\b(landmark|historic|unprecedented|groundbreaking|ground-breaking|definitive|greatest|"
    r"most important|first[- ]ever|world'?s first|india'?s first|pioneering)\b", re.I)

# Law codes for the law finder.
ACT_CODES = [("penal code", "ipc"), ("nyaya", "bns"), ("criminal procedure", "crpc"), ("nagarik", "bnss"),
             ("evidence act", "iea"), ("sakshya", "bsa"), ("constitution", "constitution")]
ACT_SHORT = {"ipc": "IPC", "bns": "BNS", "crpc": "CrPC", "bnss": "BNSS", "iea": "Evidence Act",
             "bsa": "BSA", "constitution": "Constitution"}
ACT_ORDER = ["ipc", "crpc", "iea", "constitution", "bns", "bnss", "bsa"]

site = json.load(open("site.json", encoding="utf-8"))
BASE = site["baseUrl"].rstrip("/")
PLACEHOLDER = "YOUR-GITHUB-USERNAME" in BASE
LINKS = site.get("links", {})
e = html.escape


def esc(s):
    return e(str(s if s is not None else ""), quote=True)


def safe_url(u):
    if not u:
        return None
    u = URL_ALIASES.get(u, u)
    return u if re.match(r"^https?://", u) else None


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def search_norm(s):
    """Words for the episode search, as unique words in first-seen order. Each text is added twice: as written
    ("26/11" -> "26 11", "M.C." -> "m c") and joined up ("26/11" -> "2611", "M.C." -> "mc", "Jehovah's" -> "jehovahs"),
    so a search typed either way finds it. assets/app.js cleans the typed search the same way (qnorm)."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    joined = re.sub(r"(?<=\d)[/.\-](?=\d)", "", s)
    joined = re.sub(r"(?<=[a-z])\.(?=[a-z])", "", joined)
    joined = re.sub(r"['\u2019]", "", joined)
    seen, out = set(), []
    for w in (norm(s) + " " + norm(joined)).split():
        if w not in seen:
            seen.add(w)
            out.append(w)
    return " ".join(out)


def slug_words(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower().replace("'", "").replace("’", "")).strip("-")


def slugify(title, n):
    out = []
    for w in slug_words(title).split("-"):
        if len("-".join(out + [w])) > 56:
            break
        out.append(w)
    return "ep%03d-%s" % (n, "-".join(out))


def short(s, n):
    s = " ".join(str(s).split())
    if len(s) <= n:
        return s
    return s[: n - 1].rsplit(" ", 1)[0].rstrip(",;:- ") + "…"


def jsonld(obj):
    return '<script type="application/ld+json">%s</script>' % json.dumps(
        obj, ensure_ascii=False).replace("</", "<\\/")


def act_code(act):
    a = (act or "").lower()
    for key, code in ACT_CODES:
        if key in a:
            return code
    return slug_words(act) or "other"


# ---------- load ----------
audio_map = {}
if os.path.exists("data/audio.json"):
    audio_map = json.load(open("data/audio.json", encoding="utf-8"))

def derive_case_name(feed_title):
    """Best-effort case name from a published title like 'EP06: Poetic title — The Jessica Lal Case and the ...'."""
    t = re.sub(r"^\s*(?:ep|episode)\s*\.?\s*\d+\s*[:\-–—]\s*", "", feed_title or "", flags=re.I)
    parts = re.split(r"\s*[—–]\s*", t, maxsplit=1)
    if len(parts) < 2:
        return ""
    sub = re.split(r"\s+and\s+(?:the|its|a)\s+", parts[1], maxsplit=1)[0]
    sub = re.sub(r"^the\s+", "", sub.strip(" .,:;"), flags=re.I).strip(" .,:;")
    return sub if 4 <= len(sub) <= 70 else ""


# Optional: data/seo.json maps an episode id to its plain case name (used when the episode JSON has no "caseName").
seo_map = {}
if os.path.exists("data/seo.json"):
    seo_map = json.load(open("data/seo.json", encoding="utf-8"))
# Optional: data/search-keywords.json maps an episode id to extra words the home-page search should match (case, event
# and place names such as "26/11" or "Best Bakery case"). They are used for search only and never shown on a page.
search_keywords = {}
if os.path.exists("data/search-keywords.json"):
    search_keywords = {k: v for k, v in json.load(open("data/search-keywords.json", encoding="utf-8")).items() if not k.startswith("_")}
# Optional: data/youtube.json (made by fetch_youtube.py) maps an episode id to its YouTube video.
youtube_map = {}
if os.path.exists("data/youtube.json"):
    youtube_map = json.load(open("data/youtube.json", encoding="utf-8"))

# Only episodes that are live in the podcast RSS feed are shown. fetch_audio.py records every episode it finds in
# the feed in data/audio.json, so an episode JSON that is not in there yet is not published yet: it stays hidden
# and appears by itself on the first daily build after the episode goes live. Switch this off with
# "hideUnpublished": false in site.json, or force one episode on with "forceShow": true in its JSON.
# If audio.json is missing or empty (first run, feed outage) nothing is hidden.
HIDE_UNPUBLISHED = bool(site.get("hideUnpublished", True)) and bool(audio_map)
hidden = []

episodes = []
for p in sorted(glob.glob("data/episodes/ep*.json")):
    d = json.load(open(p, encoding="utf-8"))
    if d.get("draft"):   # "draft": true keeps an episode off the site until its JSON is replaced/corrected
        print("Skipping draft episode %s" % d.get("id", p))
        continue
    m = re.match(r"ep(\d+)", d.get("id", ""), re.I)
    if not m:
        sys.exit("%s: 'id' must look like ep012" % p)
    d["n"] = int(m.group(1))
    if HIDE_UNPUBLISHED and d["id"].lower() not in audio_map and not d.get("forceShow"):
        hidden.append(d["id"])
        continue
    d["slug"] = d.get("slug") or slugify(d["title"], d["n"])
    # Case name priority: episode JSON > data/seo.json (an empty "" there means "do not use one") >
    # derived from the published podcast title ("Poetic title — The Jessica Lal Case and ...") > none.
    cn = d.get("caseName")
    if not cn:
        cn = seo_map[d["id"]] if d["id"] in seo_map else derive_case_name((audio_map.get(d["id"]) or {}).get("feedTitle", ""))
    if not site.get("useCaseNames", False):   # off by default; set "useCaseNames": true in site.json to switch on
        cn = ""
    d["caseName"] = " ".join(str(cn or "").split())
    a = audio_map.get(d["id"], {})
    d["audio"] = {**a, **(d.get("audio") or {})}
    d["listen"] = {**LINKS, **(d.get("listen") or {})}
    yt = youtube_map.get(d["id"]) or {}
    if re.match(r"^https://(www\.)?youtube\.com/watch\?v=[\w-]{6,}$", yt.get("url", "")):
        d["listen"]["youtube"] = yt["url"]   # direct link to this episode's video, instead of the playlist
        d["ytUrl"] = yt["url"]
    episodes.append(d)
episodes.sort(key=lambda x: x["n"])
if len({x["n"] for x in episodes}) != len(episodes):
    sys.exit("Duplicate episode numbers")
nums = [x["n"] for x in episodes]

# Seasons. Configure in site.json ("seasons"); default: Season 1 = EP001-EP063, Season 2 = EP064 onward.
SEASONS = site.get("seasons") or [{"number": 1, "from": 1, "to": 63}, {"number": 2, "from": 64, "to": None}]


def season_of(n):
    for sn in SEASONS:
        if n >= sn["from"] and (sn.get("to") is None or n <= sn["to"]):
            return sn
    return SEASONS[-1]


for _x in episodes:
    _s = season_of(_x["n"])
    _x["season"] = _s["number"]
    _x["sep"] = _x["n"] - _s["from"] + 1   # episode number inside its season
SEASON_EPS = {}
for _x in episodes:
    SEASON_EPS.setdefault(_x["season"], []).append(_x)


def season_cfg(num):
    return next((sn for sn in SEASONS if sn["number"] == num), {"number": num})


def season_url(num):
    return "%s/seasons/%d/" % (BASE, num)


# Analytics and feedback (both optional, set in site.json). Values are validated before use.
SUPPORT_URL = safe_url(str((site.get("support") or {}).get("url", "")).strip()) or ""
_ga = str((site.get("analytics") or {}).get("gaMeasurementId", "")).strip()
GA_ID = _ga if re.match(r"^G-[A-Z0-9]{6,14}$", _ga) else ""
_fb = str(site.get("feedbackFormUrl", "")).strip()
FEEDBACK_URL = _fb if re.match(r"^https://(docs\.google\.com/forms/|forms\.gle/)[^\s\"'<>]+$", _fb) else ""
# Study pack requests: a separate Google Form. packField is the form's entry id, so "I want this" opens with the pack chosen.
_pr = site.get("packRequest") or {}
_pu = str(_pr.get("formUrl", "")).strip()
PACK_FORM = _pu if re.match(r"^https://docs\.google\.com/forms/[^\s\"'<>?]+/viewform$", _pu) else ""
PACK_FIELD = str(_pr.get("packField", "")).strip()


def want_url(title=""):
    if not PACK_FORM:
        return FEEDBACK_URL
    if title and re.match(r"^entry\.\d+$", PACK_FIELD):
        return "%s?usp=pp_url&%s=%s" % (PACK_FORM, PACK_FIELD, quote(title, safe=""))
    return PACK_FORM



def ep_url(x):
    return "%s/episodes/%s/" % (BASE, x["slug"])


def fact(x, label):
    for f in x.get("facts", []):
        if f.get("label", "").lower() == label.lower():
            return f.get("value", "")
    return ""


def outcome(x):
    return (x.get("judgment") or {}).get("outcome") or x["hook"]


def case_label(x):
    """The name people search for ("26/11 Mumbai attacks"): caseName if set, else the episode's case or event tag.
    The case tag is always first in the list (see pipeline/gemini-case-notes-tags-keywords.md). A first tag that is in no
    group yet only counts when it reads like a case or event. Switch off with "caseTagInTitles": false in site.json."""
    if x.get("caseName"):
        return x["caseName"]
    if not site.get("caseTagInTitles", True) or not x.get("tags"):
        return ""
    t = x["tags"][0]
    g = tag_group(t)
    if g == "Cases and events" or (g == "More tags" and re.search(
            r"\b(case|cases|attacks?|murders?|killings?|tragedy|fire|scam|riots?|massacre|leak|blasts?|bombings?)\b", t, re.I)):
        return t
    return ""


def nice_date(d):
    """'2026-11-23' -> '23 Nov 2026'."""
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)", str(d or ""))
    if not m:
        return str(d or "")
    return "%d %s %s" % (int(m.group(3)), "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(m.group(2)) - 1], m.group(1))


def last_date(eps):
    """Newest publish date in a list of episodes (sitemap <lastmod> for lists)."""
    return max([(x.get("audio") or {}).get("date") or "" for x in eps] or [""])[:10]


def page_title(x):
    """Search-friendly <title>: lead with the plain case name people actually search for."""
    if not x.get("caseName") and case_label(x):
        return "%s explained: %s | %s" % (case_label(x), short(x["title"], 60), site["title"])
    if x.get("caseName"):
        return "%s: Judgment Explained | %s" % (x["caseName"], site["title"])
    return "EP%03d: %s | %s" % (x["n"], x["title"], site["title"])


def page_desc(x):
    if x.get("caseName"):
        return short("%s explained: %s" % (x["caseName"], x["hook"]), 158)
    if case_label(x):
        return short("%s: %s Timeline, ruling and the law in plain English." % (case_label(x), x["hook"]), 158)
    return short(x["hook"], 158)


def label_with_case(x):
    return ("%s — %s" % (x["title"], case_label(x))) if case_label(x) else x["title"]


# Topic pages: one page per tag in the episodes' "topics" lists.
TOPICS = {}
for _x in episodes:
    for _t in _x.get("topics", []):
        _s = slug_words(_t)
        if _s:
            TOPICS.setdefault(_s, {"slug": _s, "name": _t, "eps": []})["eps"].append(_x)

# Tags: specific labels for search and browsing (case and event names, courts, places, acts, legal ideas, themes).
# They come from data/tags.json ("episodes": {"ep021": [...]}) and/or a "tags" list in the episode JSON; both are merged.
# Rule: case, event and place names only, never the name of a judge, lawyer, accused, witness or other person.
# A tag used by two or more published episodes gets its own page at /tags/<slug>/; the rest show as plain labels.
TAGDATA = {}
if os.path.exists("data/tags.json"):
    TAGDATA = json.load(open("data/tags.json", encoding="utf-8"))
TAG_GROUPS = {g: list(v) for g, v in (TAGDATA.get("groups") or {}).items() if isinstance(v, list)}
_tag_src = TAGDATA.get("episodes") or {}
for _x in episodes:
    _seen, _out = set(), []
    for _t in list(_x.get("tags") or []) + list(_tag_src.get(_x["id"]) or []):
        _t = " ".join(str(_t).split())
        _s = slug_words(_t)
        if not _s or _s in _seen or _s in TOPICS:   # a tag that repeats a topic name stays a topic only
            continue
        _seen.add(_s)
        _out.append(_t)
    _x["tags"] = _out
TAGS = {}
for _x in episodes:
    for _t in _x["tags"]:
        TAGS.setdefault(slug_words(_t), {"slug": slug_words(_t), "name": _t, "eps": []})["eps"].append(_x)
TAG_PAGES = {s: t for s, t in TAGS.items() if len(t["eps"]) >= 2}


def tag_group(name):
    for g, names in TAG_GROUPS.items():
        if name in names:
            return g
    return "More tags"


def tag_chip(t, root, cls="chip tag"):
    s = slug_words(t)
    if s in TAG_PAGES:
        return '<a class="%s" href="%stags/%s/">%s</a>' % (cls, root, esc(s), esc(t))
    return '<span class="%s">%s</span>' % (cls, esc(t))


def read_minutes(x):
    parts = list(x.get("summary", [])) + list(x.get("takeaways", []))
    parts += [t.get("text", "") for t in x.get("timeline", [])]
    j = x.get("judgment") or {}
    parts += [j.get("outcome", "")] + list(j.get("points", []))
    for p in x.get("principles", []):
        parts += [p.get("meaning", ""), p.get("inThisCase", "")]
    return max(1, round(len(" ".join(parts).split()) / 210))


def warn_words(x):
    blob = json.dumps({k: v for k, v in x.items() if k in (
        "title", "hook", "summary", "judgment", "principles", "takeaways", "timeline")}, ensure_ascii=False)
    return sorted({m.group(0).lower() for m in WATCH.finditer(blob)})


# ---------- law finder data ----------
prov = {}
for x in episodes:
    for m in x.get("lawMapping", []):
        o = m.get("old") or {}
        sec = re.sub(r"(\d)\s*-\s*([A-Za-z])\b", r"\1\2", o.get("section", ""))  # 120-B -> 120B
        if not sec:
            continue
        code = act_code(o.get("act", ""))
        slug = "%s-%s" % (code, slug_words(sec))
        p = prov.setdefault(slug, {"slug": slug, "code": code, "act": o.get("act", ""), "section": sec,
                                   "title": o.get("title", ""), "url": o.get("url"), "news": [], "changes": [], "eps": []})
        if m.get("status") and isinstance(m.get("status"), str):
            p.setdefault("status", m["status"].strip())
        n = m.get("new")
        if n:
            tup = (n.get("act", ""), n.get("section", ""), n.get("title", ""), n.get("url"))
            if tup not in p["news"]:
                p["news"].append(tup)
        ch = m.get("change")
        if ch and len(p["changes"]) < 2 and not any(norm(ch)[:30] == norm(c)[:30] for c in p["changes"]):
            p["changes"].append(ch)
        if x not in p["eps"]:
            p["eps"].append(x)
        m["_prov"] = slug
PAGES = {s: p for s, p in prov.items() if len(p["eps"]) >= 2}  # only these get their own page


def prov_label(p):
    s = "%s %s" % (p["section"], ACT_SHORT.get(p["code"], p["act"]))
    if p.get("status"):
        return s + " (%s)" % p["status"]
    if p["news"]:
        a, sec = p["news"][0][0], p["news"][0][1]
        now = "%s %s" % (sec, ACT_SHORT.get(act_code(a), a))
        if re.sub(r"\W", "", now).lower() != re.sub(r"\W", "", s).lower():
            s += " (now %s)" % now
    return s


# ---------- share images ----------
FONTS_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"]
FONTS_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]


def _font(paths, size):
    from PIL import ImageFont
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return None


def make_og(x):
    """One 1200x630 share image per episode. Returns a site path, or None if Pillow/fonts are missing."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    court, year = fact(x, "Court"), fact(x, "Year")
    stamp = hashlib.md5(("%s|%s|%s" % (x["title"], court, year)).encode("utf-8")).hexdigest()[:6]
    path = "assets/og/%s-%s.png" % (x["id"], stamp)
    if os.path.exists(path):
        return path
    big, mid, small = _font(FONTS_BOLD, 66), _font(FONTS_REG, 34), _font(FONTS_REG, 28)
    if not (big and mid and small):
        return None
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), (122, 31, 43))
    d = ImageDraw.Draw(im)
    d.rectangle([36, 36, W - 36, H - 36], outline=(217, 178, 95), width=4)
    d.text((84, 84), "EPISODE %d" % x["n"], font=mid, fill=(217, 178, 95))
    lines, cur = [], ""
    for w in x["title"].split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=big) > W - 168 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    lines.append(cur)
    y = 150
    for ln in lines[:4]:
        d.text((84, y), ln, font=big, fill=(250, 248, 244))
        y += 84
    foot = " · ".join(v for v in (court, year) if v)
    if foot:
        d.text((84, H - 140), foot, font=small, fill=(240, 220, 180))
    d.text((84, H - 96), site["title"] + "  |  " + site["tagline"], font=small, fill=(250, 248, 244))
    os.makedirs("assets/og", exist_ok=True)
    im.save(path, optimize=True)
    return path


def make_thumb(x):
    """1280x720 YouTube thumbnail with the case name in big type -> assets/thumbs/<id>.png (upload it to the video).
    Returns the path, or None if Pillow/fonts are missing. Same input gives the same file, so no noisy commits."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    W, H = 1280, 720
    text = (x.get("caseName") or x["title"]).strip()
    text = text[0].upper() + text[1:]
    sub = " · ".join(v for v in (fact(x, "Court").split(" (")[0], fact(x, "Year")) if v)
    if not _font(FONTS_BOLD, 40):
        return None
    im = Image.new("RGB", (W, H), (122, 31, 43))
    d = ImageDraw.Draw(im)
    d.rectangle([28, 28, W - 28, H - 28], outline=(217, 178, 95), width=5)
    box_w, box_h = W - 180, 400
    lines = []
    for size in range(150, 55, -6):               # biggest type that fits in at most 4 lines
        f = _font(FONTS_BOLD, size)
        lines, cur = [], ""
        for w in text.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) > box_w and cur:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        if len(lines) <= 4 and len(lines) * size * 1.12 <= box_h and all(d.textlength(l, font=f) <= box_w for l in lines):
            break
    lh = int(size * 1.12)
    y = 170 + max(0, (box_h - lh * len(lines)) // 2)
    for ln in lines:
        d.text((90, y), ln, font=f, fill=(250, 248, 244))
        y += lh
    badge = _font(FONTS_BOLD, 46)
    d.rounded_rectangle([90, 70, 90 + 230, 140], radius=14, fill=(217, 178, 95))
    d.text((112, 80), "EP %d" % x["n"], font=badge, fill=(122, 31, 43))
    small = _font(FONTS_REG, 38)
    d.text((90, H - 130), (sub + "  ·  " if sub else "") + "Judgment explained", font=small, fill=(240, 220, 180))
    d.text((90, H - 82), site["title"], font=small, fill=(250, 248, 244))
    os.makedirs("assets/thumbs", exist_ok=True)
    path = "assets/thumbs/%s.png" % x["id"]
    im.save(path, optimize=True)
    return path


# ---------- shared page shell ----------
# Short fingerprint of the CSS and JS, added to their links so returning visitors never see new pages with old styles.
ASSET_VER = hashlib.md5(open("assets/style.css", "rb").read() + open("assets/app.js", "rb").read()).hexdigest()[:8]
def ga_snippet(noindex=False):
    if not GA_ID or noindex:
        return ""
    return ('<script async src="https://www.googletagmanager.com/gtag/js?id=%(i)s"></script>\n'
            '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}'
            "gtag('js',new Date());gtag('config','%(i)s');</script>\n" % {"i": GA_ID})


def seo_meta(keywords=None):
    """Author, keywords and geo meta tags (values come from site.json 'seo'; a page can pass its own keywords)."""
    sc = site.get("seo") or {}
    out = []
    if sc.get("author"):
        out.append('<meta name="author" content="%s">' % esc(sc["author"]))
    kw = list(keywords or []) or list(sc.get("keywords") or [])
    if kw:
        out.append('<meta name="keywords" content="%s">' % esc(", ".join(kw)))
    g = sc.get("geo") or {}
    if g.get("region"):
        out.append('<meta name="geo.region" content="%s">' % esc(g["region"]))
    if g.get("placename"):
        out.append('<meta name="geo.placename" content="%s">' % esc(g["placename"]))
    if g.get("position"):
        out.append('<meta name="geo.position" content="%s">' % esc(g["position"]))
        out.append('<meta name="ICBM" content="%s">' % esc(g["position"].replace(";", ", ")))
    out.append('<meta name="distribution" content="global">')
    out.append('<meta name="rating" content="general">')
    return "\n".join(out) + "\n"


def head(title, desc, canonical, depth, extra="", og_type="website", image_path=None, prev=None, nxt=None, noindex=False, keywords=None):
    root = "../" * depth
    img = ""
    ip = image_path or (site.get("ogImage") if site.get("ogImage") and os.path.exists(site.get("ogImage", "")) else None)
    if ip:
        img_url = "%s/%s" % (BASE, ip)
        img = ('<meta property="og:image" content="%s">\n<meta property="og:image:width" content="1200">\n'
               '<meta property="og:image:height" content="630">\n<meta name="twitter:image" content="%s">\n'
               % (esc(img_url), esc(img_url)))
    pn = ""
    if prev:
        pn += '<link rel="prev" href="%s">\n' % esc(ep_url(prev))
    if nxt:
        pn += '<link rel="next" href="%s">\n' % esc(ep_url(nxt))
    rss = LINKS.get("rss")
    rss_tag = ('<link rel="alternate" type="application/rss+xml" title="%s" href="%s">\n'
               % (esc(site["title"]), esc(rss))) if rss else ""
    robots = "noindex" if noindex else "index, follow, max-image-preview:large"
    return """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<meta name="robots" content="%(robots)s">
<meta name="theme-color" content="#7a1f2b" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#1d1916" media="(prefers-color-scheme: dark)">
<meta name="color-scheme" content="light dark">
%(seo)s<link rel="canonical" href="%(canon)s">
<link rel="alternate" hreflang="en-IN" href="%(canon)s">
<link rel="alternate" hreflang="x-default" href="%(canon)s">
%(pn)s%(rss)s<meta property="og:site_name" content="%(site)s">
<meta property="og:type" content="%(ogt)s">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(canon)s">
<meta property="og:locale" content="en_IN">
<meta name="twitter:card" content="%(card)s">
<meta property="og:image:alt" content="%(site)s podcast cover art">
<meta name="twitter:title" content="%(title)s">
<meta name="twitter:description" content="%(desc)s">
%(img)s<link rel="icon" type="image/svg+xml" href="%(fav)s">
<link rel="preload" href="%(root)sassets/fonts/source-serif-4-latin-700-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preconnect" href="https://i.ytimg.com">
<link rel="stylesheet" href="%(root)sassets/style.css?v=%(ver)s">
%(ga)s%(extra)s</head>
""" % dict(lang=site.get("lang", "en"), title=esc(title), desc=esc(desc), canon=esc(canonical), site=esc(site["title"]),
           ogt=og_type, card="summary_large_image" if img else "summary", img=img, pn=pn, rss=rss_tag,
           root=root, extra=extra, robots=robots, ver=ASSET_VER, fav=FAVICON, ga=ga_snippet(noindex), seo=seo_meta(keywords))


LOGO_SHAPES = (
    '<path d="M24 10v25M16.5 36.5h15M11 15.5h26" fill="none" stroke="%(fg)s" stroke-width="2.6" stroke-linecap="round"/>'
    '<circle cx="24" cy="10" r="2.6" fill="%(fg)s"/>'
    '<path d="M11 15.5 6.5 27M11 15.5 15.5 27M37 15.5 32.5 27M37 15.5 41.5 27" fill="none" stroke="%(fg)s" stroke-width="1.6" stroke-linecap="round"/>'
    '<path d="M5 27h12a6 6 0 0 1-12 0zM31 27h12a6 6 0 0 1-12 0z" fill="%(fg)s"/>'
)
FAVICON = ("data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="11" fill="#7a1f2b"/>'
    + LOGO_SHAPES % {"fg": "#ffffff"} + '</svg>'))


def logo_svg():
    return ('<svg class="logo" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true" focusable="false">'
            '<rect width="48" height="48" rx="11" style="fill:var(--accent)"/>' + LOGO_SHAPES % {"fg": "var(--accent-ink)"}
            ).replace('stroke="var(--accent-ink)"', 'style="stroke:var(--accent-ink)"').replace('fill="var(--accent-ink)"', 'style="fill:var(--accent-ink)"') + '</svg>'


# Main menu: (path, label, shown in the desktop bar). The rest sit in the phone/tablet menu and in the footer, so the bar
# stays on one line.
NAV = [("#episodes", "Episodes", True), ("tags/", "Tags", True), ("laws/", "Law finder", True), ("key-rulings/", "Key rulings", True),
       ("glossary/", "Glossary", True), ("case-files/", "Case files", False), ("#about", "About", False)]


def header(depth):
    root = "../" * depth
    links = "".join('<a%s href="%s%s">%s</a>' % ("" if bar else ' class="xtra"', root, esc(p), esc(l)) for p, l, bar in NAV)
    # The one-line script folds the menu before the first paint, so the page does not jump when app.js arrives.
    return """<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap bar">
<a class="brand" href="%(r)s">%(logo)s<span class="wm"><span class="nm">%(t)s</span><span class="sub">Indian court cases, explained</span></span></a>
<button class="menubtn" type="button" aria-expanded="false" aria-controls="mainnav" hidden><span class="burger" aria-hidden="true"></span><span class="ml">Menu</span></button>
<nav id="mainnav" aria-label="Main">%(links)s<a class="navsearch" href="%(r)s#q"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path d="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><span>Search</span></a></nav>
</div></header>
<script>(function(t){t.classList.add("has-menu");t.querySelector(".menubtn").hidden=false})(document.querySelector(".top"))</script>
""" % dict(r=root or "./", t=esc(site["title"]), logo=logo_svg(), links=links)


def footer(extra_disclaimer="", depth=0):
    root = "../" * depth
    ext = '<a href="%s" target="_blank" rel="noopener">%s</a>'
    more = ""
    if FEEDBACK_URL:
        more += ext % (esc(FEEDBACK_URL), "Send feedback") + ext % (esc(FEEDBACK_URL), "Sponsor an episode")
    if SUPPORT_URL:
        more += ext % (esc(SUPPORT_URL), "Support the show")
    fab = ('<a class="fab" id="feedback" href="%s" target="_blank" rel="noopener">'
           '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><path fill="currentColor" '
           'd="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/></svg>'
           '<span>Feedback</span></a>\n' % esc(FEEDBACK_URL)) if FEEDBACK_URL else ""
    return """<footer class="foot"><div class="wrap">
<nav class="foot-links" aria-label="Explore the site">%s</nav>
<p class="foot-links">%s</p>
<p class="disc">%s</p>
<p class="small">© %s %s. Case notes are drawn from public court records.%s</p>
</div>
%s</footer>
""" % ("".join('<a href="%s%s">%s</a>' % (root, esc(p), esc(l)) for p, l, _b in NAV),
       platform_links(LINKS, plain=True) + more, esc(extra_disclaimer or site.get("disclaimer", "")), date.today().year, esc(site["title"]),
       " This site uses Google Analytics to count visits; it does not collect your name or email. If you choose to send us a form, your answers are stored in Google Forms." if GA_ID else "", fab)


PLATFORMS = [("spotify", "Spotify"), ("apple", "Apple Podcasts"), ("youtube", "YouTube"), ("rss", "RSS")]


def platform_links(ln, primary=False, plain=False):
    out = []
    for key, label in PLATFORMS:
        u = ln.get(key)
        if not u:
            continue
        if plain:
            out.append('<a href="%s" rel="noopener" target="_blank">%s</a>' % (esc(u), label))
        else:
            out.append('<a class="btn %s p-%s" href="%s" rel="noopener" target="_blank">%s</a>' % (
                "" if (primary and key == "spotify") else "ghost", key, esc(u), ("Listen on " + label) if (primary and key != "rss") else label))
    return "".join(out)


def apple_embed(ln):
    u = ln.get("apple") or ""
    m = re.match(r"^https://podcasts\.apple\.com/(.+)$", u)
    return ("https://embed.podcasts.apple.com/" + m.group(1).split("?")[0]) if m else ""


# ---------- episode page ----------
THEME_LABELS = {"criminal": "Criminal & forensic", "constitutional": "Constitutional & rights", "civil": "Civil & human drama",
                "family": "Family & personal law", "privacy": "Privacy & personal safety", "corporate": "Corporate & environment",
                "commercial": "Commercial & patent", "quirky": "Quirky, serious ruling"}


def fb_block(x, label=False):
    """Per-episode vote: Liked it / Not for me. Hidden until app.js runs; the choice is kept in this browser and sent to Google Analytics as episode_feedback."""
    return ('<div class="fb votebox" data-ep="%s" data-n="%d" hidden>'
            '<span class="fbl">Did you like this episode?</span>'
            '<button type="button" class="fbb" data-v="like" aria-pressed="false">&#128077; Yes, liked it</button>'
            '<button type="button" class="fbb" data-v="dislike" aria-pressed="false">&#128078; Not for me</button>'
            '<span class="fbt small" aria-live="polite"></span></div>' % (esc(x["id"]), x["n"]))


SPEED_TIP = '<p class="small speedtip">Listening tip: we recommend 1.5x speed. The player on this site starts at 1.5x, and you can change it any time.</p>'


def player_block(x):
    a = x.get("audio") or {}
    url = safe_url(a.get("url"))
    ln = x["listen"]
    up = related_eps(x, 1)   # offered when the audio ends
    parts = ['<section class="player" id="listen" aria-label="Listen to this episode" '
             'data-title="%s" data-num="%d" data-rss="%s" data-spotify="%s" data-apple="%s" data-id="%s" data-name="%s"%s>'
             % (esc(norm(x["title"])), x["n"], esc(LINKS.get("rss") or ""), esc(ln.get("spotifyShowId") or ""),
                esc(apple_embed(ln)), esc(x["id"]), esc(x["title"]),
                (' data-next="../%s/" data-nexttitle="%s"' % (esc(up[0]["slug"]), esc("EP%03d: %s" % (up[0]["n"], up[0]["title"])))) if up else "")]
    parts.append('<h2>Listen</h2>')
    parts.append(SPEED_TIP)
    parts.append('<audio controls preload="none"%s></audio>' % ((' src="%s"' % esc(url)) if url else " hidden"))
    parts.append('<div class="pbar"><span class="pstat" aria-live="polite"></span>'
                 '<button type="button" class="btn ghost speed" hidden aria-label="Playback speed">1.5×</button></div>')
    parts.append('<div class="embed" hidden></div>')
    parts.append('<div class="btns">%s</div>' % platform_links(ln))
    parts.append('<noscript><p class="small">Turn on JavaScript to play here, or use the links above.</p></noscript></section>')
    return "".join(parts)


def section(id_, title, body):
    return '<section class="sec" id="%s"><h2>%s</h2>%s</section>\n' % (id_, esc(title), body)


def coll_section(id_, title, body):
    """Open on desktop; app.js closes it on phones so the reader can skip past it."""
    return ('<section class="sec" id="%s"><details class="coll" open><summary><h2>%s</h2><span class="chev" aria-hidden="true"></span></summary>'
            '<div class="collbody">%s</div></details></section>\n' % (id_, esc(title), body))


def ul(items):
    return "<ul>%s</ul>" % "".join("<li>%s</li>" % esc(i) for i in items)


def map_cell(side):
    if not side:
        return '<div class="mc none">—</div>'
    u = safe_url(side.get("url"))
    sec = esc(side.get("section", ""))
    sec_html = ('<a href="%s" rel="noopener" target="_blank">%s</a>' % (esc(u), sec)) if u else sec
    return ('<div class="mc"><span class="act">%s</span><strong>%s</strong><span class="ttl">%s</span></div>'
            % (esc(side.get("act", "")), sec_html, esc(side.get("title", ""))))


def yt_id(x):
    m = re.search(r"[?&]v=([\w-]{6,})$", x.get("ytUrl", ""))
    return m.group(1) if m else ""


def placeholder(x):
    """Branded 16:9 stand-in for an episode that has no YouTube video (yet), so every card has an image."""
    return ('<span class="thumb ph" role="img" aria-label="Episode %d"><svg viewBox="0 0 48 48" aria-hidden="true" focusable="false">%s</svg>'
            '<b>EP%03d</b></span>' % (x["n"], LOGO_SHAPES % {"fg": "currentColor"}, x["n"]))


def cover_override(x):
    """Optional hand-made cover: data/covers/<id>.webp (square) beats the YouTube image when the YouTube frame is wrong."""
    p = "data/covers/%s.webp" % x["id"]
    return p if os.path.exists(p) else ""


def card_thumb(x, big=False, root=""):
    """Episode YouTube thumbnail for lists (public, free). The art is square inside a 16:9 frame, so lists crop to a
    square from the large image. YouTube serves a 120px grey stand-in when the large image is missing; the onload
    check swaps to mqdefault (which always exists) in that case, and onerror does the same if the request fails."""
    cov = cover_override(x)
    if cov:
        return '<img class="thumb" src="%s%s" width="720" height="720" loading="%s" alt="">' % (root, esc(cov), "eager" if big else "lazy")
    v = yt_id(x)
    if not v:
        return placeholder(x)
    fb = "https://i.ytimg.com/vi/%s/mqdefault.jpg" % v
    # Phones show list art at 96px, so they get the 320px file instead of the 1280px one.
    small = "" if big else '<source media="(max-width:640px)" srcset="%s">' % fb
    return ('<picture>' + small + '<img class="thumb" src="https://i.ytimg.com/vi/%s/maxresdefault.jpg" width="%d" height="%d" loading="%s" alt="" '
            'referrerpolicy="no-referrer" onload="if(this.naturalWidth&lt;=120){this.onload=null;this.src=\'%s\'}" '
            'onerror="this.onerror=null;this.src=\'%s\'"></picture>' % (v, 720, 720, "eager" if big else "lazy", fb, fb)).replace("&lt;", "<")


def related_eps(x, k=4):
    """The closest other cases: shared tags count double, then shared topics, then the nearest episode number."""
    tg, tp = {slug_words(t) for t in x.get("tags", [])}, set(x.get("topics", []))

    def score(r):
        return 2 * len(tg & {slug_words(t) for t in r.get("tags", [])}) + len(tp & set(r.get("topics", [])))
    return [r for r in sorted((r for r in episodes if r is not x), key=lambda r: (-score(r), abs(r["n"] - x["n"])))[:k] if score(r)]


def render_episode(x, prev, nxt):
    url = ep_url(x)
    desc = page_desc(x)
    title = page_title(x)
    topics = x.get("topics", [])
    court, year = fact(x, "Court"), fact(x, "Year")
    mins = read_minutes(x)
    og = make_og(x)
    make_thumb(x)
    kw = ([x["caseName"]] if x.get("caseName") else []) + list(x.get("tags", [])) + list(topics)

    graph = [
        {"@type": "PodcastEpisode", "@id": url + "#episode", "url": url, "name": x["title"],
         "description": x["hook"], "episodeNumber": x["n"], "inLanguage": site.get("lang", "en"),
         "keywords": ", ".join(kw),
         "partOfSeason": {"@type": "PodcastSeason", "seasonNumber": x["season"], "name": "Season %d" % x["season"],
                          "url": season_url(x["season"])},
         "partOfSeries": {"@type": "PodcastSeries", "name": site["title"], "url": BASE + "/"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["title"], "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "EP%03d" % x["n"], "item": url}]},
    ]
    if og:
        graph[0]["image"] = "%s/%s" % (BASE, og)
    if x.get("ytUrl"):
        graph[0]["sameAs"] = [x["ytUrl"]]
    a = x.get("audio") or {}
    if a.get("date"):
        graph[0]["datePublished"] = a["date"]
    if safe_url(a.get("url")):
        graph[0]["associatedMedia"] = {"@type": "AudioObject", "contentUrl": safe_url(a["url"]), "encodingFormat": "audio/mpeg"}
    ld = jsonld({"@context": "https://schema.org", "@graph": graph})
    out = [head(title, desc, url, 2, extra=ld + "\n", og_type="article", image_path=og, prev=prev, nxt=nxt, keywords=kw)]
    out.append("<body>\n" + header(2))
    out.append('<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">%s</a> › <span>EP%03d</span></nav>\n'
               % (esc(site["title"]), x["n"]))
    meta = " · ".join(v for v in (court, year, "%d min read" % mins) if v)
    out.append('<article>\n<header class="eph"><p class="kicker"><a href="../../seasons/%d/">Season %d</a> · Episode %d%s%s%s</p><h1>%s</h1><p class="hook">%s</p>'
               '<p class="meta">%s</p>' % (x["season"], x["season"], x["sep"], (" · EP%03d" % x["n"]) if x["season"] > 1 else "",
                                           (" · " + esc(nice_date(a["date"]))) if a.get("date") else "",
                                           (" · " + esc(case_label(x))) if case_label(x) else "", esc(x["title"]),
                                           esc(x["hook"]), esc(meta)))
    if topics:
        out.append('<p class="chips">%s</p>' % "".join(
            '<a class="chip" href="../../topics/%s/">%s</a>' % (esc(slug_words(t)), esc(t)) for t in topics))
    # v26: optional social block (hashtags + share links). Absent in older episodes, so their pages are unchanged.
    soc = x.get("social") if isinstance(x.get("social"), dict) else {}
    tags = [t for t in (soc.get("hashtags") or []) if isinstance(t, str) and re.fullmatch(r"#\w{2,40}", t)]
    # Hashtags are not shown on the page any more (clutter); the one share row below replaces the caption line.
    cap = soc.get("caption") if isinstance(soc.get("caption"), str) else ""
    if False and cap:  # retired: one share row only
        msg = quote(cap + " " + url)
        out.append('<p class="meta">Share this case: <a href="https://wa.me/?text=%s" rel="noopener" target="_blank">WhatsApp</a> &middot; '
                   '<a href="https://twitter.com/intent/tweet?text=%s" rel="noopener" target="_blank">X</a> &middot; '
                   '<a href="https://www.linkedin.com/sharing/share-offsite/?url=%s" rel="noopener" target="_blank">LinkedIn</a></p>'
                   % (msg, msg, quote(url, safe="")))
    out.append('</header>\n')
    img_at = len(out)
    vid = re.search(r"[?&]v=([\w-]{6,})$", x.get("ytUrl", ""))
    cov = cover_override(x)
    if cov:
        out.append('<img class="epimg" src="../../%s" width="720" height="720" style="aspect-ratio:1/1;object-fit:cover;max-width:480px" '
                   'alt="Episode %d: %s" fetchpriority="high">\n' % (esc(cov), x["n"], esc(x["title"])))
    elif vid and og:
        # The episode's own YouTube thumbnail (public, free). Falls back: HD -> standard size -> generated card.
        v = vid.group(1)
        out.append(
            '<a class="epimg-link" href="%s" rel="noopener" target="_blank" aria-label="Watch EP%03d on YouTube">'
            '<img class="epimg" src="https://i.ytimg.com/vi/%s/maxresdefault.jpg" width="720" height="720" '
            'style="aspect-ratio:1/1;object-fit:cover;max-width:480px" alt="Episode %d thumbnail: %s" fetchpriority="high" '
            'referrerpolicy="no-referrer" onerror="if(!this.dataset.f){this.dataset.f=1;'
            'this.src=\'https://i.ytimg.com/vi/%s/hqdefault.jpg\'}else{this.parentNode.remove()}"></a>\n'
            % (esc(x["ytUrl"]), x["n"], v, x["n"], esc(x["title"]), v))
    # No generated title card: the page already shows the title, so with no cover art the image is left out.

    img_html = "".join(out[img_at:])
    del out[img_at:]
    out.append(player_block(x) + "\n")
    share_text = "%s: %s" % (x["title"], url)
    out.append('<p class="share"><a class="btn ghost" rel="noopener" target="_blank" href="https://wa.me/?text=%s">Share on WhatsApp</a>'
               '<button type="button" class="btn ghost" data-copy="%s">Copy link</button>'
               '<button type="button" class="btn ghost" data-share="%s" data-url="%s" hidden>Share…</button></p>\n'
               % (quote(share_text), esc(url), esc(x["title"]), esc(url)))
    out.append(img_html)  # cover art sits under the player, after the one share row

    keep = [f for f in x.get("facts", []) if re.search(r"offen[cs]e date|incident date|legal question|evidence", f.get("label", ""), re.I)]
    if keep:
        out.append('<dl class="facts">%s</dl>\n' % "".join(
            "<div><dt>%s</dt><dd>%s</dd></div>" % (esc(f.get("label")), esc(f.get("value"))) for f in keep))

    toc, body = [], []
    if x.get("summary"):
        toc.append(("summary", "The case in brief"))
        body.append(section("summary", "The case in brief", "".join("<p>%s</p>" % esc(p) for p in x["summary"])))
    if x.get("timeline"):
        toc.append(("timeline", "Timeline"))
        items = "".join('<li%s><time>%s</time><div><strong>%s</strong><p>%s</p></div></li>' % (
            ' class="key"' if t.get("key") else "", esc(t.get("date")), esc(t.get("title")), esc(t.get("text")))
            for t in x["timeline"])
        body.append(section("timeline", "Timeline", '<ol class="tl">%s</ol>' % items))
    j = x.get("judgment")
    if j:
        toc.append(("judgment", "What the court decided"))
        b = '<p class="outcome">%s</p>' % esc(j.get("outcome", ""))
        if j.get("points"):
            b += "<h3>Key holdings</h3>" + ul(j["points"])
        body.append(section("judgment", "What the court decided", b))
    if x.get("takeaways"):
        toc.append(("takeaways", "Key takeaways"))
        body.append('<section class="sec learn" id="takeaways"><h2>Key takeaways</h2>%s</section>\n' % ul(x["takeaways"]))
    if x.get("principles"):
        toc.append(("principles", "Legal principles"))
        items = ""
        for p in x["principles"]:
            lat = ' <em class="latin">%s</em>' % esc(p["latin"]) if p.get("latin") else ""
            items += ('<div class="pr"><h3>%s%s</h3><p>%s</p><p class="case"><strong>In this case:</strong> %s</p></div>'
                      % (esc(p.get("name")), lat, esc(p.get("meaning")), esc(p.get("inThisCase"))))
        body.append(coll_section("principles", "Legal principles", items))
    if x.get("lawMapping") or x.get("lawNote"):
        toc.append(("law", "The law then and now"))
        b = ""
        if x.get("lawNote"):
            b += '<p class="note">%s</p>' % esc(x["lawNote"])
        rows = ""
        for m in x.get("lawMapping", []):
            more = ""
            if m.get("_prov") in PAGES:
                pg = PAGES[m["_prov"]]
                more = ' <a class="more" href="../../laws/%s/">See all %d episodes on this provision →</a>' % (esc(pg["slug"]), len(pg["eps"]))
            rows += ('<li class="map">%s<span class="arrow" aria-hidden="true">→</span>%s<p class="chg">%s%s</p></li>'
                     % (map_cell(m.get("old")), map_cell(m.get("new")), esc(m.get("change", "")), more))
        if rows:
            b += ('<p class="small">Left: the law applied to this case. Right: the matching provision today '
                  '(the new criminal codes apply only to offences on or after 1 July 2024).</p>'
                  '<ul class="maps">%s</ul>' % rows)
        body.append(coll_section("law", "The law then and now", b))
    if x.get("sources"):
        toc.append(("sources", "Sources"))
        items = ""
        for s in x["sources"]:
            u = safe_url(s.get("url"))
            items += '<li>%s</li>' % (('<a href="%s" rel="noopener" target="_blank">%s</a>' % (esc(u), esc(s.get("label")))) if u else esc(s.get("label")))
        body.append(section("sources", "Sources", "<ul class='src'>%s</ul>" % items))

    if toc:
        out.append('<nav class="toc" aria-label="On this page"><strong>On this page</strong> %s</nav>\n' %
                   " ".join('<a href="#%s">%s</a>' % (i, esc(t)) for i, t in toc))
    out.extend(body)

    if x.get("tags"):
        out.append('<section class="sec" id="tags"><h2>Tags</h2><p class="chips tags">%s</p></section>\n' % "".join(tag_chip(t, "../../") for t in x["tags"]))
    related = related_eps(x)
    if related:
        out.append('<section class="sec" id="more"><h2>More cases like this</h2><ul class="relcards">%s</ul></section>\n' % "".join(
            '<li><a href="../%s/">%s<span class="rt"><span class="num">EP%03d%s</span><strong>%s</strong><span class="rh">%s</span></span></a></li>' % (
                esc(r["slug"]), card_thumb(r, root="../../"), r["n"], (" · " + esc(case_label(r))) if case_label(r) else "", esc(r["title"]), esc(short(r["hook"], 110)))
            for r in related))

    out.append('<div class="endfb">')
    out.append(fb_block(x, True))
    if FEEDBACK_URL:
        out.append('<p class="small feedbackline">Spotted a mistake, or want a case covered? <a href="%s" target="_blank" rel="noopener">Send feedback</a></p>' % esc(FEEDBACK_URL))
    out.append('</div>\n')
    out.append('<nav class="pn" aria-label="Episode navigation">')
    out.append(('<a class="prev" href="../%s/"><small>← Previous</small><span>EP%03d · %s</span></a>' % (esc(prev["slug"]), prev["n"], esc(prev["title"]))) if prev else "<span></span>")
    out.append(('<a class="next" href="../%s/"><small>Next →</small><span>EP%03d · %s</span></a>' % (esc(nxt["slug"]), nxt["n"], esc(nxt["title"]))) if nxt else "<span></span>")
    out.append('</nav>\n</article>\n</main>\n')
    out.append(footer(x.get("disclaimer", ""), 2))
    out.append('<script src="../../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


# ---------- law finder ----------
def ep_list(eps, depth):
    root = "../" * depth
    return '<ul class="rel">%s</ul>' % "".join(
        '<li><a href="%sepisodes/%s/"><span class="num">EP%03d</span> %s</a></li>' % (root, esc(r["slug"]), r["n"], esc(label_with_case(r)))
        for r in sorted(eps, key=lambda r: r["n"]))


def render_topic(t):
    url = "%s/topics/%s/" % (BASE, t["slug"])
    n = len(t["eps"])
    cases = [case_label(x) for x in sorted(t["eps"], key=lambda r: -r["n"]) if case_label(x)][:3]
    desc = short("%s: %d Indian court case%s explained in plain English, with timelines, rulings and the law%s." % (
        t["name"], n, "" if n == 1 else "s", (", including " + ", ".join(cases)) if cases else ""), 158)
    title = "%s cases in India: judgments explained | %s" % (t["name"], site["title"])
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "%s cases" % t["name"], "url": url, "description": desc,
         "inLanguage": site.get("lang", "en")},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["title"], "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": t["name"], "item": url}]}]})
    out = [head(title, desc, url, 2, extra=ld + "\n")]
    out.append("<body>\n" + header(2) + '<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">%s</a> › <span>%s</span></nav>\n' % (esc(site["title"]), esc(t["name"])))
    out.append('<article><header class="eph"><p class="kicker">Topic</p><h1>%s cases</h1><p class="hook">%d episode%s on this topic.</p></header>\n'
               % (esc(t["name"]), n, "" if n == 1 else "s"))
    out.append('<section class="sec" id="episodes"><h2>Episodes</h2><ul class="cards">%s</ul></section>\n' % "".join(
        card_html(x, "../../") for x in sorted(t["eps"], key=lambda r: -r["n"])))
    out.append(outcome_list(sorted(t["eps"], key=lambda r: -r["n"]), "../../"))
    out.append(law_chips(t["eps"], "../../"))
    others = [o for o in TOPICS.values() if o is not t]
    if others:
        out.append('<section class="sec"><h2>Other topics</h2><p class="chips">%s</p></section>\n' % "".join(
            '<a class="chip" href="../%s/">%s</a>' % (esc(o["slug"]), esc(o["name"])) for o in sorted(others, key=lambda o: o["name"])))
    out.append('<p class="note">%s</p>\n</article></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=2) + '<script src="../../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


_GLOSS = {}


def tag_meaning(name):
    """Plain-English meaning of a tag that is also a glossary term (same wording, or the same words in another form)."""
    if not _GLOSS:
        for e in glossary_entries():
            _GLOSS[norm(e["name"])] = e["meaning"]
        _GLOSS.setdefault("", "")
    k = norm(name)
    for c in (k, k.rstrip("s"), k + "s", "doctrine of " + k, "principle of " + k, k + " doctrine", k + " principle", "right to " + k, "the " + k):
        if _GLOSS.get(c):
            return _GLOSS[c]
    return ""


def outcome_list(eps, root):
    """What the court decided in each case: gives a tag page text of its own that the episode cards do not carry."""
    rows = ['<li><a href="%sepisodes/%s/#judgment">%s</a><p>%s</p></li>' % (root, esc(x["slug"]), esc(case_label(x) or x["title"]), esc(x["judgment"]["outcome"]))
            for x in eps if (x.get("judgment") or {}).get("outcome")]
    return section("decided", "What the courts decided", '<ul class="decided">%s</ul>' % "".join(rows)) if rows else ""


def law_chips(eps, root):
    """Provisions that came up in these cases and have their own page, most used first."""
    c = {}
    for x in eps:
        for sl in {m.get("_prov") for m in x.get("lawMapping", [])}:
            if sl in PAGES:
                c[sl] = c.get(sl, 0) + 1
    top = sorted(c, key=lambda sl: (-c[sl], sl))[:8]
    return section("provisions", "Laws in these cases", '<p class="chips">%s</p>' % "".join(
        '<a class="chip" href="%slaws/%s/">%s</a>' % (root, esc(sl), esc("%s %s" % (PAGES[sl]["section"], ACT_SHORT.get(PAGES[sl]["code"], "")))) for sl in top)) if top else ""


def render_tag(t):
    url = "%s/tags/%s/" % (BASE, t["slug"])
    eps = sorted(t["eps"], key=lambda r: -r["n"])
    n = len(eps)
    group = tag_group(t["name"])
    nm = t["name"]
    soft = nm[:1].lower() + nm[1:] if len(nm) > 1 and nm[1:2].islower() else nm   # "Death penalty" -> "death penalty"; "DNA evidence" stays
    if nm == "Constitution Bench":
        lead = "decided by a Constitution Bench of the Supreme Court"
    else:
        lead = {"Courts": "heard in the %s" % nm, "Places": "set in %s" % nm, "Laws and acts": "involving the %s" % nm,
                "Cases and events": "on the %s" % nm}.get(group, "on %s" % soft)
    desc = short("%d Indian court case%s %s, explained in plain English with timelines, rulings and the law: %s." % (
        n, "" if n == 1 else "s", lead, "; ".join(case_label(x) or x["title"] for x in eps[:4])), 158)
    title = "%s: Indian court cases explained | %s" % (t["name"], site["title"])
    co = {}
    for x in eps:
        for o in x.get("tags", []):
            so = slug_words(o)
            if so != t["slug"] and so in TAG_PAGES:
                co[so] = co.get(so, 0) + 1
    related = sorted(co, key=lambda so: (-co[so], TAG_PAGES[so]["name"]))[:12]
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "%s cases" % t["name"], "url": url, "description": desc,
         "inLanguage": site.get("lang", "en"), "keywords": ", ".join([t["name"]] + [TAG_PAGES[so]["name"] for so in related[:6]]),
         "about": {"@type": "Thing", "name": t["name"]},
         "mainEntity": {"@type": "ItemList", "numberOfItems": n, "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "url": ep_url(x), "name": x["title"]} for i, x in enumerate(eps)]}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["title"], "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Tags", "item": BASE + "/tags/"},
            {"@type": "ListItem", "position": 3, "name": t["name"], "item": url}]}]})
    out = [head(title, desc, url, 2, extra=ld + "\n", keywords=[t["name"]] + [TAG_PAGES[so]["name"] for so in related[:6]])]
    out.append("<body>\n" + header(2) + '<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">%s</a> › <a href="../">Tags</a> › <span>%s</span></nav>\n'
               % (esc(site["title"]), esc(t["name"])))
    out.append('<article><header class="eph"><p class="kicker">Tag · %s</p><h1>%s: Indian court cases explained</h1><p class="hook">%d episode%s %s.</p>%s</header>\n'
               % (esc(group), esc(t["name"]), n, "" if n == 1 else "s", esc(lead),
                  ('<p><strong>What it means:</strong> %s</p>' % esc(tag_meaning(nm))) if group == "Legal ideas" and tag_meaning(nm) else ""))
    out.append('<section class="sec" id="episodes"><h2>Episodes</h2><ul class="cards">%s</ul></section>\n' % "".join(
        card_html(x, "../../") for x in eps))
    out.append(outcome_list(eps, "../../"))
    out.append(law_chips(eps, "../../"))
    if related:
        out.append('<section class="sec"><h2>Related tags</h2><p class="chips">%s<a class="chip" href="../">All tags →</a></p></section>\n' % "".join(
            '<a class="chip" href="../%s/">%s <small>(%d)</small></a>' % (esc(so), esc(TAG_PAGES[so]["name"]), len(TAG_PAGES[so]["eps"])) for so in related))
    out.append('<p class="note">%s</p>\n</article></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=2) + '<script src="../../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


def render_tags_index():
    url = BASE + "/tags/"
    groups = {}
    for tg in TAGS.values():
        groups.setdefault(tag_group(tg["name"]), []).append(tg)
    order = list(TAG_GROUPS) + [g for g in groups if g not in TAG_GROUPS]
    desc = short("Browse %d Indian court cases by tag: case and event names, courts, places, laws and acts, legal ideas and themes." % len(episodes), 158)
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "Tags", "url": url, "description": desc, "inLanguage": site.get("lang", "en")},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["title"], "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Tags", "item": url}]}]})
    out = [head("Browse cases by tag | %s" % site["title"], desc, url, 1, extra=ld + "\n")]
    out.append("<body>\n" + header(1) + '<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../">%s</a> › <span>Tags</span></nav>\n' % esc(site["title"]))
    out.append('<article><header class="eph"><p class="kicker">Browse</p><h1>Cases by tag</h1>'
               '<p class="lead">Every episode is tagged with the case or event it covers, the court, the place, the laws and the legal ideas in it. '
               'Tags shared by several cases open a page listing them; the rest go straight to their episode.</p>'
               '<div class="tools"><label class="sr" for="tq">Find a tag</label>'
               '<input id="tq" type="search" placeholder="Find a tag (e.g. Mumbai, death penalty, 26/11)" autocomplete="off"></div>'
               '<p class="small" id="tempty" hidden>No tag matches. <a id="tsearch" href="../">Search the episodes instead</a>.</p></header>\n')
    for g in order:
        tl = sorted(groups.get(g, []), key=lambda tg: tg["name"].lower())
        if not tl:
            continue
        chips = []
        for tg in tl:
            if tg["slug"] in TAG_PAGES:
                chips.append('<a class="chip" href="%s/">%s <small>(%d)</small></a>' % (esc(tg["slug"]), esc(tg["name"]), len(tg["eps"])))
            else:
                x = tg["eps"][0]
                chips.append('<a class="chip" href="../episodes/%s/">%s <small>EP%03d</small></a>' % (esc(x["slug"]), esc(tg["name"]), x["n"]))
        out.append('<section class="sec taggroup" id="%s"><h2>%s</h2><p class="chips">%s</p></section>\n' % (esc(slug_words(g)), esc(g), "".join(chips)))
    out.append('<p class="note">%s</p>\n</article></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=1) + '<script src="../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


def render_alias(x):
    """Short, stable link /go/ep021/ for YouTube/Spotify descriptions: no need to know the long page slug."""
    u = esc(ep_url(x))
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Redirecting…</title>'
            '<meta name="robots" content="noindex"><link rel="canonical" href="%s">'
            '<meta http-equiv="refresh" content="0; url=%s"></head>'
            '<body><p>Taking you to <a href="%s">%s</a>…</p></body></html>\n' % (u, u, u, esc(x["title"])))


def render_prov(p):
    label = prov_label(p)
    url = "%s/laws/%s/" % (BASE, p["slug"])
    title = "%s: %s | %s" % (label, short(p["title"], 60), site["title"])
    act_s = ACT_SHORT.get(p["code"], p["act"])
    if p["news"]:
        nw = ", ".join("%s of the %s" % (s, a) for a, s, _t, _u in p["news"])
        now_txt = "The matching provision today is %s." % nw
    else:
        now_txt = "It has not been replaced; the same provision applies today."
    n = len(p["eps"])
    desc = short("%s of the %s: %s. %s Seen in %d Courtroom Chronicles cases." % (p["section"], p["act"], p["title"], now_txt, n), 158)
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": label + ": " + p["title"], "url": url, "description": desc, "inLanguage": site.get("lang", "en")},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["title"], "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Law finder", "item": BASE + "/laws/"},
            {"@type": "ListItem", "position": 3, "name": label, "item": url}]}]})
    out = [head(title, desc, url, 2, extra=ld + "\n")]
    out.append("<body>\n" + header(2) + '<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">%s</a> › <a href="../">Law finder</a> › <span>%s</span></nav>\n'
               % (esc(site["title"]), esc(p["section"] + " " + act_s)))
    out.append('<article><header class="eph"><p class="kicker">Law finder</p><h1>%s</h1><p class="hook">%s</p></header>\n' % (esc(label), esc(p["title"])))
    mapcard = '<ul class="maps"><li class="map">%s<span class="arrow" aria-hidden="true">→</span>%s</li></ul>' % (
        map_cell({"act": p["act"], "section": p["section"], "title": p["title"], "url": p["url"]}),
        "".join(map_cell({"act": a, "section": s, "title": t, "url": u}) for a, s, t, u in p["news"]) if p["news"] else '<div class="mc none">Unchanged</div>')
    out.append('<section class="sec"><h2>Then and now</h2><p>%s of the %s covers: %s. %s</p>%s'
               '<p class="small">The new criminal codes apply only to offences on or after 1 July 2024. Older cases are still decided under the old law.</p></section>\n'
               % (esc(p["section"]), esc(p["act"]), esc(p["title"].lower() if p["title"] else "this provision"), esc(now_txt), mapcard))
    if p["changes"]:
        out.append(section("changes", "What changed", "<ul>%s</ul>" % "".join("<li>%s</li>" % esc(c) for c in p["changes"])))
    out.append(section("episodes", "Cases on this site where it mattered (%d)" % n, ep_list(p["eps"], 2)))
    out.append('<p class="note">%s</p>\n</article></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=2) + '<script src="../../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


EMPTY = ('<button type="button" class="btn ghost" id="lclear" hidden>Clear</button>'
         '<p class="empty" id="lempty" hidden>No matches. Try a shorter word, or clear the filter.</p>')


def render_laws_index():
    url = BASE + "/laws/"
    nprov = len(prov)
    desc = short("Look up Indian criminal and constitutional provisions (IPC, CrPC, Evidence Act, Constitution) and what replaced them "
                 "(BNS, BNSS, BSA), with the real cases where each one mattered.", 158)
    out = [head("Law finder: old and new Indian law, with cases | " + site["title"], desc, url, 1)]
    out.append("<body>\n" + header(1) + '<main id="main" class="wrap">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../">%s</a> › <span>Law finder</span></nav>\n' % esc(site["title"]))
    out.append('<h1>Law finder</h1><p class="lead">%d provisions that came up in the cases, shown as the law then and the law today.</p>\n'
               '<div class="tools"><label class="sr" for="lq">Filter provisions</label>'
               '<input id="lq" type="search" placeholder="Filter (e.g. 302, evidence, remission)" autocomplete="off">%s</div>\n' % (nprov, EMPTY))
    groups = {}
    for p in prov.values():
        groups.setdefault(p["code"], []).append(p)
    order = [c for c in ACT_ORDER if c in groups] + [c for c in groups if c not in ACT_ORDER]

    def secnum(p):
        m = re.search(r"(\d+)", p["section"])
        return (int(m.group(1)) if m else 9999, p["section"])
    out.append('<nav class="acttabs" aria-label="Jump to act">%s</nav>\n' % " ".join(
        '<a class="chip" href="#act-%s">%s</a>' % (esc(c), esc(ACT_SHORT.get(c, groups[c][0]["act"]))) for c in order))
    for code in order:
        ps = sorted(groups[code], key=secnum)
        out.append('<section class="sec lawgroup" id="act-%s"><h2>%s</h2><ul class="lawlist">' % (esc(code), esc(ps[0]["act"])))
        for p in ps:
            if p["slug"] in PAGES:
                link = '<a href="%s/">%s</a>' % (esc(p["slug"]), esc(prov_label(p)))
                cases = "%d cases" % len(p["eps"])
            else:
                r = p["eps"][0]
                link = '<a href="../episodes/%s/#law">%s</a>' % (esc(r["slug"]), esc(prov_label(p)))
                cases = "EP%03d" % r["n"]
            out.append('<li data-s="%s"><span class="ls">%s</span> <span class="lt">%s</span> <span class="lc">%s</span></li>' % (
                esc(search_norm(prov_label(p) + " " + p["title"])), link, esc(p["title"]), esc(cases)))
        out.append("</ul></section>\n")
    out.append('<p class="note">%s</p></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=1) + '<script src="../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


# ---------- glossary ----------
def glossary_entries():
    """Plain-English terms collected from every episode's 'principles', plus optional data/glossary.json extras."""
    ents = {}
    # Optional data/glossary-merge.json: {"Shared name": ["Episode wording 1", ...]} folds near-duplicate terms into one
    # entry that lists every case. Episode pages keep their own wording.
    alias = {}
    mpath = os.path.join("data", "glossary-merge.json")
    if os.path.isfile(mpath):
        try:
            for canon, variants in json.load(open(mpath, encoding="utf-8")).items():
                for v in [canon] + list(variants):
                    alias[norm(v)] = canon
        except Exception as ex:
            print("glossary-merge.json skipped:", ex)
    for x in episodes:
        for p in (x.get("principles") or []):
            name = (p.get("name") or "").strip()
            meaning = (p.get("meaning") or "").strip()
            if not name or not meaning:
                continue
            name = alias.get(norm(name), name)
            k = norm(name)
            e = ents.setdefault(k, {"name": name, "latin": "", "meaning": meaning, "eps": []})
            if p.get("latin") and not e["latin"]:
                e["latin"] = p["latin"].strip()
            if len(meaning) > len(e["meaning"]) and len(meaning) < 400:
                e["meaning"] = meaning
            if all(r["n"] != x["n"] for r in e["eps"]):
                e["eps"].append({"n": x["n"], "slug": x["slug"]})
    extra = os.path.join("data", "glossary.json")
    if os.path.isfile(extra):
        try:
            for it in json.load(open(extra, encoding="utf-8")):
                k = norm(it.get("name", ""))
                if k and it.get("meaning"):
                    e = ents.setdefault(k, {"name": it["name"], "latin": it.get("latin", ""), "meaning": it["meaning"], "eps": []})
                    e["meaning"] = it["meaning"]
                    e["latin"] = it.get("latin", e["latin"])
        except Exception as ex:
            print("glossary.json skipped:", ex)
    return sorted(ents.values(), key=lambda e: e["name"].lower())


def render_glossary():
    url = BASE + "/glossary/"
    ents = glossary_entries()
    desc = short("Plain-English meanings of %d legal terms and principles from Indian court cases, with the episodes where each one mattered." % len(ents), 158)
    out = [head("Legal terms in plain English: Indian law glossary | " + site["title"], desc, url, 1,
                extra=jsonld({"@context": "https://schema.org", "@type": "DefinedTermSet", "name": "Courtroom Chronicles legal glossary",
                              "url": url, "hasDefinedTerm": [{"@type": "DefinedTerm", "name": e["name"], "description": e["meaning"]} for e in ents]}))]
    out.append("<body>\n" + header(1) + '<main id="main" class="wrap">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../">%s</a> › <span>Glossary</span></nav>\n' % esc(site["title"]))
    out.append('<h1>Legal terms in plain English</h1><p class="lead">%d terms and principles from the cases, each explained in everyday words '
               'with the episodes where it mattered.</p>\n'
               '<div class="tools"><label class="sr" for="lq">Filter terms</label>'
               '<input id="lq" type="search" placeholder="Filter (e.g. murder, evidence, immunity)" autocomplete="off">%s</div>\n' % (len(ents), EMPTY))
    groups = {}
    for e in ents:
        L = e["name"][:1].upper()
        groups.setdefault(L if L.isalpha() else "#", []).append(e)
    out.append('<nav class="azbar" aria-label="Jump to letter">%s</nav>\n' % " ".join(
        '<a href="#g-%s">%s</a>' % (esc(L if L != "#" else "num"), esc(L)) for L in sorted(groups)))
    for L in sorted(groups):
        out.append('<section class="sec lawgroup" id="g-%s"><h2>%s</h2><ul class="lawlist glosslist">' % (esc(L if L != "#" else "num"), esc(L)))
        for e in groups[L]:
            eps = ", ".join('<a href="../episodes/%s/">EP%03d</a>' % (esc(r["slug"]), r["n"]) for r in sorted(e["eps"], key=lambda r: r["n"]))
            lat = (' <em class="lat">(%s)</em>' % esc(e["latin"])) if e["latin"] else ""
            m = e["meaning"]
            cut = re.search(r"(?<=[.!?;])\s", m[:160]) or re.search(r"\s", m[100:]) and None
            if len(m) > 180:
                at = cut.start() + 1 if cut else m.rfind(" ", 0, 120)
                meaning = '<details><summary>%s &hellip;</summary>%s</details>' % (esc(m[:at].rstrip(" ,;:")), esc(m[at:].lstrip()))
            else:
                meaning = esc(m)
            out.append('<li data-s="%s"><span class="ls">%s%s</span><span class="lt">%s</span><span class="lc">%s</span></li>' % (
                esc(search_norm(e["name"] + " " + e["latin"] + " " + e["meaning"])), esc(e["name"]), lat, meaning,
                ("Seen in " + eps) if eps else ""))
        out.append("</ul></section>\n")
    out.append('<p class="note">%s</p></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=1) + '<script src="../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


# ---------- key rulings ----------
def render_rulings():
    url = BASE + "/key-rulings/"
    eps = [x for x in sorted(episodes, key=lambda r: -r["n"]) if (x.get("judgment") or {}).get("points") or x.get("principles") or x.get("notableStatements")]
    desc = short("What the courts actually held: outcomes, key rulings and the principles applied in %d Indian cases, explained in plain English." % len(eps), 158)
    out = [head("Key rulings and legal principles from Indian cases | " + site["title"], desc, url, 1)]
    out.append("<body>\n" + header(1) + '<main id="main" class="wrap">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../">%s</a> › <span>Key rulings</span></nav>\n' % esc(site["title"]))
    out.append('<h1>Key rulings and principles</h1><p class="lead">What the court decided in each case, and the principles it applied, '
               'in plain words. Short quoted statements are verified against the judgment text; everything else is our summary.</p>\n'
               '<div class="tools"><label class="sr" for="lq">Filter rulings</label>'
               '<input id="lq" type="search" placeholder="Filter (e.g. murder, evidence, Article 21)" autocomplete="off">' + EMPTY + '</div>\n'
               '<p class="chips" id="rthemes" aria-label="Filter by theme"><button type="button" class="chip on" data-th="">All themes</button>%s</p>\n' % "".join(
                   '<button type="button" class="chip" data-th="%s">%s</button>' % (esc(k), esc(v)) for k, v in THEME_LABELS.items()))
    for x in eps:
        j = x.get("judgment") or {}
        out.append('<details class="lawgroup rcase" data-th="%s"><summary>EP%03d: %s</summary><div class="rbody">' % (
            esc(x.get("theme") or ""), x["n"], esc(label_with_case(x))))
        if j.get("outcome"):
            out.append('<p><strong>Outcome:</strong> %s</p>' % esc(j["outcome"]))
        for q in (x.get("notableStatements") or []):
            t = (q.get("text") or "").strip()
            if not t or len(t.split()) > 40:
                continue
            by = (q.get("by") or "The Court").strip()
            ctx = (q.get("context") or "").strip()
            out.append('<blockquote class="judgeq" data-s="%s"><p>\u201c%s\u201d</p><footer>%s%s</footer></blockquote>' % (
                esc(search_norm(t)), esc(t), esc(by), (" \u2014 " + esc(ctx)) if ctx else ""))
        out.append('<ul class="lawlist glosslist rl">')
        for p in (j.get("points") or []):
            out.append('<li data-s="%s"><span class="lt">%s</span></li>' % (esc(search_norm(p)), esc(p)))
        for p in (x.get("principles") or []):
            if p.get("name") and p.get("inThisCase"):
                out.append('<li data-s="%s"><span class="ls">%s</span><span class="lt">%s</span></li>' % (
                    esc(search_norm(p["name"] + " " + p["inThisCase"])), esc(p["name"]), esc(p["inThisCase"])))
        out.append('</ul><p><a href="../episodes/%s/">Listen and read the full case notes →</a></p></div></details>\n' % esc(x["slug"]))
    out.append('<p class="note">%s</p></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=1) + '<script src="../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


# ---------- case files and packs ----------
def render_casefiles(cf):
    url = BASE + "/case-files/"
    cases, packs = cf["cases"], cf["packs"]
    desc = short("Downloadable PDF case files and study packs of Indian court cases: timeline, ruling, principles, old and new law and sources.", 158)
    out = [head("Case files and study packs (PDF) | " + site["title"], desc, url, 1)]
    out.append("<body>\n" + header(1) + '<main id="main" class="wrap">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../">%s</a> › <span>Case files</span></nav>\n' % esc(site["title"]))
    out.append('<h1>Case files and study packs</h1><p class="lead">Each case file sets out the facts, timeline, what the court decided, the principles in plain English, '
               'old and new law, and sources. Study packs group cases for revision. Both update on their own when a new episode is published. '
               'Downloads are not on sale yet. <a class="want" data-pack="any" href="%s" target="_blank" rel="noopener">Tell us you want them</a> and we will let you know.</p>\n' % esc(want_url()))
    if not cases:
        out.append("<p>Case files are being prepared.</p>")
    if packs:
        out.append('<section class="sec"><h2>Study packs</h2><ul class="cards">')
        for p in packs:
            pk = p["pack"]
            eps = ", ".join("EP%03d" % x["n"] for x in sorted(p["cases"], key=lambda r: r["n"]))
            out.append('<li class="card pack"><h3>%s</h3><p>%s</p><p class="meta">%d cases: %s</p>'
                       '<p class="meta">Not on sale yet. <a class="want" data-pack="%s" href="%s" target="_blank" rel="noopener">I want this</a></p></li>' % (
                           esc(pk["title"]), esc(pk.get("blurb", "")), len(p["cases"]), esc(eps), esc(pk.get("slug", "")), esc(want_url(pk["title"]))))
        out.append("</ul></section>\n")
    sample = max(episodes, key=lambda r: (bool(r.get("judgment", {}).get("points")), len(r.get("timeline") or []) + len(r.get("principles") or []), -r["n"]), default=None)
    if sample:
        out.append('<p class="learn">Free sample: <a href="../episodes/%s/">EP%03d, %s</a> has the full case notes (facts, timeline, ruling, principles, law then and now, sources) on one page.</p>\n' % (
            esc(sample["slug"]), sample["n"], esc(sample["title"])))
    if cases:
        out.append('<section class="sec"><h2>Individual case files</h2>'
                   '<div class="tools"><label class="sr" for="lq">Filter case files</label>'
                   '<input id="lq" type="search" placeholder="Filter (e.g. privacy, bail, evidence)" autocomplete="off"></div>'
                   '<ul class="lawlist glosslist">')
        for c in cases:
            x = c["x"]
            out.append('<li data-s="%s"><span class="ls"><a href="../episodes/%s/">EP%03d</a></span><span class="lt">%s</span>'
                       '<span class="lc">%s</span></li>' % (
                           esc(search_norm(x["title"] + " " + " ".join(x.get("topics", [])) + " " + (x.get("theme") or "") + " " + search_extra(x))), esc(x["slug"]), x["n"], esc(label_with_case(x)),
                           esc(THEME_LABELS.get(x.get("theme"), ""))))
        out.append("</ul></section>\n")
    out.append('<p class="note">%s Sources in each file are links to public judgments and official texts; check details against the original judgment before relying on them.</p></main>\n' % esc(site.get("disclaimer", "")))
    out.append(footer(depth=1) + '<script src="../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


# ---------- index ----------
def season_chips():
    if len(SEASON_EPS) < 2:
        return ""
    chips = '<button type="button" class="chip on" data-season="">All seasons</button>'
    for num in sorted(SEASON_EPS, reverse=True):
        chips += '<button type="button" class="chip" data-season="%d">Season %d <small>(%d)</small></button>' % (num, num, len(SEASON_EPS[num]))
    return '<p class="chips" id="seasons" aria-label="Filter by season">%s</p>' % chips


def render_season(num):
    eps = SEASON_EPS[num]
    cfg = season_cfg(num)
    title = "Season %d | %s" % (num, site["title"])
    blurb = cfg.get("blurb") or "Season %d of %s: %d episode%s of Indian court cases explained in plain English." % (
        num, site["title"], len(eps), "" if len(eps) == 1 else "s")
    ld = jsonld({"@context": "https://schema.org", "@type": "PodcastSeason", "name": "Season %d" % num, "seasonNumber": num,
                 "url": season_url(num), "numberOfEpisodes": len(eps), "description": blurb,
                 "partOfSeries": {"@type": "PodcastSeries", "name": site["title"], "url": BASE + "/"}})
    out = [head(title, short(blurb, 158), season_url(num), 2, extra=ld + "\n")]
    out.append("<body>\n" + header(2) + '<main id="main" class="wrap ep">\n')
    out.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">%s</a> › <span>Season %d</span></nav>\n' % (esc(site["title"]), num))
    out.append('<article><header class="eph"><p class="kicker">Season %d</p><h1>%s: Season %d</h1><p class="hook">%s</p></header>\n'
               % (num, esc(site["title"]), num, esc(blurb)))
    others = [n for n in sorted(SEASON_EPS) if n != num]
    out.append('<ul class="cards">%s</ul>' % "".join(card_html(r, "../../") for r in sorted(eps, key=lambda r: -r["n"])))
    if others:
        out.append('<p class="chips">%s</p>' % "".join('<a class="chip" href="../%d/">Season %d →</a>' % (n, n) for n in others))
    out.append("</article>\n</main>\n" + footer(depth=2) + '<script src="../../assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


def short_court(x):
    """Short court name for cards: drops bench or jurisdiction detail in brackets and 'of India' / 'of Judicature at'."""
    c = re.split(r"\s*[;/]\s*", re.sub(r"\s*\([^)]*\)", "", fact(x, "Court")))[0].strip()
    c = re.sub(r"^Supreme Court of India$", "Supreme Court", c)
    m = re.match(r"^High Court of Judicature at (.+)$", c, re.I) or re.match(r"^High Court of (.+)$", c, re.I)
    if m:
        c = m.group(1).strip() + " High Court"
    return c


def fact_year(x):
    y = fact(x, "Year")
    cands = [y] if y else []
    cands += [f.get("value", "") for f in x.get("facts", []) if re.search(r"date|decid|judg", f.get("label", ""), re.I)]
    for v in cands:
        m = re.search(r"\b(1[89]\d\d|20\d\d)\b", v or "")
        if m:
            return m.group(1)
    return ""


def dur_label(d):
    """'00:14:08' -> '14 min' (rounded); '01:05:00' -> '1 h 5 min'. Empty if unknown."""
    m = re.match(r"^(?:(\d+):)?(\d+):(\d+)$", str(d or "").strip())
    if not m:
        return ""
    mins = int(m.group(1) or 0) * 60 + int(m.group(2)) + (1 if int(m.group(3)) >= 30 else 0)
    if mins < 1:
        return ""
    return "%d min" % mins if mins < 60 else ("%d h %d min" % (mins // 60, mins % 60) if mins % 60 else "%d h" % (mins // 60))


def hero_play(x):
    """'Play latest episode' button for the home hero (hidden until app.js runs; omitted when there is no audio)."""
    a = x.get("audio") or {}
    url = safe_url(a.get("url"))
    if not url:
        return ""
    return ('<p class="heroplay"><button type="button" class="cplay hero-play" hidden data-src="%s" data-id="%s" data-n="%d" data-title="%s" '
            'data-href="episodes/%s/"><span aria-hidden="true">&#9654;</span> Play latest episode</button>'
            '<button type="button" class="btn ghost" id="surprise" hidden>Surprise me</button></p>'
            % (esc(url), esc(x["id"]), x["n"], esc(x["title"]), esc(x["slug"])))


def card_actions(x, root=""):
    """Play button (hidden until app.js runs) plus the case notes link. Without audio only the link shows."""
    a = x.get("audio") or {}
    url = safe_url(a.get("url"))
    d = dur_label(a.get("duration"))
    play = ""
    if url:
        play = ('<button type="button" class="cplay" hidden data-src="%s" data-id="%s" data-n="%d" data-title="%s" data-href="%sepisodes/%s/" '
                '><span aria-hidden="true">&#9654;</span> <span class="pl">Play%s</span><span class="sr"> episode %d: %s</span></button>'
                % (esc(url), esc(x["id"]), x["n"], esc(x["title"]), root, esc(x["slug"]), (" · " + d) if d else "", x["n"], esc(x["title"])))
    # Linked tags sit just above the actions on every card (home, topic, tag and season lists).
    return card_tags(x, root) + '<div class="cact">%s<a class="cnotes" href="%sepisodes/%s/">Case notes</a></div>' % (play, root, esc(x["slug"]))


def card_tags(x, root=""):
    """Up to four linked tags under a card (only tags that have their own page), so lists link to tag pages."""
    ts = [t for t in x.get("tags", []) if slug_words(t) in TAG_PAGES][:4]
    if not ts:
        return ""
    return '<ul class="ctags" aria-label="Tags">%s</ul>' % "".join("<li>%s</li>" % tag_chip(t, root, "ctag") for t in ts)


def card_html(x, root=""):
    """One episode card: art, number, title, hook, court/year/theme, play and case notes. Same markup on every list."""
    meta = " · ".join(v for v in (short_court(x), fact_year(x)) if v)
    return ('<li class="card"><a href="%sepisodes/%s/">%s<span class="num">EP%03d</span><h3>%s</h3></a>'
            '<p class="hook">%s</p><p class="meta">%s%s</p>%s</li>\n' % (
                root, esc(x["slug"]), card_thumb(x, root=root), x["n"], esc(x["title"]), esc(x["hook"]), esc(meta),
                (" · " + THEME_LABELS[x["theme"]]) if THEME_LABELS.get(x.get("theme")) else "", card_actions(x, root)))


def text_values(v, skip=("url", "ytUrl", "disclaimer", "script", "carousel", "audio", "listen", "slug", "id")):
    """Every piece of text in an episode's JSON, leaving out links, the disclaimer and the long social script."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            if k not in skip:
                yield from text_values(x, skip)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from text_values(x, skip)


def tag_words(x):
    """Tags from the episode JSON ("tags": ["...", ...] or [{"name": "..."}]), if it has any."""
    out = []
    for t in x.get("tags") or []:
        out.append(t if isinstance(t, str) else str((t or {}).get("name") or (t or {}).get("label") or ""))
    return out


def search_extra(x):
    """Words added to a card's quick search on top of its visible text: the case name, the episode's own "keywords"
    list (search-only, written by the case-notes pipeline), data/search-keywords.json and tags."""
    own = [k for k in (x.get("keywords") or []) if isinstance(k, str)]
    return " ".join([x.get("caseName", "")] + own + list(search_keywords.get(x["id"], [])) + tag_words(x))


SEARCH_STOP = set("the a an of and to in on for by with at from as is was were be been that this it its his her their he she "
                  "they or not but which who whom into after before under over than then there had has have would could "
                  "should may might also only any all no if when while upon such these those can did do does".split())


def search_index():
    """assets/search-index.json: for each episode number, the unique words of its whole case notes. The home page loads
    it the first time someone searches, so a search reaches the full summary, timeline, judgment and sources, not
    only the card. Word order is not kept because the search matches each typed word on its own."""
    idx = {}
    for x in episodes:
        words = search_norm(" ".join(list(text_values(x)) + [search_extra(x)])).split()
        idx[str(x["n"])] = " ".join(w for w in words if w not in SEARCH_STOP)
    return json.dumps({"v": 1, "eps": idx}, ensure_ascii=False, separators=(",", ":"))


def render_index():
    n = len(episodes)
    latest = episodes[-1]
    topics_all = sorted({t for x in episodes for t in x.get("topics", [])})
    _tc = {}
    for _x in episodes:
        for _t in set(_x.get("topics", [])):
            _tc[_t] = _tc.get(_t, 0) + 1
    topics_multi = [t for t in topics_all if _tc[t] >= 2]   # one-episode topics stay out of the home page chips; their pages remain
    desc = short("%s. %d episodes with plain-English case notes, timelines, legal principles and sources." % (site["tagline"], n), 158)
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "PodcastSeries", "name": site["title"], "url": BASE + "/", "description": site["about"],
         "inLanguage": site.get("lang", "en"), "webFeed": LINKS.get("rss"),
         "sameAs": [u for u in (LINKS.get("spotify"), LINKS.get("apple"), LINKS.get("youtube")) if u]},
        {"@type": "WebSite", "name": site["title"], "url": BASE + "/"},
        {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": ep_url(x), "name": x["title"]} for i, x in enumerate(episodes)]}]})
    verify = ('<meta name="google-site-verification" content="%s">\n' % esc(site["googleSiteVerification"])
              if site.get("googleSiteVerification") else "")
    out = [head("%s | %s" % (site["title"], site["tagline"]), desc, BASE + "/", 0, extra=verify + ld + "\n")]
    out.append("<body>\n" + header(0) + "<main id=\"main\">\n")
    out.append('<section class="hero"><div class="wrap herogrid"><div>'
               '<p class="kicker">Podcast · case notes · law finder</p><h1>%s</h1><p class="lead">%s</p>'
               '%s<div class="btns plats"><span class="small">Or listen on</span>%s</div>'
               '<ul class="stats"><li><strong>%d</strong> episodes</li><li><strong>%d</strong> topics</li><li><strong>%d</strong> provisions explained</li></ul>'
               '</div>'
               '<a class="latest" href="episodes/%s/">%s<span class="kicker">Latest · Season %d · Episode %d</span><strong>%s</strong>'
               '<span class="lo">%s</span><span class="go">Read the case notes →</span></a></div></section>\n'
               % (esc(site["title"]), esc(site["tagline"]), hero_play(latest), platform_links({k: v for k, v in LINKS.items() if k != "rss"}), n, len(topics_all), len(prov),
                  esc(latest["slug"]), card_thumb(latest, True), latest["season"], latest["sep"], esc(latest["title"]), esc(short(latest["hook"], 200))))
    out.append('<section class="wrap" id="resume" aria-label="Continue listening" hidden></section>\n')
    by_id = {x["id"]: x for x in episodes}
    famous = [by_id[i] for i in (site.get("famousCases") or []) if i in by_id and case_label(by_id[i])]
    if famous:
        out.append('<section class="wrap" id="famous"><h2>Start with a famous case</h2><p class="chips">%s<a class="chip" href="tags/#cases-and-events">All cases by name →</a></p></section>\n' % "".join(
            '<a class="chip" href="episodes/%s/">%s</a>' % (esc(x["slug"]), esc(case_label(x))) for x in famous))
    out.append('<section class="wrap" id="episodes"><h2>Episodes</h2>'
               '<div class="tools"><label class="sr" for="q">Search episodes</label>'
               '<input id="q" type="search" placeholder="Search cases, laws, places (e.g. 26/11, Best Bakery, section 302, DNA)" autocomplete="off">'
               '<label class="sr" for="sort">Sort</label><select id="sort"><option value="new">Newest first</option><option value="old">Oldest first</option></select></div>'
               '<p class="chips" id="themes" aria-label="Filter by theme">%s</p>'
               '<details class="filters"><summary>More filters: season and topic</summary>'
               '<p class="small">Season</p>%s'
               '<p class="small">Topic</p><p class="chips" id="topics">%s</p></details>'
               '<p class="small" id="count" aria-live="polite">%d episodes</p>'
               '<ul class="cards" id="list">\n' % (
                   '<button type="button" class="chip on" data-th="">All themes</button>' + "".join(
                       '<button type="button" class="chip" data-th="%s">%s</button>' % (k, esc(v)) for k, v in THEME_LABELS.items()),
                   season_chips(),
                   '<button type="button" class="chip on" data-t="">All</button>' + "".join(
                       '<button type="button" class="chip" data-t="%s">%s</button>' % (esc(t.lower()), esc(t)) for t in topics_multi), n))
    for x in sorted(episodes, key=lambda z: -z["n"]):
        blob = " ".join([x["title"], x.get("caseName", ""), x["hook"], " ".join(x.get("topics", [])), " ".join(x.get("laws", [])),
                         " ".join(f.get("value", "") for f in x.get("facts", [])), " ".join(x.get("takeaways", [])),
                         " ".join(p.get("name", "") for p in x.get("principles", [])),
                         " ".join("%s %s %s" % ((m.get("old") or {}).get("section", ""), (m.get("old") or {}).get("title", ""),
                                                (m.get("new") or {}).get("section", "")) for m in x.get("lawMapping", [])),
                         " ".join(x.get("summary", [])[:1]), search_extra(x)])
        meta = " · ".join(v for v in (short_court(x), fact_year(x)) if v)
        out.append('<li class="card" data-n="%d" data-s="%s" data-t="|%s|" data-th="%s" data-season="%d"><a href="episodes/%s/">%s'
                   '<span class="num">EP%03d</span><h3>%s</h3></a><p class="hook">%s</p><p class="meta">%s%s</p>%s</li>\n' % (
                       x["n"], esc(search_norm(blob)), esc("|".join(t.lower() for t in x.get("topics", []))), esc(x.get("theme", "")), x["season"], esc(x["slug"]), card_thumb(x), x["n"],
                       esc(x["title"]), esc(x["hook"]), esc(meta), (" · " + THEME_LABELS[x["theme"]]) if THEME_LABELS.get(x.get("theme")) else "", card_actions(x)))
    out.append('</ul><p id="none" class="small" hidden>No episodes match. Try fewer words.</p>'
               '<p class="loadmore"><button type="button" id="more" class="btn ghost" hidden>Load more episodes</button></p></section>\n')
    top = sorted(PAGES.values(), key=lambda p: -len(p["eps"]))[:8]
    if top:
        out.append('<section class="wrap" id="laws"><h2>Law finder</h2><p>Jump to a provision and see the old and new law with the cases behind it.</p>'
                   '<p class="chips">%s<a class="chip" href="laws/">All provisions →</a></p></section>\n' % "".join(
                       '<a class="chip" href="laws/%s/">%s</a>' % (esc(p["slug"]), esc("%s %s" % (p["section"], ACT_SHORT.get(p["code"], "")))) for p in top))
    out.append('<section class="wrap" id="casefiles"><h2>Case files and study packs</h2><p>Each case has a revision-ready file with the facts, timeline, ruling, principles and sources. Study packs group ten cases by subject.</p><p class="chips"><a class="chip" href="case-files/">Browse case files and packs →</a></p></section>\n')
    if TOPICS:
        out.append('<section class="wrap" id="topics-browse"><h2>Browse by topic</h2><p class="chips">%s</p></section>\n' % "".join(
            '<a class="chip" href="topics/%s/">%s <small>(%d)</small></a>' % (esc(t["slug"]), esc(t["name"]), len(t["eps"]))
            for t in sorted((t for t in TOPICS.values() if len(t["eps"]) >= 2), key=lambda t: (-len(t["eps"]), t["name"]))))
    if TAG_PAGES:
        top_tags = sorted(TAG_PAGES.values(), key=lambda t: (-len(t["eps"]), t["name"]))[:24]
        out.append('<section class="wrap" id="tags-browse"><h2>Browse by tag</h2><p>Courts, places, laws and legal ideas that come up in more than one case.</p>'
                   '<p class="chips">%s<a class="chip" href="tags/">All tags →</a></p></section>\n' % "".join(
                       '<a class="chip" href="tags/%s/">%s <small>(%d)</small></a>' % (esc(t["slug"]), esc(t["name"]), len(t["eps"])) for t in top_tags))
    out.append('<section class="wrap how" aria-label="How it works"><ol>'
               '<li><span>1</span><div><strong>Listen to the story</strong>Each case is told as an episode you can play anywhere.</div></li>'
               '<li><span>2</span><div><strong>Read the case notes</strong>Timeline, key holdings and plain-English principles.</div></li>'
               '<li><span>3</span><div><strong>Learn the law</strong>See the old provision next to what replaced it.</div></li></ol></section>\n')
    out.append('<section class="wrap" id="about"><h2>About</h2><p>%s</p>%s</section>\n</main>\n' % (esc(site["about"]), SPEED_TIP))
    out.append(footer())
    out.append('<script src="assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    return "".join(out)


def llms_text(full):
    """llms.txt (index) and llms-full.txt (detail) for AI engines. Lists only published episodes."""
    L = ["# %s" % site["title"], "", "> %s. %s" % (site["tagline"], site.get("about", "")), "",
         "Courtroom Chronicles is an English-language podcast from India that retells landmark Indian court cases as stories "
         "(criminal trials, constitutional law, civil and family disputes), then explains the law behind each one. "
         "Every episode has a web page with a summary, timeline, the court's holding, key principles and sources. "
         "Content is for education and is not legal advice.", "",
         "## Listen", "- [Spotify](%s)" % LINKS.get("spotify", BASE + "/"),
         "- [Apple Podcasts](%s)" % LINKS.get("apple", BASE + "/"), "- [YouTube](%s)" % LINKS.get("youtube", BASE + "/"),
         "- [RSS feed](%s)" % LINKS.get("rss", BASE + "/"), "", "## Site",
         "- [All episodes](%s/)" % BASE, "- [Law finder: IPC/BNS, CrPC/BNSS, Evidence Act and Constitution sections](%s/laws/)" % BASE,
         "- [Glossary: legal terms in plain English](%s/glossary/)" % BASE, "- [Key rulings and principles](%s/key-rulings/)" % BASE, "- [Browse cases by tag](%s/tags/)" % BASE, "- [Case files and study packs (PDF)](%s/case-files/)" % BASE, "- [Sitemap](%s/sitemap.xml)" % BASE]
    if FEEDBACK_URL:
        L += ["- [Feedback and questions](%s)" % FEEDBACK_URL]
    L.append("")
    for num in sorted(SEASON_EPS):
        eps = sorted(SEASON_EPS[num], key=lambda r: r["n"])
        cfg = season_cfg(num)
        L += ["## Season %d (%d episodes so far)" % (num, len(eps)), ""]
        if cfg.get("blurb"):
            L += [cfg["blurb"], ""]
        L += ["- [Season %d page](%s)" % (num, season_url(num))]
        for x in eps:
            line = "- [EP%03d: %s](%s)" % (x["n"], label_with_case(x), ep_url(x))
            hook = short(x["hook"], 220 if full else 160)
            L.append(line + (": " + hook if hook else ""))
            if full:
                oc = (x.get("judgment") or {}).get("outcome")
                if oc:
                    L.append("  - Outcome: " + short(oc, 300))
                pr = [p if isinstance(p, str) else (p.get("title") or p.get("text") or "") for p in (x.get("principles") or [])][:3]
                pr = [p for p in pr if p]
                if pr:
                    L.append("  - Principles: " + "; ".join(short(p, 140) for p in pr))
                if x.get("topics"):
                    L.append("  - Topics: " + ", ".join(x["topics"]))
                if x.get("tags"):
                    L.append("  - Tags: " + ", ".join(x["tags"]))
        L.append("")
    if TOPICS:
        L += ["## Topics", ""] + ["- [%s](%s/topics/%s/): %d episode%s" % (
            t["name"], BASE, t["slug"], len(t["eps"]), "" if len(t["eps"]) == 1 else "s")
            for t in sorted(TOPICS.values(), key=lambda t: t["name"])] + [""]
    if TAG_PAGES:
        L += ["## Tags", "", "- [All tags](%s/tags/)" % BASE] + ["- [%s](%s/tags/%s/): %d episodes" % (
            t["name"], BASE, t["slug"], len(t["eps"])) for t in sorted(TAG_PAGES.values(), key=lambda t: t["name"].lower())] + [""]
    if PAGES:
        L += ["## Laws covered", ""] + ["- [%s](%s/laws/%s/)" % (prov_label(p), BASE, sl) for sl, p in sorted(PAGES.items())] + [""]
    L += ["## Notes", "- " + site.get("disclaimer", "Educational content only; not legal advice."), ""]
    return "\n".join(L)


import casefiles


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def clean(dirname, keep):
    if os.path.isdir(dirname):
        for d in os.listdir(dirname):
            if d not in keep and os.path.isdir(os.path.join(dirname, d)):
                shutil.rmtree(os.path.join(dirname, d))


def main():
    clean("episodes", {x["slug"] for x in episodes})
    clean("laws", set(PAGES))
    clean("topics", set(TOPICS))
    clean("tags", set(TAG_PAGES))
    clean("go", {x["id"] for x in episodes})
    clean("seasons", {str(n) for n in SEASON_EPS})
    for n in SEASON_EPS:
        write("seasons/%d/index.html" % n, render_season(n))
    write("index.html", render_index())
    write("assets/search-index.json", search_index())
    for i, x in enumerate(episodes):
        prev = episodes[i - 1] if i > 0 else None
        nxt = episodes[i + 1] if i < len(episodes) - 1 else None
        write("episodes/%s/index.html" % x["slug"], render_episode(x, prev, nxt))
        write("go/%s/index.html" % x["id"], render_alias(x))
    for s, t in TOPICS.items():
        write("topics/%s/index.html" % s, render_topic(t))
    write("tags/index.html", render_tags_index())
    for s, t in TAG_PAGES.items():
        write("tags/%s/index.html" % s, render_tag(t))
    write("laws/index.html", render_laws_index())
    write("glossary/index.html", render_glossary())
    write("key-rulings/index.html", render_rulings())
    CF = casefiles.build(episodes, site, pdf=bool((site.get("caseFiles") or {}).get("pdfEnabled")))
    write("case-files/index.html", render_casefiles(CF))
    for s, p in PAGES.items():
        write("laws/%s/index.html" % s, render_prov(p))
    # remove share images that no longer match an episode
    if os.path.isdir("assets/og"):
        live = set()
        for x in episodes:
            for f in glob.glob("assets/og/%s-*.png" % x["id"]):
                live.add(os.path.basename(f))
        # keep only the newest per episode
        for x in episodes:
            fs = sorted(glob.glob("assets/og/%s-*.png" % x["id"]), key=os.path.getmtime)
            for f in fs[:-1]:
                os.remove(f)
    newest = last_date(episodes)
    urls = [(BASE + "/", "1.0", newest)] + [("%s/%s/" % (BASE, d), pr, newest) for d, pr in (
        ("laws", "0.7"), ("glossary", "0.7"), ("key-rulings", "0.7"), ("case-files", "0.8"), ("tags", "0.7"))]
    urls += [(ep_url(x), "0.8", last_date([x])) for x in episodes]
    urls += [("%s/%s/%s/" % (BASE, d, sl), "0.6", last_date(p["eps"])) for d, group in (("laws", PAGES), ("topics", TOPICS), ("tags", TAG_PAGES))
             for sl, p in group.items()]
    urls += [(season_url(n), "0.7", last_date(SEASON_EPS[n])) for n in SEASON_EPS]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
          "".join("  <url><loc>%s</loc>%s<priority>%s</priority></url>\n" % (
              esc(u), ("<lastmod>%s</lastmod>" % d) if d else "", pr) for u, pr, d in urls) + "</urlset>\n")
    # The same list as plain text: Search Console accepts it when it is slow to fetch the XML one.
    write("sitemap.txt", "".join(u + "\n" for u, _pr, _d in urls))
    write("robots.txt", "User-agent: *\nAllow: /\n\n" + "".join(
        "User-agent: %s\nAllow: /\n\n" % b for b in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-Web",
        "anthropic-ai", "PerplexityBot", "Google-Extended", "Applebot-Extended", "CCBot", "cohere-ai", "Bingbot")) +
        "Sitemap: %s/sitemap.xml\n" % BASE)
    write("llms.txt", llms_text(False))
    write("llms-full.txt", llms_text(True))
    # GitHub Pages serves this file at any missing address, however deep, so every link in it hangs off the site's base.
    nf = head("Page not found | " + site["title"], "That page does not exist.", BASE + "/404.html", 0, noindex=True).replace(
        "<head>\n", '<head>\n<base href="%s/">\n' % esc(BASE), 1)
    write("404.html", nf + "<body>\n" + header(0).split("\n", 1)[1] + '<main id="main" class="wrap ep" style="padding-top:28px"><h1>Page not found</h1>'
          '<p>That page has moved or never existed. Try one of these:</p>'
          '<p class="chips"><a class="chip" href="./">All episodes</a><a class="chip" href="./#q">Search</a><a class="chip" href="tags/">Cases by tag</a>'
          '<a class="chip" href="laws/">Law finder</a></p></main>\n' + footer() + '<script src="assets/app.js?v=' + ASSET_VER + '" defer></script>\n</body>\n</html>\n')
    write(".nojekyll", "")
    og_ok = sum(1 for x in episodes if glob.glob("assets/og/%s-*.png" % x["id"]))
    print("Built %d episode pages, %d law pages (+ law index), %d tag pages (+ tag index), share images for %d episodes." % (len(episodes), len(PAGES), len(TAG_PAGES), og_ok))
    untagged = [x["id"] for x in episodes if not x.get("tags")]
    if untagged:
        print("Episodes with no tags yet (add them to data/tags.json): %s" % ", ".join(untagged))
    if hidden:
        print("Hidden until they appear in the RSS feed (%d): %s" % (len(hidden), ", ".join(hidden)))
    if og_ok < len(episodes):
        print("  Share images need Pillow and a TrueType font (pip install pillow). Missing ones use assets/og.png.")
    if PLACEHOLDER:
        print("\nNOTE: set baseUrl in site.json to your real address, then run build.py again.")
    flagged = [(x["n"], warn_words(x)) for x in episodes if warn_words(x)]
    if flagged:
        print("\nWording to verify against your Master Standard (not errors):")
        for n, w in flagged:
            print("  EP%03d: %s" % (n, ", ".join(w)))


if __name__ == "__main__":
    main()
