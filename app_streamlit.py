from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from qa_checker.pipeline import run_pipeline
from qa_checker.core.scoring import publication_status, summarize_findings

st.set_page_config(page_title="CAKRA", layout="wide")

st.title("CAKRA (Cek Akurasi, Konsistensi dan Relevansi datA)")

PROJECT_ROOT = Path(__file__).parent
TEMPLATE_DIR = PROJECT_ROOT / "templates"
LEXICONS_DIR = PROJECT_ROOT / "config" / "lexicons"
AVAILABLE_TEMPLATES = {
    "Survei Konsumen": "survei_konsumen",
    "General": "custom",
}

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Template Laporan")
    selected_template_label = st.selectbox(
        "Jenis laporan", list(AVAILABLE_TEMPLATES.keys()), index=0
    )
    document_type = AVAILABLE_TEMPLATES[selected_template_label]

    st.header("Upload File")

    # ── General mode: 1 file saja (Word) ──────────────────
    if document_type == "custom":
        st.info(
            "Mode General melakukan pengecekan **typo, kapital, spasi ganda, dan tanda baca**.\n\n"
        )
        single_file = st.file_uploader(
            "Dokumen (.docx)", type=["docx"]
        )
        wordlist_txt = None
        # Variables not used in custom mode
        id_docx = en_docx = pdf = xlsx = None

    # ── Standard mode: upload terpisah ──────────────────────────────────────
    else:
        single_file = wordlist_txt = None
        id_docx = st.file_uploader("Narasi Pers Indonesia (.docx)", type=["docx"])
        en_docx = st.file_uploader("Narasi Pers Inggris (.docx)", type=["docx"])
        pdf = st.file_uploader("Draft Publikasi (.pdf)", type=["pdf"])
        xlsx = st.file_uploader("Data Time Series (.xlsx)", type=["xlsx"])

    run = st.button("Jalankan QA", type="primary")

    # ── Tambah Kata ke Kamus ─────────────────────────────────────────────────
    st.markdown("---")
    st.header("📖 Kelola Kamus Kata")
    # st.caption(
    #     "Tambah kata baru ke kamus bawaan agar tidak lagi ditandai sebagai typo. "
    #     "Kata akan tersimpan permanen di file kamus."
    # )

    lang_option = st.selectbox(
        "Pilih kamus",
        ["Bahasa Indonesia", "Bahasa Inggris"],
        key="lang_for_word_add",
    )
    target_lexicon = (
        LEXICONS_DIR / "list_1.0.0.txt"
        if "Indonesia" in lang_option
        else LEXICONS_DIR / "list_en_1.0.0.txt"
    )

    new_words_input = st.text_area(
        "Kata yang ingin ditambahkan",
        placeholder="Satu kata per baris, contoh:\nBI\nbank sentral\n",
        height=120,
        key="new_words_textarea",
    )

    # Upload file berisi daftar kata
    word_file_upload = st.file_uploader(
        "Atau upload file .txt berisi daftar kata baru",
        type=["txt"],
        key="word_file_upload",
    )

    if st.button("💾 Simpan Kata ke Kamus", key="btn_add_words"):
        words_to_add: list[str] = []

        # Dari text area
        if new_words_input.strip():
            words_to_add.extend(
                w.strip().lower()
                for w in new_words_input.strip().splitlines()
                if w.strip()
            )

        # Dari file upload
        if word_file_upload is not None:
            raw_bytes = word_file_upload.getbuffer()
            try:
                file_lines = raw_bytes.decode("utf-8", errors="ignore").splitlines()
            except Exception:
                file_lines = []
            words_to_add.extend(
                w.strip().lower()
                for w in file_lines
                if w.strip() and not w.strip().startswith("#")
            )

        if not words_to_add:
            st.warning("Tidak ada kata yang dimasukkan.")
        elif not target_lexicon.exists():
            st.error(f"File kamus tidak ditemukan: {target_lexicon}")
        else:
            # Baca kata yang sudah ada
            existing_words: set[str] = set()
            try:
                with open(target_lexicon, "r", encoding="utf-8", errors="ignore") as f:
                    existing_words = {line.strip().lower() for line in f if line.strip()}
            except Exception as exc:
                st.error(f"Gagal membaca kamus: {exc}")
                st.stop()

            new_unique = [w for w in words_to_add if w not in existing_words]
            duplicates = [w for w in words_to_add if w in existing_words]

            if not new_unique:
                st.info(
                    f"Semua kata sudah ada di kamus: {', '.join(duplicates[:10])}"
                    + (" ..." if len(duplicates) > 10 else "")
                )
            else:
                try:
                    with open(target_lexicon, "a", encoding="utf-8") as f:
                        f.write("\n")
                        for w in new_unique:
                            f.write(w + "\n")

                    # Invalidate the LRU cache so the next QA run re-reads the file
                    try:
                        from qa_checker.checkers.generic_typo_checker import reload_wordlist
                        reload_wordlist(str(target_lexicon))
                    except Exception:
                        pass

                    success_msg = f"✅ {len(new_unique)} kata berhasil ditambahkan ke **{target_lexicon.name}**:\n"
                    success_msg += "\n".join(f"• `{w}`" for w in new_unique[:20])
                    if len(new_unique) > 20:
                        success_msg += f"\n... dan {len(new_unique) - 20} kata lainnya."
                    st.success(success_msg)

                    if duplicates:
                        st.info(
                            f"Kata yang sudah ada (dilewati): {', '.join(duplicates[:10])}"
                            + (" ..." if len(duplicates) > 10 else "")
                        )

                except Exception as exc:
                    st.error(f"Gagal menyimpan kata: {exc}")

    st.markdown("---")

    # Preview isi kamus (opsional)
    # with st.expander("👁️ Lihat isi kamus (100 kata terakhir)"):
    #     preview_lexicon = st.selectbox(
    #         "Kamus",
    #         ["Bahasa Indonesia", "Bahasa Inggris"],
    #         key="preview_lang",
    #     )
    #     preview_file = (
    #         LEXICONS_DIR / "list_1.0.0.txt"
    #         if preview_lexicon == "Bahasa Indonesia"
    #         else LEXICONS_DIR / "list_en_1.0.0.txt"
    #     )
    #     if preview_file.exists():
    #         try:
    #             with open(preview_file, "r", encoding="utf-8", errors="ignore") as f:
    #                 lines = [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]
    #             st.caption(f"Total: {len(lines)} kata")
    #             st.code("\n".join(lines[-100:]), language=None)
    #         except Exception as exc:
    #             st.error(f"Tidak bisa membaca kamus: {exc}")
    #     else:
    #         st.warning("File kamus tidak ditemukan.")


# ── Main QA run ──────────────────────────────────────────────────────────────
if run:
    # ── Validation ──────────────────────────────────────────────────────────
    if document_type == "custom":
        if not single_file:
            st.error("Upload satu file dokumen (.docx atau .pdf) sebelum menjalankan QA.")
            st.stop()
    else:
        if not id_docx and not en_docx:
            st.error(
                "Minimal upload salah satu narasi: Bahasa Indonesia atau "
                "Bahasa Inggris (.docx)."
            )
            st.stop()

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        input_dir = base / "input"
        output_dir = base / "output"
        input_dir.mkdir()
        output_dir.mkdir()

        def save_upload(upload, filename: str) -> str | None:
            if upload is None:
                return None
            path = input_dir / filename
            path.write_bytes(upload.getbuffer())
            return str(path)

        # Route single_file for custom mode ──────────────────────────────────
        if document_type == "custom" and single_file:
            suffix = Path(single_file.name).suffix.lower()
            if suffix == ".pdf":
                id_path = en_path = None
                pdf_path = save_upload(single_file, single_file.name)
            else:  # .docx
                id_path = save_upload(single_file, single_file.name)
                en_path = pdf_path = None
        else:
            id_path = save_upload(id_docx, id_docx.name) if id_docx else None
            en_path = save_upload(en_docx, en_docx.name) if en_docx else None
            pdf_path = save_upload(pdf, pdf.name) if pdf else None

        xlsx_path = save_upload(xlsx, xlsx.name) if xlsx else None
        wordlist_path = (
            save_upload(wordlist_txt, wordlist_txt.name) if wordlist_txt else None
        )

        config_path = PROJECT_ROOT / "config" / "terms.json"
        template_path = TEMPLATE_DIR / f"{document_type}.yaml"

        with st.spinner("Sedang melakukan pengecekan QA dokumen..."):
            result = run_pipeline(
                id_path,
                en_path,
                pdf_path,
                xlsx_path,
                str(config_path),
                str(output_dir),
                document_type=document_type,
                template_path=str(template_path),
                wordlist_path=wordlist_path,
            )

        summary = summarize_findings(result["findings"])

        c0, c1, c2, c3 = st.columns(4)
        c0.metric("Score", f"{summary['score']}/100")
        c1.metric("High", summary["HIGH"])
        c2.metric("Medium", summary["MEDIUM"])
        c3.metric("Low", summary["LOW"])

        status_text = publication_status(summary["score"], summary["HIGH"])
        if summary["HIGH"] > 0 or summary["score"] < 75:
            st.error(status_text)
        elif summary["score"] < 90:
            st.warning(status_text)
        else:
            st.success(status_text)

        rows = [f.to_dict() for f in result["findings"]]
        st.dataframe(rows, use_container_width=True, hide_index=True)

        st.download_button(
            "Download QA Report Excel",
            data=Path(result["xlsx_report"]).read_bytes(),
            file_name="qa_report.xlsx",
        )
        st.download_button(
            "Download QA Report HTML",
            data=Path(result["html_report"]).read_bytes(),
            file_name="qa_report.html",
        )
else:
    st.info("Pilih jenis laporan, upload file di sidebar, lalu klik Jalankan QA.")
