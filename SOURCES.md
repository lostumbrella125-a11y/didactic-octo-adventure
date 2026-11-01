# Sources

Every verse-text field in `data/gita.json` comes from one of the sources below. Snapshots of the
downloaded files are in `sources/raw/`, with SHA-256 hashes in `sources/raw/MANIFEST.sha256`
and fetch results in `sources/raw/fetch_log.json`.

## Used

### 1. Sanskrit (Devanagari) and English translation: Annie Besant, *The Bhagavad-Gita*, 4th ed. (1922)

| | |
|---|---|
| Fields | `sanskrit`, `translation`, plus the speaker lines (*X uvāca*) used to derive `speaker` |
| Edition | Annie Besant, *The Bhagavad-Gita or The Lord's Song, with the Text in Devanagari and an English Translation*, Fourth Edition (5,000 copies), G. A. Natesan & Co., Madras, 1922 (title page: Oct. 1922; imprint on the last page: Nov. 1922). Earlier editions: Nov. 1907, Dec. 1908, June 1911. Sanskrit text with English translation, every verse numbered. |
| Translator | **Annie Besant alone.** The title page reads "by Annie Besant", and Natesan's note to the first edition says Besant granted the use of "her English translation". This is **not** the joint Besant & Bhagavan Das edition (*The Bhagavad-Gita, with Samskrit Text, Free Translation into English, a Word-for-Word Translation…*, Theosophical Publishing House, 1905). Besant's preface does say: "In the third and fourth editions I have also been much helped by Bâbu Bhagavân Dâs, to whom I add my cordial thanks." He is acknowledged as a helper, not credited as a translator. |
| URL | https://en.wikisource.org/wiki/Bhagavad-Gita_(Besant_4th) (pages `/Discourse_1` … `/Discourse_18`, fetched as rendered HTML through the MediaWiki API `action=parse`) |
| Scan | Wikisource index of the scanned book: https://en.wikisource.org/wiki/Index:Bhagavad_Gita_-_Annie_Besant_4th_edition.djvu (file `Bhagavad Gita - Annie Besant 4th edition.djvu`; most pages proofread). Internet Archive copy: https://archive.org/details/bhagavadgitaorlo00besa |
| License | **Public domain.** The Sanskrit original is public domain (ancient text). The translation was published in 1922, so it is public domain in the US (published before 1929). Besant died in 1933, so it is also public domain in countries with life + 70 years or shorter. Wikisource tags the work `{{translation-license|original={{PD-old}}|translation={{PD/US|1933}}}}`. Wikisource's own site text is CC BY-SA 4.0; we take only the transcribed book text. **Bhagavan Das:** even if his help with the 3rd and 4th editions were treated as co-authorship, the text stays public domain in the US (published 1922, before 1931) and in India (life + 60; he died in 1958). The only residual risk is in life + 70 countries, where a co-author who died in 1958 would be protected until 1 January 2029. Since he is credited only as a helper, we treat the translation as Besant's alone. |
| Snapshot | `sources/raw/besant/discourse_NN.json` (page revision ids are recorded in each record's `sources` field) |
| OCR text | Internet Archive's OCR of the same scan, https://archive.org/download/bhagavadgitaorlo00besa/bhagavadgitaorlo00besa_djvu.txt (fetched Nov 2026), saved as `sources/raw/ia/bhagavadgitaorlo00besa_djvu.txt`. Used only to see where the print breaks lines (a hyphen at a line end may be the printer's word break, not part of the word): `scripts/validate.py` checks translation hyphens against it, and the 12.14 correction relies on it. No text is taken from the OCR. Public domain (OCR of a 1922 book). |
| Corrections | Printed misprints in the Devanagari are corrected from Wikisource's [sic] notes (when GRETIL agrees) or from GRETIL's reading of the same word; see `data/FIXES.md`. |

### 2. IAST transliteration: GRETIL, *Bhagavadgītā with the commentaries of Śrīdhara, Madhusūdana, Viśvanātha and Baladeva*

| | |
|---|---|
| Fields | `transliteration` (root text only; the commentaries are skipped) |
| URL | https://gretil.sub.uni-goettingen.de/gretil/corpustei/sa_bhagavadgItA-4comm.xml (TEI). Catalogue entry: https://gretil.sub.uni-goettingen.de/gretil.html#BhG4c |
| Credits | Data entry and contribution: Gaudiya Grantha Mandira. Normalization to legacy GRETIL formats: Reinhold Grünendahl. TEI conversion: Maximilian Mehner. Publisher: GRETIL, SUB Göttingen. |
| License | **CC BY-NC-SA 4.0**, stated in the file's TEI header: `<licence target="https://creativecommons.org/licenses/by-nc-sa/4.0/">Distributed under a Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License.</licence>` |
| Snapshot | `sources/raw/gretil/sa_bhagavadgItA-4comm.xml` |

> **Consequence for this database:** the `transliteration` field is adapted from a CC BY-NC-SA 4.0
> work. So `data/gita.json` and `data/gita.sqlite` as a whole must be shared under **CC BY-NC-SA 4.0**,
> with the attribution above, and not for commercial use. To make the database public domain, rebuild
> it without GRETIL. The build already has a fallback that transliterates Besant's Devanagari
> mechanically (`scripts/gita/translit.py`).
>
> **Decision (Nov 2026):** the GRETIL transliteration is kept and the database is released under
> **CC BY-NC-SA 4.0** (attribution as above; no commercial use; share-alike). The Sanskrit and English
> fields on their own remain public domain.

### 3. Verse-count cross-check only: `gita/gita`

| | |
|---|---|
| Fields | none. We only count verses per chapter in `data/verse.json`, to log numbering differences. **No text from this dataset is used.** |
| URL | https://github.com/gita/gita (`data/verse.json`, `LICENSE`) |
| License | The repository says it is released under the Unlicense. It also bundles translations and commentaries by modern authors whose copyright status it does not explain (`data/authors.json` lists Swami Chinmayananda, Swami Gambirananda, Swami Sivananda and others). Because the provenance of its content is unclear, we take no text from it. |

## Considered and not used

| Source | Why not |
|---|---|
| **K. T. Telang, *The Bhagavadgîtâ*, Sacred Books of the East vol. 8 (1882)** (the preferred translation; public domain) | Could not be turned into per-verse records. (a) https://sacred-texts.com/hin/sbe08/ answers scripts with a Cloudflare bot challenge (HTTP 403). We did not try to get around it; the attempt is in `sources/raw/fetch_log.json` as `telang_sacred_texts`. (b) The scans on archive.org (e.g. https://archive.org/details/bhagavadgtwithsa00tela, OCR text checked by hand) and the Wikisource transcription (https://en.wikisource.org/wiki/Sacred_Books_of_the_East/Volume_8/1882/Bhagavadg%C3%AEt%C3%A2_Translation, marked *Incomplete*) show that Telang wrote **continuous prose with no verse numbers**. Only "X said:" breaks and page headers like "CHAPTER I, 24" exist. Splitting it into 700 verses would mean inventing verse boundaries, which the rules forbid. |
| Wikisource "The Glories of the Bhagavad Gita (Telang translation)" | Despite the title, this is the *Gītā-māhātmya* from the Padma Purāṇa, not Telang's translation of the Gita. |
| GRETIL `bhgce__u.htm` (BORI Critical Edition text, input by M. Tokunaga, revised by J. Smith) | No clear license. The file says only "COPYRIGHT AND TERMS OF USAGE AS FOR SOURCE FILE". Skipped under the "unclear license → skip" rule. |
| Prabhupada, Easwaran, Gita Press and other modern translations | Copyrighted. Not considered. |
