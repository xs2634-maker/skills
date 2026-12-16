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
4. Whether they care about the word or the idea. If the idea, ask for (or
   propose, then confirm) related wordings for `--related`, for example
   `patriarch\w*|misogyn\w*|female gaze|gender` beside `feminis[mt]\w*`.
5. Whether to use `--full` (every addition and removal) and `--talk`
   (current talk page threads). Suggest both for a small set of articles or
   a published claim.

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

or with a file of URLs, one per line: `--urls urls.txt`. Add `--full` to
read every revision instead of searching (see below). It needs Python 3
and, for the charts, `pip install matplotlib`. It fetches about a dozen
revisions per layer per article (binary search) and pauses between requests;
expect one to three minutes per article.

## The full trajectory (`--full`)

Without it, the script finds each layer's first label by binary search,
which assumes a layer keeps the label once it has it. With `--full` it reads
every revision (one request per 50 revisions; a few minutes for an article
with thousands of edits) and records every addition and removal. Use it when
the person asks whether a label was ever removed, contested or reverted, when
a layer has no label now but might have had one, or before citing a first
date in published work. Suggest it whenever an article has under about 2,000
revisions, or the question is about change over time.

## Related wording and the talk page

`--related REGEX` lists current sentences that use the related wording but
not the label, in `related_sentences.csv`, with an empty `relevant` column.
It shows what a search for the word alone misses. Then read the article
yourself for sentences that make the same point in other words that no
pattern caught, and add them to that file with `matched` set to
`Claude reading`. Never decide `relevant` for the person: propose, explain,
and let them mark it.

`--talk` lists threads on the current talk page that use the label, in
`talk_mentions.csv`. Talk pages are where editors argue about wording, so a
thread there often explains an addition or a removal. Archived threads are
not read; say so, and offer to open the archive links on the talk page.

## What it writes

- `report.md`: the timeline table with diff links, counts, charts, caveats.
- `label_edits.csv`: for each article and layer (categories, prose,
  citations), the first revision with the label: date, editor, edit
  summary, diff link; "never" if the layer has no label now; `bot` when the
  editor looks like a bot; `where` for prose: lead, section, table or
  caption.
- `label_sentences.csv`: every prose sentence that now uses the label, the
  section it sits in (`lead` is where the article speaks in its own voice
  most plainly), and empty `stance`, `who_makes_claim` and `note` columns.
- `reception_sources.csv`: every source cited in reception, response,
  legacy, themes and awards sections, with an automatic `kind_auto`
  (review, essay/scholarship, awards/list/news, aggregator, other) and an
  empty `kind_checked`.
- `reception_modes.png` and `label_timeline.png`.
- With `--full`: `label_trajectory.csv` (every addition and removal per
  layer, with editor, summary, diff link and a note when an edit was undone
  within two days), `label_counts.csv` (prose matches wherever the count
  changes) and `label_trajectory.png` (bars where the label is present, an
  x at each removal). `label_edits.csv` then gives the true first addition.

## Then, with the person

1. **Open the diff links** for each first edit and read them together.
   With `--full`, also open every removal: a removal can be vandalism, a
   revert, a rewrite or a deliberate editorial decision, and only the diff
   and the talk page tell which. The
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
  date: without `--full` a layer can lose and regain a label unseen; a
  citation's first date can be a bot edit; "prose" includes tables, the
  infobox and captions.
- The label is matched literally. A study of a word is not a study of an
  idea: if the person wants the idea, help them list related wordings and
  run each one, and say what the word list still misses.
