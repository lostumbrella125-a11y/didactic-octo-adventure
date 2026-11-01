# Bhagavad Gita verse database

All 700 verses of the Bhagavad Gita, one record per verse, built only from openly licensed or
public-domain sources by scripts in this repo.

| File | What |
|---|---|
| `data/gita.json` | 700 verse records (list, in order) |
| `data/gita.sqlite` | Same records in table `verses`, plus `extra_verses` and `build_log` |
| `data/extra_verses.json` | Besant's extra chapter-13 verse, which is not part of the 700 (see below) |
| `data/build_log.json` | Every numbering mismatch, parsing irregularity and alignment decision made during the build |
| `data/corrections.json` | Hand-checked text corrections applied by the build, and the reviewed Devanagari/IAST differences that were left alone |
| `data/FIXES.md` | Every correction (verse, field, before, after, source used) and every problem found but not changed |
| `SOURCES.md` | Source URLs, editions, licenses, and the sources that were considered but not used |
| `sources/raw/` | Snapshot of the downloaded source files (SHA-256 in `MANIFEST.sha256`) |
| `scripts/` | `fetch_sources.py`, `build.py`, `validate.py`; parsers in `scripts/gita/` |

**License of the data:** CC BY-NC-SA 4.0, because the IAST transliteration comes from GRETIL under
that license. Sanskrit and English are public domain. Details are in `SOURCES.md`.

## Record format

```json
{
 "id": "2.47", "chapter": 2, "verse": 47,
 "sanskrit": "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन ।\nमा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि ॥",
 "transliteration": "karmaṇy evādhikāras te mā phaleṣu kadācana |\nmā karma-phala-hetur bhūr mā te saṅgo 'stv akarmaṇi ||",
 "translation": "Thy business is with the action only, never with its fruits; so let not the fruit of action be thy motive, nor be thou to inaction attached.",
 "translator": "Annie Besant (The Bhagavad-Gita, 4th ed., 1922)",
 "speaker": "Krishna",
 "addressee": "Arjuna",
 "context": "Krishna turns to the discipline of action performed without attachment to its results.",
 "context_generated": true,
 "speaker_basis": "continues from speaker line 'श्रीभगवानुवाच' before 2.11 (Besant)",
 "sources": {"sanskrit": "Besant 1922 (Wikisource rev 9206900), printed as 2.47",
             "transliteration": "GRETIL BhG 2.47",
             "translation": "Besant 1922 (Wikisource rev 9206900), printed as 2.47"}
}
```

- **sanskrit / translation**: Besant 1922 (Wikisource transcription). **transliteration**: GRETIL root text.
  Text is copied as found, apart from the source-checked corrections listed in `data/FIXES.md`. The only other changes: the printed verse number at the end of a verse (`॥ ४७ ॥`,
  `||47||`) is removed (the danda is kept), footnote markers are dropped, and an opening speaker
  line (*X uvāca*) is moved out of the verse text into `speaker`. A speaker line that falls **inside**
  a verse (only 1.21 and 1.28) stays in the text where Besant prints it: `अर्जुन उवाच ।` as its own
  line in `sanskrit`, and "Arjuna said:" mid-sentence in `translation`.
- **speaker**: from the *uvāca* lines in the Sanskrit. A line like `अर्जुन उवाच` sets the speaker
  for that verse and every following verse until the next *uvāca* line. `श्रीभगवानुवाच` ("the Blessed
  Lord said") is recorded as `Krishna`. `speaker_basis` names the line each verse relies on. GRETIL's
  speaker lines and Besant's English "X said:" lines are used as cross-checks; differences are in the log.
- **speaker_secondary**: present only on 1.21 and 1.28, the two verses where the speaker changes
  mid-verse. `speaker` follows the conventional attribution (1.21 → Arjuna, 1.28 → Sanjaya, giving the
  usual totals Krishna 574, Arjuna 84, Sanjaya 41, Dhritarashtra 1); `speaker_secondary` names the
  other voice in the verse. The rule is `SPLIT_VERSE_PRIMARY` in `scripts/build.py`. In SQLite the
  column is NULL on all other verses.
- **addressee**: follows from the speaker by the Gita's frame dialogue: Dhritarashtra↔Sanjaya,
  Arjuna↔Krishna.
- **context**: **generated** for this database (`context_generated: true`), not source text. It is
  one neutral sentence per passage (107 passages, in `scripts/gita/contexts.py`), so neighbouring
  verses of the same passage share a sentence.
- Numbering is the standard 700-verse count: 47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 34, 27, 20, 24, 28, 78.

## Rebuild

Python 3.9+ with only the standard library; nothing to install. (`validate.py` uses
`indic_transliteration` for its Devanagari→IAST check if it is installed, and the repo's own
`scripts/gita/translit.py` otherwise.)

```bash
python3 scripts/build.py
```

```bash
python3 scripts/validate.py
```

`build.py` reads the committed snapshot in `sources/raw/`. To download the sources again (Wikisource
and GRETIL may have changed since the snapshot; the build warns if a file no longer matches
`MANIFEST.sha256`):

```bash
python3 scripts/fetch_sources.py --refresh
```

`validate.py` checks that there are 18 chapters with the standard verse counts (700 total), that ids
are unique and in order, that no field is empty, that every verse has a speaker and addressee from
{Krishna, Arjuna, Sanjaya, Dhritarashtra}, that the speaker totals are 574 / 84 / 41 / 1 and
`speaker_secondary` appears only on 1.21 and 1.28, that context is flagged as generated, that the scripts
are right (Devanagari in `sanskrit`, none in `transliteration`), and that SQLite matches the JSON.
It also runs the text checks described in `data/FIXES.md`: no stray or wrong characters, dandas and
avagraha marks consistent, the Devanagari converted to IAST matching the stored transliteration
(every reviewed difference is pinned in `data/corrections.json`), and every translation identical
to the source snapshot and free of text from the neighbouring verses.
Current result: `700 verses in 18 chapters; speakers: Krishna 574, Arjuna 84, Sanjaya 41, Dhritarashtra 1` and `OK: all checks passed`.

## Gaps and issues found

Everything below is recorded item by item in `data/build_log.json` (157 entries, 54 of them the corrections from `data/FIXES.md`; also in the SQLite
`build_log` table).

**1. The translation is Besant's (1922), not Telang's (1882).** Telang was preferred, but it can't be
used per verse. sacred-texts.com blocks scripted access with a Cloudflare challenge, and we did not
try to get around it. More importantly, every copy we could reach (archive.org scans, the Wikisource
transcription) shows that Telang's translation is continuous prose with no verse numbers. Splitting it
into 700 verses would mean inventing boundaries. Besant 1922 is public domain, prints the Sanskrit
with every verse numbered, and supplies both `sanskrit` and `translation`. See `SOURCES.md`.

**2. Verse-numbering mismatches (logged, not merged silently)**
- *Chapter 13*: Besant (like the `gita/gita` dataset) has 35 verses. Her 13.1 is Arjuna's question
  "prakṛtiṃ puruṣaṃ caiva …", which the standard 700-verse count and GRETIL leave out. It is kept in
  `data/extra_verses.json`, and Besant 13.N is stored as 13.(N−1). Each record's `sources` field
  shows the number Besant printed.
- *Chapter 1*: GRETIL's edition has 46 verses. It prints 1.26 and 1.36 as six-line verses, so the
  boundaries of 1.27–1.47 shift by half a verse. GRETIL's lines were matched to Besant's lines
  (letter-level alignment), and the transliteration of standard 1.27–1.47 was regrouped from them (21
  `resegmented` entries). In those verses a GRETIL verse-end mark `||` can appear in the middle of
  the line.
- *GRETIL file structure*: 10 root verses have no `BhG c.v` section header (2.35, 10.26, 15.6, 15.9,
  15.13, 15.16, 16.9, 16.13, 17.4, 17.14). One section is headed "Verses6-7" (12.6–7). Four section
  headers announce a different verse range than the text under them (1.20-23, 1.37, 5.8, 16.1). Two
  verse-end marks are malformed (`||35|||`, `||20|`). A stray `[*ENDNOTE]` follows 18.61. All of these
  were parsed from the text as it stands and logged.

**3. Besant transcription issues (text kept as printed)**
- Wikisource flags 39 printed readings as [sic]. We keep the printed text; the suggested readings are in the log.
- English verse markers: blank at 10.31 and 11.8, misprinted at 17.19 (printed "(20)") and 18.14
  (printed "(15)"); malformed at 3.42, 6.23, 8.20, 9.14 (printed "(42" etc.) and 18.32 (printed "32)").
  English is paired with the Sanskrit verse it follows, not with the printed marker.
- 2.6: the transcription has an ASCII `:` where the visarga `ः` belongs. Left as transcribed.
- The invocation "ॐ" / "Aum." printed above 1.1 is not part of verse 1.1.

**4. Speakers**
- A speaker change falls mid-verse at 1.21 and 1.28: Besant prints `अर्जुन उवाच` inside the verse.
  By the conventional attribution, 1.21 is assigned to Arjuna and 1.28 to Sanjaya; the other voice is
  in `speaker_secondary`. Arjuna speaks from 1.22 and 1.29 on.
- Quoted speech inside narration keeps the narrator as speaker, since speakers come only from
  *uvāca* lines. For example, 1.3–1.11 are Duryodhana's words to Drona inside Sanjaya's report, and
  are recorded as Sanjaya → Dhritarashtra. The context sentence says so.
- GRETIL has no speaker line at 1.24, 6.1, 14.21, 14.22, 17.1 and 17.2, where Besant has one;
  Besant's is used. Besant's English has no "X said:" line at 6.33 and 11.32, though the Sanskrit has one.

**5. Other**
- `sanskrit` (Besant) and `transliteration` (GRETIL) come from different editions. Small reading and
  spelling differences between them are not reconciled. GRETIL's Gauḍīya edition, for instance,
  hyphenates compounds (`karma-phala-hetur`). Every verse's two texts match closely at the letter
  level (all above 0.8 similarity, otherwise the build would log it).
- `addressee` is assigned by rule from the speaker, not read from the text.

## Web tools (MCP servers)

`.mcp.json` sets up five MCP servers for Claude Code. All of them use the Chromium at `/opt/pw-browsers`.

| Tool | MCP name | Use it for |
|---|---|---|
| Playwright MCP | `playwright` | The default choice: clicking, typing, filling forms, logging in, JavaScript-heavy pages |
| Chrome DevTools MCP | `chrome-devtools` | Everything Playwright does, plus network requests, console logs and performance traces |
| Crawl4AI | `crawl4ai` | Free bulk scraping: page → markdown, whole-site crawl, CSS-schema JSON extraction, YouTube transcripts |
| browser-use | `browser-use` | A second browser driver to try when a site blocks Playwright |
| Firecrawl MCP | `firecrawl` | Hosted scraper that gets past anti-bot checks; can map sites and run searches |

### Setup

```bash
bash scripts/setup-web-tools.sh
```

Running it again only installs what's missing. Then start `claude` in this folder and approve the project MCP servers (`/mcp` shows their status).

**Firecrawl key:** best set `FIRECRAWL_API_KEY` as an environment variable in the cloud environment settings (survives new VMs). Or put it in `~/.config/vani-web-tools/firecrawl.env` (this VM only):

```
FIRECRAWL_API_KEY=fc-...
```

Without a key, only `firecrawl_scrape` and `firecrawl_search` work, and they're rate-limited.

### Notes
- `crawl4ai` runs `scripts/mcp/crawl4ai_server.py`, a small local server built on the `crawl4ai` PyPI package. Its tools are `crawl_url`, `crawl_site`, `extract_structured` and `youtube_transcript`.
- Python Playwright is pinned to 1.63.0 because that version matches the preinstalled Chromium build.
- YouTube often blocks transcript requests from cloud/datacenter IPs. They do work from a home connection.
