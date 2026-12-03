from healthcare_rag.ingestion import cleaning


def test_hyphenation_joined_only_for_lowercase_breaks():
    assert cleaning.fix_hyphenation("blood pres-\nsure") == "blood pressure"
    assert cleaning.fix_hyphenation("Type-\n2") == "Type-\n2"


def test_fraction_slash_and_ligatures_normalized():
    assert cleaning.basic_normalize("2 ½ cups of ﬁsh") == "2 1/2 cups of fish"


def test_bullets_normalized():
    assert cleaning.normalize_bullet("• Eat less salt") == "- Eat less salt"
    assert cleaning.normalize_bullet(" Walk daily") == "- Walk daily"
    assert cleaning.normalize_bullet("n Check your feet") == "- Check your feet"
    assert cleaning.normalize_bullet("normal text") == "normal text"


def test_repeated_headers_removed_but_repeated_content_kept():
    pages = [
        f"A Week With DASH\nDay {i}\nintro {i}\n1 cup fat-free milk\nlunch item {i}\n"
        f"more text {i}\nTo learn more, visit nhlbi.nih.gov\n{i}"
        for i in range(1, 6)
    ]
    cleaned = cleaning.remove_repeated_lines(pages)
    joined = "\n".join(cleaned)
    assert joined.count("A Week With DASH") == 1          # header kept once
    assert joined.count("To learn more, visit nhlbi.nih.gov") == 1
    assert joined.count("1 cup fat-free milk") == 5       # repeated content in the middle is kept
    for i, page in enumerate(cleaned, start=1):           # page numbers gone
        assert str(i) not in page.split("\n")


def test_detect_language():
    assert cleaning.detect_language("High blood pressure is a common condition in adults.") == "en"
    assert cleaning.detect_language("ارتفاع ضغط الدم حالة شائعة لدى البالغين في العالم") == "ar"
    assert cleaning.detect_language("ضغط الدم المرتفع High blood pressure حالة شائعة") == "mixed"
    assert cleaning.detect_language("123") == "unknown"
