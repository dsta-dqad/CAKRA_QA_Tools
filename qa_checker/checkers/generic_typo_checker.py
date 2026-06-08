from __future__ import annotations

"""Generic typo checker based on external TXT wordlist(s).

Supports both Bahasa Indonesia and English in a single pass.
Accepts text blocks from Word (.docx) and PDF sources.

Wordlists loaded automatically (no user upload required):
  - config/lexicons/list_1.0.0.txt   → Bahasa Indonesia (KBBI)
  - config/lexicons/list_en_1.0.0.txt → English (en_US, from hunspell)

If the user uploads a custom .txt wordlist via the UI, it is merged on top
of the bundled wordlists so custom terms are always accepted.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from rapidfuzz import fuzz, process

from qa_checker.checkers.common import DEFAULT_COMMON_TYPOS_EN, DEFAULT_COMMON_TYPOS_ID

# Indonesian stemmer – strips imbuhan before dict lookup
try:
    from Sastrawi.Stemmer.StemmerFactory import StemmerFactory as _StemFactory
    _ID_STEMMER = _StemFactory().create_stemmer()
except ImportError:
    _ID_STEMMER = None

from qa_checker.models import Finding, TextBlock
from qa_checker.utils import excerpt

WORD_RE = re.compile(r"\b[\wÀ-ÿ]+(?:[-'][\wÀ-ÿ]+)?\b", flags=re.UNICODE)

# File types accepted by this checker
SUPPORTED_FILE_TYPES = {"docx", "pdf"}

DEFAULT_IGNORE_WORDS = {
    "rp", "pdf", "docx", "xlsx", "www", "http", "https", "html",
    "bi", "ikk", "ike", "iek", "cci", "ceci", "cei", "yoy", "mtm", "qtq",
    "etc", "vs", "ie", "eg",
    # Common 3-letter fragments that are NOT real words (OCR/extraction artifacts)
    "arz", "arz", "mrz", "znz", "xtx", "jrz",
}

# Minimum word length to check (words shorter than this are always skipped)
MIN_WORD_LENGTH = 4

# Bundled wordlist filenames (looked up relative to the project root)
_BUNDLED_ID_FILE = "list_1.0.0.txt"
_BUNDLED_EN_FILE = "list_en_1.0.0.txt"
_LEXICONS_SUBDIR = "config/lexicons"


# ── Wordlist loading ────────────────────────────────────────────────────────

def _normalise_word(value: str) -> str:
    return (value or "").strip().lower()


@lru_cache(maxsize=16)
def _load_single_wordlist(path_str: str) -> frozenset:
    """Load one TXT wordlist into a frozenset of normalised words."""
    path = Path(path_str)
    words: Set[str] = set()
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            item = _normalise_word(line)
            if not item or item.startswith("#"):
                continue
            words.add(item)
            for part in WORD_RE.findall(item):
                part = _normalise_word(part)
                if part and len(part) >= MIN_WORD_LENGTH:
                    words.add(part)
    return frozenset(words)


def reload_wordlist(path_str: str) -> None:
    """Invalidate the cache for a specific wordlist path so it is re-read on next use."""
    try:
        _load_single_wordlist.cache_clear()
    except Exception:
        pass


def _find_project_root(config: dict) -> Optional[Path]:
    """Resolve the project root from config metadata."""
    tpl_path = config.get("_template_path")
    if tpl_path:
        root = Path(tpl_path).resolve().parent.parent
        if root.exists():
            return root
    return None


def _bundled_wordlist_paths(config: dict) -> List[str]:
    """Return paths for bundled ID and EN wordlists that actually exist."""
    roots: List[Path] = []
    project_root = _find_project_root(config)
    if project_root:
        roots.append(project_root)
    roots.append(Path.cwd())

    found: List[str] = []
    for root in roots:
        for fname in (_BUNDLED_ID_FILE, _BUNDLED_EN_FILE):
            candidate = root / _LEXICONS_SUBDIR / fname
            if candidate.exists():
                found.append(str(candidate))
        if found:
            break  # found at this root — stop searching

    # Deduplicate while preserving order
    seen: Set[str] = set()
    result: List[str] = []
    for p in found:
        if p not in seen:
            seen.add(p)
            result.append(p)
    return result


def _resolve_custom_wordlist(config: dict, explicit_path: Optional[str]) -> Optional[str]:
    """Return the path of a user-supplied custom wordlist, if any."""
    if explicit_path:
        p = Path(explicit_path)
        return str(p) if p.exists() else None

    template = config.get("_template", {}) if isinstance(config, dict) else {}
    if isinstance(template, dict):
        custom = template.get("generic_typo_wordlist") or template.get("wordlist_path")
        if custom:
            # Only use the template path if it is NOT one of the bundled files
            # (they are loaded automatically via _bundled_wordlist_paths)
            if Path(custom).name not in (_BUNDLED_ID_FILE, _BUNDLED_EN_FILE):
                p = Path(custom)
                if p.exists():
                    return str(p)
    return None


def _build_combined_wordlist(
    config: dict,
    explicit_path: Optional[str],
) -> Tuple[frozenset, Tuple[str, ...]]:
    """Merge bundled wordlists + optional custom wordlist into one set."""
    paths = _bundled_wordlist_paths(config)
    custom = _resolve_custom_wordlist(config, explicit_path)
    if custom and custom not in paths:
        paths.append(custom)

    if not paths:
        return frozenset(), ()

    combined: Set[str] = set()
    for p in paths:
        combined.update(_load_single_wordlist(p))

    sorted_words = tuple(sorted(combined))
    return frozenset(combined), sorted_words


# ── Word-level helpers ──────────────────────────────────────────────────────



def _is_ocr_block(block: TextBlock) -> bool:
    return block.file_type == "pdf" and "OCR" in (block.location or "")


def _is_noise_block(block: TextBlock) -> bool:
    text = (block.text or "").strip()
    compact = re.sub(r"\s+", "", text)
    if not compact:
        return True
    if compact.lower() in DEFAULT_IGNORE_WORDS:
        return True
    if len(compact) <= 3 and (compact.isalpha() or compact.isdigit()):
        return True
    if re.fullmatch(r"[•·*\-–—_.,;:!?|/\\]+", compact):
        return True
    return False

def _should_skip_word(raw: str, low: str, ignore_words: Set[str]) -> bool:
    if not low:
        return True
    if low in ignore_words:
        return True
    # Skip short words – too many false positives for 3-char and under
    if len(low) < MIN_WORD_LENGTH:
        return True
    if any(ch.isdigit() for ch in raw):
        return True
    if raw.isupper() and len(raw) <= 8:
        return True
    if re.fullmatch(r"[ivxlcdm]+", low):
        return True
    # Skip words that look like extraction artifacts: all consonants, no vowel
    _VOWELS = set("aeiouàáâãäåæèéêëìíîïòóôõöùúûüāēīōū")
    if not any(c in _VOWELS for c in low):
        return True
    return False


def _candidate_choices(word: str, sorted_words: Sequence[str]) -> List[str]:
    first = word[:1]
    length = len(word)
    return [
        c for c in sorted_words
        if c.startswith(first) and abs(len(c) - length) <= 2 and " " not in c
    ]


def _nearest_suggestion(word: str, sorted_words: Sequence[str]) -> str:
    choices = _candidate_choices(word, sorted_words)
    if not choices:
        return ""
    match = process.extractOne(word, choices, scorer=fuzz.ratio)
    if not match:
        return ""
    suggestion, score, _ = match
    threshold = 86 if len(word) <= 6 else 88
    return suggestion if score >= threshold else ""


def _stem_id(word: str) -> str:
    if _ID_STEMMER is None:
        return word
    return _ID_STEMMER.stem(word)


def _simple_indonesian_base_forms(word: str) -> Set[str]:
    """Return conservative Indonesian base-form candidates for inflected words.

    Custom / Generic still uses the TXT dictionary as the source of truth, but
    Indonesian publication text often contains normal derived forms that are not
    listed one-by-one in the wordlist, for example ``dibandingkan`` while the
    list only contains ``banding``. This helper prevents those normal forms from
    becoming false typo findings. It is intentionally conservative and only
    accepts a word when one of the generated base candidates exists in the TXT
    wordlist. Explicit preferred corrections are checked before this helper, so
    special forms such as ``tercermin`` -> ``tecermin`` are still reported.
    """
    w = _normalise_word(word)
    if len(w) < MIN_WORD_LENGTH:
        return set()

    candidates: Set[str] = set()
    suffixes = ("kannya", "annya", "inya", "kan", "nya", "lah", "kah", "pun", "an", "ku", "mu", "i")
    prefixes = (
        "meng", "meny", "men", "mem", "me",
        "peng", "peny", "pen", "pem", "pe",
        "ber", "bel", "be", "per", "pel",
        "ter", "te", "di", "ke", "se",
    )

    def add(value: str) -> None:
        value = _normalise_word(value)
        if len(value) >= MIN_WORD_LENGTH and value != w:
            candidates.add(value)

    forms: Set[str] = {w}

    # Strip suffixes first and repeatedly once: sebelumnya -> sebelum,
    # dibandingkannya -> dibandingkan -> dibanding.
    for form in list(forms):
        for suf in suffixes:
            if form.endswith(suf) and len(form) > len(suf) + 2:
                stripped = form[:-len(suf)]
                add(stripped)
                forms.add(stripped)
                for suf2 in suffixes:
                    if stripped.endswith(suf2) and len(stripped) > len(suf2) + 2:
                        add(stripped[:-len(suf2)])
                        forms.add(stripped[:-len(suf2)])

    # Strip common prefixes, then strip suffixes from the prefix-stripped form.
    for form in list(forms):
        for pref in prefixes:
            if form.startswith(pref) and len(form) > len(pref) + 2:
                stem = form[len(pref):]
                add(stem)

                # Light meN-/peN- normalization for common assimilation cases.
                if pref in {"meng", "peng"}:
                    add("k" + stem)
                elif pref in {"men", "pen"}:
                    add("t" + stem)
                elif pref in {"mem", "pem"}:
                    add("p" + stem)
                elif pref in {"meny", "peny"}:
                    add("s" + stem)

                for suf in suffixes:
                    if stem.endswith(suf) and len(stem) > len(suf) + 2:
                        add(stem[:-len(suf)])

    return candidates


def _is_valid_inflected_word(word: str, valid_words: Set[str], use_stemming: bool) -> bool:
    """Return True when an Indonesian derived form has a valid dictionary base."""
    if not use_stemming:
        return False

    stem = _stem_id(word)
    if stem and stem != word and stem in valid_words:
        return True

    return any(candidate in valid_words for candidate in _simple_indonesian_base_forms(word))


def _word_level_preferred_corrections(config: dict) -> dict[str, str]:
    """Return explicit word corrections that must be flagged before wordlist lookup.

    This is intentionally checked before the normal wordlist/stemming logic.
    Some non-standard forms can be morphologically related to valid roots, but
    in Custom / Generic mode the TXT wordlist is the source of truth. Example:
    ``tercermin`` should still be flagged when the accepted form in the TXT
    list is ``tecermin``.
    """
    corrections: dict[str, str] = {}

    for source in (DEFAULT_COMMON_TYPOS_ID, DEFAULT_COMMON_TYPOS_EN):
        for wrong, right in source.items():
            wrong_norm = _normalise_word(wrong)
            right_norm = _normalise_word(right)
            if wrong_norm and right_norm and " " not in wrong_norm and wrong_norm != right_norm:
                corrections[wrong_norm] = right_norm

    template = config.get("_template", {}) if isinstance(config, dict) else {}
    if isinstance(template, dict):
        custom = template.get("generic_typo_preferred_corrections", {})
        if isinstance(custom, dict):
            for wrong, right in custom.items():
                wrong_norm = _normalise_word(str(wrong))
                right_norm = _normalise_word(str(right))
                if wrong_norm and right_norm and " " not in wrong_norm and wrong_norm != right_norm:
                    corrections[wrong_norm] = right_norm

    return corrections


# ── Public entry point ──────────────────────────────────────────────────────

def run(
    blocks: Iterable[TextBlock],
    config: dict,
    wordlist_path: Optional[str] = None,
) -> List[Finding]:
    """Check typos against the bundled ID + EN wordlists (plus any custom list).

    No user upload is required — the bundled wordlists are loaded automatically.
    """
    valid_words, sorted_words = _build_combined_wordlist(config, wordlist_path)

    if not valid_words:
        return [Finding(
            "HIGH",
            "Custom / Generic - Typo Wordlist",
            "wordlist",
            "Konfigurasi",
            "",
            "File kamus kata tidak ditemukan.",
            (
                "Pastikan file config/lexicons/list_1.0.0.txt dan/atau "
                "list_en_1.0.0.txt tersedia."
            ),
            status="FAIL",
        )]

    template = config.get("_template", {}) if isinstance(config, dict) else {}
    ignore_words = set(DEFAULT_IGNORE_WORDS)
    if isinstance(template, dict):
        ignore_words.update(
            _normalise_word(x)
            for x in template.get("generic_typo_ignore_words", [])
            if x
        )

    findings: List[Finding] = []
    seen: Set[Tuple[str, str, str]] = set()

    check_ocr = bool(template.get("generic_typo_check_ocr", False))
    use_stemming = bool(template.get("generic_typo_use_stemming", False))
    preferred_corrections = _word_level_preferred_corrections(config)

    for block in blocks:
        if block.file_type not in SUPPORTED_FILE_TYPES:
            continue
        if _is_noise_block(block):
            continue
        if _is_ocr_block(block) and not check_ocr:
            continue

        for raw in WORD_RE.findall(block.text or ""):
            low = _normalise_word(raw)
            if _should_skip_word(raw, low, ignore_words):
                continue

            preferred = preferred_corrections.get(low, "")
            if preferred:
                key = (block.file_name, block.location, low)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(Finding(
                    "MEDIUM",
                    "Custom / Generic - Typo Wordlist",
                    block.file_name,
                    block.location,
                    excerpt(block.text),
                    f"Kata '{raw}' tidak sesuai dengan bentuk baku di kamus.",
                    f"Gunakan bentuk baku: '{preferred}'.",
                    evidence=f"word={raw}; preferred={preferred}",
                    status="WARNING",
                ))
                continue

            if low in valid_words:
                continue

            # Optional Indonesian morphology check. This prevents valid derived
            # forms such as "dibandingkan" or "sebelumnya" from becoming false
            # typo findings when the TXT list contains only the base form.
            # Explicit preferred corrections above still take priority.
            if _is_valid_inflected_word(low, valid_words, use_stemming):
                continue

            key = (block.file_name, block.location, low)
            if key in seen:
                continue
            seen.add(key)

            suggestion = _nearest_suggestion(low, sorted_words)
            if suggestion:
                suggestion_text = (
                    f"Cek penulisan kata. Saran terdekat dari kamus: '{suggestion}'."
                )
            else:
                suggestion_text = (
                    "Cek penulisan kata atau tambahkan ke daftar pengecualian "
                    "jika kata tersebut merupakan istilah/nama resmi."
                )
            evidence = f"word={raw}"
            if suggestion:
                evidence += f"; suggestion={suggestion}"

            findings.append(Finding(
                "MEDIUM",
                "Custom / Generic - Typo Wordlist",
                block.file_name,
                block.location,
                excerpt(block.text),
                f"Kata '{raw}' tidak ditemukan pada kamus.",
                suggestion_text,
                evidence=evidence,
                status="WARNING",
            ))

    return findings
