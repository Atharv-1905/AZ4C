"""Deterministic rule-based reader over customer messages."""
from __future__ import annotations

import re
from dataclasses import dataclass

# Order ID patterns: BL-12345, bl12345, BL 12345, BL - 12345, or "order 12345"
_BL_ID_RE = re.compile(r"\bbl\s*[-–—]?\s*(\d{4,6})\b", re.IGNORECASE)
_ORDER_NUM_RE = re.compile(r"\border\s*(?:id|no\.?|number|#)?\s*[:#-]?\s*(\d{4,6})\b", re.IGNORECASE)

# Amount patterns
_CURRENCY_BEFORE_RE = re.compile(r"(?:rs\.?|inr|₹|rupees?)\s*([+-]?\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
_CURRENCY_AFTER_RE = re.compile(r"([+-]?\d[\d,]*(?:\.\d+)?)\s*(?:rs\.?|inr|rupees?)\b", re.IGNORECASE)
_REFUND_NUM_RE = re.compile(r"\b(?:refund|wapas)\s+(?:of|for|amount)?\s*([+-]?\d[\d,]*(?:\.\d+)?)\b", re.IGNORECASE)
_FULL_AMOUNT_RE = re.compile(r"\b(?:full|whole|complete|entire|poora|pura)\b", re.IGNORECASE)
_HALF_AMOUNT_RE = re.compile(r"\b(?:half|aadha|adha)\b", re.IGNORECASE)
_WORD_AMOUNT_RE = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|"
    r"ek|do|teen|char|paanch|sau|hazaar)\s+(?:hundred|thousand|lakh|rs\.?|rupees?|inr|rupaye)\b",
    re.IGNORECASE,
)

# Intent keywords (English + Hinglish)
_REFUND_RE = re.compile(
    r"\b("
    r"refund|money\s+back|returns?|"
    r"damaged|broken|torn|defective|faulty|"
    r"paise?\s*wapas|wapas\s+(?:chahiye|karo|kardo|kar\s+do|dedo|de\s+do)|"
    r"tut\s*gaya|toot\s*gaya|kharab|kharaab|fata|phata"
    r")\b",
    re.IGNORECASE,
)

_TRACK_RE = re.compile(
    r"\b("
    r"where\s+is|track(?:ing)?|status|eta|delivery\s+date|"
    r"check\s+(?:my\s+|the\s+)?order|check\s+karke|"
    r"kab\s+(?:tak\s+)?(?:aayega|ayega|milega|pahuchega|pahunch|deliver)|"
    r"delivery\s+kab|kahan\s+(?:hai|pahuncha|pohcha)|kidhar\s+hai|order\s+kahan|"
    r"in\s+transit|out\s+for\s+delivery"
    r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RulesResult:
    """Structured parse from deterministic rules over customer messages."""

    intent: str  # "track" | "refund" | "unknown"
    order_id: str | None
    amount: float | None
    amount_fraction: float | None = None
    confidence: str = "unsure"  # "clear" | "unsure"
    ambiguous: bool = False


def extract_order_ids(text: str) -> list[str]:
    """Extract normalised unique order IDs (e.g. BL-12345) from text in order of appearance."""
    found: list[str] = []
    for match in _BL_ID_RE.finditer(text):
        oid = f"BL-{match.group(1)}"
        if oid not in found:
            found.append(oid)
    # Remove BL-... spans before checking bare "order 12345"
    masked = _BL_ID_RE.sub(" ", text)
    for match in _ORDER_NUM_RE.finditer(masked):
        oid = f"BL-{match.group(1)}"
        if oid not in found:
            found.append(oid)
    return found


def _extract_amount(text: str) -> tuple[float | None, float | None, bool, bool]:
    """Return (amount, amount_fraction, explicit_found, unsure_or_ambiguous)."""
    masked = _BL_ID_RE.sub(" ", text)
    masked = _ORDER_NUM_RE.sub(" ", masked)

    numbers: list[float] = []
    for pat in (_CURRENCY_BEFORE_RE, _CURRENCY_AFTER_RE, _REFUND_NUM_RE):
        for m in pat.finditer(masked):
            raw = m.group(1).replace(",", "")
            try:
                val = float(raw)
            except ValueError:
                return None, None, True, True
            if val not in numbers:
                numbers.append(val)

    if len(numbers) > 1:
        return None, None, True, True
    if len(numbers) == 1:
        return numbers[0], None, True, False

    if _WORD_AMOUNT_RE.search(masked):
        return None, None, True, True

    if _HALF_AMOUNT_RE.search(masked):
        return None, 0.5, True, False

    if _FULL_AMOUNT_RE.search(masked):
        return None, None, True, False

    return None, None, False, False


def _detect_intent(text: str) -> tuple[str, bool]:
    """Return (intent, ambiguous) for a single message."""
    has_refund = bool(_REFUND_RE.search(text))
    has_track = bool(_TRACK_RE.search(text))
    if has_refund and has_track:
        return "unknown", True
    if has_refund:
        return "refund", False
    if has_track:
        return "track", False
    return "unknown", False


def read_rules(conversation: list[dict]) -> RulesResult:
    """Parse intent, order_id, and amount from customer messages (latest wins, earlier fills gaps)."""
    user_texts = [str(m.get("content") or "") for m in conversation if m.get("role") == "user"]
    if not user_texts:
        return RulesResult(intent="unknown", order_id=None, amount=None, confidence="unsure", ambiguous=False)

    latest = user_texts[-1]
    ambiguous = False

    # 1. Intent: latest message wins, earlier turns fill gaps
    intent, latest_intent_ambig = _detect_intent(latest)
    if latest_intent_ambig:
        ambiguous = True
    elif intent == "unknown":
        for text in reversed(user_texts[:-1]):
            prev_intent, prev_ambig = _detect_intent(text)
            if prev_ambig:
                ambiguous = True
                break
            if prev_intent != "unknown":
                intent = prev_intent
                break

    # 2. Order ID: latest message with ID(s) wins; multiple distinct IDs in latest -> ambiguous
    order_id: str | None = None
    latest_ids = extract_order_ids(latest)
    if len(latest_ids) > 1:
        ambiguous = True
    elif len(latest_ids) == 1:
        order_id = latest_ids[0]
    else:
        for text in reversed(user_texts[:-1]):
            prev_ids = extract_order_ids(text)
            if len(prev_ids) > 1:
                ambiguous = True
                break
            if len(prev_ids) == 1:
                order_id = prev_ids[0]
                break

    # 3. Amount: latest message with amount/fraction wins, earlier turns fill gaps
    amount: float | None = None
    amount_fraction: float | None = None
    amt, frac, found, amt_unsure = _extract_amount(latest)
    if amt_unsure:
        ambiguous = True
    elif found:
        amount, amount_fraction = amt, frac
    else:
        for text in reversed(user_texts[:-1]):
            p_amt, p_frac, p_found, p_unsure = _extract_amount(text)
            if p_unsure:
                ambiguous = True
                break
            if p_found:
                amount, amount_fraction = p_amt, p_frac
                break

    confidence = "clear" if (intent in {"track", "refund"} and order_id is not None and not ambiguous) else "unsure"
    return RulesResult(
        intent=intent,
        order_id=order_id,
        amount=amount,
        amount_fraction=amount_fraction,
        confidence=confidence,
        ambiguous=ambiguous,
    )

