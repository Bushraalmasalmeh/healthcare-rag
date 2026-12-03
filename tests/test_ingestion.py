import json

import docx

from healthcare_rag.ingestion import ingest_directory, load_processed


def _make_docx(path):
    document = docx.Document()
    document.core_properties.title = "Clinic Hand Hygiene Policy"
    document.add_heading("Hand hygiene", level=1)
    document.add_paragraph("Clean hands before and after every patient contact.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Moment"
    table.cell(0, 1).text = "Action"
    table.cell(1, 0).text = "Before patient contact"
    table.cell(1, 1).text = "Use alcohol-based hand rub"
    document.save(path)


def test_ingest_directory_txt_docx_duplicates_and_manifest(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "processed"
    raw.mkdir()
    (raw / "faq_ar.txt").write_text(
        "ما هو ضغط الدم المرتفع؟ هو حالة يكون فيها ضغط الدم أعلى من الطبيعي.\fالصفحة الثانية عن العلاج والوقاية.",
        encoding="utf-8")
    (raw / "copy_of_faq.txt").write_bytes((raw / "faq_ar.txt").read_bytes())   # exact duplicate
    (raw / "notes.xyz").write_text("unsupported", encoding="utf-8")
    _make_docx(raw / "policy.docx")

    docs = ingest_directory(raw, out)

    assert len(docs) == 2                                   # duplicate skipped, .xyz ignored
    by_type = {d.file_type: d for d in docs}
    txt, word = by_type["txt"], by_type["docx"]

    assert txt.language == "ar"
    assert [p.page_number for p in txt.pages] == [1, 2]     # form feed = page break
    assert word.title == "Clinic Hand Hygiene Policy"
    assert "## Hand hygiene" in word.pages[0].text
    assert "Before patient contact | Use alcohol-based hand rub" in word.pages[0].text

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert {m["doc_id"] for m in manifest} == {d.doc_id for d in docs}

    reloaded = {d.doc_id: d for d in load_processed(out)}
    assert reloaded[txt.doc_id].pages[0].text == txt.pages[0].text


def test_reingest_replaces_old_output(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "processed"
    raw.mkdir()
    (raw / "a.txt").write_text("Diabetes care plan for adults with type 2 diabetes.", encoding="utf-8")
    ingest_directory(raw, out)
    (raw / "a.txt").unlink()
    (raw / "b.txt").write_text("Hypertension follow-up schedule for clinic nurses.", encoding="utf-8")

    docs = ingest_directory(raw, out)

    assert [d.source for d in docs] == ["b.txt"]
    assert len(list(out.glob("*.json"))) == 2               # b.json + manifest.json only
