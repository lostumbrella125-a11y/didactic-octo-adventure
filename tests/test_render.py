"""Renderer: placeholders become exact stored text; nothing is guessed."""

import logging
import sqlite3

import pytest

from render import DEFAULT_DB_PATH, render, verse_card
from render.store import default_store


def stored(vid):
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    row = conn.execute(
        "SELECT sanskrit, transliteration, translation, translator, speaker FROM verses WHERE id=?", (vid,)
    ).fetchone()
    conn.close()
    return dict(zip(["sanskrit", "transliteration", "translation", "translator", "speaker"], row, strict=True))


def test_verse_card_has_every_field_exactly():
    out = render("{{verse:2.47}}")
    s = stored("2.47")
    assert out.events == []
    assert out.cited == ["2.47"]
    flat = out.text.replace("  \n> ", "\n")  # undo the Markdown hard breaks inside the blockquote
    for f in ("sanskrit", "transliteration", "translation", "translator", "speaker"):
        assert s[f] in flat, f
    assert "Bhagavad Gita 2.47" in out.text


def test_multiline_stored_text_is_kept_line_for_line():
    out = render("{{verse:2.22}}").text
    for line in stored("2.22")["transliteration"].split("\n"):
        assert f"> {line}" in out


def test_range():
    out = render("Before.\n{{verse:2.62-2.63}}\nAfter.")
    assert out.cited == ["2.62", "2.63"]
    assert stored("2.62")["translation"] in out.text
    assert stored("2.63")["translation"] in out.text
    assert out.text.index("2.62") < out.text.index("2.63")
    assert out.events == []


def test_card_is_its_own_block():
    out = render("See this: {{verse:2.47}} and then more.").text
    assert "See this:\n\n> **Bhagavad Gita 2.47**" in out
    assert "— Annie Besant" in out and "\n\nand then more." in out


def test_quote_exact_substring_rendered_inline():
    out = render("Krishna names {{quote:16.21|Triple is the gate of this hell}}, lust, anger, greed.")
    assert out.events == []
    assert out.text.strip() == "Krishna names “Triple is the gate of this hell” (16.21), lust, anger, greed."


@pytest.mark.parametrize("vid, wrong", [
    ("16.21", "triple gate of this hell"),          # eval failure ls-05
    ("6.38", "is destroyed like a rent cloud"),     # eval failure sc-02
    ("16.21", "triple is the gate of this hell"),   # case differs
    ("16.21", "Triple is the gate of this hell."),  # punctuation added
    ("16.21", "Triple is the gate  of this hell"),  # whitespace differs
    ("2.47", "Triple is the gate of this hell"),    # right text, wrong verse
    ("16.21", ""),                                  # empty
])
def test_quote_mismatch_falls_back_to_full_card_and_logs(vid, wrong, caplog):
    with caplog.at_level(logging.WARNING, logger="gita.render"):
        out = render(f"He says {{{{quote:{vid}|{wrong}}}}} here.")
    assert [e.kind for e in out.events] == ["quote_mismatch"]
    assert f"Bhagavad Gita {vid}" in out.text
    assert stored(vid)["translation"] in out.text
    if wrong:
        assert f"“{wrong}”" not in out.text
    assert "quote_mismatch" in caplog.text


@pytest.mark.parametrize("ph", [
    "{{verse:2.73}}",       # chapter 2 has 72 verses
    "{{verse:19.1}}",
    "{{verse:0.1}}",
    "{{verse:2}}",
    "{{verse:two.47}}",
    "{{quote:2.99|Thy business is with the action only}}",
])
def test_invalid_id_removed_and_logged(ph, caplog):
    with caplog.at_level(logging.WARNING, logger="gita.render"):
        out = render(f"A {ph} B")
    assert out.text.strip() == "A  B"
    assert out.cited == []
    assert len(out.events) == 1 and out.events[0].kind in ("invalid_id", "malformed_placeholder")
    assert caplog.records


@pytest.mark.parametrize("ph", [
    "{{verse:2.70-2.75}}",   # runs past the end of the chapter
    "{{verse:2.63-2.62}}",   # backwards
    "{{verse:2.72-3.1}}",    # crosses chapters
])
def test_invalid_range_removed_whole(ph):
    out = render(f"A {ph} B")
    assert out.text.strip() == "A  B"
    assert [e.kind for e in out.events] == ["invalid_range"]
    assert out.cited == []


@pytest.mark.parametrize("ph", [
    "{{verses:2.47}}", "{{Verse:2.47}}", "{{verse:2.47|x}}", "{{quote:2.47}}", "{{2.47}}", "{{}}",
])
def test_malformed_removed(ph):
    out = render(f"A {ph} B")
    assert out.text.strip() == "A  B"
    assert [e.kind for e in out.events] == ["malformed_placeholder"]


def test_unclosed_placeholder_removed():
    out = render("A {{quote:2.47|Thy business is with the action only\nNext line.")
    assert "Thy business" not in out.text
    assert "Next line." in out.text
    assert [e.kind for e in out.events] == ["unclosed_placeholder"]


def test_whitespace_and_leading_zero_ids_are_not_guesses():
    assert render("{{verse: 2.47 }}").cited == ["2.47"]
    assert render("{{verse:02.047}}").cited == ["2.47"]


def test_stored_text_is_not_corrected():
    # The renderer prints the stored fields exactly as they are, whatever they contain.
    from render import default_store
    rec = default_store().get_id("18.66")
    out = render("{{verse:18.66}}").text
    for line in rec.transliteration.splitlines():
        assert line.rstrip() in out


def test_every_verse_renders():
    store = default_store()
    for v in store.all():
        card = verse_card(v)
        assert v.translation in card and v.speaker in card
