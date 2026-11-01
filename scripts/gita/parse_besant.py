"""Parse Annie Besant's *The Bhagavad-Gita* (4th ed., 1922) as transcribed on
English Wikisource ("Bhagavad-Gita (Besant 4th)/Discourse N").

The rendered page interleaves, for every verse:
  * a Sanskrit block  <div class="wst-lang" lang="sa"> ... ॥ N ॥ </div>
    (optionally preceded inside the block by a speaker line "X उवाच ।"),
  * an optional English speaker line "X said:",
  * the English rendering, closed by <span class="wst-floatright">(N)</span>.

Footnote markers (<sup class="reference">) and the footnote list are dropped.
Wikisource {{SIC}} tooltips are kept exactly as printed; the editor's suggested
reading is only reported in the log. No text is rewritten.
"""
import html
import json
import re
from html.parser import HTMLParser

DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVA_END_RE = re.compile(r"॥\s*([०-९]+)\s*॥\s*$")
EN_NUM_RE = re.compile(r"^\(?(\d+)\)?$")  # "(42" / "32)" occur where a [sic] tooltip splits the marker
EN_SAID_RE = re.compile(r"^(?P<who>[^.]{1,40}?) said:$")
DEVA_UVACA_RE = re.compile(r"^(?P<who>\S+?)\s*(?:उवाच|ुवाच)\s*।?$")  # also matches sandhi form श्रीभगवानुवाच


class _Tokenizer(HTMLParser):
    """Turn the page into a flat list of ('sa'|'en'|'num'|'break', text) tokens."""

    VOID = {"br", "img", "hr", "link", "meta", "wbr", "input"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens = []
        self.stack = []  # (tag, kind) kinds: sa, skip, num, sic, None
        self.buf = []
        self.sics = []

    def _kind(self):
        for _, k in reversed(self.stack):
            if k in ("skip", "num"):
                return k
        for _, k in reversed(self.stack):
            if k == "sa":
                return "sa"
        return "en"

    def _flush(self):
        text = "".join(self.buf)
        self.buf = []
        for line in text.split("\n"):
            line = re.sub(r"[ \t ​]+", " ", line).strip()
            if line:
                self.tokens.append((self._cur_kind, line))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        kind = None
        if tag in ("style", "script") or "reference" in cls.split() or "references" in cls.split() \
                or "wst-header" in cls or "mw-cite-backlink" in cls or "ws-noexport" in cls \
                or "pagenum" in cls or tag == "sup":
            kind = "skip"
        elif a.get("lang") == "sa":
            kind = "sa"
        elif "wst-floatright" in cls:
            kind = "num"
            self._num_start = None  # set once the marker's run is flushed
        elif "wst-tooltip" in cls:
            kind = "sic"
            self.sics.append(html.unescape(a.get("title", "")))
        if tag in ("p", "div", "li", "ol", "hr") or kind in ("sa", "num"):
            self._end_run()
        if tag not in self.VOID:
            self.stack.append((tag, kind))

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        # pop to matching tag
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == tag:
                popped = self.stack[idx:]
                if any(k in ("sa", "num") for _, k in popped) or tag in ("p", "div", "li"):
                    self._end_run()
                if self.stack[idx][1] == "num" and not (self.tokens and self.tokens[-1][0] == "num"):
                    # marker box left empty in the transcription (printed number missing)
                    self.tokens.append(("num", ""))
                del self.stack[idx:]
                break

    def handle_data(self, data):
        kind = self._kind()
        if kind == "skip":
            return
        if self.buf and kind != self._cur_kind:
            self._end_run()
        self._cur_kind = kind
        self.buf.append(data)

    def _end_run(self):
        if self.buf:
            self._flush()

    _cur_kind = "en"


def parse_discourse(page_html, chapter):
    tok = _Tokenizer()
    tok.feed(page_html)
    tok._end_run()
    tokens = tok.tokens

    verses, log = {}, []
    for s in tok.sics:
        sug = re.sub(r"^\[sic\]\s*", "", s).strip().strip("'")
        log.append({"source": "besant", "type": "sic", "id": f"{chapter}",
                    "detail": "Wikisource flags a printed reading in this chapter as [sic]"
                              + (f" (suggested reading: '{sug}')" if sug else "") + "; printed text kept"})

    sa_lines, sa_uvaca = [], None
    sa, en = {}, {}
    en_parts, en_said = [], None
    last_sa = None  # number of the most recent Sanskrit verse
    colophon = False
    for kind, text in tokens:
        if kind == "sa":
            if text.startswith("इति श्रीमद्भगवद्गीता") or colophon:
                colophon = True
                continue
            if text == "ॐ":  # invocation printed above 1.1
                log.append({"source": "besant", "type": "invocation_dropped", "id": f"{chapter}.1",
                            "detail": "standalone 'ॐ' line (and 'Aum.' in the English) above the first verse not included in the verse text"})
                continue
            um = DEVA_UVACA_RE.match(text)
            if um and not sa_lines:
                sa_uvaca = text.rstrip(" ।").strip()
                continue
            sa_lines.append(text)
            m = DEVA_END_RE.search(text)
            if m:
                n = int(m.group(1).translate(DEVA_DIGITS))
                if last_sa is not None and n != last_sa + 1:
                    log.append({"source": "besant", "type": "sanskrit_sequence_gap", "id": f"{chapter}.{n}",
                                "detail": f"Sanskrit verse {n} follows verse {last_sa}"})
                if n in sa:
                    log.append({"source": "besant", "type": "duplicate_verse", "id": f"{chapter}.{n}",
                                "detail": "Sanskrit verse number repeated; first kept"})
                else:
                    sa[n] = {"devanagari": "\n".join(sa_lines), "uvaca": sa_uvaca}
                if en_parts:
                    log.append({"source": "besant", "type": "dropped_english", "id": f"{chapter}.{n}",
                                "detail": "English text without a verse marker before this verse: " + " ".join(en_parts)[:200]})
                sa_lines, sa_uvaca, en_parts, en_said = [], None, [], None
                last_sa = n
        elif kind == "num":
            m = EN_NUM_RE.match(text)
            if text == "" and last_sa is not None:
                log.append({"source": "besant", "type": "english_marker_missing", "id": f"{chapter}.{last_sa}",
                            "detail": f"verse marker after the English rendering is blank in the transcription; paired with preceding Sanskrit verse {last_sa}"})
                m = re.match(r"(\d+)", str(last_sa))
            if not m or last_sa is None:
                log.append({"source": "besant", "type": "odd_verse_marker", "id": f"{chapter}", "detail": text})
                continue
            printed = int(m.group(1))
            if text and not re.fullmatch(r"\(\d+\)", text):
                log.append({"source": "besant", "type": "english_marker_malformed", "id": f"{chapter}.{last_sa}",
                            "detail": f"English verse marker printed as {text!r} in the transcription (expected '(N)'); "
                                      f"read as {printed} and removed from the translation"})
            # The English rendering always follows its Sanskrit verse, so it is paired
            # with the preceding Sanskrit number; the printed "(N)" is only checked.
            n = last_sa
            if printed != n:
                log.append({"source": "besant", "type": "english_marker_mismatch", "id": f"{chapter}.{n}",
                            "detail": f"English rendering printed with marker ({printed}) but follows Sanskrit verse {n}; paired with {n}"})
            if n in en:
                log.append({"source": "besant", "type": "duplicate_verse", "id": f"{chapter}.{n}",
                            "detail": "two English renderings after one Sanskrit verse; first kept"})
            else:
                en[n] = {"english": " ".join(en_parts).strip(), "said": en_said}
            en_parts, en_said = [], None
        elif kind == "en" and last_sa is not None and not colophon:
            sm = EN_SAID_RE.match(text)
            if sm and not en_parts:
                en_said = text
                continue
            en_parts.append(text)
    if sa_lines:
        log.append({"source": "besant", "type": "unterminated_sanskrit", "id": f"{chapter}",
                    "detail": " / ".join(sa_lines)})
    return sa, en, log


def parse(raw_dir):
    """Return (verses, log): verses[(ch, n)] = {devanagari, uvaca, english, said, revid}."""
    verses, log = {}, []
    for ch in range(1, 19):
        with open(f"{raw_dir}/discourse_{ch:02d}.json", encoding="utf-8") as f:
            page = json.load(f)["parse"]
        sa, en, lg = parse_discourse(page["text"], ch)
        log += lg
        for n in sorted(set(sa) | set(en)):
            if n not in sa or n not in en:
                log.append({"source": "besant", "type": "unpaired_verse", "id": f"{ch}.{n}",
                            "detail": "present only in the " + ("English" if n in en else "Sanskrit") + " text"})
            rec = {"revid": page.get("revid")}
            rec.update(sa.get(n, {"devanagari": None, "uvaca": None}))
            rec.update(en.get(n, {"english": None, "said": None}))
            verses[(ch, n)] = rec
    return verses, log
