# CAKRA

**CAKRA** adalah singkatan dari **Cek Akurasi, Konsistensi, dan Relevansi datA**. Project ini dibuat untuk membantu proses **Quality Assurance (QA) awal dokumen publikasi statistik** secara otomatis.

CAKRA bukan pengganti reviewer manusia. Sistem ini berfungsi sebagai alat bantu untuk menemukan potensi kesalahan lebih cepat, lebih rapi, dan lebih konsisten sebelum dokumen masuk ke tahap review manual.

---

## 1. Gambaran Singkat

CAKRA dapat digunakan untuk mengecek beberapa aspek dokumen publikasi, seperti:

| Area Pengecekan | Contoh yang Dicek |
|---|---|
| Typo dan ejaan | Kata tidak ada di kamus, salah ketik, istilah tidak baku |
| Kapitalisasi | Huruf kapital yang tidak sesuai konteks |
| Spasi dan tanda baca | Spasi ganda, tanda baca berulang, format kalimat kurang rapi |
| Konsistensi istilah | Perbedaan penulisan istilah resmi Indonesia dan Inggris |
| Konsistensi angka | Angka di narasi dibandingkan dengan PDF atau Excel sumber |
| Arah narasi | Narasi naik/turun/stabil dibandingkan dengan angka yang ditemukan |
| Keselarasan bilingual | Perbandingan narasi Bahasa Indonesia dan Bahasa Inggris |

Output utama CAKRA adalah laporan QA dalam bentuk:

- `qa_report.xlsx`
- `qa_report.html`

---

## 2. Mode Pengecekan

Saat ini CAKRA memiliki dua mode utama.

### 2.1 Mode Survei Konsumen

Mode ini digunakan untuk dokumen **Survei Konsumen**.

File yang dapat digunakan:

| File | Format | Keterangan |
|---|---|---|
| Narasi Bahasa Indonesia | `.docx` | Dokumen narasi Indonesia |
| Narasi Bahasa Inggris | `.docx` | Dokumen narasi Inggris |
| Draft publikasi | `.pdf` | Dokumen publikasi final/draft |
| Data time series | `.xlsx` | Sumber data pembanding |

Pengecekan yang aktif pada mode ini antara lain:

- kualitas teks;
- konsistensi istilah;
- arah narasi naik/turun/stabil;
- angka narasi terhadap sumber data;
- angka PDF terhadap Excel;
- keselarasan Indonesia dan Inggris;
- OCR PDF jika diaktifkan.

Konfigurasi mode ini ada di:

```text
templates/survei_konsumen.yaml
```

---

### 2.2 Mode General / Custom

Mode ini digunakan untuk pengecekan dokumen umum.

Fokus utama mode ini adalah:

- typo berbasis kamus `.txt`;
- kapitalisasi;
- spasi ganda;
- tanda baca.

File yang digunakan:

| File | Format | Keterangan |
|---|---|---|
| Dokumen utama | `.docx` | Dokumen yang ingin dicek |

Kamus bawaan ada di:

```text
config/lexicons/list_1.0.0.txt
config/lexicons/list_en_1.0.0.txt
```

Konfigurasi mode ini ada di:

```text
templates/custom.yaml
```

Catatan: PDF pada mode General/Custom dapat dibaca, tetapi pengecekan PDF berbasis OCR dinonaktifkan secara default untuk mengurangi false positive akibat teks PDF yang tidak terbaca sempurna.

---

## 3. Struktur Folder Project

Struktur utama project:

```text
cakra/
├── app_streamlit.py
├── main.py
├── requirements.txt
├── pyproject.toml
├── README.md
│
├── config/
│   ├── terms.json
│   └── lexicons/
│       ├── list_1.0.0.txt
│       └── list_en_1.0.0.txt
│
├── templates/
│   ├── survei_konsumen.yaml
│   └── custom.yaml
│
├── qa_checker/
│   ├── pipeline.py
│   ├── report.py
│   ├── models.py
│   │
│   ├── core/
│   │   ├── pipeline.py
│   │   ├── config_loader.py
│   │   └── scoring.py
│   │
│   ├── extractors/
│   │   └── document_extractors.py
│   │
│   ├── checkers/
│   │   ├── text_quality_checker.py
│   │   ├── terminology_checker.py
│   │   ├── logic_checker.py
│   │   ├── number_consistency_checker.py
│   │   ├── bilingual_checker.py
│   │   ├── generic_typo_checker.py
│   │   └── generic_format_checker.py
│   │
│   ├── adapters/
│   │   ├── registry.py
│   │   ├── generic_excel_adapter.py
│   │   └── survei_konsumen_adapter.py
│   │
│   └── utils/
│
└── tests/
```

---

## 4. Instalasi

### 4.1 Persyaratan

Pastikan sudah terpasang:

- Python 3.10 atau lebih baru;
- pip;
- virtual environment, disarankan;
- Tesseract OCR, opsional jika ingin membaca PDF hasil scan.

---

### 4.2 Install di Windows

Buka terminal atau PowerShell di folder project, lalu jalankan:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

---

### 4.3 Install di Mac/Linux

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 5. Cara Menjalankan Aplikasi Streamlit

Jalankan perintah berikut dari folder utama project:

```bash
streamlit run app_streamlit.py
```

Atau:

```bash
python -m streamlit run app_streamlit.py
```

Setelah itu, browser akan membuka halaman aplikasi CAKRA.

---

## 6. Cara Menggunakan dari UI

### 6.1 Mode Survei Konsumen

Langkah penggunaan:

1. Buka aplikasi dengan Streamlit.
2. Pada sidebar, pilih jenis laporan **Survei Konsumen**.
3. Upload file yang tersedia:
   - Narasi Pers Indonesia `.docx`;
   - Narasi Pers Inggris `.docx`;
   - Draft Publikasi `.pdf`;
   - Data Time Series `.xlsx`.
4. Klik tombol **Jalankan QA**.
5. Lihat hasil ringkasan score dan daftar temuan.
6. Download laporan dalam format Excel atau HTML.

Minimal file yang diperlukan adalah salah satu narasi `.docx`, baik Indonesia maupun Inggris.

---

### 6.2 Mode General

Langkah penggunaan:

1. Buka aplikasi dengan Streamlit.
2. Pada sidebar, pilih jenis laporan **General**.
3. Upload satu dokumen `.docx`.
4. Klik tombol **Jalankan QA**.
5. Lihat daftar temuan typo, kapitalisasi, spasi, dan tanda baca.
6. Download laporan hasil QA.

Mode General cocok digunakan ketika hanya ingin mengecek kualitas teks dasar tanpa membandingkan dengan Excel atau PDF lain.

---

## 7. Mengelola Kamus Kata

Pada sidebar aplikasi terdapat bagian **Kelola Kamus Kata**.

Fitur ini digunakan untuk menambahkan kata baru ke kamus agar tidak lagi dianggap sebagai typo.

Contoh kata yang dapat ditambahkan:

```text
Bank Indonesia
BI
IKK
IKE
IEK
tecermin
```

Cara menambahkan kata:

1. Pilih kamus Bahasa Indonesia atau Bahasa Inggris.
2. Masukkan kata pada text area, satu kata per baris.
3. Atau upload file `.txt` berisi daftar kata.
4. Klik **Simpan Kata ke Kamus**.

File kamus yang digunakan:

```text
config/lexicons/list_1.0.0.txt
config/lexicons/list_en_1.0.0.txt
```

---

## 8. Cara Menjalankan lewat Command Line

Selain lewat UI Streamlit, CAKRA juga dapat dijalankan melalui terminal.

Contoh untuk mode Survei Konsumen:

```bash
python main.py \
  --document-type survei_konsumen \
  --id-docx "input/Narasi SK April 2026.docx" \
  --en-docx "input/Narasi SK April 2026 English.docx" \
  --pdf "input/SK April 2026.pdf" \
  --xlsx "input/Data SK April 2026.xlsx" \
  --out "output"
```

Contoh untuk mode General/Custom:

```bash
python main.py \
  --document-type custom \
  --template "templates/custom.yaml" \
  --id-docx "input/Dokumen.docx" \
  --out "output"
```

Jika ingin menggunakan kamus tambahan:

```bash
python main.py \
  --document-type custom \
  --template "templates/custom.yaml" \
  --id-docx "input/Dokumen.docx" \
  --wordlist "input/kamus_tambahan.txt" \
  --out "output"
```

---

## 9. Output Laporan

Setelah pengecekan selesai, sistem menghasilkan dua file:

```text
output/qa_report.xlsx
output/qa_report.html
```

### 9.1 Isi `qa_report.xlsx`

File Excel memiliki beberapa sheet:

| Sheet | Isi |
|---|---|
| Summary | Ringkasan score, status, dan jumlah temuan |
| Findings | Detail seluruh temuan QA |
| Extracted_Text | Teks hasil ekstraksi dari dokumen |

Kolom penting pada sheet `Findings`:

| Kolom | Keterangan |
|---|---|
| Severity | Tingkat risiko temuan |
| Status | Status temuan |
| Category | Jenis pengecekan |
| File | Nama file sumber |
| Location | Lokasi temuan dalam dokumen |
| Text Excerpt | Potongan teks yang bermasalah |
| Issue | Penjelasan masalah |
| Suggestion | Saran perbaikan |
| Evidence | Bukti pendukung jika tersedia |

---

## 10. Scoring dan Status QA

CAKRA menggunakan skor awal `100`. Setiap temuan akan mengurangi skor berdasarkan tingkat severity.

| Severity | Penalti | Contoh Umum |
|---|---:|---|
| HIGH | 20 | Perbedaan angka penting, arah narasi tidak sesuai data |
| MEDIUM | 8 | Istilah kurang konsisten, format penting kurang sesuai |
| LOW | 2 | Typo ringan, spasi, tanda baca, minor formatting |

Status QA dihitung berdasarkan score dan jumlah temuan HIGH.

| Kondisi | Status |
|---|---|
| Ada temuan HIGH atau score < 75 | Belum lolos QA - perlu revisi mayor |
| Score 75 sampai < 90 | Belum lolos QA - perlu revisi terbatas |
| Score 90 sampai < 100 | Lolos QA dengan minor edit |
| Score 100 | Lolos QA |

Logika scoring ada di:

```text
qa_checker/core/scoring.py
```

---

## 11. Alur Kerja Sistem

Secara sederhana, alur kerja CAKRA adalah:

```text
Upload file
   ↓
Baca template sesuai jenis dokumen
   ↓
Ekstraksi teks dari DOCX, PDF, dan XLSX
   ↓
Jalankan checker sesuai rules di template
   ↓
Kumpulkan semua temuan
   ↓
Hitung score dan status QA
   ↓
Generate report Excel dan HTML
```

File utama pengatur alur pipeline:

```text
qa_checker/core/pipeline.py
```

---

## 12. Konfigurasi Template

Setiap jenis dokumen memiliki template sendiri di folder:

```text
templates/
```

Contoh isi rule pada template:

```yaml
rules:
  validate_text_quality: true
  validate_terminology: true
  validate_direction: true
  validate_data_vs_excel: true
  validate_pdf_vs_excel: true
  validate_bilingual: true
```

Jika ingin menonaktifkan pengecekan tertentu, ubah nilainya menjadi `false`.

Contoh:

```yaml
rules:
  validate_direction: false
```

Dengan konfigurasi tersebut, pengecekan arah narasi naik/turun/stabil tidak dijalankan.

---

## 13. Cara Menambah Jenis Dokumen Baru

Untuk developer, cara paling aman menambah jenis dokumen baru adalah membuat template baru tanpa mengubah logic lama.

Misalnya ingin menambah jenis dokumen `survei_penjualan_eceran`.

### 13.1 Buat Template Baru

Buat file:

```text
templates/survei_penjualan_eceran.yaml
```

Contoh isi awal:

```yaml
document_type: survei_penjualan_eceran
display_name: Survei Penjualan Eceran
version: 1

source_of_truth:
  primary: excel

indicators:
  - code: IPR
    name_id: Indeks Penjualan Riil
    name_en: Real Sales Index
    alias_id:
      - IPR
      - Indeks Penjualan Riil
    alias_en:
      - RSI
      - Real Sales Index

rules:
  validate_text_quality: true
  validate_terminology: true
  validate_direction: true
  validate_data_vs_excel: true
  validate_pdf_vs_excel: true
  validate_bilingual: true
```

---

### 13.2 Daftarkan di UI Streamlit

Buka file:

```text
app_streamlit.py
```

Cari bagian:

```python
AVAILABLE_TEMPLATES = {
    "Survei Konsumen": "survei_konsumen",
    "General": "custom",
}
```

Tambahkan jenis dokumen baru:

```python
AVAILABLE_TEMPLATES = {
    "Survei Konsumen": "survei_konsumen",
    "Survei Penjualan Eceran": "survei_penjualan_eceran",
    "General": "custom",
}
```

---

### 13.3 Tambahkan Adapter Jika Struktur Excel Berbeda

Jika struktur Excel dokumen baru berbeda jauh, buat adapter baru di folder:

```text
qa_checker/adapters/
```

Lalu daftarkan di:

```text
qa_checker/adapters/registry.py
```

Contoh:

```python
from .survei_penjualan_eceran_adapter import SurveiPenjualanEceranAdapter


def get_adapter(document_type: str):
    adapters = {
        "survei_konsumen": SurveiKonsumenAdapter,
        "survei_penjualan_eceran": SurveiPenjualanEceranAdapter,
        "custom": GenericExcelAdapter,
    }
    return adapters.get(document_type, GenericExcelAdapter)()
```

---

## 14. Cara Menambah Checker Baru

Checker adalah modul pengecekan. Semua checker berada di folder:

```text
qa_checker/checkers/
```

Langkah umum menambah checker baru:

1. Buat file checker baru, misalnya:

```text
qa_checker/checkers/new_checker.py
```

2. Buat fungsi `run()` yang menerima `TextBlock` dan `config`.

Contoh sederhana:

```python
from qa_checker.models import Finding, TextBlock


def run(blocks: list[TextBlock], config: dict) -> list[Finding]:
    findings = []

    for block in blocks:
        if "contoh salah" in block.text.lower():
            findings.append(
                Finding(
                    severity="LOW",
                    category="Contoh Checker",
                    file_name=block.file_name,
                    location=block.location,
                    text_excerpt=block.text[:200],
                    issue="Terdapat frasa yang perlu dicek ulang.",
                    suggestion="Periksa dan sesuaikan frasa tersebut.",
                )
            )

    return findings
```

3. Panggil checker tersebut di:

```text
qa_checker/core/pipeline.py
```

4. Tambahkan rule baru di template YAML agar checker bisa dinyalakan atau dimatikan.

Contoh:

```yaml
rules:
  validate_new_checker: true
```

---

## 15. File Penting untuk Developer

| File | Fungsi |
|---|---|
| `app_streamlit.py` | Tampilan aplikasi Streamlit |
| `main.py` | Entry point command line |
| `qa_checker/core/pipeline.py` | Alur utama proses QA |
| `qa_checker/pipeline.py` | Wrapper agar kompatibel dengan pemanggilan lama |
| `qa_checker/core/config_loader.py` | Membaca `terms.json` dan template YAML |
| `qa_checker/core/scoring.py` | Perhitungan score dan status QA |
| `qa_checker/report.py` | Export laporan Excel dan HTML |
| `qa_checker/models.py` | Struktur data `TextBlock` dan `Finding` |
| `qa_checker/extractors/document_extractors.py` | Ekstraksi DOCX, PDF, XLSX |
| `qa_checker/checkers/` | Kumpulan logic pengecekan |
| `qa_checker/adapters/` | Adapter untuk membaca struktur data tertentu |
| `templates/` | Konfigurasi jenis dokumen |
| `config/terms.json` | Kamus istilah dan mapping bilingual |
| `config/lexicons/` | Kamus typo Bahasa Indonesia dan Inggris |
| `tests/` | Unit test project |

---

## 16. Menjalankan Test

Untuk memastikan program tetap berjalan setelah ada perubahan, jalankan:

```bash
pytest
```

Jika ingin menjalankan satu file test tertentu:

```bash
pytest tests/test_generic_typo_checker.py
```

Jika ada error import, pastikan menjalankan perintah dari folder utama project.

---

## 17. Troubleshooting

### 17.1 `ModuleNotFoundError`

Penyebab umum:

- menjalankan script bukan dari folder utama project;
- virtual environment belum aktif;
- dependency belum terinstall.

Solusi:

```bash
pip install -r requirements.txt
python -m streamlit run app_streamlit.py
```

---

### 17.2 File PDF Tidak Terbaca Sempurna

Beberapa PDF sulit dibaca karena:

- PDF berupa hasil scan;
- teks berada dalam bentuk gambar;
- struktur PDF tidak rapi;
- hasil OCR menghasilkan potongan kata yang salah.

Solusi yang dapat dicoba:

- gunakan file Word atau Excel sebagai sumber utama jika tersedia;
- aktifkan OCR hanya jika benar-benar diperlukan;
- cek sheet `Extracted_Text` untuk melihat teks apa yang berhasil dibaca sistem.

---

### 17.3 Kata Benar Terdeteksi Typo

Penyebab umum:

- kata belum ada di kamus;
- istilah merupakan singkatan khusus;
- nama lembaga atau istilah teknis belum masuk daftar ignore.

Solusi:

- tambahkan kata ke kamus melalui sidebar aplikasi;
- atau edit langsung file kamus di `config/lexicons/`;
- atau tambahkan kata ke `generic_typo_ignore_words` pada `templates/custom.yaml`.

---

### 17.4 Hasil Terlalu Banyak False Positive

Solusi:

- cek kembali template YAML;
- nonaktifkan checker yang belum sesuai;
- tambahkan istilah resmi ke `config/terms.json`;
- tambahkan kata teknis ke kamus;
- cek hasil ekstraksi di sheet `Extracted_Text`.

---

## 18. Batasan Sistem

CAKRA masih memiliki beberapa batasan:

1. Sistem tidak menggantikan keputusan reviewer manusia.
2. PDF hasil scan atau PDF dengan layout kompleks dapat sulit dibaca secara sempurna.
3. Pengecekan typo berbasis kamus dapat menghasilkan false positive jika kamus belum lengkap.
4. Pengecekan arah narasi bergantung pada angka dan konteks yang berhasil diekstrak.
5. Struktur Excel yang berbeda memerlukan template atau adapter tambahan.

---

## 19. Rekomendasi Pengembangan Lanjutan

Beberapa pengembangan yang dapat dilakukan berikutnya:

1. Menambah template untuk jenis publikasi statistik lain.
2. Menambah adapter khusus untuk format Excel yang berbeda.
3. Meningkatkan kualitas ekstraksi PDF dan OCR.
4. Menambahkan validasi grafik terhadap data sumber.
5. Menambahkan halaman manajemen konfigurasi langsung di UI.
6. Menambahkan export report dalam format PDF.
7. Menambahkan log riwayat pengecekan per dokumen.

---

## 20. Catatan Penggunaan

Gunakan CAKRA sebagai alat bantu pengecekan awal. Temuan yang dihasilkan perlu tetap divalidasi oleh PIC atau reviewer karena beberapa temuan dapat bersifat indikatif, terutama untuk dokumen dengan struktur kompleks atau teks hasil ekstraksi PDF yang kurang rapi.