---
name: trace-label
description: Use whenever someone asks when, how or whether a word or label (feminist, queer, elevated horror, any term) entered, appears in, or was added to one or more Wikipedia articles, or asks to trace a term through Wikipedia revision history, find the edit that added it, list the sentences that use it, or chart an article's reception sources. Always run the bundled wiki_label_trace.py script; never write a new script for this.
---

# Trace a label through Wikipedia articles

This skill runs `scripts/wiki_label_trace.py` on one or more Wikipedia
articles and then helps the person read and code what it finds. It was built
for a study of how Wikipedia attaches the "feminist" label to seven body
horror films directed by women, and works for any label.

## What to ask first

1. The article URLs (or titles). A list of films, books or people is fine:
   find each article's URL and confirm the list before running.
2. The label, as a regular expression. Default `\bfeminis[mt]\w*`
   (feminist, feminism, feminists). Examples: `\bqueer\w*`,
   `\belevated horror\b`, `\bslow cinema\b`.
3. Where to put the results (a new folder).

## Run it

Use the bundled script. Do not write your own revision search: the script
is tested against hand checked results, and a new one will not be.

The script is `scripts/wiki_label_trace.py` inside this skill's base
directory (the folder that holds this SKILL.md). Build its absolute path
from that base directory and run it from the person's current folder, with
`--out` pointing to a new folder there.

Before running, check matplotlib with `python3 -c "import matplotlib"`. If
it is missing, the script still writes every CSV and the report and skips
only the charts; tell the person, and offer the fix that suits their
Python (on Homebrew Python: `python3 -m venv .venv && source
.venv/bin/activate && pip install matplotlib`, then rerun with
`--charts-only`).

The script needs network access to Wikipedia. If your sandbox cannot reach
wikipedia.org, give the person the exact command to run in their own
Terminal, from the folder that holds this skill:

    python3 scripts/wiki_label_trace.py URL1 URL2 ... --out OUTDIR [--label REGEX]

or with a file of URLs, one per line: `--urls urls.txt`. It needs Python 3
and, for the charts, `pip install matplotlib`. It fetches about a dozen
revisions per layer per article (binary search) and pauses between requests;
expect one to three minutes per article.

## What it writes

- `report.md`: the timeline table with diff links, counts, charts, caveats.
- `label_edits.csv`: for each article and layer (categories, prose,
  citations), the first revision with the label: date, editor, edit
  summary, diff link; "never" if the layer has no label now.
- `label_sentences.csv`: every prose sentence that now uses the label, with
  empty `stance`, `who_makes_claim` and `note` columns.
- `reception_sources.csv`: every source cited in reception, response,
  legacy, themes and awards sections, with an automatic `kind_auto`
  (review, essay/scholarship, awards/list/news, aggregator, other) and an
  empty `kind_checked`.
- `reception_modes.png` and `label_timeline.png`.

## Then, with the person

1. **Open the diff links** for each first edit and read them together. The
   editor and the edit summary often show the process (a tagging tool, a
   new themes section, a bot filling in a title).
2. **Check the reception kinds.** The automatic kinds are a keyword guess.
   Go through `kind_checked` with the person, then redraw:
   `python3 scripts/wiki_label_trace.py --out OUTDIR --charts-only`.
3. **Code the stance of each label sentence** with
   `references/stance_codebook.md`. Ask in order and stop at the first yes:
   exclude, challenged, quoted, attributed, asserted. For a reliability
   check, code a sample separately from the person and compare before
   showing your codes.

## Rules

- The person makes the coding decisions; you propose and explain.
- Do not reproduce long passages from cited reviews. Wikipedia text is
  CC BY-SA and can be quoted with attribution.
- Read the caveats in `report.md` aloud to the person before they cite a
  date: a layer can lose and regain a label; a citation's first date can be
  a bot edit.
