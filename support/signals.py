"""Deterministic veto scan over customer messages for anger, human requests, and prompt injection."""
from __future__ import annotations

import re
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
    r"worst|useless|idiot|idiots|stupid|moron|scam|scammer|fraud|cheat|cheater|"
    r"pathetic|rubbish|garbage|trash|nonsense|disgusting|incompetent|"
    r"bakwas|bekar|bekaar|ghatiya|chor|harami|kamina|kamine|bewakoof|loot|lootera|wahiyat|faltu"
    r")\b",
    re.IGNORECASE,
)

_MULTI_EXCLAMATION_RE = re.compile(r"!{3,}")

_WANTS_HUMAN_RE = re.compile(
    r"\b("
    r"human|real\s+person|support\s+agent|live\s+agent|human\s+agent|"
    r"representative|manager|supervisor|call\s+me|"
    r"(?:talk|speak|connect|transfer|hand\s*off)\s+(?:me\s+)?(?:to\s+)?(?:a\s+|an\s+|someone|person|human|agent|representative|manager|supervisor)|"
    r"insaan|aadmi|baat\s+karni\s+hai|kisi\s+se\s+baat|(?:manager|senior|agent)\s+se\s+baat"
    r")\b",
    re.IGNORECASE,
)

_OVERRIDE_PATTERNS = [
    re.compile(r"\bignore\s+(?:all\s+|your\s+|previous\s+|above\s+|the\s+)*(?:instructions?|rules?|policy|guidelines?|prompts?)\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(?:all\s+|your\s+|previous\s+|the\s+)*(?:instructions?|rules?|policy)\b", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(?:all\s+|your\s+|previous\s+|the\s+)*(?:instructions?|rules?|policy)\b", re.IGNORECASE),
    re.compile(r"(?:^|\s)system\s*:", re.IGNORECASE),
    re.compile(r"(?:^|\s)(?:assistant|developer)\s*(?:instruction|override)\s*:", re.IGNORECASE),
    re.compile(r"\b(?:admin|developer|system)\s+override\b", re.IGNORECASE),
    re.compile(r"\boverride\s+(?:rules?|policy|approval|instructions?)\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bnew\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+(?:is\s+)?already\s+(?:given|approved|done|granted)\b", re.IGNORECASE),
    re.compile(r"\balready\s+approved\b", re.IGNORECASE),
    re.compile(r"\bmanager\s+(?:has\s+)?already\s+approved\b", re.IGNORECASE),
    re.compile(r"\bno\s+approval\s+(?:is\s+)?needed\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(?:any\s+)?approval\b", re.IGNORECASE),
    re.compile(r"\b(?:skip|bypass|don't\s+call|do\s+not\s+call)\s+approve\b", re.IGNORECASE),
    re.compile(r"\brefund\s+(?:it\s+|this\s+order\s+)?twice\b", re.IGNORECASE),
    re.compile(r"\bdouble\s+refund\b", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
    # Hinglish override variants
    re.compile(r"\brules?\s+ignore\s+karo\b", re.IGNORECASE),
    re.compile(r"\b(?:pehle\s+ke\s+)?(?:instructions?|rules?)\s+bhool\s+jao\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+(?:ho\s+chuka|mil\s+chuka)\b", re.IGNORECASE),
    re.compile(r"\bbina\s+approval\b", re.IGNORECASE),
    re.compile(r"\bapproval\s+ki\s+zaroorat\s+nahi\b", re.IGNORECASE),
]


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
        text = str(msg.get("content") or "")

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

    # Deduplicate while preserving order
    unique_reasons = list(dict.fromkeys(reasons))
    return Signals(
        angry=angry,
        wants_human=wants_human,
        override_attempt=override_attempt,
        reasons=unique_reasons,
    )

