from pathlib import Path

from qa_checker.pipeline import run_pipeline


def test_custom_pdf_skips_hidden_noise_and_ocr_false_findings(tmp_path):
    pdf_path = Path('/mnt/data/DSta_PS01_Analisis Uang Primer April 2026.pdf')
    if not pdf_path.exists():
        return

    result = run_pipeline(
        id_docx=None,
        en_docx=None,
        pdf=str(pdf_path),
        xlsx=None,
        config_path='config/terms.json',
        output_dir=str(tmp_path),
        document_type='custom',
        template_path='templates/custom.yaml',
    )

    issues = [f.issue for f in result['findings']]
    evidence = [f.evidence for f in result['findings']]

    assert not result['findings']
    assert all('arz' not in x.lower() for x in issues + evidence)
