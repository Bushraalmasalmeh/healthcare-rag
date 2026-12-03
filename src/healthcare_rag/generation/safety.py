"""Rule-based emergency detection that does not depend on the documents or the LLM.

If a question describes possible emergency symptoms, the assistant shows an urgent-care notice
first, even when the documents have no answer. Patterns are deliberately broad: a false alarm
costs a sentence, a missed emergency could cost much more. This is a safety net, not triage.
"""
from __future__ import annotations

import re

from healthcare_rag.ingestion.arabic import normalize_arabic

EMERGENCY_PATTERNS_EN = [
    r"chest (pain|pressure|tightness)", r"pain in (my|the) chest",
    r"(can'?t|cannot|can not|hard to|trouble|difficulty|struggling to) breath",
    r"short(ness)? of breath", r"not breathing",
    r"stroke", r"face (is )?droop", r"slurred speech", r"(sudden )?numb(ness)? (on|in) one side",
    r"weakness (on|in) one side", r"(passed|passing) out", r"faint(ed|ing)", r"unconscious",
    r"unresponsive", r"seizure", r"convulsion",
    r"severe bleeding", r"bleeding (heavily|a lot|won'?t stop)", r"vomiting blood", r"coughing (up )?blood",
    r"suicid", r"kill (my ?self|myself)", r"self[- ]harm", r"hurt(ing)? myself", r"end my life",
    r"overdose", r"took too many (pills|tablets)", r"poison",
    r"anaphyla", r"(throat|tongue|lips?) (is |are )?swell", r"severe allergic",
    r"blood sugar (is )?(below|under) ?[1-5]\d\b", r"\b(1[89]\d|2\d\d)\s*/\s*(1[2-9]\d)\b",  # BP >= 180/120
]

# Arabic patterns are matched after removing diacritics/tatweel
EMERGENCY_PATTERNS_AR = [
    r"[أا]لم (في |ب)ال?صدر", r"[أا]لم ال?صدر", r"وجع (في |ب)ال?صدر", r"ضيق (في )?(ال)?تنفس", r"صعوبة (في )?(ال)?تنفس",
    r"لا (أستطيع|استطيع) (ال)?تنفس", r"اختناق",
    r"جلطة", r"سكتة", r"شلل", r"تنميل (في )?(جهة|جانب)", r"(فقدان|فقد|فاقد) (ال)?وعي", r"إغماء|اغماء|أغمي|اغمي",
    r"تشنج", r"نوبة صرع",
    r"نزيف (حاد|شديد|لا يتوقف)", r"(تقيؤ|استفراغ) (ال)?دم", r"سعال (ب)?(ال)?دم",
    r"انتحار", r"(أقتل|اقتل) نفسي", r"(أؤذي|اؤذي|إيذاء|ايذاء) (نفسي|النفس)", r"(أنهي|انهي) حياتي",
    r"جرعة زائدة", r"تسمم", r"تورم (في )?(الحلق|اللسان|الشفاه|الوجه)", r"حساسية شديدة",
    r"\b(1[89]\d|2\d\d)\s*/\s*(1[2-9]\d)\b",
]

_EN_RE = re.compile("|".join(EMERGENCY_PATTERNS_EN), re.IGNORECASE)
_AR_RE = re.compile("|".join(EMERGENCY_PATTERNS_AR))

EMERGENCY_NOTICE = {
    "en": ("If this is happening now, it may be a medical emergency. Call your local emergency number "
           "or go to the nearest emergency department immediately. Do not wait for an online answer."),
    "ar": ("إذا كان هذا يحدث الآن فقد تكون حالة طارئة. اتصل برقم الطوارئ المحلي أو توجه إلى أقرب قسم طوارئ "
           "فوراً، ولا تنتظر إجابة عبر الإنترنت."),
}


def detect_emergency(question: str) -> bool:
    return bool(_EN_RE.search(question) or _AR_RE.search(normalize_arabic(question)))
