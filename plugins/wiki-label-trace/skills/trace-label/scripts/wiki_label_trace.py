#!/usr/bin/env python3
"""Trace how a label enters Wikipedia articles.

Give it one or more Wikipedia article URLs (any language edition) and a label
(a regular expression, default: feminis[mt]). For each article it finds

  1. the exact edit where the label first entered each layer of the article:
     category tags, article prose, and citation titles (binary search over
     the full revision history, so only about a dozen revisions are fetched);
  2. every prose sentence that now carries the label, ready for stance
     coding (asserted, attributed, quoted, challenged, exclude);
  3. the sources cited in the reception sections, sorted by a keyword
     heuristic into reviews, essays and scholarship, and awards, lists and
     news, with an empty column for checking each by hand;

and draws two charts across all the articles: reception_modes.png and
label_timeline.png. A report.md summarises everything.

Usage:
  python3 wiki_label_trace.py URL [URL ...] --out OUTDIR [--label REGEX]
  python3 wiki_label_trace.py --urls urls.txt --out OUTDIR

Needs network access to Wikipedia (run it in your own Terminal) and,
for the charts, matplotlib. Standard library otherwise.

Caveats, also written into report.md:
- The search assumes that once a layer has the label it keeps it. If the
  label was added, removed and added again, the date found is one of the
  additions, not necessarily the first; check the diff link.
- A citation's first date can be when a bot filled in its title, not when
  the source was first cited.
- Reception kinds are a guess from titles, outlets and URLs. Check them.
"""
import argparse, csv, json, re, sys, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

UA = "wiki-label-trace/0.1.1 (https://github.com/xs2634-maker/skills)"

REF = re.compile(r"<ref[^>/]*>(.*?)</ref>", re.S | re.I)
CAT = re.compile(r"\[\[Category:([^\]|]+)", re.I)
SECTION = re.compile(r"\n==\s*([^=\n]+?)\s*==\s*\n")
RECEPTION = re.compile(r"reception|response|critical|accolades|legacy|analysis|themes|awards", re.I)
AWARDS = re.compile(r"oscar|academy award|award|nominat|golden globe|bafta|c[ée]sar|box office|opens|opening|"
                    r"gross|weekend|predict|best (films|movies)|top \d+|ranking|\blist\b|lineup|line-up|palme|"
                    r"festival|winners?|\bwins?\b|critics' choice|satellite|saturn|guild|deadline|variety\.com/\d+/(?:biz|film/(?:awards|box))", re.I)
ESSAY = re.compile(r"essay|journal|university|press|reappraisal|reevaluation|years of|years later|retrospective|"
                   r"bfi|criterion|metrograph|artforum|sight and sound|film comment|cin[ée]aste|senses of cinema|"
                   r"doi|jstor|sagepub|tandfonline|muse\.jhu", re.I)


# ---------------------------------------------------------------- fetching

class Wiki:
    def __init__(self, host, pause=0.5):
        self.api = f"https://{host}/w/api.php"
        self.pause = pause
        self.calls = 0

    def get(self, **params):
        params.update(format="json", formatversion="2")
        req = urllib.request.Request(self.api + "?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.load(r)
                self.calls += 1
                time.sleep(self.pause)
                return data
            except Exception as e:  # network hiccup or rate limit
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt * 2)

    def revisions(self, title):
        """All revisions, oldest first: revid, timestamp, user, comment."""
        out, cont = [], {}
        while True:
            d = self.get(action="query", prop="revisions", titles=title, rvlimit="max", rvdir="newer",
                         rvprop="ids|timestamp|user|comment", redirects="1", **cont)
            page = d["query"]["pages"][0]
            if page.get("missing"):
                raise SystemExit(f"No such article: {title}")
            out += page.get("revisions", [])
            if "continue" not in d:
                return page["title"], out
            cont = d["continue"]

    def text(self, revid):
        d = self.get(action="query", prop="revisions", revids=revid, rvprop="content", rvslots="main")
        return d["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]


def parse_url(u):
    u = u.strip()
    if not u.startswith("http"):
        return "en.wikipedia.org", u.replace("_", " ")
    p = urllib.parse.urlparse(u)
    title = urllib.parse.unquote(p.path.split("/wiki/", 1)[-1]).replace("_", " ")
    return p.netloc, title


# ---------------------------------------------------------------- parsing

def field(body, *keys):
    for k in keys:
        m = re.search(r"\|\s*" + k + r"\s*=\s*([^|}]*)", body, re.I)
        if m and m.group(1).strip():
            return re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", m.group(1)).replace("''", "").strip()
    return ""


def prose(text):
    t = REF.sub("", text)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"\n==\s*(References|Notes|Citations|External links|Further reading|See also|Sources)\s*==.*", "", t, flags=re.S | re.I)
    t = CAT.sub("", t)
    for _ in range(8):
        t2 = re.sub(r"\{\{[^{}]*\}\}", "", t)
        if t2 == t:
            break
        t = t2
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"\[\[(?:File|Image):[^\]|]*\|(?:[^\[\]]|\[\[[^\]]*\]\])*\|((?:[^\[\]]|\[\[[^\]]*\]\])*)\]\]", r"\1.", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return t.replace("'''", "").replace("''", "")


def layers(text, label):
    return {"categories": any(label.search(c) for c in CAT.findall(text)),
            "prose": bool(label.search(prose(text))),
            "citations": any(label.search(b) for b in REF.findall(text))}


def sentences(text, label):
    out = []
    for para in prose(text).split("\n"):
        if para.strip().startswith(("|", "{", "!", "=")):
            continue
        for s in re.split(r"(?<=[.!?\"”])\s+(?=[A-Z\"“'])", para):
            if label.search(s):
                out.append(" ".join(s.split()))
    return out


def reception(text):
    parts = SECTION.split(text)
    return "\n".join(parts[i + 1] for i in range(1, len(parts) - 1, 2) if RECEPTION.search(parts[i]))


def kind(body):
    t = " ".join([field(body, "title"), field(body, "work", "website", "newspaper", "magazine", "publisher", "journal"),
                  field(body, "url")])
    if re.search(r"rotten tomatoes|metacritic|cinemascore", t, re.I):
        return "aggregator"
    if field(body, "journal") or ESSAY.search(t) or re.search(r"doi\s*=", body, re.I):
        return "essay/scholarship"
    if re.search(r"review", t, re.I):
        return "review"
    if AWARDS.search(t):
        return "awards/list/news"
    return "other"


def release_year(text, first_ts):
    m = re.search(r"\[\[Category:(\d{4}) films", text)
    if m:
        return int(m.group(1))
    m = re.search(r"\|\s*released\s*=[^\n]*?(\d{4})", text)
    return int(m.group(1)) if m else int(first_ts[:4])


# ---------------------------------------------------------------- search

def first_edit(wiki, revs, layer, label, now_has):
    """Binary search for the first revision whose layer has the label."""
    if not now_has:
        return None
    lo, hi = -1, len(revs) - 1          # revs[hi] has it; revs[lo] does not (lo=-1: before creation)
    cache = {}
    while hi - lo > 1:
        mid = (lo + hi) // 2
        rid = revs[mid]["revid"]
        if rid not in cache:
            cache[rid] = layers(wiki.text(rid), label)
        if cache[rid][layer]:
            hi = mid
        else:
            lo = mid
    return revs[hi]


# ---------------------------------------------------------------- main

def trace(url, label, wiki_for=Wiki):
    host, title = parse_url(url)
    wiki = wiki_for(host)
    title, revs = wiki.revisions(title)
    now = wiki.text(revs[-1]["revid"])
    year = release_year(now, revs[0]["timestamp"])
    have = layers(now, label)
    edits = []
    for layer in ("categories", "prose", "citations"):
        r = first_edit(wiki, revs, layer, label, have[layer])
        edits.append({"article": title, "layer": layer, "first_date": r["timestamp"][:10] if r else "never",
                      "revid": r["revid"] if r else "", "editor": r.get("user", "") if r else "",
                      "summary": r.get("comment", "") if r else "",
                      "diff": f"https://{host}/w/index.php?diff={r['revid']}" if r else ""})
    sents = [{"article": title, "sentence": s, "stance": "", "who_makes_claim": "", "note": ""} for s in sentences(now, label)]
    srcs = []
    for b in REF.findall(reception(now)):
        srcs.append({"article": title, "kind_auto": kind(b), "kind_checked": "",
                     "outlet": field(b, "work", "website", "newspaper", "magazine", "journal", "publisher"),
                     "title": field(b, "title", "chapter"), "date": field(b, "date", "year"),
                     "url": field(b, "url"), "has_label": bool(label.search(b))})
    meta = {"article": title, "host": host, "release_year": year, "revisions": len(revs),
            "created": revs[0]["timestamp"][:10], "current_revid": revs[-1]["revid"],
            "api_calls": wiki.calls}
    return meta, edits, sents, srcs


def write_csv(path, rows, fields):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)


def charts(out, metas, edits, srcs):
    try:
        import datetime as dt
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: skipping charts (pip install matplotlib)")
        return []
    INK, INK2, GRID = "#191919", "#666666", "#e5e5e5"
    C = ["#257de0", "#f47230", "#00b894"]
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                         "xtick.color": INK2, "ytick.color": INK})
    names = [m["article"] for m in metas]
    ys = list(range(len(names)))[::-1]
    h = max(2.4, 0.6 * len(names) + 1.6)
    made = []
    # reception modes
    kinds = ["review", "essay/scholarship", "awards/list/news"]
    labels = ["Reviews", "Essays and scholarship", "Awards, lists and news"]
    fig, ax = plt.subplots(figsize=(9, h))
    for y, n in zip(ys, names):
        c = Counter((s["kind_checked"] or s["kind_auto"]) for s in srcs if s["article"] == n)
        left = 0
        for k, col in zip(kinds, C):
            if c[k]:
                ax.barh(y, c[k], left=left, color=col, height=0.6, edgecolor="white", linewidth=2)
                ax.text(left + c[k] / 2, y, str(c[k]), ha="center", va="center", fontsize=8.5,
                        color="white" if c[k] >= 3 else INK)
            left += c[k]
        ax.text(left + 0.3, y, f"{left}", va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(ys, names)
    ax.set_xlabel("Sources cited in reception sections (automatic kinds; check by hand)")
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in C], labels, loc="lower left",
              bbox_to_anchor=(0, 1.0), ncol=3, frameon=False)
    fig.tight_layout(); fig.savefig(out / "reception_modes.png", dpi=200); plt.close(fig)
    made.append("reception_modes.png")
    # label timeline
    marks = ["s", "o", "D"]; lnames = ["Category tag", "Article prose", "Citation title"]
    end = dt.date.today()
    start_all = dt.date(min(m["release_year"] for m in metas) - 1, 1, 1)
    fig, ax = plt.subplots(figsize=(9, h))
    for y, m in zip(ys, metas):
        s0 = dt.date(m["release_year"], 1, 1)
        ax.plot([s0, end], [y, y], color=GRID, linewidth=2, zorder=1)
        ax.plot([s0], [y], marker="|", markersize=14, color=INK2, zorder=2)
        any_hit = False
        for li, layer in enumerate(("categories", "prose", "citations")):
            e = next(e for e in edits if e["article"] == m["article"] and e["layer"] == layer)
            if e["first_date"] != "never":
                any_hit = True
                ax.plot([dt.date.fromisoformat(e["first_date"])], [y + (li - 1) * 0.14], marker=marks[li],
                        markersize=8, color=C[li], markeredgecolor="white", markeredgewidth=1.2,
                        linestyle="none", zorder=3)
        if not any_hit:
            ax.text(end, y, "no label in any layer  ", ha="right", va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(ys, names); ax.set_xlim(start_all, end)
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    hd = [plt.Line2D([], [], marker=mk, color=c, linestyle="none", markersize=8) for mk, c in zip(marks, C)]
    hd.append(plt.Line2D([], [], marker="|", color=INK2, linestyle="none", markersize=12))
    ax.legend(hd, lnames + ["Release year"], loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False)
    fig.tight_layout(); fig.savefig(out / "label_timeline.png", dpi=200); plt.close(fig)
    made.append("label_timeline.png")
    return made


def report(out, label, metas, edits, sents, srcs, made):
    L = [f"# Label trace: `{label.pattern}`", "",
         f"Articles: {len(metas)}. Made with wiki_label_trace.py on {time.strftime('%Y-%m-%d')}.", "",
         "## When the label entered each layer", "",
         "| Article | Release | Categories | Prose | Citations |", "|---|---|---|---|---|"]
    for m in metas:
        cells = []
        for layer in ("categories", "prose", "citations"):
            e = next(e for e in edits if e["article"] == m["article"] and e["layer"] == layer)
            cells.append(e["first_date"] if e["first_date"] == "never" else f"[{e['first_date']}]({e['diff']}) by {e['editor']}")
        L.append(f"| {m['article']} | {m['release_year']} | " + " | ".join(cells) + " |")
    L += ["", "## Label sentences in the prose now", "",
          f"{len(sents)} sentences in label_sentences.csv, with empty stance columns. Code them with "
          "references/stance_codebook.md (exclude, challenged, quoted, attributed, asserted, in that order).", ""]
    for m in metas:
        n = sum(s["article"] == m["article"] for s in sents)
        L.append(f"- {m['article']}: {n}")
    L += ["", "## Reception sources by kind (automatic, check by hand)", "",
          "| Article | Reviews | Essays and scholarship | Awards, lists and news | Other | Cite the label |", "|---|---|---|---|---|---|"]
    for m in metas:
        c = Counter(s["kind_auto"] for s in srcs if s["article"] == m["article"])
        lab = sum(s["has_label"] for s in srcs if s["article"] == m["article"])
        L.append(f"| {m['article']} | {c['review']} | {c['essay/scholarship']} | {c['awards/list/news']} | "
                 f"{c['other'] + c['aggregator']} | {lab} |")
    if made:
        L += ["", "## Charts", ""] + [f"![{p}]({p})" for p in made]
    L += ["", "## Caveats", "",
          "- The first date assumes a layer keeps the label once it has it; open the diff link to confirm.",
          "- A citation's first date can be a bot filling in a title, not the first time the source was cited.",
          "- Reception kinds are guessed from titles, outlets and URLs; fill in kind_checked and rerun with --charts-only.",
          "- Release year comes from the article's \"YYYY films\" category, else the infobox, else the article's creation year."]
    (out / "report.md").write_text("\n".join(L) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("urls", nargs="*", help="Wikipedia article URLs or titles")
    ap.add_argument("--urls", dest="url_file", help="a text file with one URL per line")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--label", default=r"\bfeminis[mt]\w*", help="regular expression for the label (case insensitive)")
    ap.add_argument("--charts-only", action="store_true",
                    help="redraw charts and report from OUT's CSVs (after you fill in kind_checked); no network")
    a = ap.parse_args(argv)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    label = re.compile(a.label, re.I)
    if a.charts_only:
        metas = json.loads((out / "articles.json").read_text())
        rd = lambda n: list(csv.DictReader(open(out / n)))
        edits, sents, srcs = rd("label_edits.csv"), rd("label_sentences.csv"), rd("reception_sources.csv")
        for s in srcs: s["has_label"] = s["has_label"] == "True"
        report(out, label, metas, edits, sents, srcs, charts(out, metas, edits, srcs))
        print("redrew charts and report in", out); return
    urls = list(a.urls)
    if a.url_file:
        urls += [l.strip() for l in open(a.url_file) if l.strip() and not l.startswith("#")]
    if not urls:
        ap.error("give at least one Wikipedia URL")
    metas, edits, sents, srcs = [], [], [], []
    for u in urls:
        print("tracing", u, file=sys.stderr)
        m, e, s, r = trace(u, label)
        metas.append(m); edits += e; sents += s; srcs += r
        print(f"  {m['article']}: {m['revisions']} revisions, {m['api_calls']} requests, "
              f"{len(s)} label sentences, {len(r)} reception sources", file=sys.stderr)
    (out / "articles.json").write_text(json.dumps(metas, indent=1))
    write_csv(out / "label_edits.csv", edits, list(edits[0]))
    write_csv(out / "label_sentences.csv", sents, ["article", "sentence", "stance", "who_makes_claim", "note"])
    write_csv(out / "reception_sources.csv", srcs,
              ["article", "kind_auto", "kind_checked", "outlet", "title", "date", "url", "has_label"])
    report(out, label, metas, edits, sents, srcs, charts(out, metas, edits, srcs))
    print("wrote", out)


if __name__ == "__main__":
    main()
