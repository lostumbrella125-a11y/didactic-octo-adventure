# Data fixes: `data/gita.json` and `data/gita.sqlite`

This file lists every change made to the verse texts after the full audit of November 2026, and
every problem found that was **not** changed, with the reason. All changes were checked against the
sources in `SOURCES.md`: the Besant 1922 Wikisource snapshot in `sources/raw/besant/`, the scanned
1922 print it was transcribed from (Internet Archive `bhagavadgitaorlo00besa`, the same scan as the
Wikisource file *Bhagavad Gita - Annie Besant 4th edition.djvu*; page numbers below are scan page
numbers), and the GRETIL file `sources/raw/gretil/sa_bhagavadgItA-4comm.xml` (line numbers below).
Nothing was corrected from memory. Where the source itself is unclear, the text was left alone and
the case is listed as unresolved.

The changes (both passes) live in `data/corrections.json`; `scripts/build.py` applies them after building the
records from the raw sources, so a rebuild reproduces the corrected files. A correction whose
`before` text is not found exactly once stops the build. Each corrected field's `sources` entry
ends with "(corrected, see data/FIXES.md)", and every applied correction is logged in
`data/build_log.json` (source `correction`).

## The two reported errors

* **18.66 transliteration** (`tvā`, `mokṣyayiṣyāmi`). `mokṣyayiṣyāmi` is a typo in GRETIL's root
  text (line 17544); the print and GRETIL's own commentary read *mokṣayiṣyāmi*. **Fixed.**
  `tvā` is **not** an error: the 1922 print reads **अहं त्वा** (scan page 270), as GRETIL does. The
  mismatch came from the Wikisource transcription, which added an anusvara (`त्वां`). The
  **Devanagari** was corrected to `त्वा`, and the transliteration keeps `tvā`.
* **2.22 transliteration** (`naro "parāṇi`). There is no `"` in this verse in `data/gita.json` or
  `data/gita.sqlite`, on this branch or on any other branch of the repository. Both have
  `naro 'parāṇi` with an ASCII apostrophe, which is the avagraha as GRETIL writes it (line 1717),
  matching `नरोऽपराणि`. No transliteration field contains a `"` anywhere. **No change needed.** The
  validator now rejects `"` in Sanskrit and IAST fields.

## How the audit was done

1. **Characters.** Every character of every text field was listed and checked: stray quotes,
   colons, zero-width characters, encoding junk, double spaces, space before punctuation,
   unbalanced quotation marks.
2. **Devanagari vs IAST.** Each verse's Devanagari was converted to IAST with
   `indic_transliteration` 2.3.82 and compared letter by letter with the stored transliteration,
   after folding spacing, punctuation, avagraha and nasal spellings. 88 verses differed before
   folding and 61 after. Each one was checked against the GRETIL root text and commentary, and
   where the Devanagari was in doubt, against the scan.
3. **Translations.** All 700 were checked: non-empty, identical to the English printed for that
   verse in the Besant snapshot, no shared passages with the neighbouring verse, no verse markers or
   footnote debris.

`scripts/validate.py` now runs all of these checks (see its docstring).

## Changes

54 changes in 52 verses. No translation, speaker or context field was changed.

### Devanagari: encoding errors (12)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 2.6 | sanskrit | `जिजीविषाम:` | `जिजीविषामः` | Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 30: the print has a visarga (ः); the transcription typed an ASCII colon ':' (U+003A). Already flagged in data/build_log.json as non_devanagari_char. |
| 1.22 | sanskrit | `योद्⟨U+200C⟩धु` | `योद्धु` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 6.23 | sanskrit | `विद्याद्⟨U+200C⟩` | `विद्याद्` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 6.25 | sanskrit | `परमेद्⟨U+200C⟩` | `परमेद्` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 6.34 | sanskrit | `बलवद्⟨U+200C⟩` | `बलवद्` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 6.40 | sanskrit | `कश्चिद्⟨U+200C⟩दुर्गतिं` | `कश्चिद्दुर्गतिं` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 13.21 | sanskrit | `भुङ्⟨U+200C⟩क्ते` | `भुङ्क्ते` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 15.20 | sanskrit | `एतद्⟨U+200C⟩बुध्वा` | `एतद्बुध्वा` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. The print uses a conjunct here (Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 226). |
| 16.10 | sanskrit | `मोहाद्⟨U+200C⟩गृहीत्वा` | `मोहाद्गृहीत्वा` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 17.9 | sanskrit | `कट्⟨U+200C⟩वम्ल` | `कट्वम्ल` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 18.15 | sanskrit | `वाङ्⟨U+200C⟩मनो` | `वाङ्मनो` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |
| 18.63 | sanskrit | `गुह्याद्⟨U+200C⟩गुह्यतरं` | `गुह्याद्गुह्यतरं` | Wikisource transcription of Besant 1922 contains U+200C ZERO WIDTH NON-JOINER here (an invisible rendering hint, not a letter; it breaks text search). Removed; the letters are unchanged. |

### Devanagari: Wikisource transcription differs from the 1922 print (2)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 15.8 | sanskrit | `गृहित्वैतानि` | `गृहीत्वैतानि` | Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 222: the print reads गृहीत्वैतानि (long ī sign written after ह); the Wikisource transcription has short ि. The GRETIL root text (line 14696) also reads gṛhītvaitāni. |
| 18.66 | sanskrit | `अहं त्वां` | `अहं त्वा` | Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 270: the print reads अहं त्वा (no anusvara; anusvara on अहं is clearly visible on the same line). Agrees with GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 17544 'ahaṃ tvā'. The Wikisource transcription added an anusvara. |

### Transliteration: typos in GRETIL's root text (16)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 2.53 | transliteration | `avāpsyasyi` | `avāpsyasi` | Besant 1922 Devanagari (this record's `sanskrit` field) reads अवाप्स्यसि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 2698 root text has the typo 'avāpsyasyi'. The commentary in the same GRETIL file has the correct form: line 2708 '... avāpsyasi'. |
| 6.35 | transliteration | `durṇigrahaṃ` | `durnigrahaṃ` | Besant 1922 Devanagari (this record's `sanskrit` field) reads दुर्निग्रहं. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 7283 root text has the typo 'durṇigrahaṃ'. The commentary in the same GRETIL file has the correct form: line 7292 'durnigrahaṃ duḥkhenāpi ...'. |
| 6.45 | transliteration | `prayatnād yat tu` | `prayatnād yatamānas tu` | Besant 1922 Devanagari (this record's `sanskrit` field) reads प्रयत्नाद्यतमानस्तु. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 7642 root text has the typo 'prayatnād yat tu'. The commentary in the same GRETIL file has the correct form: line 7658 'prayatnād yatamānaḥ ...' (word 'yatamānas' dropped from the root text). |
| 8.28 | transliteration | `dāneṣu yat puṇyaphalaṃ \|` | `dāneṣu yat puṇyaphalaṃ pradiṣṭam \|` | Besant 1922 Devanagari (this record's `sanskrit` field) reads दानेषु यत्पुण्यफलं प्रदिष्टम्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 9276 root text has the typo 'dāneṣu yat puṇyaphalaṃ \|'. The commentary in the same GRETIL file has the correct form: line 9309 '... puṇya-phalaṃ ... pradiṣṭam uktam' (word dropped from the root text). |
| 10.6 | transliteration | ` / mānasā jātā` | ` / mad-bhāvā mānasā jātā` | Besant 1922 Devanagari (this record's `sanskrit` field) reads मद्भावा मानसा जाता. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 10347 root text has the typo 'mānasā jātā'. The commentary in the same GRETIL file has the correct form: line 10349 'mad-bhāvā madīyo bhāvaḥ ...' (word dropped from the root text). |
| 10.8 | transliteration | ` / matvā bhajante` | ` / iti matvā bhajante` | Besant 1922 Devanagari (this record's `sanskrit` field) reads इति मत्वा भजन्ते. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 10390 root text has the typo 'matvā bhajante'. The commentary in the same GRETIL file has the correct form: line 10607 '... iti matvā bhajante mām ...' (word dropped from the root text). |
| 14.15 | transliteration | `pralīnastam asi` | `pralīnas tamasi` | Besant 1922 Devanagari (this record's `sanskrit` field) reads प्रलीनस्तमसि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 14112 root text has the typo 'pralīnastam asi'. The commentary in the same GRETIL file has the correct form: line 14115 '... tamasi pravṛddhe sati pralīno mṛto ...' (wrong word split). |
| 14.15 | transliteration | `jāyata \|\|` | `jāyate \|\|` | Besant 1922 Devanagari (this record's `sanskrit` field) reads मूढयोनिषु जायते. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 14112 root text has the typo 'jāyata \|\|'. The commentary in the same GRETIL file has the correct form: line 14115 '... mūḍha-yoniṣu jāyate'. |
| 14.19 | transliteration | `drṣṭānupaśyati` | `draṣṭānupaśyati` | Besant 1922 Devanagari (this record's `sanskrit` field) reads द्रष्टाऽनुपश्यति. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 14187 root text has the typo 'drṣṭānupaśyati'. |
| 18.17 | transliteration | `hatvā.api` | `hatvāpi` | Besant 1922 Devanagari (this record's `sanskrit` field) reads हत्वाऽपि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 16576 root text has the typo 'hatvā.api'. The commentary in the same GRETIL file has the correct form: line 7096 'hatvāpi sa imān lokān ...' (this verse quoted in the commentary on another verse); stray '.' in the root text. |
| 18.22 | transliteration | `ahetukam` | `ahaitukam` | Besant 1922 Devanagari (this record's `sanskrit` field) reads अहैतुकम्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 16697 root text has the typo 'ahetukam'. The commentary in the same GRETIL file has the correct form: line 16701 '... ahaitukaṃ nirupapattikaṃ ...'; print confirmed, Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 255. |
| 18.36 | transliteration | `nigacchhati` | `nigacchati` | Besant 1922 Devanagari (this record's `sanskrit` field) reads निगच्छति. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 16958 root text has the typo 'nigacchhati'. The commentary in the same GRETIL file has the correct form: line 16969 'duḥkhāntaṃ nigacchati ...'. |
| 18.47 | transliteration | `paradharmot` | `paradharmāt` | Besant 1922 Devanagari (this record's `sanskrit` field) reads परधर्मात्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 17138 root text has the typo 'paradharmot'. The commentary in the same GRETIL file has the correct form: line 4114 '... para-dharmāt sakāśāt' (same phrase in 3.35). |
| 18.58 | transliteration | `matprasādat` | `matprasādāt` | Besant 1922 Devanagari (this record's `sanskrit` field) reads मत्प्रसादात्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 17375 root text has the typo 'matprasādat'. The commentary in the same GRETIL file has the correct form: line 17379 '... mat-prasādāt sarvāṇy api ...'. |
| 18.66 | transliteration | `mokṣyayiṣyāmi` | `mokṣayiṣyāmi` | Besant 1922 Devanagari (this record's `sanskrit` field) reads मोक्षयिष्यामि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 17544 root text has the typo 'mokṣyayiṣyāmi'. The commentary in the same GRETIL file has the correct form: line 17547 '... sarva-pāpebhyo 'haṃ mokṣayiṣyāmi'; print confirmed, Besant 1922 print, scan https://archive.org/details/bhagavadgitaorlo00besa (same scan as Wikisource 'Bhagavad Gita - Annie Besant 4th edition.djvu'), page 270. |
| 18.72 | transliteration | `pranaṣṭas` | `praṇaṣṭas` | Besant 1922 Devanagari (this record's `sanskrit` field) reads प्रणष्टस्ते. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml line 17708 root text has the typo 'pranaṣṭas'. |

### Transliteration: missing avagraha in GRETIL's chapter 18 (14)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 18.9 | transliteration | `kriyaterjuna` | `kriyate 'rjuna` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: क्रियतेऽर्जुन. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('kriyaterjuna'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.26 | transliteration | `muktasaṅgonahaṃvādī` | `muktasaṅgo 'nahaṃvādī` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: मुक्तसङ्गोऽनहंवादी. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('muktasaṅgonahaṃvādī'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.27 | transliteration | `hiṃsātmakośuciḥ` | `hiṃsātmako 'śuciḥ` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: हिंसात्मकोऽशुचिः. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('hiṃsātmakośuciḥ'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.28 | transliteration | `naiṣkṛtikolasaḥ` | `naiṣkṛtiko 'lasaḥ` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: नैष्कृतिकोऽलसः. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('naiṣkṛtikolasaḥ'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.34 | transliteration | `dhārayaterjuna` | `dhārayate 'rjuna` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: धारयतेऽर्जुन. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('dhārayaterjuna'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.37 | transliteration | `pariṇāmemṛtopamam` | `pariṇāme 'mṛtopamam` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: परिणामेऽमृतोपमम्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('pariṇāmemṛtopamam'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.38 | transliteration | `agremṛtopamam` | `agre 'mṛtopamam` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: तदग्रेऽमृतोपमम्. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('agremṛtopamam'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.60 | transliteration | `avaśopi` | `avaśo 'pi` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: अवशोऽपि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('avaśopi'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.61 | transliteration | `hṛddeśerjuna` | `hṛddeśe 'rjuna` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: हृद्देशेऽर्जुन. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('hṛddeśerjuna'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.64 | transliteration | `iṣṭosi` | `iṣṭo 'si` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: इष्टोऽसि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('iṣṭosi'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.65 | transliteration | `priyosi` | `priyo 'si` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: प्रियोऽसि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('priyosi'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.67 | transliteration | `yobhyasūyati` | `yo 'bhyasūyati` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: योऽभ्यसूयति. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('yobhyasūyati'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.71 | transliteration | `sopi` | `so 'pi` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: सोऽपि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('sopi'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). |
| 18.73 | transliteration | `sthitosmi` | `sthito 'smi` | Besant 1922 Devanagari (this record's `sanskrit` field) has an avagraha: स्थितोऽस्मि. GRETIL sources/raw/gretil/sa_bhagavadgItA-4comm.xml: in the root text of chapter 18 (from 18.9 on) the avagraha apostrophe is missing and the words are run together ('sthitosmi'); everywhere else the same file writes avagraha as "' " (e.g. 2.22 "naro 'parāṇi"). Its commentary on this verse (line 17728) writes "sthito 'smi". |

### Transliteration: danda placement in chapter 1 (build artefact) (10)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 1.27 | transliteration | `śvaśurān suhṛdaś caiva senayor ubhayor api \|\| / tān samīkṣya sa kaunteyaḥ sarvān bandhūn avasthitān \|` | `śvaśurān suhṛdaś caiva senayor ubhayor api \| / tān samīkṣya sa kaunteyaḥ sarvān bandhūn avasthitān \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.28 | transliteration | `kṛpayā parayāviṣṭo viṣīdann idam abravīt \|\| / dṛṣṭvemān svajanān kṛṣṇa yuyutsuṃ samupasthitam \|` | `kṛpayā parayāviṣṭo viṣīdann idam abravīt \| / dṛṣṭvemān svajanān kṛṣṇa yuyutsuṃ samupasthitam \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.29 | transliteration | `sīdanti mama gātrāṇi mukhaṃ ca pariśuṣyati \|\| / vepathuś ca śarīre me romaharṣaś ca jāyate \|` | `sīdanti mama gātrāṇi mukhaṃ ca pariśuṣyati \| / vepathuś ca śarīre me romaharṣaś ca jāyate \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.30 | transliteration | `gāṇḍīvaṃ sraṃsate hastāt tvak caiva paridahyate \|\| / na ca śaknomy avasthātuṃ bhramatīva ca me manaḥ \|` | `gāṇḍīvaṃ sraṃsate hastāt tvak caiva paridahyate \| / na ca śaknomy avasthātuṃ bhramatīva ca me manaḥ \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.31 | transliteration | `nimittāni ca paśyāmi viparītāni keśava \|\| / na ca śreyo 'nupaśyāmi hatvā svajanam āhave \|` | `nimittāni ca paśyāmi viparītāni keśava \| / na ca śreyo 'nupaśyāmi hatvā svajanam āhave \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.32 | transliteration | `na kāṅkṣe vijayaṃ kṛṣṇa na ca rājyaṃ sukhāni ca \|\| / kiṃ no rājyena govinda kiṃ bhogair jīvitena vā \|` | `na kāṅkṣe vijayaṃ kṛṣṇa na ca rājyaṃ sukhāni ca \| / kiṃ no rājyena govinda kiṃ bhogair jīvitena vā \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.33 | transliteration | `yeṣām arthe kāṅkṣitaṃ no rājyaṃ bhogāḥ sukhāni ca \|\| / ta ime 'vasthitā yuddhe prāṇāṃs tyaktvā dhanāni ca \|` | `yeṣām arthe kāṅkṣitaṃ no rājyaṃ bhogāḥ sukhāni ca \| / ta ime 'vasthitā yuddhe prāṇāṃs tyaktvā dhanāni ca \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.34 | transliteration | `ācāryāḥ pitaraḥ putrās tathaiva ca pitāmahāḥ \|\| / mātulāḥ śvaśurāḥ pautrāḥ śyālāḥ saṃbandhinas tathā \|` | `ācāryāḥ pitaraḥ putrās tathaiva ca pitāmahāḥ \| / mātulāḥ śvaśurāḥ pautrāḥ śyālāḥ saṃbandhinas tathā \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.35 | transliteration | `etān na hantum icchāmi ghnato 'pi madhusūdana \|\| / api trailokyarājyasya hetoḥ kiṃ nu mahīkṛte \|` | `etān na hantum icchāmi ghnato 'pi madhusūdana \| / api trailokyarājyasya hetoḥ kiṃ nu mahīkṛte \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |
| 1.36 | transliteration | `nihatya dhārtarāṣṭrān naḥ kā prītiḥ syāj janārdana \|\| / pāpam evāśrayed asmān hatvaitān ātatāyinaḥ \|` | `nihatya dhārtarāṣṭrān naḥ kā prītiḥ syāj janārdana \| / pāpam evāśrayed asmān hatvaitān ātatāyinaḥ \|\|` | Build artefact: GRETIL's chapter 1 has 46 verses and its verse boundaries are half a verse off from Besant's here, so build.py re-grouped GRETIL's lines (logged as align/resegmented in data/build_log.json) and carried GRETIL's verse-final '\|\|' into the middle of the verse. Besant 1922 Devanagari for this verse (this record's `sanskrit` field) has '।' after the first half and '॥' at the end; the dandas are set the same way. No letters changed. |

## Second pass (November 2026): reported verses and the stricter scan

Reported for checking: **11.32** transliteration, **12.14** transliteration and translation, **4.6**
Sanskrit, **2.64**, **16.9** and **2.3** Devanagari, **1.8** transliteration. All seven were wrong and are
fixed. Every fix comes from a source in `SOURCES.md` (the Besant snapshot in `sources/raw/besant/`,
the 1922 scan it was transcribed from, the GRETIL file) or the scan's OCR text from the Internet
Archive, now saved as `sources/raw/ia/bhagavadgitaorlo00besa_djvu.txt`. Nothing was corrected from memory.

**Why the first audit let them through.** It treated a Devanagari line and a transliteration that
say different things as acceptable whenever each field faithfully copied *its own* source (Besant's
print for the Devanagari, GRETIL's edition for the transliteration), and it kept the 1922 print's
misprints in the Devanagari. A reader sees the three fields side by side, so 1.8 showed
*jayadrathaḥ* in the transliteration under Devanagari and English that name Saumadatti only, and 2.3
showed a misspelt Devanagari word. The rules are now:

1. **The Devanagari is Besant's text, without misprints.** A printed reading is corrected when a
   source gives the correction: Wikisource's proofreaders' [sic] note, when GRETIL agrees (12 verses); or,
   when there is no [sic] note, GRETIL's reading of the same word, after checking the scan (4 verses).
2. **The transliteration transliterates the Devanagari shown with it.** Where GRETIL's edition reads
   differently from Besant's, the transliteration takes Besant's reading, which is also the one
   Besant's translation follows (17 verses). The letters were checked by
   `scripts/validate.py`: each changed transliteration now matches the Devanagari letter for letter.
3. **The translation is Besant's printed English**, minus printer's line-break hyphens (1 verse).

All 34 changes are in `data/corrections.json` and applied by `scripts/build.py`.

### The seven reported verses

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 11.32 | transliteration | `tvā na` | `tvāṃ na` | GRETIL's edition reads 'tvā na' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'ऋतेऽपि त्वां' (checked on the scan; GRETIL's commentary glosses its 'tvā' as 'tvām'). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 12.14 | transliteration | `yo mad-bhaktaḥ` | `yo me bhaktaḥ` | GRETIL's edition reads 'yo mad-bhaktaḥ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'यो मे भक्तः' (checked on the scan, print page 182). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 12.14 | translation | `with the self-controlled,` | `with the self controlled,` | Besant 1922 scan (Wikisource file 'Bhagavad Gita - Annie Besant 4th edition.djvu' = archive.org bhagavadgitaorlo00besa), print page 182 (djvu page 192): 'self-' ends a printed line and 'controlled' starts the next, so the hyphen is the printer's line-break hyphen (OCR: sources/raw/ia/bhagavadgitaorlo00besa_djvu.txt). The same book prints the same phrase without a hyphen mid-line three verses earlier, 12.11: 'with the self controlled'. The Wikisource transcription kept the hyphen when it joined the lines. |
| 4.6 | sanskrit | `स्वामधिष्टाय` | `स्वामधिष्ठाय` | Wikisource's proofreaders mark the printed reading as [sic] and give 'स्वामधिष्ठाय' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 4.6, line 4554: 'svām adhiṣṭhāya'). Printed misprint corrected. |
| 2.64 | sanskrit | `रागद्वेषवियुक्तैस्तुं` | `रागद्वेषवियुक्तैस्तु` | Wikisource's proofreaders mark the printed reading as [sic] and give 'रागद्वेषवियुक्तैस्तु' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 2.64, line 2943: 'rāga-dveṣa-viyuktais tu'). Printed misprint corrected. |
| 16.9 | sanskrit | `एतव` | `एतां` | No [sic] note on Wikisource. The printed letters are a misprint of the word GRETIL gives (GRETIL BhG 16.9: 'etāṃ dṛṣṭim avaṣṭabhya'); Besant 1922 scan (Wikisource file 'Bhagavad Gita - Annie Besant 4th edition.djvu' = archive.org bhagavadgitaorlo00besa), page 220 of the print (djvu page 230): the type is damaged at this word — 'एतव' followed by a stray raised sort — so the print does not give a readable word; Besant's own translation renders it 'Holding this view' (etāṃ dṛṣṭim = this view). Wikisource transcribes 'एतव' without comment. Corrected to GRETIL's reading, written in Devanagari. |
| 2.3 | sanskrit | `त्यक्त्वोत्तिष्ट` | `त्यक्त्वोत्तिष्ठ` | Wikisource's proofreaders mark the printed reading as [sic] and give 'त्यक्त्वोत्तिष्ठ' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 2.3, sources/raw/gretil line 1154: 'tyaktvottiṣṭha'). Printed misprint corrected. |
| 1.8 | transliteration | `saumadattir jayadrathaḥ` | `saumadattis tathaiva ca` | GRETIL's edition reads 'saumadattir jayadrathaḥ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'सौमदत्तिस्तथैव च' (checked on the scan; translation: 'and Saumadatti also'). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. Jayadratha is not named in Besant's text of this verse. |

### Same errors found by the stricter scan in other verses (rerun on all 700)

| Verse | Field | Before | After | Source used |
|---|---|---|---|---|
| 2.41 | sanskrit | `व्ययसायात्मिका` | `व्यवसायात्मिका` | Wikisource's proofreaders mark the printed reading as [sic] and give 'व्यवसायात्मिका' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 2.41: 'vyavasāyātmikā'). Printed misprint corrected. |
| 3.43 | sanskrit | `बुध्वा` | `बुद्ध्वा` | Wikisource's proofreaders mark the printed reading as [sic] and give 'बुद्ध्वा' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 3.43: 'buddhvā'). Printed misprint corrected. |
| 4.29 | sanskrit | `रुध्वा` | `रुद्ध्वा` | Wikisource's proofreaders mark the printed reading as [sic] and give 'रुद्ध्वा' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 4.29: 'ruddhvā'). Printed misprint corrected. |
| 5.8 | sanskrit | `गच्छन्श्वसन्स्वपन्` | `गच्छन्स्वपन्श्वसन्` | Wikisource's proofreaders mark the printed reading as [sic] and give 'गच्छन्स्वपन्श्वसन्' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 5.8: 'gacchan svapañ śvasan'). Printed misprint corrected. |
| 6.11 | sanskrit | `चेलाजिन` | `चैलाजिन` | Wikisource's proofreaders mark the printed reading as [sic] and give 'चैलाजिन' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 6.11: 'cailājinakuśottaram'). Printed misprint corrected. |
| 12.18 | sanskrit | `मानपमानयोः` | `मानापमानयोः` | Wikisource's proofreaders mark the printed reading as [sic] and give 'मानापमानयोः' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 12.18: 'mānāpamānayoḥ'). Printed misprint corrected. |
| 13.32 | sanskrit | `तथाऽऽमा` | `तथाऽऽत्मा` | Wikisource's proofreaders mark the printed reading as [sic] and give 'तथाऽऽत्मा' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 13.32: 'tathātmā'). Printed misprint corrected. |
| 18.51 | sanskrit | `नियस्य` | `नियम्य` | Wikisource's proofreaders mark the printed reading as [sic] and give 'नियम्य' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 18.51: 'niyamya'). Printed misprint corrected. |
| 18.73 | sanskrit | `स्मूतिर्लब्धा` | `स्मृतिर्लब्धा` | Wikisource's proofreaders mark the printed reading as [sic] and give 'स्मृतिर्लब्धा' as the intended reading (tooltip in sources/raw/besant snapshot); GRETIL root text agrees (GRETIL BhG 18.73: 'smṛtir labdhā'). Printed misprint corrected. |
| 6.24 | sanskrit | `सङ्कल्पप्रभावान्` | `सङ्कल्पप्रभवान्` | No [sic] note on Wikisource. The printed letters are a misprint of the word GRETIL gives (GRETIL BhG 6.24: 'saṃkalpa-prabhavān'); the print (checked on the scan) has 'प्रभावान्', an extra ा in a compound meaning 'born of imagination'. Corrected to GRETIL's reading, written in Devanagari. |
| 11.23 | sanskrit | `लोका प्रव्यथितास्` | `लोकाः प्रव्यथितास्` | No [sic] note on Wikisource. The printed letters are a misprint of the word GRETIL gives (GRETIL BhG 11.23: 'lokāḥ pravyathitās'); the print (checked on the scan) drops the visarga. Corrected to GRETIL's reading, written in Devanagari. |
| 15.20 | sanskrit | `बुध्वा` | `बुद्ध्वा` | No [sic] note on Wikisource. The printed letters are a misprint of the word GRETIL gives (GRETIL BhG 15.20: 'buddhvā'); same misprint as 3.43, where Wikisource marks 'बुध्वा' [sic] and gives 'बुद्ध्वा'. Corrected to GRETIL's reading, written in Devanagari. |
| 1.28 | transliteration | `dṛṣṭvemān svajanān` | `dṛṣṭvemaṃ svajanaṃ` | GRETIL's edition reads 'dṛṣṭvemān svajanān' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'दृष्ट्वेमं स्वजनं'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 2.26 | transliteration | `naivaṃ` | `nainaṃ` | GRETIL's edition reads 'naivaṃ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'नैनं'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 3.2 | transliteration | `vyāmiśreṇaiva` | `vyāmiśreṇeva` | GRETIL's edition reads 'vyāmiśreṇaiva' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'व्यामिश्रेणेव' (checked on the scan). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 7.11 | transliteration | `balavatāṃ cāhaṃ` | `balavatām asmi` | GRETIL's edition reads 'balavatāṃ cāhaṃ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'बलवतामस्मि'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 8.7 | transliteration | `asaṃśayaḥ` | `asaṃśayam` | GRETIL's edition reads 'asaṃśayaḥ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'असंशयम्'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 11.16 | transliteration | `tvā sarvato` | `tvāṃ sarvato` | GRETIL's edition reads 'tvā sarvato' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'त्वां' (checked on the scan). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 11.20 | transliteration | `rūpam idaṃ tavograṃ` | `rūpam ugraṃ tavedam` | GRETIL's edition reads 'rūpam idaṃ tavograṃ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'रूपमुग्रं तवेदम्' (word order). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 11.21 | transliteration | `tvā sura-saṃghā` | `tvāṃ sura-saṃghā` | GRETIL's edition reads 'tvā sura-saṃghā' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'त्वां' (checked on the scan). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 11.43 | transliteration | `apratima-prabhāva` | `apratima-prabhāvaḥ` | GRETIL's edition reads 'apratima-prabhāva' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'अप्रतिमप्रभावः' (nominative; GRETIL has the vocative). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 13.17 | transliteration | `viṣṭhitam` | `dhiṣṭhitam` | GRETIL's edition reads 'viṣṭhitam' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'धिष्ठितम्' (GRETIL's commentary mentions this reading: 'dhiṣṭhitam iti pāṭhe'). The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 14.18 | transliteration | `vṛttasthā` | `vṛttisthā` | GRETIL's edition reads 'vṛttasthā' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'वृत्तिस्था'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 16.4 | transliteration | `'timānaś` | `'bhimānaś` | GRETIL's edition reads ''timānaś' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'दर्पोऽभिमानश्च'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 16.13 | transliteration | `labdham idaṃ` | `labdham imaṃ` | GRETIL's edition reads 'labdham idaṃ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'लब्धमिमं'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |
| 18.68 | transliteration | `asaṃśayaḥ` | `asaṃśayam` | GRETIL's edition reads 'asaṃśayaḥ' here; Besant's Devanagari for this verse (the `sanskrit` field, which Besant's translation follows) reads 'असंशयम्'. The transliteration is changed to transliterate Besant's printed reading, so the displayed Sanskrit, transliteration and translation agree. |

### Rerun result

`python3 scripts/validate.py` on all 700 verses after these fixes: **all checks pass**. 14 verses
still differ letter-for-letter between the Devanagari and the transliteration, all with the same words
(listed below). Run against the data as it was before this pass, the new checks report all seven
reported verses (and the 27 others above).

### Wikisource [sic] notes not applied (2)

| Verse | Printed | Suggested | Why not applied |
|---|---|---|---|
| 3.8 | `प्रसिध्येदकर्मणः` | `प्रसिद्ध्येदकर्मणः` | Wikisource's suggestion only adds the doubled consonant before य (a spelling convention of this print, cf. युद्ध्यस्व 11.34); GRETIL reads 'prasidhyed', the printed form. Same word, so the printed text is kept. |
| 4.22 | `निबध्यते` | `निबद्ध्यते` | Same as 3.8: the suggestion only doubles the consonant before य; GRETIL reads 'nibadhyate', the printed form. Same word, printed text kept. |

## Unresolved (not changed)

| Verse | Field | Problem | Why it was not fixed |
|---|---|---|---|
| 13.30 | translation | Ends "…then he reacheth the Eternal" with no full stop. | On the scan (page 206) there may be a very faint dot after "ETERNAL", but it is too faint to call. Wikisource has no full stop and no [sic]. |

(16.9, unresolved after the first audit, is fixed above.)

### English: verse 3.20 (fixed, third pass, November 2026)

Reported by the agent in eval run r3 (`eval/results/run-2026-11-01-r3/issues.jsonl`): the 3.20
translation read "welfare of he world". Checked against the Besant source listed in SOURCES.md:

| Verse | Field | Before | After | Evidence |
|---|---|---|---|---|
| 3.20 | translation | `welfare of he world` | `welfare of the world` | Wikisource's proofreaders mark the printed "he" as [sic] with the intended reading "the" (tooltip in `sources/raw/besant/discourse_03.json`, verse 20). The print has a damaged letter here: Internet Archive's OCR of the same scan (print page 53, djvu page 63) reads "be world" (`sources/raw/ia/bhagavadgitaorlo00besa_djvu.txt`, line 1547). Neither word fits the sentence; Besant's same phrase in 3.25 is "the welfare of the world". |

Applied as a `print_misprint_sic` correction in `data/corrections.json`. Rebuilt with
`scripts/build.py` and `python -m gita_search.index`, and `scripts/validate.py` passes. The other
English [sic] notes (mostly punctuation, verse numbers or Besant's own spellings) are still
unreviewed and unchanged; this pass reviewed 3.20 only.

## Differences kept: same words, different spelling (14)

These verses still differ between the Devanagari and the transliteration, but the words are the
same. Each is listed with a fingerprint in `data/corrections.json` → `accepted_mismatches`; the
validator fails if one changes later, if a new difference appears, or if an entry's category is
anything other than `sandhi_convention`, `spelling_convention` or `structure`.

| Verse | Category | Note |
|---|---|---|
| 1.21 | structure | Besant prints the speaker line 'अर्जुन उवाच' inside the verse; GRETIL's verse text has no speaker line. Not an error. |
| 1.28 | structure | Besant prints 'अर्जुन उवाच' inside the verse (structure); GRETIL does not. The words of the verse now agree: the transliteration's 'dṛṣṭvemān svajanān' (GRETIL) was changed to Besant's 'dṛṣṭvemaṃ svajanaṃ' (see data/FIXES.md). |
| 2.3 | spelling_convention | Spelling convention only: Besant क्लैव्यं (v) vs GRETIL klaibyaṃ (b), the same word. The misprint त्यक्त्वोत्तिष्ट was corrected to त्यक्त्वोत्तिष्ठ from Wikisource's [sic] note (see data/FIXES.md). |
| 2.6 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 2.22 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 4.14 | spelling_convention | Spelling convention only: Besant बद्ध्यते (doubled consonant before य, as in युद्ध्यस्व 11.34) vs GRETIL badhyate, the same word. Not a misprint: in 4.22 Wikisource's proofreaders mark Besant's ungeminated निबध्यते as [sic] and give निबद्ध्यते, so this print's convention is the geminated form. |
| 9.20 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 9.21 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.22 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.28 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.29 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.34 | sandhi_convention | Pāda-boundary sandhi (व्यथिष्ठाः / vyathiṣṭhā) plus spelling convention युद्ध्यस्व (Besant, gemination) vs yudhyasva (GRETIL). Same words. |
| 15.2 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 15.5 | sandhi_convention | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |

### Other observations

* **Quotation mark opened in 1.3 is never closed.** Duryodhana's speech (1.3–1.11) opens with `"`
  and has no closing quote. The print has none either (scan page 15, end of 1.11). Left as printed;
  the validator knows about this one case. Speeches over several verses (3.10–3.12, 16.13–16.15)
  re-open the quote at the start of each verse and close it at the end. That is the book's style,
  and they are balanced.
* **Translations without final punctuation** in 14.16, 14.18 (which also ends "…the vilest", with
  "qualities" missing), 15.8 and 15.9 are printed that way. Wikisource marks each one [sic]. 10.4
  ends without punctuation because the sentence continues in 10.5. Not changed.
* **Translation markers.** In the print, the English for 17.19 is numbered (20) and the English for
  18.14 is numbered (15). By content, both are attached to the correct verse (the build pairs
  English with the preceding Sanskrit verse; logged in `data/build_log.json`). Every translation was
  compared with the source snapshot and with its neighbours: none is empty, and none contains text
  from the next or previous verse. Shared phrases between neighbours (e.g. "in the destruction of a
  family" in 1.38–1.40, "duty born of his own nature" in 18.42–18.44) are Besant's own repeated
  wording.
* **Hyphens at the end of Devanagari lines** (11.19, 11.29, 11.30, 15.5) mark a word that runs
  over the line break, as in the print. Kept.
* **Transliterations without a `|` at the half-verse** (e.g. 3.7, 3.15, 10.2–10.6, 11.40). GRETIL
  leaves these lines unterminated (already logged in `data/build_log.json`). Not changed: these are
  missing punctuation, not wrong characters.
* **Besant's spellings in the English** (`Bhṛigu`, `Vṛishnis`, `Dhṛitarâshtra` mixing ṛ with "ri",
  `â`/`î`/`û` for long vowels) are as transcribed from the print. Not changed.

## Re-checking

```
python3 scripts/build.py      # rebuilds from sources/raw/ and applies data/corrections.json
python3 scripts/validate.py   # all checks, including the ones above
```

`validate.py` uses `indic_transliteration` when it is installed (`pip install
indic_transliteration`). Otherwise it uses the repository's own `scripts/gita/translit.py`; both
give the same result.
