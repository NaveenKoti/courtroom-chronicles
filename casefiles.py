"""Builds PDF case files (one per episode) and study packs (several cases in one PDF) from data/episodes/*.json.

Called by build.py on every build, so a new episode gets its case file and every pack that is defined by a rule
(newest N cases on a topic / theme) refreshes by itself. PDFs are deterministic, so unchanged files do not
create new commits. Needs reportlab (installed in the GitHub Action). If reportlab is missing the step is skipped.
"""
import hashlib
import json
import os

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    OK = True
except Exception:  # pragma: no cover
    OK = False

PDF_DIR = os.path.join("case-files", "pdf")
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"]
F, FB, FI = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


def _fonts():
    global F, FB, FI
    for d in FONT_DIRS:
        reg, bold, ital = (os.path.join(d, n) for n in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf"))
        if all(os.path.isfile(p) for p in (reg, bold, ital)):
            pdfmetrics.registerFont(TTFont("CCSans", reg))
            pdfmetrics.registerFont(TTFont("CCSans-B", bold))
            pdfmetrics.registerFont(TTFont("CCSans-I", ital))
            pdfmetrics.registerFontFamily("CCSans", normal="CCSans", bold="CCSans-B", italic="CCSans-I", boldItalic="CCSans-B")
            F, FB, FI = "CCSans", "CCSans-B", "CCSans-I"
            return


def esc(s):
    return (str(s or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _styles():
    ink = colors.HexColor("#1f2937")
    return {
        "title": ParagraphStyle("t", fontName=FB, fontSize=20, leading=25, textColor=ink, spaceAfter=6),
        "kicker": ParagraphStyle("k", fontName=FB, fontSize=9, leading=12, textColor=colors.HexColor("#8a5a00"), spaceAfter=4),
        "hook": ParagraphStyle("h", fontName=FI, fontSize=11, leading=15, textColor=colors.HexColor("#374151"), spaceAfter=10),
        "h2": ParagraphStyle("h2", fontName=FB, fontSize=12.5, leading=16, textColor=ink, spaceBefore=12, spaceAfter=5),
        "p": ParagraphStyle("p", fontName=F, fontSize=9.6, leading=14, textColor=ink, spaceAfter=5),
        "li": ParagraphStyle("li", fontName=F, fontSize=9.6, leading=14, textColor=ink, leftIndent=12, bulletIndent=2, spaceAfter=3),
        "q": ParagraphStyle("q", fontName=FI, fontSize=9.8, leading=14, textColor=ink, leftIndent=10, borderPadding=(2, 2, 2, 8), spaceAfter=2),
        "small": ParagraphStyle("s", fontName=F, fontSize=7.8, leading=11, textColor=colors.HexColor("#4b5563"), spaceAfter=3),
        "cell": ParagraphStyle("c", fontName=F, fontSize=8.6, leading=11.5, textColor=ink),
        "cellb": ParagraphStyle("cb", fontName=FB, fontSize=8.6, leading=11.5, textColor=ink),
        "cover": ParagraphStyle("cv", fontName=FB, fontSize=26, leading=32, textColor=ink, alignment=TA_CENTER, spaceAfter=10),
        "coversub": ParagraphStyle("cs", fontName=F, fontSize=12, leading=17, textColor=colors.HexColor("#374151"), alignment=TA_CENTER, spaceAfter=6),
    }


def _link(url, label=None):
    u = esc(url)
    return '<link href="%s" color="#1d4ed8">%s</link>' % (u, esc(label or url))


def case_story(x, S, site, with_cover_header=True):
    """Flowables for one case."""
    st = []
    st.append(Paragraph("EP%03d  ·  COURTROOM CHRONICLES CASE FILE" % x["n"], S["kicker"]))
    st.append(Paragraph(esc(x["title"]), S["title"]))
    if x.get("hook"):
        st.append(Paragraph(esc(x["hook"]), S["hook"]))

    facts = [f for f in (x.get("facts") or []) if f.get("label") and f.get("value")]
    if facts:
        rows = [[Paragraph(esc(f["label"]), S["cellb"]), Paragraph(esc(f["value"]), S["cell"])] for f in facts]
        t = Table(rows, colWidths=[42 * mm, 128 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        st += [t]

    summ = x.get("summary") or []
    if isinstance(summ, str):
        summ = [summ]
    if summ:
        st.append(Paragraph("The case in brief", S["h2"]))
        st += [Paragraph(esc(p), S["p"]) for p in summ]

    if x.get("timeline"):
        st.append(Paragraph("Timeline", S["h2"]))
        rows = [[Paragraph(esc(e.get("date", "")), S["cellb"]), Paragraph("<b>%s</b><br/>%s" % (esc(e.get("title", "")), esc(e.get("text", ""))), S["cell"])]
                for e in x["timeline"]]
        t = Table(rows, colWidths=[28 * mm, 142 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#e5e7eb")),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        st.append(t)

    j = x.get("judgment") or {}
    if j.get("outcome") or j.get("points"):
        st.append(Paragraph("What the court decided", S["h2"]))
        if j.get("outcome"):
            st.append(Paragraph("<b>Outcome:</b> %s" % esc(j["outcome"]), S["p"]))
        for p in j.get("points") or []:
            st.append(Paragraph(esc(p), S["li"], bulletText="•"))

    qs = [q for q in (x.get("notableStatements") or []) if (q.get("text") or "").strip() and len(q["text"].split()) <= 40]
    if qs:
        st.append(Paragraph("Notable statements from the judgment", S["h2"]))
        for q in qs:
            st.append(Paragraph("“%s”" % esc(q["text"].strip()), S["q"]))
            st.append(Paragraph("%s%s" % (esc(q.get("by") or "The Court"), (" — " + esc(q["context"])) if q.get("context") else ""), S["small"]))

    if x.get("principles"):
        st.append(Paragraph("Legal principles in plain English", S["h2"]))
        for p in x["principles"]:
            if not p.get("name"):
                continue
            lat = (" (%s)" % esc(p["latin"])) if p.get("latin") else ""
            st.append(Paragraph("<b>%s</b>%s: %s <i>In this case:</i> %s" % (esc(p["name"]), lat, esc(p.get("meaning", "")), esc(p.get("inThisCase", ""))), S["li"], bulletText="•"))

    lm = x.get("lawMapping") or []
    if lm:
        st.append(Paragraph("Old law and new law", S["h2"]))
        rows = [[Paragraph("Old provision", S["cellb"]), Paragraph("New provision", S["cellb"]), Paragraph("What changed", S["cellb"])]]
        for m in lm:
            o, n = m.get("old") or {}, m.get("new") or {}
            fmt = lambda d: ("%s %s<br/>%s" % (esc(d.get("act", "")), esc(d.get("section", "")), esc(d.get("title", "")))) if d else "-"
            rows.append([Paragraph(fmt(o), S["cell"]), Paragraph(fmt(n), S["cell"]), Paragraph(esc(m.get("change", "")), S["cell"])])
        t = Table(rows, colWidths=[56 * mm, 56 * mm, 58 * mm], repeatRows=1)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db"))]))
        st.append(t)
        if x.get("lawNote"):
            st.append(Paragraph(esc(x["lawNote"]), S["small"]))

    if x.get("takeaways"):
        st.append(Paragraph("Key takeaways", S["h2"]))
        for t_ in x["takeaways"]:
            st.append(Paragraph(esc(t_), S["li"], bulletText="•"))

    srcs = [s for s in (x.get("sources") or []) if str(s.get("url", "")).startswith("https://")]
    if srcs:
        st.append(Paragraph("Sources", S["h2"]))
        for s_ in srcs:
            st.append(Paragraph("%s<br/>%s" % (esc(s_.get("label", "")), _link(s_["url"])), S["li"], bulletText="•"))
    return st


def _footer(title):
    def draw(c, doc):
        c.saveState()
        c.setFont(F, 7.5)
        c.setFillColor(colors.HexColor("#6b7280"))
        c.drawString(18 * mm, 10 * mm, "Courtroom Chronicles  ·  %s" % title[:70])
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, "Page %d" % doc.page)
        c.restoreState()
    return draw


def _disclaimer(x_list, site, S):
    d = (x_list[0].get("disclaimer") if x_list else "") or site.get("disclaimer", "")
    return [Spacer(1, 8), Paragraph(esc(d), S["small"]),
            Paragraph("Case files are summaries for education, built from public court records. Check every detail against the original judgment before relying on it.", S["small"])]


def _doc(path, title):
    return SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                             title=title, author="Courtroom Chronicles", invariant=1)


def _sig(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def load_packs():
    p = os.path.join("data", "packs.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else []


def load_themes():
    p = os.path.join("data", "themes.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}


def select(pack, eps, themes):
    """Pick cases by rule, newest first, no case twice in one pack."""
    chosen = []
    for rule in pack["picks"]:
        want = rule["count"]
        for x in sorted(eps, key=lambda r: -r["n"]):
            if want <= 0:
                break
            if x in chosen or not (x.get("judgment") or x.get("principles")):
                continue
            ok = True
            if rule.get("topic"):
                ok = rule["topic"].lower() in [t.lower() for t in x.get("topics", [])]
            if ok and rule.get("theme"):
                ok = (x.get("theme") or themes.get(x["id"])) == rule["theme"]
            if ok:
                chosen.append(x)
                want -= 1
    return chosen


def build(episodes, site, pdf=False):
    """Returns {"cases": [...], "packs": [...]} with file paths and sizes. PDFs are written only when pdf=True
    (switched on from site.json "caseFiles.pdfEnabled" once the store is ready). Empty if reportlab is missing."""
    if not OK:
        print("casefiles: reportlab not installed, skipped")
        return {"cases": [], "packs": []}
    _fonts()
    S = _styles()
    os.makedirs(PDF_DIR, exist_ok=True)
    themes = load_themes()
    stamp_path = os.path.join(PDF_DIR, ".stamps.json")
    stamps = json.load(open(stamp_path)) if os.path.isfile(stamp_path) else {}
    new_stamps = {}
    keep = set()
    out = {"cases": [], "packs": []}

    def emit(fname, sig, make):
        path = os.path.join(PDF_DIR, fname)
        if not pdf:
            return None
        keep.add(fname)
        new_stamps[fname] = sig
        if stamps.get(fname) != sig or not os.path.isfile(path):
            make(path)
        return path

    for x in sorted(episodes, key=lambda r: -r["n"]):
        if not (x.get("judgment") or x.get("principles")):
            continue
        fname = "EP%03d-case-file.pdf" % x["n"]

        def make(path, x=x):
            doc = _doc(path, "Case file EP%03d: %s" % (x["n"], x["title"]))
            story = case_story(x, S, site) + _disclaimer([x], site, S)
            doc.build(story, onFirstPage=_footer(x["title"]), onLaterPages=_footer(x["title"]))
        path = emit(fname, _sig(x, "v1"), make)
        out["cases"].append({"x": x, "file": ("case-files/pdf/" + fname) if pdf else "", "kb": max(1, os.path.getsize(path) // 1024) if path else 0})

    for pk in load_packs():
        chosen = select(pk, episodes, themes)
        if len(chosen) < 2:
            continue
        fname = "%s.pdf" % pk["slug"]

        def make(path, pk=pk, chosen=chosen):
            doc = _doc(path, pk["title"])
            story = [Spacer(1, 50 * mm), Paragraph("COURTROOM CHRONICLES", S["kicker"]), Paragraph(esc(pk["title"]), S["cover"]),
                     Paragraph(esc(pk.get("blurb", "")), S["coversub"]), Spacer(1, 10 * mm),
                     Paragraph("%d case files" % len(chosen), S["coversub"]), Spacer(1, 8 * mm)]
            for x in chosen:
                story.append(Paragraph("EP%03d  %s" % (x["n"], esc(x["title"])), S["li"], bulletText="•"))
            story += [PageBreak()]
            for i, x in enumerate(chosen):
                story += case_story(x, S, site)
                if i < len(chosen) - 1:
                    story.append(PageBreak())
            story += _disclaimer(chosen, site, S)
            doc.build(story, onFirstPage=_footer(pk["title"]), onLaterPages=_footer(pk["title"]))
        path = emit(fname, _sig(pk, [x for x in chosen], "v1"), make)
        out["packs"].append({"pack": pk, "cases": chosen, "file": ("case-files/pdf/" + fname) if pdf else "", "kb": max(1, os.path.getsize(path) // 1024) if path else 0})

    for f in os.listdir(PDF_DIR):  # drop PDFs for packs/cases that no longer exist
        if f.endswith(".pdf") and f not in keep:
            os.remove(os.path.join(PDF_DIR, f))
    if pdf:
        json.dump(new_stamps, open(stamp_path, "w"), indent=1, sort_keys=True)
    return out
