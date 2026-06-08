from qa_checker.checkers.generic_typo_checker import run
from qa_checker.models import TextBlock


def test_generic_typo_detects_tercermin_when_only_tecermin_is_in_wordlist(tmp_path):
    wordlist = tmp_path / "words.txt"
    wordlist.write_text("tecermin\nkeyakinan\nkonsumen\ntetap\n", encoding="utf-8")

    block = TextBlock(
        "sample.docx",
        "docx",
        "id",
        "Paragraf 1",
        "Keyakinan konsumen tetap tercermin dalam indeks.",
    )
    config = {
        "_template": {
            "generic_typo_use_stemming": False,
            "generic_typo_preferred_corrections": {"tercermin": "tecermin"},
        }
    }

    findings = run([block], config, str(wordlist))

    assert any("tercermin" in f.issue.lower() for f in findings)
    assert any("tecermin" in f.suggestion.lower() for f in findings)


def test_generic_typo_accepts_tecermin_from_wordlist(tmp_path):
    wordlist = tmp_path / "words.txt"
    wordlist.write_text("tecermin\nkeyakinan\nkonsumen\ntetap\n", encoding="utf-8")

    block = TextBlock(
        "sample.docx",
        "docx",
        "id",
        "Paragraf 1",
        "Keyakinan konsumen tetap tecermin dalam indeks.",
    )
    config = {"_template": {"generic_typo_use_stemming": False}}

    findings = run([block], config, str(wordlist))

    assert not any("tecermin" in f.issue.lower() for f in findings)


def test_generic_typo_accepts_common_indonesian_inflected_forms_from_base_wordlist(tmp_path):
    wordlist = tmp_path / "words.txt"
    wordlist.write_text("banding\nsebelum\njaga\nindeks\nkonsumen\n", encoding="utf-8")

    block = TextBlock(
        "sample.docx",
        "docx",
        "id",
        "Paragraf 1",
        "Indeks konsumen dibandingkan sebelumnya tetap terjaganya.",
    )
    config = {"_template": {"generic_typo_use_stemming": True}}

    findings = run([block], config, str(wordlist))
    issues = "\n".join(f.issue.lower() for f in findings)

    assert "dibandingkan" not in issues
    assert "sebelumnya" not in issues
    assert "terjaganya" not in issues


def test_generic_typo_still_flags_preferred_correction_even_with_stemming(tmp_path):
    wordlist = tmp_path / "words.txt"
    wordlist.write_text("tecermin\ncermin\nkeyakinan\nkonsumen\ntetap\n", encoding="utf-8")

    block = TextBlock(
        "sample.docx",
        "docx",
        "id",
        "Paragraf 1",
        "Keyakinan konsumen tetap tercermin dalam indeks.",
    )
    config = {
        "_template": {
            "generic_typo_use_stemming": True,
            "generic_typo_preferred_corrections": {"tercermin": "tecermin"},
        }
    }

    findings = run([block], config, str(wordlist))

    assert any("tercermin" in f.issue.lower() for f in findings)
    assert any("tecermin" in f.suggestion.lower() for f in findings)
