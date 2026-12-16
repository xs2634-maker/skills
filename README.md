# Plugins by Xinyu (Eva) Sun

Claude plugins from my media studies research at Columbia University. Each plugin is a folder under `plugins/`; install the marketplace once and pick the plugins you want.

## wiki-label-trace

A Claude plugin for media studies research on Wikipedia. Give it Wikipedia article links and a label (by default "feminist"), and it finds the exact edit where the label first entered each article's category tags, prose and citation titles, lists every sentence in the article that uses the label so you can code its stance, and sorts the sources cited in the reception sections into reviews, essays and scholarship, and awards, lists and news. It draws a label timeline and a reception chart and writes a short report with links to every diff.

It was built for a study of how English Wikipedia attaches the label "feminist" to seven body horror films directed by women (Trouble Every Day, In My Skin, American Mary, Raw, Revenge, Titane, The Substance); their links are in `plugins/wiki-label-trace/examples_body_horror_urls.txt`. It works on any article, any label and any language edition.

### Questions it answers

Wikipedia is often the first page people, search engines and AI models read about anything, and its wording is decided one edit at a time. This plugin turns that history into evidence you can cite:

- **When** did the article start calling its subject X, and who made the edit? (`--full`: was the word ever removed, fought over, put back?)
- **Where** does the word sit: a category tag, the lead sentence, a reception section, a table, the title of a cited source?
- **In whose voice**: does the article say it itself, credit it to a critic, put it in quotation marks, or argue with it?
- **On whose authority**: which kinds of sources does the article lean on?

It is meant for researchers and students in media, communication, film, literature and the digital humanities; for journalists and fact checkers asking how a public figure or an event came to be described a certain way; for Wikipedia editors and librarians auditing how a set of articles treats a term; and for anyone teaching how online knowledge is made. Examples: when an artist's page began calling her work "country"; whether a film is called a "documentary" in the article's own voice or only by critics; when "box office bomb" or "cult film" entered a film's page; how a company founder's lead sentence changed after a verdict.

It does the finding; you do the judging. Every date links to its diff, and stance coding is left to a person.

### Install

**Claude Code**

    /plugin marketplace add xs2634-maker/skills
    /plugin install wiki-label-trace@xs2634-maker-plugins

Then quit Claude Code and start it again.

**Cowork**: Customize, Plugins, Add, Add marketplace, and paste `xs2634-maker/skills`. Then install wiki-label-trace from it and start a new chat.

### Use

Start Claude in an empty folder and ask, for example:

    Trace when the label feminist entered https://en.wikipedia.org/wiki/The_Substance

or, to see every time the label was added or removed, not just the first:

    Trace the full history of the label feminist in https://en.wikipedia.org/wiki/Revenge_(2017_film)

or, to see what a search for one word misses, and what editors argue about:

    Trace feminist in https://en.wikipedia.org/wiki/Titane, list related wording (patriarchy, misogyny, gender) and check the talk page

or with several links and another label:

    Trace when the label queer entered these articles: https://en.wikipedia.org/wiki/Titane https://en.wikipedia.org/wiki/Raw_(film)

Claude runs the bundled script, then offers to open the diffs with you, check the reception kinds, and code the stance of each label sentence with the codebook in `skills/trace-label/references/stance_codebook.md` (exclude, challenged, quoted, attributed, asserted).

You can also run the script yourself:

    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py URL [URL ...] --out my-run [--label REGEX]
    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py URL --out my-run --full   # every addition and removal
    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py URL --out my-run --related "patriarch\w*|misogyn\w*|gender" --talk
    python3 plugins/wiki-label-trace/skills/trace-label/scripts/wiki_label_trace.py --out my-run --charts-only   # after you fill in kind_checked

To check the script without touching Wikipedia, run the offline test: `python3 plugins/wiki-label-trace/tests/test_trajectory.py`.

### What you need

- Python 3. The script uses only the standard library.
- Network access to Wikipedia. If Claude's sandbox cannot reach wikipedia.org (Cowork usually cannot), Claude gives you the command to run in your own Terminal.
- Optional, for the charts: matplotlib. On a Mac with Homebrew Python: `python3 -m venv .venv && source .venv/bin/activate && pip install matplotlib`. Without it, every CSV and the report are still written.
- No API key and no account.

### What it writes

`report.md`, `label_edits.csv` (first edit per layer: date, editor, summary, diff link, or "never"), `label_sentences.csv` (sentences with the section they sit in, lead included, and empty stance columns), `reception_sources.csv` (sources with an automatic kind and an empty `kind_checked`), `reception_modes.png`, `label_timeline.png`. With `--full`, also `label_trajectory.csv` (every addition and removal per layer, with a note when an edit was undone within two days), `label_counts.csv` (how many times the prose uses the label, wherever that changes) and `label_trajectory.png` (when each layer carried the label). With `--related`, `related_sentences.csv` (sentences that use related wording but not the label, to mark relevant or not). With `--talk`, `talk_mentions.csv` (threads on the current talk page that use the label). `label_edits.csv` flags edits by bot accounts and says whether the first prose match sits in the lead, a section, a table or an image caption.

### What it cannot do

- The label is a regular expression matched literally: "queer" does not find "LGBTQ". Write `queer|LGBT` to look for both. It traces a word, not an idea: sentences that make the same point in other words are not found, and the name of another work (a film called Queer) is.
- Without `--full`, the first date assumes a layer keeps the label once it has it. If the label was removed and added again, the date may be a later addition. `--full` reads every revision and gives the true first date, at the cost of one request per 50 revisions.
- A citation's first date can be a bot filling in a title, not the first time the source was cited.
- Reception kinds are a keyword guess tuned for film articles. Check them by hand.
- Release year comes from the article's "YYYY films" category, else the infobox, else the year the article was created.
- It reads the current talk page with `--talk`, but not its archives, and never editors' other edits. It shows who made an edit, not why: open the diff and the talk page.
- Category tags are recognised in every language edition, but section names used to find reception sources and the "YYYY films" release year are English; other editions fall back to the article's creation year.
- An article tells you about Wikipedia, not about the world: a label's absence can mean nobody used it, or that nobody who used it edited the page.
- Stance coding is yours to do: the plugin finds the sentences, you decide.
- The prose layer counts article text outside categories, citations and templates, so tables and image captions are in it and the infobox is not. `label_edits.csv` now says where the first match sits; open the diff before you cite it.

## License

MIT. See LICENSE. Wikipedia text the plugin fetches is CC BY-SA; credit it when you quote it.
