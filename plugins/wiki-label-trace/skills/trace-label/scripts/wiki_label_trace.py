#!/usr/bin/env python3
r"""Trace how a label enters Wikipedia articles.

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

With --full it also reads every revision of every article and records each
time the label was added to or removed from each layer (label_trajectory.csv,
label_counts.csv and label_trajectory.png). That shows labels that came and
went, edit wars and reverts, and gives the true first date, not just the one
the binary search lands on. It costs one request per 50 revisions.

Other options:
  --related REGEX  list current sentences that use related wording but not
                   the label (related_sentences.csv), for a person to judge
  --talk           list the threads on the article's current talk page that
                   use the label (talk_mentions.csv)
Category tags are recognised in any language edition. Edits by accounts
whose names end in "bot" are flagged, and each first prose match says
whether it sits in the lead, a section, a table or an image caption.

Usage:
  python3 wiki_label_trace.py URL [URL ...] --out OUTDIR [--label REGEX]
  python3 wiki_label_trace.py --urls urls.txt --out OUTDIR
  python3 wiki_label_trace.py URL --out OUTDIR --full   # every addition and removal
  python3 wiki_label_trace.py URL --out OUTDIR --related "patriarch\w*|misogyn\w*" --talk

Needs network access to Wikipedia (run it in your own Terminal) and,
for the charts, matplotlib. Standard library otherwise.

Caveats, also written into report.md:
- Without --full, the search assumes that once a layer has the label it
  keeps it. If the label was added, removed and added again, the date found
  is one of the additions, not necessarily the first; check the diff link,
  or rerun with --full.
- A citation's first date can be when a bot filled in its title, not when
  the source was first cited.
- Reception kinds are a guess from titles, outlets and URLs. Check them.
"""
import argparse, csv, json, re, sys, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

UA = "wiki-label-trace/0.1.2 (https://github.com/xs2634-maker/skills)"

REF = re.compile(r"<ref[^>/]*>(.*?)</ref>", re.S | re.I)
CAT = re.compile(r"\[\[Category:([^\]|]+)", re.I)
BOT = re.compile(r"bot\b|bot$", re.I)


def use_categories(names):
    """Recognise category tags under every local name of the namespace (Kategorie, Catégorie, ...)."""
    global CAT
    alt = "|".join(sorted({re.escape(n) for n in names if n}, key=len, reverse=True)) or "Category"
    CAT = re.compile(r"\[\[\s*(?:" + alt + r")\s*:([^\]|]+)", re.I)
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

    def stream(self, title, batch=50):
        """Every revision with its wikitext, oldest first, a batch at a time.
        A revision whose text is hidden or deleted comes with text None."""
        cont = {}
        while True:
            d = self.get(action="query", prop="revisions", titles=title, rvlimit=str(batch), rvdir="newer",
                         rvprop="ids|timestamp|user|comment|content", rvslots="main", redirects="1", **cont)
            for r in d["query"]["pages"][0].get("revisions", []):
                main = r.get("slots", {}).get("main", {})
                yield r, (None if main.get("texthidden") or "content" not in main else main["content"])
            if "continue" not in d:
                return
            cont = d["continue"]

    def namespace_names(self, ns):
        """Local, canonical and alias names of a namespace (14 = categories, 1 = talk)."""
        d = self.get(action="query", meta="siteinfo", siprop="namespaces|namespacealiases")
        q = d["query"]
        n = next((x for x in q["namespaces"].values() if x.get("id") == ns), {}) if isinstance(q["namespaces"], dict) \
            else next((x for x in q["namespaces"] if x.get("id") == ns), {})
        names = {n.get("name", ""), n.get("canonical", "")}
        names |= {a.get("alias", "") for a in q.get("namespacealiases", []) if a.get("id") == ns}
        return [x for x in names if x]

    def current(self, title):
        """Current wikitext of any page, or None if it does not exist."""
        d = self.get(action="query", prop="revisions", titles=title, rvprop="content", rvslots="main", redirects="1")
        pg = d["query"]["pages"][0]
        return None if pg.get("missing") else pg["revisions"][0]["slots"]["main"]["content"]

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


def sentences(text, label, exclude=None):
    """(section, sentence) for every running sentence that matches label
    (and not exclude); "lead" is the text before the first heading."""
    out, section = [], "lead"
    for para in prose(text).split("\n"):
        st = para.strip()
        h = re.match(r"=+\s*(.*?)\s*=+$", st)
        if h:
            section = h.group(1)
            continue
        if st.startswith(("|", "{", "!")):
            continue
        for s in re.split(r"(?<=[.!?\"”])\s+(?=[A-Z\"“'])", para):
            if label.search(s) and not (exclude and exclude.search(s)):
                out.append((section, " ".join(s.split())))
    return out


def locate(text, label):
    """Where the first prose match sits: lead, section: NAME, table or caption."""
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
    section, in_table = None, False
    for line in t.split("\n"):
        st = line.strip()
        h = re.match(r"==+\s*(.*?)\s*==+$", st)
        if h:
            section = h.group(1); continue
        if st.startswith("{|"):
            in_table = True
        m = label.search(line)
        if m:
            if in_table or st.startswith(("|", "!")):
                return "table"
            for f in re.finditer(r"\[\[(?:File|Image|Datei|Fichier|Archivo|Fichero|Bild):[^\n]*?\]\](?!\])", line, re.I):
                if f.start() <= m.start() < f.end():
                    return "caption"
            return "lead" if section is None else f"section: {section}"
        if st.startswith("|}"):
            in_table = False
    return ""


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


def trajectory(wiki, title, label, host, revert_days=2):
    """Read every revision; return the add and remove events per layer and
    the prose match count wherever it changes."""
    import datetime as dt
    state = {l: False for l in ("categories", "prose", "citations")}
    events, counts, last_count, hidden = [], [], 0, 0
    for r, text in wiki.stream(title):
        if text is None:                       # hidden revision: keep the last known state
            hidden += 1
            continue
        has = layers(text, label)
        n = len(label.findall(prose(text)))
        base = {"article": title, "date": r["timestamp"][:10], "timestamp": r["timestamp"], "revid": r["revid"],
                "editor": r.get("user", ""), "summary": r.get("comment", ""),
                "diff": f"https://{host}/w/index.php?diff={r['revid']}"}
        for layer, now in has.items():
            if now != state[layer]:
                events.append(dict(base, layer=layer, event="added" if now else "removed", prose_matches=n, note="",
                                   bot=bool(BOT.search(base["editor"])),
                                   where=locate(text, label) if (layer == "prose" and now) else ""))
                state[layer] = now
        if n != last_count:
            counts.append(dict(base, prose_matches=n))
            last_count = n
    # mark quick reversals: a removal undone (or an addition removed) within revert_days
    ts = lambda e: dt.datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00"))
    for layer in state:
        evs = [e for e in events if e["layer"] == layer]
        for a, b in zip(evs, evs[1:]):
            gap = ts(b) - ts(a)
            if gap <= dt.timedelta(days=revert_days):
                hours = gap.total_seconds() / 3600
                span = f"{hours:.0f} hours" if hours < 48 else f"{gap.days} days"
                a["note"] = (a["note"] + "; " if a["note"] else "") + f"undone after {span}"
                b["note"] = (b["note"] + "; " if b["note"] else "") + f"undoes the edit of {a['date']}"
    return events, counts, hidden


def summarise(events, title):
    """Per layer: times added and removed, true first date, present now."""
    rows = []
    for layer in ("categories", "prose", "citations"):
        evs = [e for e in events if e["article"] == title and e["layer"] == layer]
        adds = [e for e in evs if e["event"] == "added"]
        rows.append({"article": title, "layer": layer, "times_added": len(adds),
                     "times_removed": sum(e["event"] == "removed" for e in evs),
                     "first_ever": adds[0]["date"] if adds else "never",
                     "present_now": bool(evs) and evs[-1]["event"] == "added"})
    return rows


# ---------------------------------------------------------------- main

def threads(text, label):
    """(thread heading, excerpt) for each talk page thread that uses the label."""
    out = []
    parts = re.split(r"\n(==+)\s*(.*?)\s*\1\s*\n", "\n" + text)
    blocks = [("(top)", parts[0])] + [(parts[i + 1], parts[i + 2]) for i in range(1, len(parts) - 2, 3)]
    for head, body in blocks:
        m = label.search(body)
        if m:
            a, b = max(0, m.start() - 140), min(len(body), m.end() + 160)
            out.append((head, " ".join(body[a:b].split()), len(label.findall(body))))
    return out


def trace(url, label, wiki_for=None, full=False, related=None, talk=False):
    host, title = parse_url(url)
    wiki = (wiki_for or Wiki)(host)
    if hasattr(wiki, "namespace_names"):
        try:
            use_categories(wiki.namespace_names(14) + ["Category"])
        except Exception:
            use_categories(["Category"])
    title, revs = wiki.revisions(title)
    now = wiki.text(revs[-1]["revid"])
    year = release_year(now, revs[0]["timestamp"])
    have = layers(now, label)
    traj, counts, hidden = [], [], 0
    if full:
        traj, counts, hidden = trajectory(wiki, title, label, host)
    edits = []
    for layer in ("categories", "prose", "citations"):
        if full:   # the true first addition, even if the label was later removed
            first = next((e for e in traj if e["layer"] == layer and e["event"] == "added"), None)
            r = next((x for x in revs if first and x["revid"] == first["revid"]), None)
        else:
            r = first_edit(wiki, revs, layer, label, have[layer])
        edits.append({"article": title, "layer": layer, "first_date": r["timestamp"][:10] if r else "never",
                      "revid": r["revid"] if r else "", "editor": r.get("user", "") if r else "",
                      "summary": r.get("comment", "") if r else "",
                      "diff": f"https://{host}/w/index.php?diff={r['revid']}" if r else "",
                      "present_now": have[layer],
                      "method": "full scan" if full else "binary search",
                      "bot": bool(r and BOT.search(r.get("user", ""))),
                      "where": (locate(wiki.text(r["revid"]), label) if (r and layer == "prose") else "")})
    sents = [{"article": title, "section": sec, "sentence": s, "stance": "", "who_makes_claim": "", "note": ""}
             for sec, s in sentences(now, label)]
    rel = [{"article": title, "section": sec, "sentence": s, "matched": related.search(s).group(0),
            "relevant": "", "note": ""} for sec, s in sentences(now, related, exclude=label)] if related else []
    talks = []
    if talk and hasattr(wiki, "current"):
        try:
            tname = (wiki.namespace_names(1) or ["Talk"])[0]
        except Exception:
            tname = "Talk"
        ttext = wiki.current(f"{tname}:{title}")
        for head, ex, n in threads(ttext or "", label):
            talks.append({"article": title, "thread": head, "matches": n, "excerpt": ex,
                          "link": f"https://{host}/wiki/{urllib.parse.quote((tname + ':' + title).replace(' ', '_'))}"})
    srcs = []
    for b in REF.findall(reception(now)):
        srcs.append({"article": title, "kind_auto": kind(b), "kind_checked": "",
                     "outlet": field(b, "work", "website", "newspaper", "magazine", "journal", "publisher"),
                     "title": field(b, "title", "chapter"), "date": field(b, "date", "year"),
                     "url": field(b, "url"), "has_label": bool(label.search(b))})
    meta = {"article": title, "host": host, "release_year": year, "revisions": len(revs),
            "created": revs[0]["timestamp"][:10], "current_revid": revs[-1]["revid"],
            "api_calls": wiki.calls, "full": full, "hidden_revisions": hidden}
    return meta, edits, sents, srcs, traj, counts, rel, talks


def write_csv(path, rows, fields):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)


def trajectory_chart(out, metas, traj):
    """One row per article, one thin lane per layer: bars where the label is present."""
    import datetime as dt
    import matplotlib.pyplot as plt
    INK2, GRID = "#666666", "#e5e5e5"
    C = ["#257de0", "#f47230", "#00b894"]
    layers_ = ("categories", "prose", "citations")
    d = lambda e: dt.date.fromisoformat(e["date"])
    end = dt.date.today()
    names = [m["article"] for m in metas]
    start_all = min([dt.date(m["release_year"], 1, 1) for m in metas] +
                    [d(e) for e in traj] or [end])
    fig, ax = plt.subplots(figsize=(9, max(2.6, 0.75 * len(names) + 1.6)))
    for i, n in enumerate(names):
        y0 = (len(names) - 1 - i)
        for li, layer in enumerate(layers_):
            y = y0 + (1 - li) * 0.22
            ax.plot([start_all, end], [y, y], color=GRID, linewidth=1, zorder=1)
            evs = [e for e in traj if e["article"] == n and e["layer"] == layer]
            spans, opened = [], None
            for e in evs:
                if e["event"] == "added":
                    opened = e
                elif opened:
                    spans.append((d(opened), d(e))); opened = None
                    ax.plot([d(e)], [y], marker="x", markersize=6, color=INK2, zorder=4)
            if opened:
                spans.append((d(opened), end))
            for a, b in spans:
                ax.plot([a, max(b, a + dt.timedelta(days=3))], [y, y], color=C[li], linewidth=6,
                        solid_capstyle="butt", zorder=3)
    ax.set_yticks(range(len(names))[::-1], names); ax.set_xlim(start_all, end)
    ax.set_ylim(-0.6, len(names) - 0.4)
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    hd = [plt.Line2D([], [], color=c, linewidth=6) for c in C] + \
         [plt.Line2D([], [], marker="x", color=INK2, linestyle="none", markersize=6)]
    ax.legend(hd, ["Category tag", "Article prose", "Citation title", "Removed"], loc="lower left",
              bbox_to_anchor=(0, 1.0), ncol=4, frameon=False)
    fig.tight_layout(); fig.savefig(out / "label_trajectory.png", dpi=200); plt.close(fig)
    return "label_trajectory.png"


def charts(out, metas, edits, srcs, traj=()):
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
    if traj:
        made.append(trajectory_chart(out, metas, traj))
    return made


def report(out, label, metas, edits, sents, srcs, made, traj=(), rel=(), talks=(), related=None):
    L = [f"# Label trace: `{label.pattern}`", "",
         f"Articles: {len(metas)}. Made with wiki_label_trace.py on {time.strftime('%Y-%m-%d')}.", "",
         "## When the label entered each layer", "",
         "| Article | Release | Categories | Prose | Citations |", "|---|---|---|---|---|"]
    for m in metas:
        cells = []
        for layer in ("categories", "prose", "citations"):
            e = next(e for e in edits if e["article"] == m["article"] and e["layer"] == layer)
            if e["first_date"] == "never":
                cells.append("never"); continue
            extra = []
            if str(e.get("bot")) == "True":
                extra.append("bot")
            if e.get("where"):
                extra.append(e["where"])
            cells.append(f"[{e['first_date']}]({e['diff']}) by {e['editor']}" + (f" ({', '.join(extra)})" if extra else ""))
        L.append(f"| {m['article']} | {m['release_year']} | " + " | ".join(cells) + " |")
    L += ["", "## Label sentences in the prose now", "",
          f"{len(sents)} sentences in label_sentences.csv, with empty stance columns. Code them with "
          "references/stance_codebook.md (exclude, challenged, quoted, attributed, asserted, in that order).", ""]
    for m in metas:
        ss = [s for s in sents if s["article"] == m["article"]]
        lead = sum(s.get("section") == "lead" for s in ss)
        L.append(f"- {m['article']}: {len(ss)}" + (f" ({lead} in the lead, where the article speaks in its own voice)" if lead else ""))
    if related is not None:
        L += ["", f"## Related wording without the label: `{related.pattern}`", "",
              f"{len(rel)} sentences in related_sentences.csv use related wording but not the label. Mark each "
              "`relevant` yes or no: they show what a search for the word alone misses.", ""]
        for m in metas:
            L.append(f"- {m['article']}: {sum(r['article'] == m['article'] for r in rel)}")
    if talks:
        L += ["", "## Talk page threads that use the label", "",
              "Current talk page only; archived threads are not read. Excerpts in talk_mentions.csv.", ""]
        for t in talks:
            L.append(f"- {t['article']}: \u201c{t['thread']}\u201d ({t['matches']} use{'' if str(t['matches']) == '1' else 's'}) [talk page]({t['link']})")
    L += ["", "## Reception sources by kind (automatic, check by hand)", "",
          "| Article | Reviews | Essays and scholarship | Awards, lists and news | Other | Cite the label |", "|---|---|---|---|---|---|"]
    for m in metas:
        c = Counter(s["kind_auto"] for s in srcs if s["article"] == m["article"])
        lab = sum(s["has_label"] for s in srcs if s["article"] == m["article"])
        L.append(f"| {m['article']} | {c['review']} | {c['essay/scholarship']} | {c['awards/list/news']} | "
                 f"{c['other'] + c['aggregator']} | {lab} |")
    if traj:
        L += ["", "## Full trajectory (every revision read)", "",
              "Every time the label was added to or removed from a layer, in label_trajectory.csv; the number "
              "of prose matches wherever it changes, in label_counts.csv.", "",
              "| Article | Layer | Times added | Times removed | First ever | Present now |", "|---|---|---|---|---|---|"]
        for m in metas:
            for r in summarise(traj, m["article"]):
                L.append(f"| {m['article']} | {r['layer']} | {r['times_added']} | {r['times_removed']} | "
                         f"{r['first_ever']} | {'yes' if r['present_now'] else 'no'} |")
        gone = [e for e in traj if e["event"] == "removed"]
        if gone:
            L += ["", f"Removals ({len(gone)}). Open each diff: a removal can be vandalism, a revert, a rewrite or a "
                  "deliberate decision.", ""]
            for e in gone[:40]:
                L.append(f"- {e['article']}, {e['layer']}: [{e['date']}]({e['diff']}) by {e['editor']}"
                         + (" (bot)" if str(e.get("bot")) == "True" else "")
                         + (f", \u201c{e['summary']}\u201d" if e["summary"] else "")
                         + (f" ({e['note']})" if e["note"] else ""))
            if len(gone) > 40:
                L.append(f"- and {len(gone) - 40} more in label_trajectory.csv")
        hid = sum(m.get("hidden_revisions", 0) for m in metas)
        if hid:
            L += ["", f"{hid} revisions have hidden or deleted text and were skipped; the state before them was kept."]
    if made:
        L += ["", "## Charts", ""] + [f"![{p}]({p})" for p in made]
    full = any(m.get("full") for m in metas)
    L += ["", "## Caveats", "",
          ("- Every revision was read, so first dates are the true first additions; a layer may have lost the label "
           "since (see Present now)." if full else
           "- The first date assumes a layer keeps the label once it has it; open the diff link to confirm, or rerun with --full."),
          "- Prose means article text outside categories, citations and templates (so not the infobox), including tables "
          "and image captions; the Prose column says where the first match sits. "
          "label_sentences.csv lists running sentences only. Open the diff before citing a prose date.",
          "- The label is matched literally: it traces a word, not an idea. Sentences that say the same thing in other "
          "words are missed (use --related to see some), and the title of another work that contains the word is caught.",
          "- \"bot\" marks accounts whose names end in bot; it is a guess from the name.",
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
    ap.add_argument("--full", action="store_true",
                    help="read every revision and record each addition and removal (slower: one request per 50 revisions)")
    ap.add_argument("--related", help="regular expression for related wording; lists sentences that use it but not the label")
    ap.add_argument("--talk", action="store_true", help="list threads on the current talk page that use the label")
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
        opt = lambda n: rd(n) if (out / n).exists() else []
        traj, rel, talks = opt("label_trajectory.csv"), opt("related_sentences.csv"), opt("talk_mentions.csv")
        related = re.compile(a.related, re.I) if a.related else (re.compile("(see related_sentences.csv)") if rel else None)
        report(out, label, metas, edits, sents, srcs, charts(out, metas, edits, srcs, traj), traj, rel, talks, related)
        print("redrew charts and report in", out); return
    urls = list(a.urls)
    if a.url_file:
        urls += [l.strip() for l in open(a.url_file) if l.strip() and not l.startswith("#")]
    if not urls:
        ap.error("give at least one Wikipedia URL")
    related = re.compile(a.related, re.I) if a.related else None
    metas, edits, sents, srcs, traj, counts, rel, talks = [], [], [], [], [], [], [], []
    for u in urls:
        print("tracing", u, "(reading every revision)" if a.full else "", file=sys.stderr)
        m, e, s, r, t, c, rl, tk = trace(u, label, full=a.full, related=related, talk=a.talk)
        metas.append(m); edits += e; sents += s; srcs += r; traj += t; counts += c; rel += rl; talks += tk
        print(f"  {m['article']}: {m['revisions']} revisions, {m['api_calls']} requests, "
              f"{len(s)} label sentences, {len(r)} reception sources"
              + (f", {sum(x['event'] == 'removed' for x in t)} removals" if a.full else ""), file=sys.stderr)
    (out / "articles.json").write_text(json.dumps(metas, indent=1))
    write_csv(out / "label_edits.csv", edits, list(edits[0]))
    write_csv(out / "label_sentences.csv", sents, ["article", "section", "sentence", "stance", "who_makes_claim", "note"])
    if related:
        write_csv(out / "related_sentences.csv", rel, ["article", "section", "sentence", "matched", "relevant", "note"])
    if a.talk:
        write_csv(out / "talk_mentions.csv", talks, ["article", "thread", "matches", "excerpt", "link"])
    write_csv(out / "reception_sources.csv", srcs,
              ["article", "kind_auto", "kind_checked", "outlet", "title", "date", "url", "has_label"])
    if a.full:
        write_csv(out / "label_trajectory.csv", traj,
                  ["article", "layer", "event", "date", "timestamp", "revid", "editor", "bot", "summary", "diff",
                   "where", "prose_matches", "note"])
        write_csv(out / "label_counts.csv", counts,
                  ["article", "date", "timestamp", "revid", "editor", "summary", "diff", "prose_matches"])
    report(out, label, metas, edits, sents, srcs, charts(out, metas, edits, srcs, traj), traj, rel, talks, related)
    print("wrote", out)


if __name__ == "__main__":
    main()
