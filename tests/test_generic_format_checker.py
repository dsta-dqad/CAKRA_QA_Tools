from qa_checker.checkers.generic_format_checker import run
from qa_checker.models import TextBlock


def test_generic_format_checker_detects_capital_spacing_and_punctuation():
    block = TextBlock(
        "sample.docx",
        "docx",
        "id",
        "Paragraf 1",
        "kalimat awal kecil. ini  punya spasi ganda ,dan tanda baca!! Salah.lagi",
    )

    findings = run([block], {})
    issues = [f.issue for f in findings]
    categories = [f.category for f in findings]

    assert any("Awal kalimat" in issue for issue in issues)
    assert any("spasi ganda" in issue.lower() for issue in issues)
    assert any("spasi sebelum tanda baca" in issue for issue in issues)
    assert any("Tidak ada spasi setelah tanda baca" in issue for issue in issues)
    assert any("Tanda baca berulang" in issue for issue in issues)
    assert "Custom / Generic - Kapitalisasi" in categories
    assert "Custom / Generic - Spasi" in categories
    assert "Custom / Generic - Tanda Baca" in categories


def test_generic_format_checker_ignores_decimal_numbers_and_supported_files_only():
    docx = TextBlock("sample.docx", "docx", "id", "Paragraf 1", "Inflasi 2,5% dan indeks 123.4 tetap aman.")
    xlsx = TextBlock("sample.xlsx", "xlsx", "id", "Sheet1", "salah  spasi")

    findings = run([docx, xlsx], {})

    assert findings == []


def test_generic_format_checker_ignores_tiny_docx_noise_fragment():
    block = TextBlock("sample.docx", "docx", "id", "Paragraf 1", "arz")

    findings = run([block], {})

    assert findings == []


def test_docx_extractor_reads_current_visible_word_text_without_old_deleted_text(tmp_path):
    """DOCX extractor should read current Word text, not old deleted fragments."""
    from zipfile import ZipFile
    from docx import Document
    from qa_checker.legacy_extractors import extract_docx
    from qa_checker.checkers.generic_format_checker import run

    docx_path = tmp_path / "current_word_text.docx"
    doc = Document()
    doc.add_paragraph("Kalimat pertama. erkembangan ekonomi meningkat.")
    doc.save(docx_path)

    with ZipFile(docx_path, "r") as zin:
        files = {name: zin.read(name) for name in zin.namelist()}

    xml = files["word/document.xml"].decode("utf-8")
    xml = xml.replace(
        "<w:t>Kalimat pertama. erkembangan ekonomi meningkat.</w:t>",
        (
            "<w:t>Kalimat pertama. </w:t>"
            '<w:ins w:id="0" w:author="tester" w:date="2026-05-20T00:00:00Z">'
            '<w:r><w:t>p</w:t></w:r>'
            '</w:ins>'
            '<w:del w:id="1" w:author="tester" w:date="2026-05-20T00:00:00Z">'
            '<w:r><w:delText>P</w:delText></w:r>'
            '</w:del>'
            "<w:r><w:t>erkembangan ekonomi meningkat.</w:t></w:r>"
        ),
    )
    files["word/document.xml"] = xml.encode("utf-8")

    with ZipFile(docx_path, "w") as zout:
        for name, data in files.items():
            zout.writestr(name, data)

    blocks = extract_docx(docx_path, "id")
    joined = "\n".join(block.text for block in blocks)
    assert "perkembangan ekonomi" in joined
    assert "Kalimat pertama. erkembangan ekonomi" not in joined
    assert "pPerkembangan" not in joined

    findings = run(blocks, {})
    cap_issues = [f for f in findings if "Kapitalisasi" in f.category]
    assert any("perkembangan" in f.issue for f in cap_issues)
    assert not any("'erkembangan'" in f.issue for f in cap_issues)
