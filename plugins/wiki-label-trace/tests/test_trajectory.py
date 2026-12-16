"""Offline tests with a fake article (no network).

Run from the repository root:  python3 plugins/wiki-label-trace/tests/test_trajectory.py
"""
import re, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/trace-label/scripts"))
import wiki_label_trace as W

LEAD = "'''Film''' is a 2001 horror film about patriarchy.\n"
BASE = LEAD + "\n==Reception==\nCritics liked it.<ref>{{cite web |title=Review |work=Variety}}</ref>\n"
FEM = BASE.replace("Critics liked it.", "Critics called it a feminist film.")
TABLE = '\n==Accolades==\n{| class="wikitable"\n|-\n| Feminist Film Prize || Nominated\n|}\n'
CAT = "\n[[Kategorie:2001 films]]\n[[Kategorie:Feminist films]]"      # a localized category namespace
# prose gains the label in 2012, loses it in 2013, regains it in 2018; one hidden revision; a bot edit last
TEXTS = [BASE, FEM, BASE, BASE, None, FEM, FEM, FEM + CAT, FEM + CAT + TABLE]
YEARS = [2010, 2012, 2013, 2014, 2015, 2018, 2019, 2020, 2021]
USERS = ["U0", "U1", "U2", "U3", "U4", "U5", "U6", "U7", "Citation bot"]
REVS = [{"revid": 100 + i, "timestamp": f"{y}-01-01T00:00:00Z", "user": u, "comment": f"edit {i}"}
        for i, (y, u) in enumerate(zip(YEARS, USERS))]
TALK = "Intro.\n== Is it feminist? ==\nI do not think feminist fits here. ~~~~\n== Poster ==\nNew poster.\n"


class FakeWiki:
    def __init__(self, host):
        self.calls = 0

    def revisions(self, title):
        return "Film", REVS

    def text(self, revid):
        i = revid - 100
        while TEXTS[i] is None:
            i -= 1
        return TEXTS[i]

    def stream(self, title, batch=50):
        yield from zip(REVS, TEXTS)

    def namespace_names(self, ns):
        return {14: ["Kategorie", "Category"], 1: ["Diskussion"]}[ns]

    def current(self, title):
        assert title == "Diskussion:Film"
        return TALK


label = re.compile(r"\bfeminis[mt]\w*", re.I)
related = re.compile(r"\bpatriarch\w*", re.I)
first = lambda rows, layer: next(r for r in rows if r["layer"] == layer)

_, fast, *_ = W.trace("Film", label, wiki_for=FakeWiki)
meta, full, sents, _, traj, counts, rel, talks = W.trace("Film", label, wiki_for=FakeWiki, full=True,
                                                          related=related, talk=True)
assert first(fast, "prose")["first_date"] == "2018-01-01", "binary search lands on the re-addition"
assert first(full, "prose")["first_date"] == "2012-01-01", "the full scan finds the true first addition"
assert first(full, "prose")["where"] == "section: Reception"
assert first(full, "categories")["first_date"] == "2020-01-01", "localized category namespace is recognised"
assert [(e["event"], e["date"]) for e in traj if e["layer"] == "prose"] == [
    ("added", "2012-01-01"), ("removed", "2013-01-01"), ("added", "2018-01-01")]
assert meta["hidden_revisions"] == 1
s = {r["layer"]: r for r in W.summarise(traj, "Film")}
assert s["prose"]["times_added"] == 2 and s["prose"]["times_removed"] == 1 and s["citations"]["first_ever"] == "never"
assert [x["section"] for x in sents] == ["Reception"]
assert len(rel) == 1 and rel[0]["section"] == "lead" and rel[0]["matched"].lower() == "patriarchy"
assert len(talks) == 1 and talks[0]["thread"] == "Is it feminist?"
assert W.locate(TABLE, label) == "table"
assert W.locate("Intro.\n[[File:Poster.jpg|thumb|A feminist poster]]\n", label) == "caption"
assert W.BOT.search("Citation bot") and W.BOT.search("InternetArchiveBot") and not W.BOT.search("Botticelli")

with tempfile.TemporaryDirectory() as d:
    W.Wiki = FakeWiki
    W.main(["Film", "--out", d, "--full", "--related", r"\bpatriarch\w*", "--talk"])
    names = {p.name for p in Path(d).iterdir()}
    assert {"label_trajectory.csv", "label_counts.csv", "related_sentences.csv", "talk_mentions.csv",
            "report.md"} <= names
    rep = (Path(d) / "report.md").read_text()
    assert "Full trajectory" in rep and "Related wording" in rep and "Is it feminist?" in rep
    W.main(["--out", d, "--charts-only"])
print("ok: binary search 2018-01-01, full scan 2012-01-01; locations, related wording, talk page, "
      "localized categories and bot flags checked")
