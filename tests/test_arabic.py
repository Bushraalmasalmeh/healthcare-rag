"""Arabic repair rules, using real patterns seen in public health PDFs."""
from healthcare_rag.ingestion import arabic
from healthcare_rag.ingestion.cleaning import basic_normalize, clean_pages


def test_presentation_forms_become_normal_letters():
    # "ضغط الدم" written with presentation-form glyphs, as some PDFs export it
    assert basic_normalize("ﺿﻐﻂ اﻟﺪم") == "ضغط الدم"


def test_tatweel_and_diacritics_removed():
    assert arabic.normalize_arabic("أنــــواع") == "أنواع"
    # doubled damma from a broken font: "يُُكتب" -> "يكتب"
    assert arabic.normalize_arabic("يُُكتب السُكري") == "يكتب السكري"


def test_ligature_glyph_names_repaired_at_slash_slot():
    line = "/صابة بأمراض القلب. lamalefhamzabelowisolatedarabiا"
    assert arabic.repair_ligature_glyph_names(line) == "لإصابة بأمراض القلب. ا"


def test_ligature_without_slot_is_removed_not_left_as_ascii():
    out = arabic.repair_ligature_glyph_names("كلمة (lamalefisolatedarabi) أخرى")
    assert "lamalef" not in out


def test_visual_order_detected_and_fixed():
    lines = [
        ".وحدك لست فأنت",
        "السكري؟ داء هو ما",
        ":يلي بما للإصابة",
    ]
    assert arabic.is_visual_order(lines)
    assert arabic.fix_visual_line(lines[0]) == "فأنت لست وحدك."
    assert arabic.fix_visual_line(lines[1]) == "ما هو داء السكري؟"
    assert arabic.fix_visual_line(lines[2]) == "للإصابة بما يلي:"


def test_visual_fix_keeps_numbers_and_moves_misplaced_period():
    # visual: ". 120/80 من أقل" -> logical: "أقل من 120/80."
    assert arabic.fix_visual_line(". 120/80 من أقل") == "أقل من 120/80."
    # period glued to the wrong word in visual order
    assert arabic.fix_visual_line("يكتب وهو. رقمين بواسطة") == "بواسطة رقمين. وهو يكتب"


def test_logical_order_text_is_not_reversed():
    lines = ["تناول طعاما صحيا:", "حول الغذاء الصحي.", "داء السكري خلال فترات"]
    assert not arabic.is_visual_order(lines)


def test_clean_pages_end_to_end_visual_document():
    pages = ["السكري؟ داء هو ما\n.وحدك لست فأنت\n:يلي بما\nالأعصاب تلف n"]
    cleaned, warnings = clean_pages(pages)
    assert cleaned[0].split("\n") == ["ما هو داء السكري؟", "فأنت لست وحدك.", "بما يلي:", "- تلف الأعصاب"]
    assert any("visual" in w for w in warnings)
