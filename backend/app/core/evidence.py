"""
Evidence utilities shared by the analysis, answer and verification steps.

Everything here works on the text of retrieved chunks, so any statistic the
system reports can be traced back to a passage in the corpus.
"""

import re
import unicodedata
from typing import Any, Dict, Iterable, List, Tuple

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_DASHES[ord("·")] = "."  # Lancet-style middle-dot decimal point


def normalize_text(text: str) -> str:
    """NFKC-normalise PDF text (ligatures, thin spaces), unify dashes and whitespace."""
    text = unicodedata.normalize("NFKC", text or "").translate(_DASHES)
    return re.sub(r"\s+", " ", text).strip()


# --- Statistic extraction -------------------------------------------------

_NUM = r"(\d+(?:\.\d+)?)"
_HR_RE = re.compile(r"\b(?:hazard ratio|HR)\b[\s,:;(]*(?:was|of)?\s*" + r"(\d+\.\d+)", re.I)
_CI_RE = re.compile(
    r"\b95\s*%\s*(?:CI|confidence interval)\b[\s,:;]*" + _NUM + r"\s*(?:to|-)\s*" + _NUM, re.I
)
_P_RE = re.compile(r"(?<![A-Za-z])P\s*([<>=≤≥])\s*(0?\.\d+)", re.I)


def _context(text: str, start: int, end: int, width: int = 120) -> str:
    left = max(0, start - width)
    right = min(len(text), end + width)
    snippet = text[left:right].strip()
    return ("..." if left > 0 else "") + snippet + ("..." if right < len(text) else "")


def extract_statistics(text: str, limit: int = 8) -> List[Dict[str, str]]:
    """Pull hazard ratios, 95% CIs and P values from a chunk, each with its surrounding text."""
    norm = normalize_text(text)
    found: List[Dict[str, str]] = []
    seen = set()

    def add(kind: str, value: str, m: re.Match) -> None:
        key = (kind, value)
        if key in seen:
            return
        seen.add(key)
        found.append({
            "type": kind, "value": value, "context": _context(norm, m.start(), m.end()), "_pos": m.start()
        })

    for m in _HR_RE.finditer(norm):
        add("Hazard Ratio", m.group(1), m)
    for m in _CI_RE.finditer(norm):
        add("95% CI", f"{m.group(1)} to {m.group(2)}", m)
    for m in _P_RE.finditer(norm):
        add("P value", f"P {m.group(1)} {m.group(2)}", m)

    # Keep document order so a value reads next to its neighbours.
    found.sort(key=lambda s: s.pop("_pos"))
    return found[:limit]


# --- Claim verification ---------------------------------------------------

# Percentages (26%, 6.6%), decimals (0.74) and whole numbers of two or more digits
# (882, 1,648). Single digits are skipped (list markers, "4 drugs"), as are years
# and page numbers.
_CLAIM_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?\s?%|\d+\.\d+|\d{2,})(?![\d,]\d)")
_SKIP_CLAIMS = {"95%"}  # the "95% CI" label itself
_PAGE_BEFORE = re.compile(r"(?:\bpages?|\bpp?\.)\s*$", re.I)


def _canonical(num: str) -> str:
    """'7.0%' -> '7', '0.50' -> '0.5', '1,648' -> '1648' (for comparing values)."""
    n = num.rstrip("%").replace(",", "").replace(" ", "")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def extract_numeric_claims(answer: str, question: str = "") -> List[str]:
    """Numbers in an answer that must be backed by a source.

    Numbers that also appear in the question (e.g. the "7%" in "below 7%") are
    restatements, not claims, and are skipped.
    """
    text = normalize_text(answer)
    asked = {_canonical(m.group(1)) for m in _CLAIM_RE.finditer(normalize_text(question))}
    claims: List[str] = []
    seen = set()
    for m in _CLAIM_RE.finditer(text):
        raw = m.group(1).replace(" ", "")
        canon = _canonical(raw)
        if raw in _SKIP_CLAIMS or canon in seen or canon in asked:
            continue
        if "." not in raw and "%" not in raw:
            value = int(raw.replace(",", ""))
            if 1900 <= value <= 2100 or _PAGE_BEFORE.search(text[:m.start()]):
                continue
        seen.add(canon)
        claims.append(raw)
    return claims


_CITE_RE = re.compile(r"\[S(\d+)\]")
# One bracket holding several sources, possibly mixed with Calc or written as a range:
# [S1, S3], [S1; 3], [S1, Calc], 【Calc, S2】, [S1-S3], [S2–4]
_SOURCE_TOKEN = r"S?\d+(?:\s*[-–]\s*S?\d+)?"
_ANY_CITE_RE = re.compile(
    rf"[\[【]\s*((?:S\d+(?:\s*[-–]\s*S?\d+)?|Calc)(?:\s*[,;]\s*(?:{_SOURCE_TOKEN}|Calc))*)\s*[\]】]", re.I
)
# A range wider than this is more likely a typo than a real citation; it is left unexpanded.
_MAX_CITE_RANGE = 10


def _expand_source_token(tok: str) -> List[str]:
    """'S3' -> ['S3']; 'S1-S3' or 'S1–3' -> ['S1', 'S2', 'S3']."""
    nums = [int(n) for n in re.findall(r"\d+", tok)]
    if len(nums) == 2 and nums[0] <= nums[1] and nums[1] - nums[0] < _MAX_CITE_RANGE:
        return [f"S{n}" for n in range(nums[0], nums[1] + 1)]
    return [f"S{n}" for n in nums]


def normalize_citations(answer: str) -> str:
    """Rewrite citation variants models produce as one bracket per source.

    【S3】, [S1, S3], [S1; 3], [S1, Calc] and ranges such as [S1-S3] become [S1][S3], [S1][Calc],
    [S1][S2][S3] and so on, so every source is recognised by the verifier.
    """
    def fix(m: re.Match) -> str:
        out = []
        for tok in re.split(r"\s*[,;]\s*", m.group(1).strip()):
            if tok.lower() == "calc":
                out.append("[Calc]")
            else:
                out.extend(f"[{s}]" for s in _expand_source_token(tok))
        return "".join(out)
    return _ANY_CITE_RE.sub(fix, answer)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z*#(\[])")


def citation_segments(answer: str) -> List[Tuple[str, List[int]]]:
    """Split an answer into sentences paired with the [S#] sources they cite.

    A sentence without its own citation takes the next citation on the same line,
    since several sentences often share one citation at the end. A citation that
    follows the full stop ("... 0.95). [S2]") belongs to the sentence before it.
    """
    segments: List[Tuple[str, List[int]]] = []
    for line in answer.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = _SENTENCE_SPLIT.split(line)
        merged: List[str] = []
        for p in parts:
            if merged and _CITE_RE.match(p):
                # Leading "[S2] ..." after a split: move the citations to the previous sentence.
                lead = re.match(r"(?:\s*\[S\d+\])+", p).group(0)
                merged[-1] += " " + lead.strip()
                p = p[len(lead):].strip()
                if not p:
                    continue
            merged.append(p)
        cites = [[int(n) for n in _CITE_RE.findall(p)] for p in merged]
        inherited: List[int] = []
        for i in range(len(merged) - 1, -1, -1):
            if cites[i]:
                inherited = cites[i]
            else:
                cites[i] = list(inherited)
        segments.extend(zip(merged, cites))
    return segments


def _number_pattern(claim: str) -> re.Pattern:
    """Match the claim's value in source text, allowing equivalent spellings:
    '0.74' / '.74', '7' / '7.0', '1648' / '1,648'."""
    int_part, _, frac = _canonical(claim).partition(".")
    if int_part in ("", "0"):
        body, before = r"0?", r"(?<![\d.])"  # "0.95" in "0.58,0.95" is fine
    else:
        body = r",?".join(re.escape(d) for d in int_part)
        before = r"(?<![\d.])(?<!\d,)"  # but "262" must not match inside "1,262"
    body += (r"\." + re.escape(frac) + r"0*") if frac else r"(?:\.0+)?"
    return re.compile(before + body + r"(?!\d)(?!\.\d)(?!,\d)")


# --- Statistic groups: an estimate with its confidence interval ---------------

# "0.74 (0.58 to 0.95)", "0.74 (95% CI, 0.58-0.95)", "0.74; 95% CI 0.58 to 0.95".
# Decimals only, so percentages such as "26% (5%-42%)" are not treated as a group.
_DEC = r"(\d*\.\d+)"
_GROUP_RE = re.compile(
    _DEC + r"\s*(?:\(|;|,)\s*(?:95\s*%\s*(?:CI|confidence interval)\s*(?:\[CI\])?\s*[,:]?\s*)?"
    + _DEC + r"\s*(?:to|-)\s*" + _DEC + r"\s*\)?"
)


def extract_stat_groups(answer: str) -> List[Tuple[str, str, str]]:
    """(estimate, ci_low, ci_high) triples written in an answer."""
    groups = []
    for m in _GROUP_RE.finditer(normalize_text(answer)):
        est, lo, hi = m.groups()
        try:
            if not float(lo) <= float(hi):
                continue
        except ValueError:
            continue
        if (est, lo, hi) not in groups:
            groups.append((est, lo, hi))
    return groups


def find_group_source(group: Tuple[str, str, str], chunks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """First chunk where the estimate is followed, within one statement, by exactly this CI.

    Catches answers that pair a real estimate with a real interval from a different outcome,
    e.g. "HR 0.74 (0.51 to 1.08)" when 0.74 belongs to the primary outcome and 0.51-1.08
    to nonfatal MI. Each number alone would pass the per-number check.
    """
    est, lo, hi = (_number_pattern(n).pattern for n in group)
    # Between estimate and CI: no other number, except the "95%" label ("0.74; 95% CI, 0.51 to 1.08").
    # Manuscript PDFs carry line numbers that land inside a CI ("0.73- 78 0.95"); allow one such integer.
    pattern = re.compile(est + r"(?:[^0-9]|95\s*%){0,50}?" + lo + r"\s*(?:to|-|,)\s*(?:\d{1,3}\s+)?" + hi, re.I)
    for c in chunks:
        if pattern.search(normalize_text(c.get("text", ""))):
            return c
    return {}


def find_claim_source(claim: str, chunks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Return the first chunk whose text contains the number, or {} if none does."""
    pattern = _number_pattern(claim)
    for c in chunks:
        if pattern.search(normalize_text(c.get("text", ""))):
            return c
    return {}


# --- Sentence selection for extractive answers ----------------------------

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-]+")
_STOP = {
    "the", "and", "for", "with", "what", "were", "was", "did", "does", "how", "which", "that",
    "this", "are", "from", "into", "than", "have", "has", "had", "patients", "type", "diabetes",
    "trial", "study", "in", "of", "to", "a", "an", "on", "is", "it", "by", "or", "be", "as", "at",
}


def query_terms(question: str) -> set:
    return {w for w in _WORD_RE.findall(question.lower()) if w not in _STOP and len(w) > 2}


# Running page headers/footers that PDF extraction glues onto sentences,
# e.g. "n engl j med 375;19 nejm.org November 10, 2016 1843".
_PAGE_FURNITURE = [
    re.compile(r"n engl j med \d+;\d+\s+nejm\.org\s+\w+ \d+, \d{4}\s*\d*", re.I),
    re.compile(r"Downloaded from \S+ (?:on|by) .*?(?:reserved\.|$)", re.I),
    re.compile(r"diabetesjournals\.org/care", re.I),
    re.compile(r"Diabetes Care Volume \d+, Supplement \d+, \w+ \d{4}", re.I),
]
_JUNK_SENTENCE = re.compile(
    r"copyright|all rights reserved|produced by nejm group|massachusetts medical society"
    r"|\bdoi\b|https?://|www\."
    r"|\b(?:19|20)\d{2};\s*\d+"           # citation "2016;375:1834"
    r"|^\s*\d+\.\s+[A-Z][a-z]+ [A-Z]{1,3},"   # reference list "15. Zhao L, ..."
    r"|\b(?:Figure|Table) \d+\.?$",            # bare figure/table captions
    re.I,
)


def _clean_sentence(s: str) -> str:
    for pat in _PAGE_FURNITURE:
        s = pat.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _is_readable(s: str) -> bool:
    """Reject page furniture, reference-list entries and number-heavy table rows."""
    if len(s) < 40 or _JUNK_SENTENCE.search(s):
        return False
    tokens = s.split()
    numeric = sum(bool(re.fullmatch(r"[\d.,()%\-<>=]+", t)) for t in tokens)
    return numeric / max(len(tokens), 1) <= 0.3


def best_sentences(question: str, text: str, k: int = 2) -> List[str]:
    """Rank a chunk's readable sentences by overlap with the question, preferring ones with statistics."""
    terms = query_terms(question)
    raw = re.split(r"(?<=[.;])\s+(?=[A-Z(])", normalize_text(text))
    sentences = [c for c in (_clean_sentence(s) for s in raw) if _is_readable(c)]
    scored = []
    for idx, s in enumerate(sentences):
        words = set(_WORD_RE.findall(s.lower()))
        overlap = len(terms & words)
        has_stat = bool(_HR_RE.search(s) or _CI_RE.search(s) or _P_RE.search(s))
        score = overlap + (2 if has_stat else 0)
        if score > 0:
            scored.append((score, idx, s[:400]))
    scored.sort(key=lambda x: (-x[0], x[1]))
    if not scored:
        # No word overlap (e.g. synonyms such as "HbA1c" vs "glycated hemoglobin"):
        # fall back to the passage's opening sentences rather than showing nothing.
        return [s[:400] for s in sentences if len(s) >= 60][:k]
    return [s for _, _, s in scored[:k]]
