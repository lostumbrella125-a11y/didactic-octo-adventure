# Data fixes: `data/gita.json` and `data/gita.sqlite`

This file lists every change made to the verse texts after the full audit of November 2026, and
every problem found that was **not** changed, with the reason. All changes were checked against the
sources in `SOURCES.md`: the Besant 1922 Wikisource snapshot in `sources/raw/besant/`, the scanned
1922 print it was transcribed from (Internet Archive `bhagavadgitaorlo00besa`, the same scan as the
Wikisource file *Bhagavad Gita - Annie Besant 4th edition.djvu*; page numbers below are scan page
numbers), and the GRETIL file `sources/raw/gretil/sa_bhagavadgItA-4comm.xml` (line numbers below).
Nothing was corrected from memory. Where the source itself is unclear, the text was left alone and
the case is listed as unresolved.

The changes live in `data/corrections.json`; `scripts/build.py` applies them after building the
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

## Unresolved (not changed)

| Verse | Field | Problem | Why it was not fixed |
|---|---|---|---|
| 16.9 | sanskrit | Besant has `एतव`; GRETIL `etāṃ`. | The print is damaged at this spot (scan page 230): `एतव` with a stray raised `ा`/`ं` sort. The intended reading cannot be read from the page, and Wikisource transcribes `एतव` without a [sic]. Needs a second copy of the 1922 edition. |
| 13.30 | translation | Ends "…then he reacheth the Eternal" with no full stop. | On the scan (page 206) there may be a very faint dot after "ETERNAL", but it is too faint to call. Wikisource has no full stop and no [sic]. |

## Found and deliberately not changed

These are differences between the sources, or faithful copies of the printed book. Changing them
would mean picking a reading the source does not give. All of them are recorded with a fingerprint
in `data/corrections.json` → `accepted_mismatches`. The validator fails if any of these verses
changes later, or if a new, unlisted difference appears.

### Misprints in the 1922 print, reproduced in `sanskrit` (the transliteration has the standard form) (16)

| Verse | Note |
|---|---|
| 2.3 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (त्यक्त्वोत्तिष्ट for -त्तिष्ठ); also क्लैव्यं (Besant) vs klaibyaṃ (GRETIL), a v/b spelling difference. Not changed: no source gives a corrected Besant text. |
| 2.41 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (व्ययसायात्मिका for व्यवसायात्मिका); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 42). Not changed: no source gives a corrected Besant text. |
| 2.64 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (स्तुं with a stray anusvara); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 51). Not changed: no source gives a corrected Besant text. |
| 3.43 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (बुध्वा for बुद्ध्वा); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 70). Not changed: no source gives a corrected Besant text. |
| 4.6 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (अधिष्टाय for अधिष्ठाय). Not changed: no source gives a corrected Besant text. |
| 4.14 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (बद्ध्यते); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 75). Not changed: no source gives a corrected Besant text. |
| 4.29 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (रुध्वा for रुद्ध्वा); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 80). Not changed: no source gives a corrected Besant text. |
| 5.8 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (word order श्वसन्स्वपन्; Wikisource's suggested reading has GRETIL's order ...स्वपन्श्वसन्). Not changed: no source gives a corrected Besant text. |
| 6.11 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (चेलाजिन for चैलाजिन). Not changed: no source gives a corrected Besant text. |
| 6.24 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. The print reads सङ्कल्पप्रभावान् (checked on the scan (archive.org bhagavadgitaorlo00besa, page 105)); GRETIL saṃkalpa-prabhavān. Not changed: no source gives a corrected Besant text. |
| 11.23 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. The print reads लोका without visarga (checked on the scan (archive.org bhagavadgitaorlo00besa, page 171)); GRETIL lokāḥ. Not changed: no source gives a corrected Besant text. |
| 12.18 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (मानपमानयोः for मानापमानयोः); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 193). Not changed: no source gives a corrected Besant text. |
| 13.32 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (तथाऽऽमा for तथाऽऽत्मा); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 206). Not changed: no source gives a corrected Besant text. |
| 15.20 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. The print reads बुध्वा (checked on the scan (archive.org bhagavadgitaorlo00besa, page 226)); GRETIL buddhvā. Not changed: no source gives a corrected Besant text. |
| 18.51 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (नियस्य for नियम्य); also checked on the scan (archive.org bhagavadgitaorlo00besa, page 265). Not changed: no source gives a corrected Besant text. |
| 18.73 | Besant 1922 misprint, reproduced faithfully in `sanskrit`; the transliteration (GRETIL) has the standard form. Wikisource proofreaders mark this printed reading [sic] (logged in data/build_log.json), i.e. the 1922 print has it (स्मूति for स्मृति). (The avagraha in this verse's transliteration was corrected; see FIXES.md.) Not changed: no source gives a corrected Besant text. |

### Different readings in Besant's and GRETIL's editions (17)

| Verse | Note |
|---|---|
| 1.8 | Different reading in the two editions; each field reproduces its source. Besant सौमदत्तिस्तथैव च (checked on the scan (archive.org bhagavadgitaorlo00besa, page 13)); GRETIL 'saumadattir jayadrathaḥ'. Two known readings. |
| 1.28 | Besant prints 'अर्जुन उवाच' inside the verse (structure). Also a reading difference: Besant दृष्ट्वेमं स्वजनं, GRETIL 'dṛṣṭvemān svajanān'. Both readings are attested; left as each source has it. |
| 2.26 | Different reading in the two editions; each field reproduces its source. Besant नैनं, GRETIL 'naivaṃ'. |
| 3.2 | Different reading in the two editions; each field reproduces its source. Besant व्यामिश्रेणेव (checked on the scan (archive.org bhagavadgitaorlo00besa, page 56)), GRETIL 'vyāmiśreṇaiva'. |
| 7.11 | Different reading in the two editions; each field reproduces its source. Besant बलवतामस्मि, GRETIL 'balavatāṃ cāhaṃ'. |
| 8.7 | Different reading in the two editions; each field reproduces its source. Besant असंशयम्, GRETIL 'asaṃśayaḥ' (its commentary, line 8815: 'asaṃśayaḥ saṃśayo 'tra nāsti'). |
| 11.16 | Different reading in the two editions; each field reproduces its source. Besant त्वां (checked on the scan (archive.org bhagavadgitaorlo00besa, page 168)), GRETIL 'tvā' (enclitic form; GRETIL's commentaries gloss 'tvā tvām'). |
| 11.20 | Different reading in the two editions; each field reproduces its source. Besant रूपमुग्रं तवेदम्, GRETIL 'rūpam idaṃ tavograṃ' (word order). |
| 11.21 | Different reading in the two editions; each field reproduces its source. Besant त्वां (checked on the scan (archive.org bhagavadgitaorlo00besa, page 170)), GRETIL 'tvā'. |
| 11.32 | Different reading in the two editions; each field reproduces its source. Besant त्वां (checked on the scan (archive.org bhagavadgitaorlo00besa, page 176)), GRETIL 'tvā' (its commentary: 'ṛte 'pi tvā tvām arjunaṃ'). |
| 11.43 | Different reading in the two editions; each field reproduces its source. Besant अप्रतिमप्रभावः (nominative), GRETIL 'apratima-prabhāva' (vocative; its commentary reads 'he apratima-prabhāva'). |
| 12.14 | Different reading in the two editions; each field reproduces its source. Besant यो मे भक्तः, GRETIL 'yo mad-bhaktaḥ'. |
| 13.17 | Different reading in the two editions; each field reproduces its source. Besant धिष्ठितम्, GRETIL 'viṣṭhitam' (its commentary mentions both: 'dhiṣṭhitam iti pāṭhe'). |
| 14.18 | Different reading in the two editions; each field reproduces its source. Besant वृत्तिस्था, GRETIL 'vṛttasthā' (its commentary: 'jaghanya-guṇa-vṛttasthā'). |
| 16.4 | Different reading in the two editions; each field reproduces its source. Besant अभिमानश्च, GRETIL "'timānaś" (atimāna; discussed in its commentary). |
| 16.13 | Different reading in the two editions; each field reproduces its source. Besant इमं, GRETIL 'idaṃ'. |
| 18.68 | Different reading in the two editions; each field reproduces its source. Besant असंशयम्, GRETIL 'asaṃśayaḥ' (same pair as 8.7). |

### Sandhi at a half-line boundary, and spelling conventions (same words) (10)

| Verse | Note |
|---|---|
| 2.6 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 2.22 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 9.20 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 9.21 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.22 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.28 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.29 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 11.34 | Pāda-boundary sandhi (व्यथिष्ठाः / vyathiṣṭhā) plus spelling convention युद्ध्यस्व (Besant, gemination) vs yudhyasva (GRETIL). Same words. |
| 15.2 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |
| 15.5 | Sandhi at a pāda (half-line) boundary: Besant keeps the pausal form (e.g. visarga) at the end of a printed line, GRETIL applies sandhi across it (or the reverse, e.g. 2.22 'jīrṇāni / anyāni'). Same words; not an error. |

### Structure (1)

| Verse | Note |
|---|---|
| 1.21 | Besant prints the speaker line 'अर्जुन उवाच' inside the verse; GRETIL's verse text has no speaker line. Not an error. |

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
