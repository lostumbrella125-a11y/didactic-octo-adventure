"""Unit tests for query parsing: verse references, speakers, chapters. No database needed."""

import pytest

from gita_search.query import VerseRef, parse_chapter, parse_query, parse_refs, parse_speaker


def refs(text):
    return [str(r) for r in parse_refs(text)]


# --------------------------------------------------------------------------- verse references

@pytest.mark.parametrize("text, expected", [
    # bare dotted / colon
    ("2.47", ["2.47"]),
    ("What does 2.47 say?", ["2.47"]),
    ("2:47", ["2.47"]),
    ("Quote 3.35 for me.", ["3.35"]),
    ("Show me the verse about a leaf, a flower, a fruit — 9.26.", ["9.26"]),
    # with a book prefix
    ("BG 2.22", ["2.22"]),
    ("bg2.22", ["2.22"]),
    ("Gita 6:5", ["6.5"]),
    ("What is Gita 6:5?", ["6.5"]),
    ("Give me Bhagavad Gita 18.66.", ["18.66"]),
    ("Bhagavad-Gita 4.7", ["4.7"]),
    # chapter ... verse ...
    ("chapter 4 verse 7", ["4.7"]),
    ("Chapter 4 verse 7 — what is it?", ["4.7"]),
    ("ch. 4 v. 7", ["4.7"]),
    ("chapter four, verse 7", ["4.7"]),
    ("verse 7 of chapter 4", ["4.7"]),
    ("verse 7 of the fourth chapter", ["4.7"]),
    # several verses / ranges
    ("verses 62 and 63 of chapter 2", ["2.62-63"]),
    ("Read me chapter 2, verses 62 and 63.", ["2.62-63"]),
    ("chapter 2 verses 62-64", ["2.62-64"]),
    ("chapter 2 verses 62 to 64", ["2.62-64"]),
    ("chapter 2 verses 47 and 50", ["2.47", "2.50"]),
    ("2.62-63", ["2.62-63"]),
    ("2.62–2.63", ["2.62-63"]),
    ("2.62 to 2.64", ["2.62-64"]),
    ("12.13–20", ["12.13-20"]),
    ("2.47 and 3.19", ["2.47", "3.19"]),
    ("BG 2.47, 2.48", ["2.47", "2.48"]),
    ("What does Krishna say in 11.32?", ["11.32"]),
])
def test_reference_forms(text, expected):
    assert refs(text) == expected


@pytest.mark.parametrize("text", [
    "What does Krishna say about anger?",
    "I'm angry at my mom",
    "version 2.0 of my life",       # verse 0 is not a verse
    "I scored 20.5% on the exam",    # chapter 20 does not exist; percent
    "my GPA is 3.5%",
    "What does Arjuna ask in chapter 3?",  # chapter alone is a filter, not a reference
    "2.47.1",
    "a new chapter in my life",
])
def test_not_a_reference(text):
    assert refs(text) == []


def test_reference_keeps_order_and_dedupes():
    assert refs("3.19, then 2.47, then 3.19 again") == ["3.19", "2.47"]


def test_verse_ref_str():
    assert str(VerseRef(2, 47, 47)) == "2.47" and VerseRef(2, 47, 47).single
    assert str(VerseRef(2, 62, 63)) == "2.62-63"


# --------------------------------------------------------------------------- speakers

@pytest.mark.parametrize("text, expected", [
    ("What does Arjuna ask in chapter 3?", "Arjuna"),
    ("What doubts does Arjuna raise in chapter 6?", "Arjuna"),
    ("What does Krishna say about anger?", "Krishna"),
    ("How does Krishna say the restless mind can be controlled?", "Krishna"),
    ("What question does Dhritarashtra ask Sanjaya?", "Dhritarashtra"),
    ("What does Sanjaya say at the very end of the Gita?", "Sanjaya"),
    ("Arjuna's questions about the Self", "Arjuna"),
    ("according to the Lord, what is yoga?", "Krishna"),
    ("what does arjuna ask", "Arjuna"),
])
def test_speaker_detected(text, expected):
    assert parse_speaker(text) == expected


@pytest.mark.parametrize("text", [
    "What qualities make a devotee dear to Krishna?",  # Krishna is not the one speaking
    "What does the Gita say about faith?",
    "In chapter 1, what does Duryodhana say to his teacher?",  # not a speaker in the database
    "I'm angry at my mom",
])
def test_no_speaker(text):
    assert parse_speaker(text) is None


# --------------------------------------------------------------------------- chapters

@pytest.mark.parametrize("text, expected", [
    ("What does Arjuna ask in chapter 3?", 3),
    ("In chapter 1, what does Duryodhana say to his teacher?", 1),
    ("summarise ch. 12", 12),
    ("What is in the sixth chapter?", 6),
    ("chapter eighteen", 18),
    ("How does the last chapter end?", 18),
])
def test_chapter_detected(text, expected):
    assert parse_chapter(text) == expected


@pytest.mark.parametrize("text", [
    "What does Krishna say about anger?",
    "chapter 19",                       # does not exist: no filter rather than a wrong one
    "compare chapter 2 and chapter 3",  # several chapters: no single filter
    "a new chapter in my life",
])
def test_no_chapter(text):
    assert parse_chapter(text) is None


def test_parse_query_reference_suppresses_chapter_filter():
    p = parse_query("chapter 4 verse 7")
    assert [str(r) for r in p.refs] == ["4.7"] and p.chapter is None


def test_parse_query_speaker_and_chapter():
    p = parse_query("What does Arjuna ask in chapter 3?")
    assert p.refs == [] and p.speaker == "Arjuna" and p.chapter == 3
