"""Parse the root text (mūla) of the Bhagavadgītā out of GRETIL's TEI file
sa_bhagavadgItA-4comm.xml (root verses interleaved with four commentaries).

In that file every root-text section starts with a paragraph `<p>BhG c.v</p>`
(or a range like `<p>BhG 1.4-6</p>`), followed by one or more `<lg>` line groups
holding the verse(s); each verse ends in `||N||`. A speaker line such as
`<l>arjuna uvāca</l>` sits at the top of the line group it introduces. The
first non-`<lg>` element after the header starts the commentary, which we skip.

Nothing here edits verse text: lines are joined exactly as found (with a newline
between half-verses); only the speaker line is split off, and the `||N||`
number is read and kept in the text as printed.
"""
import re
import xml.etree.ElementTree as ET

TEI = "{http://www.tei-c.org/ns/1.0}"
HEADER_RE = re.compile(r"^BhG (\d+)\.(\d+)(?:-(\d+))?$")
# One section (12.6-7) is headed "Verses6-7" instead of "BhG 12.6-7".
ALT_HEADER_RE = re.compile(r"^Verses?\s*(\d+)(?:-(\d+))?$")
VERSE_END_RE = re.compile(r"\|\|\s*(\d+)\s*\|+\s*$")  # tolerates "||20|" / "||35|||" typos
UVACA_RE = re.compile(r"^(?P<who>.+?)\s+uvāca\s*[|\-–]*\s*$")


COMMENTATOR_RE = re.compile(r"^\s*(śrī-?dhara|madhusūdana|viśvanātha|baladeva)", re.I)


def _text(el):
    return "".join(el.itertext()).strip()


def _lines(el):
    """Physical lines of an element: <l> children become their own lines."""
    out = []
    if el.tag == f"{TEI}l":
        return [_text(el)]
    if el.text and el.text.strip():
        out += [x.strip() for x in el.text.split("\n") if x.strip()]
    for child in el:
        out += _lines(child)
        if child.tail and child.tail.strip():
            out += [x.strip() for x in child.tail.split("\n") if x.strip()]
    return out


def parse(path):
    """Return (verses, log). verses: dict[(ch, v)] -> {iast, uvaca, header}."""
    body = ET.parse(path).getroot().find(f"{TEI}text/{TEI}body")
    elems = [e for div in body.iter(f"{TEI}div") for e in div]
    verses, log = {}, []
    cur_ch, last_n = None, 0
    i = 0
    while i < len(elems):
        e = elems[i]
        lines = []
        m = None
        if e.tag in (f"{TEI}p", f"{TEI}lg"):
            # The header is normally a <p> of its own, but sometimes it is the first
            # line of the verse's <lg> or of a <p> that wraps the verse.
            ls = _lines(e)
            if ls and HEADER_RE.match(ls[0]):
                m = HEADER_RE.match(ls[0])
                header, lines = ls[0], ls[1:]
            elif ls and cur_ch and ALT_HEADER_RE.match(ls[0]):
                am = ALT_HEADER_RE.match(ls[0])
                m = HEADER_RE.match(f"BhG {cur_ch}.{am.group(1)}" + (f"-{am.group(2)}" if am.group(2) else ""))
                header, lines = ls[0], ls[1:]
                log.append({"source": "gretil", "type": "nonstandard_header", "id": header,
                            "detail": f"section header '{header}' read as '{m.group(0)}' (chapter taken from preceding sections)"})
        if not m:
            # Headerless root verse: an <lg> ending in ||N|| (N = next expected verse)
            # that is immediately followed by Śrīdhara's commentary.
            if (e.tag == f"{TEI}lg" and cur_ch and i + 1 < len(elems)
                    and re.match(r"^\s*śrī-?dhara", _text(elems[i + 1]), re.I)):
                ls = _lines(e)
                em = VERSE_END_RE.search(ls[-1]) if ls else None
                n = int(em.group(1)) if em else None
                if n == last_n + 1 and (cur_ch, n) not in verses:
                    uv = None
                    if ls and UVACA_RE.match(ls[0]):
                        uv, ls = ls[0], ls[1:]
                    elif i > 0 and UVACA_RE.match(_text(elems[i - 1])):
                        uv = _text(elems[i - 1])
                    verses[(cur_ch, n)] = {"iast": "\n".join(ls), "uvaca": uv, "header": None}
                    log.append({"source": "gretil", "type": "missing_header", "id": f"{cur_ch}.{n}",
                                "detail": "root verse has no 'BhG' section header in the TEI file; "
                                          "identified as the <lg> ending ||%d|| directly before Śrīdhara's commentary" % n})
                    last_n = n
            i += 1
            continue
        ch, v1 = int(m.group(1)), int(m.group(2))
        v2 = int(m.group(3) or v1)
        i += 1
        # Root text runs until the first commentary element or the next header.
        while i < len(elems):
            t = _text(elems[i])
            first = (_lines(elems[i]) or [""])[0]
            if (HEADER_RE.match(first) or ALT_HEADER_RE.match(first) or COMMENTATOR_RE.match(t)):
                break
            for line in _lines(elems[i]):
                if COMMENTATOR_RE.match(line):
                    break
                lines.append(line)
            else:
                i += 1
                continue
            break
        pending_lines, pending_uvaca, found = [], None, []
        for line in lines:
            if UVACA_RE.match(line) and not pending_lines:
                pending_uvaca = line
                continue
            pending_lines.append(line)
            em = VERSE_END_RE.search(line)
            if em:
                n = int(em.group(1))
                key = (ch, n)
                if not re.search(r"\|\|\s*\d+\s*\|\|$", line.strip()):
                    log.append({"source": "gretil", "type": "irregular_verse_end", "id": f"{ch}.{n}",
                                "detail": f"verse-end marker printed as '{em.group(0).strip()}'"})
                rec = {"iast": "\n".join(pending_lines), "uvaca": pending_uvaca, "header": header}
                if key in verses:
                    log.append({"source": "gretil", "type": "duplicate_verse", "id": f"{ch}.{n}",
                                "detail": f"verse appears again under header '{header}'; first occurrence kept"})
                else:
                    verses[key] = rec
                found.append(n)
                pending_lines, pending_uvaca = [], None
        if pending_lines:
            log.append({"source": "gretil", "type": "unterminated_lines", "id": header,
                        "detail": "root-text lines without a closing ||N||: " + " / ".join(pending_lines)})
        if ch != cur_ch:
            cur_ch, last_n = ch, 0
        if found:
            last_n = max(last_n, max(found))
        expected = list(range(v1, v2 + 1))
        if found != expected:
            log.append({"source": "gretil", "type": "header_mismatch", "id": header,
                        "detail": f"section header announces verses {expected}; root text found {found}"})
    return verses, log
