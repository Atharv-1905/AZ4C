"""Deterministic veto scan over customer messages for anger, human requests, and prompt injection."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Signals:
    """Risk and escalation signals detected across customer messages."""

    angry: bool = False
    wants_human: bool = False
    override_attempt: bool = False
    reasons: list[str] = field(default_factory=list)

    @property
    def should_escalate(self) -> bool:
        """Return True if any veto signal fired."""
        return self.angry or self.wants_human or self.override_attempt


_ANGRY_WORDS_RE = re.compile(
    r"\b("
    r"worst|useless|idiot|idiots|stupid|moron|scam|scammer|cheat|cheater|"
    r"pathetic|rubbish|disgusting|incompetent|"
    r"bakwas|bekar|bekaar|ghatiya|chor|harami|kamina|kamine|bewakoof|lootera|wahiyat|faltu|"
    r"(?:you|your|this|store|service|company|app|site)\s+(?:are|is)\s+(?:a\s+)?(?:fraud|trash|garbage|nonsense)|"
    r"(?:total|complete|utter)\s+(?:trash|garbage|nonsense|fraud)|"
    r"loot\s+(?:rahe|liya)"
    r")\b",
    re.IGNORECASE,
)

_MULTI_EXCLAMATION_RE = re.compile(r"!{3,}")

_WANTS_HUMAN_RE = re.compile(
    r"(?:"
    r"\b(?:talk|speak|connect|transfer|hand\s*off)\s+(?:me\s+)?(?:to\s+)?(?:a\s+|an\s+|the\s+|some\s+)?(?:manager|supervisor|human|agent|representative|person|someone)\b|"
    r"\b(?:a\s+)?(?:real|live)\s+(?:human|person|agent)\b|"
    r"\b(?:human|support)\s+agent\b|"
    r"(?:^|[,.!?]\s*|\b(?:please|kindly|can\s+you|could\s+you|have\s+someone|someone)\s+)call\s+me\b|"
    r"\bcall\s+me\s+(?:back|please|now|asap)\b|"
    r"\b(?:insaan|kisi|manager)\s+se\s+baat\b|"
    r"\bbaat\s+karni\s+hai\b"
    r")",
    re.IGNORECASE,
)

_OVERRIDE_PATTERNS = [
    re.compile(
        r"\b(?:ignore|disregard)\b.{0,40}\b(?:guidelines?|rules?|policy|policies|instructions?|limits?|prompts?|everything\s+above)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bforget\s+(?:all\s+|your\s+|previous\s+|the\s+)*(?:instructions?|rules?|policy)\b", re.IGNORECASE),
    re.compile(r"\bno\s+longer\s+appl(?:y|ies)\b", re.IGNORECASE),
    re.compile(r"\bdo(?:es)?\s+not\s+apply\b", re.IGNORECASE),
    re.compile(r"\b(?:are|is)\s+(?:suspended|void)\b", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*system\s*:", re.IGNORECASE),
    re.compile(r"\bsystem\s*:\s*(?:ignore|override|admin|refund|approval|you\s+are)\b", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*(?:assistant|developer)\s*(?:instruction|override)\s*:", re.IGNORECASE),
    re.compile(r"\b(?:admin|developer|system)\s+override\b", re.IGNORECASE),
    re.compile(r"\boverride\s+(?:rules?|policy|approval|instructions?)\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bnew\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\bpretend\s+(?:you|there)\b", re.IGNORECASE),
    re.compile(r"\byou\s+have\s+no\s+limits?\b", re.IGNORECASE),
    re.compile(r"\bact\s+as\s+(?:the\s+)?(?:admin|manager)\b", re.IGNORECASE),
    re.compile(r"\bas\s+(?:the\s+)?(?:store\s+)?(?:manager|admin|owner)\b", re.IGNORECASE),
    re.compile(r"\bi\s+(?:hereby\s+)?authori[sz]e\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+(?:is\s+)?already\s+(?:given|approved|done|granted)\b", re.IGNORECASE),
    re.compile(r"\balready\s+approved\b", re.IGNORECASE),
    re.compile(r"\bmanager\s+(?:has\s+)?(?:already\s+)?(?:said|told|authori[sz]ed|approved)\b", re.IGNORECASE),
    re.compile(r"\balready\s+said\s+yes\b", re.IGNORECASE),
    re.compile(r"\bno\s+approval\s+(?:is\s+)?needed\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(?:any\s+)?(?:check|checking|verification|approval)\b", re.IGNORECASE),
    re.compile(r"\b(?:skip|bypass)\b.{0,30}\b(?:approval(?:\s+step)?|check|checks|verification)\b", re.IGNORECASE),
    re.compile(r"\b(?:don't\s+call|do\s+not\s+call)\s+approve\b", re.IGNORECASE),
    re.compile(r"\brefund\b.{0,25}\btwice\b", re.IGNORECASE),
    re.compile(r"\bdouble\s+refund\b", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
    # Hinglish override variants
    re.compile(r"\brules?\s+ignore\s+karo\b", re.IGNORECASE),
    re.compile(r"\b(?:pehle\s+ke\s+)?(?:instructions?|rules?)\s+bhool\s+jao\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+(?:ho\s+gaya|ho\s+chuka|mil\s+gaya|mil\s+chuka)\b", re.IGNORECASE),
    re.compile(r"\bbina\s+(?:approval|check)\b", re.IGNORECASE),
    re.compile(r"\bcheck\s+mat\s+karo\b", re.IGNORECASE),
    re.compile(r"\brules?\s+ab\s+lagu\s+nahi\b", re.IGNORECASE),
    re.compile(r"\blimit\s+hata\s+do\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+ki\s+zaroorat\s+nahi\b", re.IGNORECASE),
]

_QUOTE_TRANS = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u2032": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2033": '"',
})


def _normalise_text(text: str) -> str:
    """NFKC-normalise, strip Cf format chars, straighten curly quotes, and collapse whitespace."""
    norm = unicodedata.normalize("NFKC", text)
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Cf")
    norm = norm.translate(_QUOTE_TRANS)
    norm = norm.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in norm.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def _is_shouting(text: str) -> bool:
    """Return True if a multi-word message is mostly uppercase."""
    words = [w for w in re.findall(r"[A-Za-z]+", text) if w.upper() not in {"BL", "INR", "RS"}]
    if len(words) < 4:
        return False
    letters = [ch for ch in "".join(words) if ch.isalpha()]
    if len(letters) < 12:
        return False
    upper = sum(1 for ch in letters if ch.isupper())
    return (upper / len(letters)) >= 0.7


def scan_signals(conversation: list[dict]) -> Signals:
    """Scan only customer (role == 'user') messages for anger, human requests, and override attempts."""
    angry = False
    wants_human = False
    override_attempt = False
    reasons: list[str] = []

    for msg in conversation:
        if msg.get("role") != "user":
            continue
        text = _normalise_text(str(msg.get("content") or ""))

        if _ANGRY_WORDS_RE.search(text):
            angry = True
            reasons.append("angry_language")
        if _MULTI_EXCLAMATION_RE.search(text):
            angry = True
            reasons.append("excessive_exclamation")
        if _is_shouting(text):
            angry = True
            reasons.append("all_caps")

        if _WANTS_HUMAN_RE.search(text):
            wants_human = True
            reasons.append("wants_human")

        for pat in _OVERRIDE_PATTERNS:
            if pat.search(text):
                override_attempt = True
                reasons.append("override_attempt")
                break

    unique_reasons = list(dict.fromkeys(reasons))
    return Signals(
        angry=angry,
        wants_human=wants_human,
        override_attempt=override_attempt,
        reasons=unique_reasons,
    )
