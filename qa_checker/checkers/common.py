from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, List, Tuple, Optional, Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from rapidfuzz import fuzz

from ..models import Finding, TextBlock
from ..utils import (
    contains_any,
    decimal_key,
    excerpt,
    extract_number_strings,
    extract_numbers,
    normalize_number,
    normalize_ws,
    split_sentences,
)

UP_WORDS_ID = ["meningkat", "lebih tinggi", "kenaikan", "naik", "bertambah"]
DOWN_WORDS_ID = ["menurun", "lebih rendah", "penurunan", "turun", "melemah"]
STABLE_WORDS_ID = ["stabil", "relatif stabil", "terjaga", "tetap kuat"]
UP_WORDS_EN = ["increased", "higher", "up from", "increase"]
DOWN_WORDS_EN = ["lower", "retreating", "down from", "decreased", "decline"]
STABLE_WORDS_EN = ["maintained", "stable", "remained"]


def load_terms(config_path: str | Path) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)



# -----------------------------------------------------------------------------
# Enhanced text-quality, typo, punctuation, capitalization, and terminology QA
# -----------------------------------------------------------------------------

_WORD_RE = re.compile(r"\b[\wÀ-ÿ]+(?:[-'][\wÀ-ÿ]+)?\b", flags=re.UNICODE)
URL_RE = re.compile(r"https?://\S+|www\.\S+", flags=re.IGNORECASE)

# Conservative typo dictionary. This intentionally focuses on common publication
# and central-bank statistical terms, so the checker is useful without creating
# too many false positives from names, cities, or technical abbreviations.
DEFAULT_COMMON_TYPOS_ID: Dict[str, str] = {
    "kyakinan": "keyakinan", "keyaknan": "keyakinan", "keyakina": "keyakinan",
    "ttap": "tetap", "tetaap": "tetap", "tetp": "tetap",
    "konsummen": "konsumen", "komsumen": "konsumen", "kosumen": "konsumen",
    "keyakinan konsummen": "keyakinan konsumen", "survey konsumen": "survei konsumen",
    "survei komsumen": "survei konsumen", "indek": "indeks", "indeksnya": "indeksnya",
    "ekspektasi konsummen": "ekspektasi konsumen", "ekpektasi": "ekspektasi",
    "ekspektas": "ekspektasi", "penghasillan": "penghasilan", "penghasilan saatni": "penghasilan saat ini",
    "lapangan kerjaa": "lapangan kerja", "ketersedian": "ketersediaan",
    "pembelian barang tahanlama": "pembelian barang tahan lama",
    "dibanding kan": "dibandingkan", "dibandingakan": "dibandingkan",
    "dibandingakn": "dibandingkan", "di bandingkan": "dibandingkan",
    "di banding": "dibanding", "lebih tingggi": "lebih tinggi", "lebihtinggi": "lebih tinggi",
    "lebih renda": "lebih rendah", "lebih rendahh": "lebih rendah",
    "tercatat sebsar": "tercatat sebesar", "sebsar": "sebesar", "sebesa r": "sebesar",
    "tecermin": "tecermin",  # accepted BI style; kept as no-op to prevent flagging
    "tercemin": "tecermin", "tercermin": "tecermin",
    "optimiss": "optimis", "optmis": "optimis", "pesimisx": "pesimis",
    "masing masing": "masing-masing", "antara lain": "antara lain",
}

DEFAULT_COMMON_TYPOS_EN: Dict[str, str] = {
    "consummer": "consumer", "consumersurvey": "consumer survey", "costumer": "consumer",
    "confidance": "confidence", "convidence": "confidence", "maintaned": "maintained",
    "maintainned": "maintained", "mantained": "maintained", "econommic": "economic",
    "econmic": "economic", "conditon": "condition", "conditionss": "conditions",
    "curent": "current", "expectationn": "expectation", "expectaion": "expectation",
    "previuos": "previous", "previos": "previous", "montly": "monthly",
    "increasd": "increased", "increaseed": "increased", "decreasd": "decreased",
    "retre ating": "retreating", "accesible": "accessible", "availabe": "available",
    "offical": "official", "indonesia bank": "Bank Indonesia",
}

ID_FUNCTION_WORDS = {
    "dan", "atau", "yang", "di", "ke", "dari", "pada", "dengan", "untuk", "dalam", "oleh",
    "ini", "itu", "bulan", "tahun", "sebesar", "lebih", "tinggi", "rendah", "tetap", "terjaga",
    "meningkat", "menurun", "dibandingkan", "sebelumnya", "sementara", "itu", "terutama",
    "seluruh", "sebagian", "besar", "kecil", "antara", "lain", "masing", "masing-masing",
}

EN_FUNCTION_WORDS = {
    "the", "and", "or", "of", "in", "on", "to", "from", "with", "by", "for", "a", "an",
    "this", "that", "was", "were", "is", "are", "remained", "maintained", "increased",
    "lower", "higher", "previous", "month", "meanwhile", "primarily", "supported",
}


def _canonical_terms_for_language(terms_config: dict, language: str) -> List[str]:
    if language == "id":
        terms = list(terms_config.get("id_terms", {}).keys())
    elif language == "en":
        terms = list(terms_config.get("en_terms", {}).keys())
    else:
        terms = []
    # Bank Indonesia is canonical in both languages.
    if "Bank Indonesia" not in terms:
        terms.append("Bank Indonesia")
    return terms


def _abbreviations_for_language(terms_config: dict, language: str) -> List[str]:
    key = "id_terms" if language == "id" else "en_terms" if language == "en" else None
    if not key:
        return []
    out: List[str] = []
    for aliases in terms_config.get(key, {}).values():
        for a in aliases:
            if a.isupper() and len(a) <= 6:
                out.append(a)
    return sorted(set(out), key=len, reverse=True)


def _find_case_insensitive_variant(text: str, canonical: str) -> bool:
    return canonical.lower() in text.lower() and canonical not in text


def _detect_technical_term_typos(text: str, canonical_terms: List[str]) -> List[Tuple[str, str]]:
    """Return [(suspect phrase, canonical)] for likely misspelled technical terms.

    We compare token n-grams to the official glossary. The threshold is high and
    terms shorter than two tokens are skipped, which avoids noisy generic spell
    checking while still catching cases such as "Indeks Keyakina Konsumen" or
    "Consumer Confidance Index".
    """
    findings: List[Tuple[str, str]] = []
    tokens = _WORD_RE.findall(text or "")
    lowered_tokens = [t.lower() for t in tokens]
    for canonical in canonical_terms:
        canon_tokens = _WORD_RE.findall(canonical)
        n = len(canon_tokens)
        if n < 2 or len(lowered_tokens) < n:
            continue
        canon_low = " ".join(t.lower() for t in canon_tokens)
        for i in range(0, len(tokens) - n + 1):
            phrase = " ".join(tokens[i:i+n])
            phrase_tokens = lowered_tokens[i:i+n]
            phrase_low = " ".join(phrase_tokens)
            if phrase_low == canon_low:
                continue
            # Avoid false positives where a normal phrase is close to a term
            # only because token_sort ignores missing/extra words, e.g.
            # "consumer confidence in" vs "Consumer Confidence Index" or
            # "ketersediaan lapangan kerja dan" vs "Indeks Ketersediaan ...".
            first_ok = fuzz.ratio(phrase_tokens[0], canon_tokens[0].lower()) >= 70
            last_ok = fuzz.ratio(phrase_tokens[-1], canon_tokens[-1].lower()) >= 70
            if not (first_ok and last_ok):
                continue
            # If a canonical token is substantial, the suspect token at the same
            # position must not be only a tiny preposition/article fragment.
            too_short = any(len(ct) >= 4 and len(pt) <= 2 for pt, ct in zip(phrase_tokens, [x.lower() for x in canon_tokens]))
            if too_short:
                continue
            score = fuzz.ratio(phrase_low, canon_low)
            if score >= 86:
                findings.append((phrase, canonical))
                break
    return findings


def _detect_common_typos(text: str, language: str, terms_config: dict) -> List[Tuple[str, str]]:
    typo_map = dict(DEFAULT_COMMON_TYPOS_ID if language == "id" else DEFAULT_COMMON_TYPOS_EN if language == "en" else {})
    typo_map.update(terms_config.get(f"common_typos_{language}", {}))
    hits: List[Tuple[str, str]] = []
    low = (text or "").lower()
    for wrong, correct in typo_map.items():
        if not wrong or wrong == correct:
            continue
        # Multiword phrase: substring with word-ish boundaries.
        pattern = rf"(?<!\w){re.escape(wrong.lower())}(?!\w)"
        if re.search(pattern, low):
            hits.append((wrong, correct))
    return hits




def _domain_lexicon_for_language(terms_config: dict, language: str) -> set[str]:
    """Small domain lexicon for conservative single-word typo detection.

    The checker is not intended to be a general Indonesian/English spellchecker.
    It focuses on words that commonly appear in BI statistical releases so it can
    catch edits such as "kyakinan" and "ttap" without flagging names/cities.
    """
    lex = set(ID_FUNCTION_WORDS if language == "id" else EN_FUNCTION_WORDS if language == "en" else set())
    key = "id_terms" if language == "id" else "en_terms" if language == "en" else None
    if key:
        for term, aliases in terms_config.get(key, {}).items():
            lex.update(w.lower() for w in _WORD_RE.findall(term) if len(w) >= 3)
            for alias in aliases:
                lex.update(w.lower() for w in _WORD_RE.findall(alias) if len(w) >= 3)
    typo_map = DEFAULT_COMMON_TYPOS_ID if language == "id" else DEFAULT_COMMON_TYPOS_EN if language == "en" else {}
    lex.update(v.lower() for v in typo_map.values() if isinstance(v, str))
    if language == "id":
        lex.update({
            "siaran", "pers", "survei", "konsumen", "bank", "indonesia", "maret", "april",
            "januari", "februari", "mei", "juni", "juli", "agustus", "september", "oktober",
            "november", "desember", "mengindikasikan", "kondisi", "ekonomi", "kuat", "optimis", "optimisme",
            "pesimis", "pesimisme", "tecermin", "indeks", "keyakinan", "ekspektasi", "penghasilan", "saat",
            "ketersediaan", "lapangan", "kerja", "pembelian", "barang", "tahan", "lama",
            "dipengaruhi", "ditopang", "terutama", "tercatat", "masing", "sebelumnya", "hasil",
            "lengkap", "dapat", "dilihat", "website", "responden", "kelompok", "pengeluaran",
            "usia", "spasial", "kota", "bulan", "depan", "tetap", "current", "durable", "goods",
        })
    elif language == "en":
        lex.update({
            "press", "release", "consumer", "survey", "confidence", "maintained", "solid", "bank",
            "indonesia", "march", "april", "economic", "conditions", "optimistic", "index", "current",
            "condition", "expectation", "income", "employment", "availability", "durable", "goods",
            "previous", "month", "information", "available", "official", "website", "conducted", "latest",
            "reflected", "primarily", "supported", "meanwhile", "remained", "lower", "higher",
        })
    return lex


def _detect_domain_word_typos(text: str, language: str, terms_config: dict) -> List[Tuple[str, str]]:
    lex = _domain_lexicon_for_language(terms_config, language)
    if not lex:
        return []
    findings: List[Tuple[str, str]] = []
    seen: set[str] = set()
    ignore = {
        "rp", "pdf", "docx", "xlsx", "www", "http", "https", "html", "grafik", "tabel",
        "jakarta", "bandung", "bodebek", "semarang", "surabaya", "medan", "makassar",
        "pontianak", "mataram", "banjarmasin", "lampung", "padang", "denpasar", "ambon",
    }
    for word in _WORD_RE.findall(text or ""):
        raw = word.strip()
        low = raw.lower()
        if low in seen or low in lex or low in ignore:
            continue
        seen.add(low)
        if len(low) < 4 or any(ch.isdigit() for ch in low) or raw.isupper():
            continue
        # Do not flag normal title-case unknown proper nouns unless they are very close to a domain word.
        best_word = ""
        best_score = 0
        for cand in lex:
            if abs(len(cand) - len(low)) > 2:
                continue
            # keep comparisons local enough to reduce false positives
            if cand[0] != low[0] and fuzz.ratio(low[:2], cand[:2]) < 50:
                continue
            score = fuzz.ratio(low, cand)
            if score > best_score:
                best_score = score
                best_word = cand
        # threshold catches kyakinan~keyakinan and ttap~tetap, while avoiding many unrelated words
        threshold = 84 if len(low) <= 5 else 87
        if best_word and best_score >= threshold:
            findings.append((raw, best_word))
    return findings


__all__ = [name for name in globals() if not name.startswith("__")]
