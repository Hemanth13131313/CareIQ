"""Controlled, human-reviewed bilingual status dictionary (English / Telugu).

Do NOT use unconstrained LLM translation for patient/family status messages.
Telugu text is drafted for academic demo and flagged for native-speaker review.
"""

from __future__ import annotations

REFERRAL_STATUS_MESSAGES: dict[str, dict[str, str]] = {
    "DRAFT": {
        "en": "Referral is being prepared by the local hospital team.",
        "te": "స్థానిక ఆసుపత్రి వైద్య బృందం రిఫరల్‌ను సిద్ధం చేస్తోంది.",
    },
    "REVIEWED": {
        "en": "Referral details reviewed by the doctor and ready to send.",
        "te": "డాక్టర్ రిఫరల్ వివరాలను పరిశీలించారు; పంపడానికి సిద్ధంగా ఉంది.",
    },
    "SENT": {
        "en": "Referral is being reviewed by the receiving hospital team.",
        "te": "స్వీకరించే ఆసుపత్రి వైద్య బృందం రిఫరల్‌ను పరిశీలిస్తోంది.",
    },
    "NEEDS_INFO": {
        "en": "The local hospital is sharing additional details requested by the receiving team.",
        "te": "స్వీకరించే బృందం కోరిన అదనపు వివరాలను స్థానిక ఆసుపత్రి పంపుతోంది.",
    },
    "ACCEPTED": {
        "en": "Hospital accepted the referral and reserved a bed.",
        "te": "ఆసుపత్రి రిఫరల్‌ను అంగీకరించి పడకను కేటాయించింది.",
    },
    "TRANSFER_STARTED": {
        "en": "Patient transfer is on the way to the receiving hospital.",
        "te": "రోగిని స్వీకరించే ఆసుపత్రికి తరలిస్తున్నారు.",
    },
    "ARRIVED": {
        "en": "Patient has safely arrived at the receiving hospital.",
        "te": "రోగి స్వీకరించే ఆసుపత్రికి క్షేమంగా చేరుకున్నారు.",
    },
    "TREATMENT_COMPLETE": {
        "en": "Primary treatment is complete; follow-up summary is being prepared.",
        "te": "ప్రధాన చికిత్స పూర్తయింది; తదుపరి సూచనలు సిద్ధమవుతున్నాయి.",
    },
    "COUNTER_REFERRAL_SENT": {
        "en": "Treatment summary has been sent back to the local hospital.",
        "te": "చికిత్స సారాంశం స్థానిక ఆసుపత్రికి తిరిగి పంపబడింది.",
    },
    "CLOSED": {
        "en": "Referral journey completed.",
        "te": "రిఫరల్ ప్రక్రియ పూర్తయింది.",
    },
    "REJECTED": {
        "en": "This hospital could not accommodate the transfer; the team is checking another suitable hospital.",
        "te": "ఈ ఆసుపత్రిలో సదుపాయం లేదు; మరొక సరైన ఆసుపత్రిని పరిశీలిస్తున్నారు.",
    },
    "CANCELLED": {
        "en": "Referral was cancelled by the care team.",
        "te": "వైద్య బృందం రిఫరల్‌ను రద్దు చేసింది.",
    },
}

RECORD_HEALTH_MESSAGES: dict[str, dict[str, str]] = {
    "VERIFIED": {
        "en": "Patient records reviewed and aligned.",
        "te": "రోగి రికార్డులు పరిశీలించి సరిపోల్చబడ్డాయి.",
    },
    "REVIEW_NEEDED": {
        "en": "Care team is reviewing record details.",
        "te": "వైద్య బృందం రికార్డు వివరాలను పరిశీలిస్తోంది.",
    },
    "ATTENTION_REQUIRED": {
        "en": "Important record item is under clinician review.",
        "te": "ముఖ్యమైన రికార్డు అంశం డాక్టర్ పరిశీలనలో ఉంది.",
    },
}

PRIORITY_LABELS: dict[str, dict[str, str]] = {
    "CRITICAL": {"en": "Critical Priority", "te": "అత్యవసర ప్రాధాన్యత"},
    "HIGH": {"en": "High Priority", "te": "అధిక ప్రాధాన్యత"},
    "MODERATE": {"en": "Moderate Priority", "te": "మధ్యస్థ ప్రాధాన్యత"},
    "ROUTINE": {"en": "Routine Priority", "te": "సాధారణ ప్రాధాన్యత"},
}


def get_referral_status_text(state: str, lang: str = "en") -> str:
    safe_lang = "te" if lang == "te" else "en"
    entry = REFERRAL_STATUS_MESSAGES.get(state, REFERRAL_STATUS_MESSAGES["SENT"])
    return entry[safe_lang]


def get_record_health_text(status: str, lang: str = "en") -> str:
    safe_lang = "te" if lang == "te" else "en"
    entry = RECORD_HEALTH_MESSAGES.get(status, RECORD_HEALTH_MESSAGES["REVIEW_NEEDED"])
    return entry[safe_lang]


def get_priority_label(priority: str | None, lang: str = "en") -> str:
    safe_lang = "te" if lang == "te" else "en"
    if not priority:
        return "Pending assessment" if safe_lang == "en" else "అంచనా పెండింగ్‌లో ఉంది"
    return PRIORITY_LABELS.get(priority, {"en": priority, "te": priority})[safe_lang]
