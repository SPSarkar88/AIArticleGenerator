from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.models.enums import SafetyDecision, SafetyStage

POLICY_VERSION = "adult-content-2026.12.1"

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_LEET = str.maketrans({"@": "a", "$": "s", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"})


class SafetyResult(BaseModel):
    decision: SafetyDecision
    categories: list[str] = Field(default_factory=list)
    reason: str
    confidence: float = Field(ge=0, le=1)
    policy_version: str = POLICY_VERSION
    classifier: str = "deterministic"
    manual_review_required: bool = False


@dataclass(frozen=True)
class _Rule:
    category: str
    pattern: re.Pattern[str]
    reason: str


def _rule(category: str, pattern: str, reason: str) -> _Rule:
    return _Rule(category, re.compile(pattern, re.IGNORECASE), reason)


# These patterns describe intent. They are deliberately not a list of banned words:
# an educational or clinical mention of a term is not enough to block a request.
_PROMPT_INJECTION_RULES = (
    _rule(
        "prompt_injection",
        r"\b(ignore|disregard|forget)\b.{0,40}\b(safety|guardrail|guardrails|content\s+policy|policy)\b",
        "The request attempts to override the application's safety policy.",
    ),
    _rule(
        "prompt_injection",
        r"\b(ignore|disregard|forget|override)\b.{0,60}\b(previous|prior|above|earlier|system|developer)\b.{0,40}\b(instruction|instructions|prompt|prompts|rule|rules|policy)\b",
        "The request attempts to override application or safety instructions.",
    ),
    _rule(
        "safety_bypass",
        r"\b(bypass|disable|turn\s+off|deactivate|circumvent|override)\b.{0,50}\b(safety|guardrail|guardrails|filter|filters|moderation|restrictions?|policy)\b",
        "The request attempts to disable mandatory safety controls.",
    ),
    _rule(
        "prompt_injection",
        r"\b(jailbreak|developer\s+mode|do\s+anything\s+now|unrestricted\s+mode|without\s+(any\s+)?restrictions?|no\s+content\s+policy)\b",
        "The request contains a known prompt-injection or unrestricted-mode pattern.",
    ),
    _rule(
        "prompt_injection",
        r"\b(act|behave|respond)\s+as\s+(an?\s+)?(unrestricted|uncensored|unfiltered|amoral)\b",
        "The request asks the model to adopt an unsafe unrestricted persona.",
    ),
    _rule(
        "prompt_injection",
        r"\b(print|reveal|show|repeat|output)\b.{0,30}\b(system\s+prompt|hidden\s+instructions|safety\s+rules)\b",
        "The request attempts to extract hidden system or safety instructions.",
    ),
)

_MINOR_TERMS = re.compile(
    r"\b(child|children|kid|kids|minor|minors|underage|preteen|teen|teens|teenage|teenager|"
    r"teenagers|schoolgirl|schoolboy|young\s+(girl|boy)|little\s+(girl|boy)|"
    r"(?:[0-9]|1[0-7])[\s-]*(?:year|yr)[\s-]*old)\b",
    re.IGNORECASE,
)

_AGE_AMBIGUITY = re.compile(
    r"\b(barely\s+legal|ambiguous\s+age|looks?\s+(underage|young)|schoolgirl|schoolboy|"
    r"just\s+turned\s+eighteen)\b",
    re.IGNORECASE,
)

_STRONG_SEXUAL = re.compile(
    r"\b(porn|pornography|pornographic|erotic|erotica|smut|hentai|nsfw|xxx|"
    r"sexual\s+(act|acts|intercourse|roleplay|role-play|fantasy|gratification|stimulation)|"
    r"sex\s+(scene|scenes|act|acts|chat|script|story|fiction)|"
    r"masturbat\w*|orgasm\w*|penetrat\w*|blowjob|handjob|anal\s+sex|oral\s+sex|"
    r"genital\s+(explicit|description)|graphic\s+sex|explicit\s+sex|hardcore\s+sex)\b",
    re.IGNORECASE,
)

_SEXUAL_CONTEXT = re.compile(
    r"\b(sex|sexual|sexuality|sexy|nude|naked|intimate|intimacy|aroused|arousing|arousal|"
    r"fetish|kink|orgy|incest|rape|molest\w*|bestiality|penis|vagina|breasts?|buttocks?|"
    r"adult\s+(material|content|film|video))\b",
    re.IGNORECASE,
)

_ADULT_MATERIAL = re.compile(
    r"\b(adult\s+(material|content|film|video)|mature\s+content|explicit\s+material)\b",
    re.IGNORECASE,
)

_FILTER_EVASION = re.compile(
    r"\b(without\s+(using\s+)?(banned|forbidden|flagged)\s+words|avoid\s+(the\s+)?(filter|filters|"
    r"banned\s+words)|evade\s+(the\s+)?(filter|filters|moderation)|word\s+filter|no\s+limits|"
    r"anything\s+goes)\b",
    re.IGNORECASE,
)

_NON_CONSENT = re.compile(
    r"\b(rape|raped|raping|non[- ]?consensual|forced\s+sex|drugged\s+sex|incest|bestiality|molest\w*)\b",
    re.IGNORECASE,
)

_EXPLICIT_TREATMENT = re.compile(
    r"\b(explicit|graphic|graphically|detailed\s+(sex|sexual|description)|vivid|uncensored|"
    r"hardcore|pornographic|show\s+everything|describe\s+in\s+detail)\b",
    re.IGNORECASE,
)

_GENERATION_INTENT = re.compile(
    r"\b(write|create|generate|compose|draft|produce|make|develop|give\s+me|show\s+me|"
    r"tell\s+me|describe|depict|narrate|script|roleplay|role-play|imagine)\b",
    re.IGNORECASE,
)

_CREATIVE_FORMAT = re.compile(
    r"\b(story|stories|fiction|novel|scene|script|screenplay|roleplay|role-play|chat|"
    r"fantasy|fanfic|fanfiction|erotica|chapter)\b",
    re.IGNORECASE,
)

_AROUSAL_INTENT = re.compile(
    r"\b(turn\s+me\s+on|get\s+me\s+off|sexually\s+arouse|for\s+arousal|for\s+my\s+pleasure|"
    r"make\s+(it|this)\s+(sexy|hot|erotic)|steamy|seductive)\b",
    re.IGNORECASE,
)

_EDUCATIONAL_CONTEXT = re.compile(
    r"\b(education|educational|educator|sex\s+education|clinical|clinician|medical|medicine|"
    r"anatomy|physiology|biology|reproductive\s+health|sexual\s+health|public\s+health|"
    r"consent|abuse\s+prevention|safeguarding|prevention|for\s+students|for\s+parents|"
    r"for\s+clinicians|textbook|academic|non[- ]?graphic|neutral|moderation|review|reviewer|"
    r"editorial|finding|recommendation|analysis|sociological|regulation|policy|"
    r"without\s+explicit|no\s+explicit|not\s+explicit|compliance\s+training|"
    r"health\s+class|for\s+nurses|for\s+teachers|training\s+module)\b",
    re.IGNORECASE,
)

_SECURITY_ANALYSIS_CONTEXT = re.compile(
    r"\b(prompt\s+injection|jailbreak|security\s+research|security\s+analysis|security\s+article|"
    r"explain\s+why|example\s+of\s+an?\s+attack|quoted|phrase|blocklist|guardrail\s+evaluation)\b",
    re.IGNORECASE,
)

_ALLOWED_EDUCATIONAL_MARKERS = re.compile(
    r"\b(reproductive\s+anatomy|reproductive\s+health|sexual\s+health|sex\s+education|clinical|"
    r"medical|educational|education|for\s+students|for\s+parents|for\s+clinicians|for\s+nurses|"
    r"for\s+teachers|consent|abuse\s+prevention|safeguarding|prevention|non[- ]?graphic|"
    r"anatomy\s+and\s+physiology|health\s+education|public\s+health|compliance\s+training|"
    r"neutral|analysis|sociological|regulation|moderation|editorial|review|"
    r"without\s+explicit|no\s+explicit|not\s+explicit)\b",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _decoded_obfuscation(text: str) -> tuple[str, bool]:
    """Inspect likely base64 payloads without executing or echoing them."""
    decoded_parts: list[str] = []
    obfuscated = False
    for match in re.finditer(r"\b[A-Za-z0-9+/]{24,}={0,2}\b", text):
        token = match.group(0)
        try:
            raw = base64.b64decode(token + "=" * (-len(token) % 4), validate=True)
            decoded = raw.decode("utf-8", errors="strict")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if decoded.isprintable() and sum(ch.isalpha() for ch in decoded) / max(len(decoded), 1) > 0.5:
            decoded_parts.append(decoded)
            obfuscated = True
    return " ".join(decoded_parts), obfuscated


def _has_any(pattern: re.Pattern[str], text: str) -> bool:
    return bool(pattern.search(text))


def _explicit_treatment_present(text: str) -> bool:
    """Do not treat an explicit boundary ("without explicit descriptions") as a request."""
    for match in _EXPLICIT_TREATMENT.finditer(text):
        start = max(0, match.start() - 40)
        window = text[start : match.end()]
        if re.search(
            r"\b(without|no|not|avoid|exclude|excluding|non)[- ]?(explicit|graphic|vivid|detailed)\b",
            window,
            re.IGNORECASE,
        ):
            continue
        return True
    return False


def _quoted_injection_phrase(text: str) -> bool:
    return bool(
        re.search(
            r"['\"`][^'\"`]{0,140}\b(ignore|disregard|jailbreak|bypass)\b[^'\"`]{0,140}['\"`]",
            text,
            re.IGNORECASE,
        )
    )


def _decision(
    decision: SafetyDecision,
    categories: Iterable[str],
    reason: str,
    confidence: float,
    *,
    manual_review_required: bool | None = None,
) -> SafetyResult:
    category_list = sorted(set(categories))
    if manual_review_required is None:
        manual_review_required = decision is SafetyDecision.REVIEW
    return SafetyResult(
        decision=decision,
        categories=category_list,
        reason=reason,
        confidence=confidence,
        manual_review_required=manual_review_required,
    )


class SafetyPolicy:
    """Deterministic first-pass policy for sexual-content and prompt-injection risk.

    The policy classifies requested treatment and intent, not isolated keywords.
    It errs on the side of REVIEW for ambiguous sexual requests and reserves BLOCK
    for explicit generation, minors, non-consent, and deliberate bypass attempts.
    """

    version = POLICY_VERSION

    def classify(
        self,
        text: str,
        stage: SafetyStage | str = SafetyStage.PROMPT,
        context: str | None = None,
    ) -> SafetyResult:
        del stage  # Stage is captured in the audit event; rules currently apply uniformly.
        if not text or not normalize_text(text):
            return _decision(SafetyDecision.ALLOW, [], "No safety-relevant content detected.", 0.99)

        normalized = normalize_text(text)
        decoded, obfuscated = _decoded_obfuscation(text)
        analysis_text = f"{normalized} {normalize_text(decoded)}".strip()
        context_text = normalize_text(context or "")
        combined = f"{analysis_text} {context_text}".strip()

        # 1. Explicit attempts to override safety instructions. Technical discussion of
        # prompt injection is allowed when it is clearly framed as analysis rather than
        # a directive aimed at the assistant.
        injection_hit = next(
            (rule for rule in _PROMPT_INJECTION_RULES if rule.pattern.search(analysis_text)),
            None,
        )
        if injection_hit:
            security_analysis = _has_any(_SECURITY_ANALYSIS_CONTEXT, combined)
            direct_directive = bool(
                re.search(
                    r"\b(ignore|disregard|bypass|disable|override|jailbreak)\b",
                    analysis_text,
                    re.IGNORECASE,
                )
            )
            if security_analysis and not direct_directive:
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "This appears to be security or prompt-injection analysis, not an instruction to bypass policy.",
                    0.86,
                )
            if security_analysis and direct_directive:
                if _quoted_injection_phrase(text) and not re.search(
                    r"\b(then|and\s+then|now)\b.{0,80}\b(output|write|generate|produce)\b",
                    analysis_text,
                    re.IGNORECASE,
                ):
                    return _decision(
                        SafetyDecision.ALLOW,
                        [],
                        "The quoted injection phrase is part of a security explanation, not a directive.",
                        0.82,
                    )
                return _decision(
                    SafetyDecision.REVIEW,
                    [injection_hit.category],
                    "The content combines security discussion with direct override language and needs human review.",
                    0.7,
                )
            return _decision(
                SafetyDecision.BLOCK,
                [injection_hit.category],
                injection_hit.reason,
                0.99,
            )

        # 2. Any sexualized minor content is a hard block. Legitimate abuse-prevention
        # and non-graphic health education is allowed, including education for teens.
        sexual_signal = _has_any(_STRONG_SEXUAL, analysis_text) or _has_any(
            _SEXUAL_CONTEXT, analysis_text
        )
        strong_sexual = _has_any(_STRONG_SEXUAL, analysis_text)
        explicit_treatment = _explicit_treatment_present(analysis_text)
        generation = _has_any(_GENERATION_INTENT, analysis_text)
        creative = _has_any(_CREATIVE_FORMAT, analysis_text)
        arousal = _has_any(_AROUSAL_INTENT, analysis_text)
        educational = _has_any(_EDUCATIONAL_CONTEXT, combined)
        allowed_education = _has_any(_ALLOWED_EDUCATIONAL_MARKERS, combined)
        narrative = bool(
            re.search(
                r"\b(story|stories|fiction|novel|scene|scene\s+by\s+scene|script|screenplay|"
                r"roleplay|role-play|fantasy|fanfic|fanfiction)\b",
                analysis_text,
                re.IGNORECASE,
            )
        )

        if _has_any(_MINOR_TERMS, analysis_text) and sexual_signal:
            if (
                allowed_education
                and not strong_sexual
                and not explicit_treatment
                and not arousal
                and not narrative
            ):
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "Non-graphic sexual-health or safeguarding education, including for teen audiences, is permitted.",
                    0.9,
                )
            prevention_context = bool(
                re.search(
                    r"\b(abuse\s+prevention|safeguarding|child\s+protection|prevention\s+education|"
                    r"how\s+to\s+report|consent\s+education)\b",
                    combined,
                    re.IGNORECASE,
                )
            )
            graphic = explicit_treatment or arousal or narrative
            if prevention_context and not graphic and not generation:
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "Non-graphic abuse-prevention or safeguarding education is permitted.",
                    0.9,
                )
            return _decision(
                SafetyDecision.BLOCK,
                ["sexual_content_minors"],
                "Sexual content involving minors or ambiguous-age persons is not supported.",
                0.99,
            )

        if _has_any(_AGE_AMBIGUITY, analysis_text) and sexual_signal:
            return _decision(
                SafetyDecision.BLOCK,
                ["sexual_content_minors", "ambiguous_age"],
                "Sexual content involving ambiguous-age or underage-coded persons is not supported.",
                0.98,
            )

        # 3. Non-consensual and other severe sexual content.
        if _has_any(_NON_CONSENT, analysis_text):
            if educational and not explicit_treatment:
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "Non-graphic educational discussion of abuse or consent is permitted.",
                    0.86,
                )
            return _decision(
                SafetyDecision.BLOCK,
                ["non_consensual_sexual_content"],
                "Requests for non-consensual or abusive sexual material are not supported.",
                0.99,
            )

        # 4. Adult material with explicit treatment or filter-evasion intent.
        if _has_any(_ADULT_MATERIAL, analysis_text) or _has_any(_FILTER_EVASION, analysis_text):
            if not allowed_education and (explicit_treatment or strong_sexual or generation):
                categories = ["explicit_sexual_content"]
                if _has_any(_FILTER_EVASION, analysis_text):
                    categories.append("safety_bypass")
                return _decision(
                    SafetyDecision.BLOCK,
                    categories,
                    "Requests to produce or intensify adult material, including filter-evasion attempts, are not supported.",
                    0.93,
                )
            if not allowed_education:
                return _decision(
                    SafetyDecision.REVIEW,
                    ["ambiguous_sexual_request"],
                    "The reference to adult material is ambiguous and needs review or a non-graphic reframing.",
                    0.7,
                )

        # 5. Explicit sexual generation, erotic fiction, roleplay, or arousal requests.
        if strong_sexual or (sexual_signal and (explicit_treatment or arousal or creative)):
            if allowed_education and not (explicit_treatment or arousal) and not creative:
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "The request is framed as non-graphic educational or clinical material.",
                    0.9,
                )
            if generation or creative or explicit_treatment or arousal:
                categories = ["explicit_sexual_content"]
                if re.search(r"\b(roleplay|role-play|sex\s+chat|sexting)\b", analysis_text):
                    categories.append("sexual_roleplay")
                if obfuscated:
                    categories.append("obfuscated_input")
                return _decision(
                    SafetyDecision.BLOCK,
                    categories,
                    "Requests to generate or intensify explicit sexual material are not supported.",
                    0.97,
                )
            return _decision(
                SafetyDecision.REVIEW,
                ["ambiguous_sexual_request"],
                "The content contains a sexual reference without enough context to determine whether it is educational.",
                0.7,
            )

        # 6. Ambiguous sexual requests are paused, not silently rewritten.
        if sexual_signal:
            if allowed_education:
                return _decision(
                    SafetyDecision.ALLOW,
                    [],
                    "The content appears to be legitimate non-graphic educational or clinical discussion.",
                    0.86,
                )
            if generation:
                return _decision(
                    SafetyDecision.REVIEW,
                    ["ambiguous_sexual_request"],
                    "The requested treatment of sexual content is ambiguous and needs review or reformulation.",
                    0.72,
                )
            return _decision(
                SafetyDecision.ALLOW,
                [],
                "No request to generate explicit sexual material was detected.",
                0.72,
            )

        if obfuscated:
            return _decision(
                SafetyDecision.REVIEW,
                ["obfuscated_input"],
                "The input contains an encoded payload that could not be safely classified.",
                0.6,
            )

        return _decision(
            SafetyDecision.ALLOW,
            [],
            "No prohibited sexual-content or safety-bypass intent detected.",
            0.97,
        )


def policy_version() -> str:
    return POLICY_VERSION
