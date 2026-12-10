# Plugins by Xinyu (Eva) Sun

Claude plugins from my media studies research at Columbia University. Each plugin is a folder under `plugins/`; install the marketplace once and pick the plugins you want.

## wiki-label-trace

A Claude plugin for media studies research on Wikipedia. Give it Wikipedia article links and a label (by default "feminist"), and it finds the exact edit where the label first entered each article's category tags, prose and citation titles, lists every sentence in the article that uses the label so you can code its stance, and sorts the sources cited in the reception sections into reviews, essays and scholarship, and awards, lists and news. It draws a label timeline and a reception chart and writes a short report with links to every diff.

It was built for a study of how English Wikipedia attaches the label "feminist" to seven body horror films directed by women (Trouble Every Day, In My Skin, American Mary, Raw, Revenge, Titane, The Substance); their links are in `plugins/wiki-label-trace/examples_body_horror_urls.txt`. It works on any article, any label and any language edition.

### Install

**Claude Code**

    /plugin marketplace add xs2634-maker/skills
    /plugin install wiki-label-trace@xs2634-maker-plugins

Then quit Claude Code and start it again.

**Cowork**: Customize, Plugins, Add, Add marketplace, and paste `xs2634-maker/skills`. Then install wiki-label-trace from it and start a new chat.

### Use

Start Claude in an empty folder and ask, for example:

    Trace when the label feminist entered https://en.wikipedia.org/wiki/The_Substance

or with several links and another label:

    Trace when the label queer entered these articles: https://en.wikipedia.org/wiki/Titane https://en.wikipedia.org/wiki/Raw_(film)

Claude runs the bundled script, then offers to open the diffs with you, check the reception kinds, and code the stance of each label sentence with the codebook in `skills/trace-label/references/stance_codebook.md` (exclude, challenged, quoted, attributed, asserted).

You can also run the script yourself:

    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py URL [URL ...] --out my-run [--label REGEX]
    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py --out my-run --charts-only   # after you fill in kind_checked

### What you need

- Python 3. The script uses only the standard library.
- Network access to Wikipedia. If Claude's sandbox cannot reach wikipedia.org (Cowork usually cannot), Claude gives you the command to run in your own Terminal.
- Optional, for the charts: matplotlib. On a Mac with Homebrew Python: `python3 -m venv .venv && source .venv/bin/activate && pip install matplotlib`. Without it, every CSV and the report are still written.
- No API key and no account.

### What it writes

`report.md`, `label_edits.csv` (first edit per layer: date, editor, summary, diff link, or "never"), `label_sentences.csv` (sentences with empty stance columns), `reception_sources.csv` (sources with an automatic kind and an empty `kind_checked`), `reception_modes.png`, `label_timeline.png`.

### What it cannot do

- The label is a regular expression matched literally: "queer" does not find "LGBTQ". Write `queer|LGBT` to look for both.
- The first date assumes a layer keeps the label once it has it. If the label was removed and added again, the date may be a later addition: open the diff.
- A citation's first date can be a bot filling in a title, not the first time the source was cited.
- Reception kinds are a keyword guess tuned for film articles. Check them by hand.
- Release year comes from the article's "YYYY films" category, else the infobox, else the year the article was created.
- It reads the current article and the revision history only, not talk pages or editors' histories.
- Stance coding is yours to do: the plugin finds the sentences, you decide.
- The prose layer counts any article text outside categories and citations, including tables, the infobox and image captions. label_sentences.csv lists prose sentences only, so a prose date with no sentences usually means the label sits in a table or caption. Open the diff before you cite it.

## License

MIT. See LICENSE. Wikipedia text the plugin fetches is CC BY-SA; credit it when you quote it.
