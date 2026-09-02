# UN condemnation statistics

A static [Elm](https://elm-lang.org/) site, published with GitHub Pages, that
plots ongoing armed conflicts on a scatter chart:

- **X axis** — cumulative people killed (log scale)
- **Y axis** — number of UN resolutions condemning the conflict, toggleable by
  body (Security Council / General Assembly / Human Rights Council & its
  pre-2006 predecessor the Commission on Human Rights / all)

Data is gathered by Python scrapers and committed as `data.json`, which the Elm
app loads at runtime.

### Interacting

- Switch the **view** between the **scatter** plot (deaths vs. condemnations) and
  a **bar chart** of total condemnations per country, sorted highest first. The
  bars use full, un-windowed per-country totals (so Israel isn't undercounted by
  being split across its wars) and include other condemned states (North Korea,
  South Africa…) as grey bars mapped to their own country.
- Hover a dot or a country chip to highlight a country's conflicts; click a
  country chip to keep it highlighted.
- Click dots to **select** them (multiple); selecting dims everything else.
- In the selection panel, expand a conflict to see the **actual resolutions**
  counted, each linking to its document on `docs.un.org`.
- Toggle the **chamber** (SC / GA / HRC / all bodies), the **count scope**
  (condemns the state itself / acts in the country / both — default), the
  **wording** (condemned only / also deplored & denounced), and **grouping**
  (one dot per conflict, or per country with deaths summed and condemnations
  unioned).
- Limit to a **year range** with the dual-thumb slider (both ends inclusive,
  start kept ≤ end); both charts update live as you drag. Narrowing to 2022–
  2025, for instance, pushes Russia near the top from the Ukraine-invasion
  resolutions.
- In the **bar view**, condemnations tied to no charted country aren't dumped in
  one "Other" lump — they're split into labelled buckets shown as slate bars
  alongside the countries (colour) and other condemned states (grey): **armed-
  group ideology** (Islamist / jihadist, Communist / Maoist, other rebel &
  separatist groups, piracy), and the many resolutions that condemn a *practice*
  rather than a party, by **theme** (terrorism, racism & apartheid, torture,
  children, refugees, violence against women, trafficking, mercenaries,
  religious intolerance, …). Note: a group operating in a charted country (ISIL
  in Iraq, Al-Shabaab in Somalia) is counted under that country, so the slate
  "Islamist / jihadist" bar is only the *transnational* remainder.
- **Click any bar** (country, other state, or group) to list the actual
  resolutions behind it below the chart, each linking to its document; the
  selection is stored in the URL (`bar=`) so it's shareable.
- **Collapse recurring series** (toggle, default off): the UN re-adopts the same
  resolution every year (Israel alone has ~6–8 annual resolutions — settlements,
  the Golan, Palestinian self-determination…). With this on, each recurring
  series counts once instead of once-per-year, so Israel drops from ~196 to ~30
  distinct resolutions and the ranking reflects *distinct* condemnations rather
  than annual repetition. An LLM assigns each resolution a canonical series
  title (per counted country/group); the detail panel then lists the series with
  their repeat counts.
- In the **scatter**, an **"Other"** marker (top-left gutter, off the deaths
  scale) shows the same no-charted-country total as a single point. (Notably the
  UN has never condemned China by name, and condemns Russia only via the GA/HRC —
  the SC is vetoed.)
- All of those plus the selection and sticky countries are stored in the URL
  query (`?view=…&chamber=…&scope=…&alt=…&group=…&from=…&to=…&collapse=…&bar=…&sel=…&cty=…`), so copying the page
  link **shares the exact view**.

## Data sources

Condemnations are counted from the **actual UN resolution texts** across four
bodies — the Security Council, General Assembly, Human Rights Council and its
pre-2006 predecessor the **Commission on Human Rights** (1993–2005). Every
resolution that says "condemn" (~2,650 across the four) is read by an **LLM
(Claude Sonnet)** which decides *which state the resolution actually condemns*,
in several rounds:

1. **Open classification** — the model reads each resolution's condemnation
   clauses and sorts the target(s) into *chart country* / *other state* /
   *non-state actor*, or none.
2. **Verification** — every chart-country attribution is re-checked with a
   strict "is the STATE itself the perpetrator?" test, which removes
   location/victim false positives (resolutions condemning Al-Shabaab *in*
   Somalia, M23 *in* the DRC, the assassination *of* Haiti's president, …).
3. **Recall audit** — resolutions classified as "no target" that nonetheless
   mention a chart country are re-examined for missed condemnations (recall came
   out ~98%).
4. **Situation pass** — a separate LLM pass tags, per resolution, *which
   charted country's situation the condemnation concerns* (location), even when
   the blamed party is an armed group, "all parties", or an external aggressor.
   So "condemns all violations in Yemen by all parties" → Yemen, and "aggression
   against Ukraine" → Ukraine.
5. **Alternate wording** — the ~370 resolutions that *deplore / denounce /
   censure* a state without using "condemn" are classified the same way and
   offered as a softer "+ deplored / denounced" tier in the UI.

This replaced a naive "condemn + country co-occur" rule that over-counted badly
(it credited Mexico with cultural-property resolutions and Somalia with
Al-Shabaab condemnations).

A conflict's count has three **scopes** (toggle in the UI):
- **Condemns the state** — resolutions condemning the country's own government / forces.
- **Acts in the country** — resolutions whose condemnation concerns the country's
  situation, whoever is blamed (armed groups, "all parties", an aggressor). This
  is where Somalia (Al-Shabaab), Yemen (all parties), and Ukraine (Russia's
  aggression) get their condemnations.
- **Both** (default) — the union.

**Palestine** is included as its own country. The UN almost never names Hamas,
the Palestinian Authority, the PLO or Islamic Jihad in a condemnation — it
condemns Palestinian-side violence generically ("acts of terrorism", "rocket
fire against Israeli civilian areas", "suicide bombings", the 7 October 2023
attacks). A dedicated LLM pass reads every condemnation in the Israeli–
Palestinian context and flags those condemning Palestinian-side acts; those count
as condemnations of **Palestine** (~39, mostly the HRC "Also condemns the firing
of rockets against Israeli civilian areas" clauses and the GA "peaceful
settlement" years that name the suicide bombings or the rocket fire). Its death
toll is cumulative Palestinian fatalities since 1948. A resolution whose only
symmetric recital is "condemning all acts of violence and terror against
civilians on both sides" does *not* count — see the corrections caveat below.

| Axis | Source | How |
| --- | --- | --- |
| Killed | [Wikipedia: List of ongoing armed conflicts](https://en.wikipedia.org/wiki/List_of_ongoing_armed_conflicts) | Parse the four conflict tables (every conflict with 100+ cumulative deaths); death toll = lower bound of the range. |
| Killed (Arab–Israeli wars) | [Wikipedia: Arab–Israeli conflict](https://en.wikipedia.org/wiki/Arab%E2%80%93Israeli_conflict) | The aggregated row is split into its individual wars; deaths = Israeli + Arab deaths per war. |
| Killed (Palestine) | [Wikipedia: Casualties of the Israeli–Palestinian conflict](https://en.wikipedia.org/wiki/Casualties_of_the_Israeli%E2%80%93Palestinian_conflict) | Cumulative Palestinian deaths since 1948 (lower bound). |
| Security Council | [CR-UNSC corpus](https://zenodo.org/records/11212056) (CC0) | Full text of every SC resolution, 1946–2024. |
| General Assembly | [UN DGACM gText](https://github.com/UNxml/GAresolutions) (2019+ & emergency sessions) + [docs.un.org](https://docs.un.org/) PDFs (regular sessions ~1990–2018) | gText XML body text; docs.un.org PDFs via `pdftotext`. |
| Human Rights Council | [docs.un.org](https://docs.un.org/) PDFs (sessions 1–58 + special sessions, 2006–2025) | Each `A/HRC/RES/…` PDF fetched from the UN document API and converted with `pdftotext`. |
| Commission on Human Rights | [OHCHR](https://ap.ohchr.org/) `.doc` files (1993–2005) | The HRC's predecessor; each `E/CN.4/RES/…` Word doc converted with `textutil`. Folded into the "Human Rights" chamber toggle. |

### Caveats

- **Arab–Israeli wars use time-window matching.** Because resolutions don't
  name wars, each war's condemnations are the LLM-confirmed Israel-condemning
  resolutions adopted *during its years* — narrowed by a place keyword
  (Gaza / Lebanon / Suez / Red Sea) so the concurrent 2023– wars don't all
  collect the same resolutions.
- **Adjudicated corrections.** A precision audit re-read every condemnation
  clause behind all 1,138 attributions and removed 292 the text does not
  support. The mistakes came in fixed shapes, each repeating across a whole
  annual series: a *symmetric* recital ("condemning all acts of violence and
  terror against civilians on both sides") counted for both parties even though
  it blames neither; the *other side's* condemnation counted for this one; an
  act condemned with *no actor named*; a condemnation *referred to* rather than
  made ("its resolution 111 (1956), which condemned …"); a *call on someone else
  to condemn*; and "condemned" in the *judicial* sense (sentenced, not
  censured). The verdicts, with a reason each, are the `NO_CONDEMNATION` and
  `WRONG_TARGET` tables in `scrapers/classify.py`, applied inside the loaders so
  the "Other" bucket and the group buckets follow. Palestine fell from 82 to 39
  and Israel's state count from 181 to 161; 21 documents that never condemn
  anything in their own voice now count for nobody at all.
- **LLM judgement.** Condemnation targets are decided by an LLM reading the
  condemn-clauses (cached under `scrapers/.cache/classify*`). It is far more
  accurate than co-occurrence but not infallible. Resolutions condemning a
  non-state actor (a terrorist or rebel group) or a state not on the chart count
  for no conflict — which is why many insurgencies correctly read 0.
- **Asymmetric time coverage.** SC text covers 1946–2024; GA text covers
  ~1990–2026 (docs.un.org PDFs for regular sessions 45–73, gText XML for 2019+
  and the emergency special sessions). Pre-1990 GA resolutions are not included
  (the older PDFs are scanned images that need OCR), so historical Arab–Israeli
  wars (Six-Day, Yom Kippur, 1982 Lebanon) still show little/no GA signal.
  GA captures e.g. the ES-11 condemnations of Russia over Ukraine, which the
  Security Council never passed due to the veto. The gText filename parser used
  to drop every file the upstream repo names without an `A_RES_` prefix, which
  cost the whole of session 75, plus `A/RES/77/268-297` and `A/RES/ES-11/6`; it
  now reads 1,928 of the 1,929 English files (the one rejection is a French
  document filed in the English directory). The 52 condemn-resolutions that
  restores are in the corpus but not yet in `data.json`, which needs a full
  classification run to pick them up. On the human-rights side the
  Council covers 2006– and the Commission 1993–2005; the Commission's earlier
  years (1946–1992, different document numbering) are not yet included. Use the
  year slider to focus on any window.
- **Direct UN access.** The [UN Digital Library](https://digitallibrary.un.org/)
  itself blocks bulk scraping (HTTP 202, empty body); the corpora above mirror
  its resolution texts in machine-readable form.
- Multi-country conflicts are mapped to a single primary country (the first
  location listed). Override per-conflict via `OVERRIDES` in
  `scrapers/scrape.py`; add historical/alias names in `scrapers/sources.py`.

## Project layout

```
index.html                Page shell that mounts the app (served at site root)
data.json                 Committed data snapshot (scraper output)
elm.js                    Compiled app (built by build.sh / CI)
src/Main.elm              Elm scatter-plot app (hand-rolled SVG)
scrapers/
  conflicts.py            Deaths table (Wikipedia)            -> x axis
  sc_condemnations.py     Security Council corpus (CR-UNSC)
  ga_condemnations.py     General Assembly XML (UN DGACM, 2019+)
  ga_docs.py              General Assembly PDFs (docs.un.org, 1990-2018)
  hrc_docs.py             Human Rights Council PDFs (docs.un.org, 2006-2025)
  chr_docs.py             Commission on Human Rights .doc files (OHCHR, 1993-2005)
  arab_israeli.py         Splits Arab–Israeli into its wars
  condemn_clauses.py      Extracts the "Condemns…" clauses for the LLM
  classify.py             LLM condemnation-target verdicts (condemn / alt / HRC)
  sources.py              Download cache + helpers
  scrape.py               Orchestrates -> data.json
build.sh                  elm make -> elm.js
.github/workflows/        GitHub Pages build & deploy
```

## Refreshing the data

```bash
python3 -m venv .venv
.venv/bin/pip install -r scrapers/requirements.txt
.venv/bin/python scrapers/classify.py prep        # SC+GA condemn batches
.venv/bin/python scrapers/classify.py prep_alt    # deplore/denounce batches
.venv/bin/python scrapers/classify.py prep_hrc    # HRC condemn batches
.venv/bin/python scrapers/classify.py prep_chr    # Commission (CHR) condemn batches
.venv/bin/python scrapers/classify.py prep_about  # situation/location batches
.venv/bin/python scrapers/classify.py prep_chr_about    # CHR situation batches
.venv/bin/python scrapers/classify.py prep_palestine    # Israeli–Palestinian batches
#   For each cache dir, run the LLM over batch_*.json -> verdict_*.json;
#   Claude Sonnet subagents or the Anthropic API. Then re-verify the chart
#   attributions (perpetrator vs location) and apply.
.venv/bin/python scrapers/classify.py merge       # state targets (SC+GA)
.venv/bin/python scrapers/classify.py merge_alt   # alt verdicts
.venv/bin/python scrapers/classify.py merge_hrc   # HRC state targets
.venv/bin/python scrapers/classify.py merge_chr   # CHR state targets
.venv/bin/python scrapers/classify.py merge_about # situation/about map
.venv/bin/python scrapers/classify.py merge_chr_about   # CHR situation/about map
.venv/bin/python scrapers/classify.py merge_palestine   # Palestinian-side condemnations
.venv/bin/python scrapers/scrape.py               # writes data.json (incl. coverage)
# Optional "collapse recurring series" support: one LLM pass per counted entity
# assigns each resolution a canonical series title (so annual repeats collapse).
.venv/bin/python scrapers/classify.py prep_series       # per-entity series-title batches
#   LLM writes <name>.verdict.json {symbol: title} into .cache/series/, then:
.venv/bin/python scrapers/scrape.py               # re-run to fold "series" into data.json
```

The first run downloads the SC corpus (~8 MB), the GA repo (~115 MB), and
~8,000 GA + ~1,500 HRC resolution PDFs from docs.un.org (extracted to text) into
`scrapers/.cache/` (git-ignored). The PDF scrapes take ~1 hour the first time;
everything is cached (including LLM verdicts), so later runs are fast. Commit
the updated `data.json`.

## Building the site locally

```bash
./build.sh                                      # needs the elm 0.19.1 binary
python3 -m http.server 8000                     # then open http://localhost:8000
```

## Publishing

Pushing to `main` triggers `.github/workflows/deploy.yml`, which builds the Elm
app and deploys the repository root to GitHub Pages. Enable it once under
**Settings → Pages → Source: GitHub Actions**.
