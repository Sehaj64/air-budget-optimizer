from __future__ import annotations

import json
import logging
import os
import re
from typing import Literal, Optional

from .models import CoachContextPayload, CoachStructuredResponse, HighlightedSwap

logger = logging.getLogger(__name__)


def detect_language(question: str) -> Literal["en", "hi", "hinglish"]:
    q = question.strip()
    if re.search(r"[\u0900-\u097F]", q):
        return "hi"
    hinglish_markers = [
        "kya",
        "main",
        "mein",
        "shaam",
        "subah",
        "khol",
        "sakta",
        "sakti",
        "hoon",
        "hai",
        "kab",
        "kitna",
        "baje",
        "bahar",
        "khidki",
        "karna",
        "chahiye",
        "abhi",
        "aaj",
        "ghar",
        "daud",
        "mask",
        "balcony",
    ]
    lower = q.lower()
    hits = sum(1 for w in hinglish_markers if re.search(rf"\b{re.escape(w)}\b", lower))
    if hits >= 2 or ("kya" in lower and ("hai" in lower or "hoon" in lower or "sakta" in lower)):
        return "hinglish"
    return "en"


def build_deterministic_grounded_reply(
    question: str,
    ctx: CoachContextPayload,
) -> CoachStructuredResponse:
    lang = detect_language(question)
    lower = question.lower()
    top_swaps = ctx.swapOptions[:2]

    highlighted = [
        HighlightedSwap(
            activityId=s.activityId,
            suggestedHour=ctx.cleanestWindow.startHour,
            maskAction=s.maskAction,
            estimatedSavingsUg=s.estimatedSavingsUg,
            plainReason=s.plainReason,
        )
        for s in top_swaps
    ]

    cited = [
        f"{ctx.baselineDoseUg} µg baseline",
        f"{ctx.optimizedDoseUg} µg optimized",
        f"-{ctx.savingsPercent}%",
        ctx.cleanestWindow.label,
        f"{ctx.cleanestWindow.avgPm25} µg/m³",
    ]

    asks_balcony_or_home = any(
        k in lower
        for k in [
            "balcony", "khidki", "window", "vent", "khol",
            "purifier", "ghar", "home", "कमरा", "खिड़की", "hepa", "ach",
        ]
    )
    asks_run_or_outdoor = any(
        k in lower for k in ["run", "walk", "exercise", "jog", "daud", "bahar", "outdoor", "दौड़", "टहल"]
    )
    asks_mask_or_commute = any(
        k in lower for k in ["mask", "n95", "commute", "ride", "helmet", "bike", "scooter", "मास्क"]
    )
    asks_health_or_cig = any(
        k in lower for k in ["cig", "smoke", "health", "lungs", "bad", "danger", "सिगरेट", "नुकसान", "phephde"]
    )
    asks_senior_or_asthma = any(
        k in lower
        for k in [
            "senior", "asthma", "parent", "elder", "mummy", "papa",
            "dadi", "nana", "inhaler", "breathing", "सांस", "दमा", "बुजुर्ग",
        ]
    )

    base_cigs = f"{ctx.baselineDoseUg / 440:.1f}"
    opt_cigs = f"{ctx.optimizedDoseUg / 440:.1f}"
    commute_swap = next(
        (s for s in ctx.swapOptions if any(w in s.activityTitle.lower() for w in ["commute", "ride", "clinic"])),
        None,
    )

    if lang == "hi":
        if ctx.isAllDaySevere:
            spoken = (
                f"आज {ctx.cityName} में पूरे दिन हवा बेहद खराब है, हर घंटे PM2.5 250 से ऊपर है। "
                f"खिड़की न खोलें और बाहर दौड़ने के बजाय घर के अंदर ही व्यायाम करें, "
                f"इससे आपकी रोज़ की खपत {ctx.baselineDoseUg} से घटकर {ctx.optimizedDoseUg} माइक्रोग्राम रह जाएगी।"
            )
        elif asks_senior_or_asthma:
            spoken = (
                f"बुजुर्गों और अस्थमा में सुबह और शाम {ctx.peakHour.label} "
                f"({ctx.peakHour.pm25} µg/m³) पर बाहर न निकलें और इनहेलर पास रखें। "
                f"धूप वाले {ctx.cleanestWindow.label} ({ctx.cleanestWindow.avgPm25} µg/m³) "
                f"समय में सैर या क्लिनिक जाएं, "
                f"इससे दैनिक लोड {ctx.baselineDoseUg} से घटकर {ctx.optimizedDoseUg} माइक्रोग्राम रह जाता है।"
            )
        elif asks_health_or_cig:
            spoken = (
                f"{ctx.cityName} में बिना बदलाव के {ctx.baselineDoseUg} माइक्रोग्राम PM2.5 "
                f"लगभग {base_cigs} सिगरेट के धुएं के बराबर है। "
                f"स्मार्ट बदलाव से यह घटकर {ctx.optimizedDoseUg} माइक्रोग्राम (~{opt_cigs} सिगरेट) रह जाता है।"
            )
        elif asks_mask_or_commute and commute_swap:
            spoken = (
                f"सफर के दौरान N95 मास्क पहनने से आपके रास्ते की खपत घटती है और "
                f"{commute_swap.estimatedSavingsUg} माइक्रोग्राम की बचत होती है। "
                f"कुल मिलाकर आपका दैनिक बजट {ctx.baselineDoseUg} से {ctx.optimizedDoseUg} माइक्रोग्राम तक आ जाता है।"
            )
        elif asks_balcony_or_home:
            spoken = (
                f"शाम {ctx.peakHour.label} के आसपास प्रदूषण {ctx.peakHour.pm25} तक बढ़ता है, "
                "इसलिए शाम को बालकनी बंद रखें। "
                f"ताज़ी हवा के लिए सिर्फ {ctx.homeVentWindowLabel} के बीच 30 मिनट खिड़की खोलें, "
                f"जब बाहर PM2.5 करीब {ctx.cleanestWindow.avgPm25} रहता है।"
            )
        else:
            spoken = (
                f"{ctx.cityName} में आज सबसे साफ समय {ctx.cleanestWindow.label} है। "
                f"स्मार्ट बदलाव अपनाने से आपका दैनिक एयर बजट {ctx.baselineDoseUg} से घटकर "
                f"{ctx.optimizedDoseUg} माइक्रोग्राम ({ctx.savingsPercent}% बचत) हो जाता है।"
            )
        summary_points = [
            f"सबसे साफ समय: {ctx.cleanestWindow.label} ({ctx.cleanestWindow.avgPm25} µg/m³)",
            f"अनुमानित बचत: {ctx.savingsUg} µg (−{ctx.savingsPercent}%) · ~{base_cigs} → {opt_cigs} cig eq.",
        ]
    elif lang == "hinglish":
        if ctx.isAllDaySevere:
            spoken = (
                f"Aaj {ctx.cityName} mein har ghante PM2.5 250 se upar hai, "
                "isliye shaam ya subah balcony mat kholiye. "
                f"Outdoor workout ko indoor shift karne se aapka daily intake {ctx.baselineDoseUg} µg "
                f"se ghatkar {ctx.optimizedDoseUg} µg ({ctx.savingsPercent}% kam) ho jayega."
            )
        elif asks_health_or_cig:
            spoken = (
                f"Aaj {ctx.cityName} mein {ctx.baselineDoseUg} µg PM2.5 approx "
                f"{base_cigs} cigarettes jitna load deta hai. "
                f"Smart swaps apply karne par yeh {ctx.optimizedDoseUg} µg (~{opt_cigs} cigarettes) par aa jata hai."
            )
        elif asks_senior_or_asthma:
            spoken = (
                f"Asthma ya senior parents ke liye subah thand aur shaam {ctx.peakHour.label} "
                f"peak ({ctx.peakHour.pm25} µg/m³) mein bahar jana avoid karein. "
                f"Walk aur clinic visit ko {ctx.cleanestWindow.label} ({ctx.cleanestWindow.avgPm25} µg/m³) "
                f"par shift karne se load {ctx.baselineDoseUg} µg se {ctx.optimizedDoseUg} µg ho jata hai."
            )
        elif asks_mask_or_commute and commute_swap:
            spoken = (
                f"Commute par well-fitted N95 mask lagane se aap "
                f"{commute_swap.estimatedSavingsUg} µg bacha sakte hain. "
                f"Isse aapka daily total {ctx.baselineDoseUg} µg se {ctx.optimizedDoseUg} µg "
                f"({ctx.savingsPercent}% kam) ho jayega."
            )
        elif asks_balcony_or_home:
            spoken = (
                f"Shaam {ctx.peakHour.label} par pollution {ctx.peakHour.pm25} µg/m³ tak peak karta hai, "
                "isliye shaam ko balcony band rakhein. "
                f"Aaj ghar ventilate karne ka sabse safe window {ctx.homeVentWindowLabel} hai, "
                f"jab bahar PM2.5 sirf {ctx.cleanestWindow.avgPm25} µg/m³ rahega."
            )
        elif asks_run_or_outdoor:
            spoken = (
                f"Aaj outdoor run ya walk ke liye sabse clean window {ctx.cleanestWindow.label} "
                f"hai ({ctx.cleanestWindow.avgPm25} µg/m³). "
                f"Peak hour se shift karne par aapka dose {ctx.baselineDoseUg} µg se "
                f"{ctx.optimizedDoseUg} µg tak aa sakta hai."
            )
        else:
            spoken = (
                f"{ctx.cityName} mein aaj aapka baseline intake {ctx.baselineDoseUg} µg hai. "
                f"Cleanest window {ctx.cleanestWindow.label} use karke aur N95 pehen kar "
                f"aap {ctx.savingsUg} µg ({ctx.savingsPercent}%) bacha sakte hain."
            )
        summary_points = [
            f"Cleanest window: {ctx.cleanestWindow.label} ({ctx.cleanestWindow.avgPm25} µg/m³)",
            f"Evening peak: {ctx.peakHour.label} ({ctx.peakHour.pm25} µg/m³) — windows band rakhein",
            (
                f"Total savings: {ctx.baselineDoseUg} µg → {ctx.optimizedDoseUg} µg "
                f"(−{ctx.savingsPercent}% · ~{base_cigs} → {opt_cigs} cig eq.)"
            ),
        ]
    else:
        if ctx.isAllDaySevere:
            spoken = (
                f"Today is an all-day severe smog episode in {ctx.cityName} with PM2.5 above 250 µg/m³ every hour. "
                f"Skip outdoor rescheduling, move exercise indoors, and seal windows to cut intake "
                f"from {ctx.baselineDoseUg} µg to {ctx.optimizedDoseUg} µg (−{ctx.savingsPercent}%)."
            )
        elif asks_health_or_cig:
            spoken = (
                f"At {ctx.baselineDoseUg} µg, your unoptimized day in {ctx.cityName} equals roughly "
                f"{base_cigs} cigarettes of PM2.5 exposure. "
                f"Applying your swaps drops it to {ctx.optimizedDoseUg} µg (~{opt_cigs} cigarettes), "
                f"saving {ctx.savingsUg} µg."
            )
        elif asks_senior_or_asthma:
            spoken = (
                f"For seniors with asthma in {ctx.cityName}, keep windows sealed before the {ctx.peakHour.label} "
                f"peak ({ctx.peakHour.pm25} µg/m³), skip dry sweeping/incense, and keep a reliever inhaler handy. "
                f"Moving walks and clinic visits to the warmer {ctx.cleanestWindow.label} window "
                f"({ctx.cleanestWindow.avgPm25} µg/m³) drops exposure from {ctx.baselineDoseUg} µg "
                f"to {ctx.optimizedDoseUg} µg (−{ctx.savingsPercent}%)."
            )
        elif asks_mask_or_commute and commute_swap:
            spoken = (
                f"Adding a well-fitted N95 mask on your commute cuts {commute_swap.estimatedSavingsUg} µg alone "
                "(a 75% particle filter factor). "
                f"Combined with timing shifts, your day drops from {ctx.baselineDoseUg} µg "
                f"to {ctx.optimizedDoseUg} µg."
            )
        elif asks_balcony_or_home:
            spoken = (
                f"Avoid opening balcony doors near the {ctx.peakHour.label} peak ({ctx.peakHour.pm25} µg/m³). "
                f"Instead, cross-ventilate for 30 minutes during {ctx.homeVentWindowLabel} "
                f"({ctx.cleanestWindow.avgPm25} µg/m³), then seal up with {ctx.purifierSummary}."
            )
        elif asks_run_or_outdoor:
            spoken = (
                f"Your safest outdoor exercise window in {ctx.cityName} today is {ctx.cleanestWindow.label} "
                f"({ctx.cleanestWindow.avgPm25} µg/m³) when midday dispersion clears trapped smog. "
                f"That shift brings your daily total from {ctx.baselineDoseUg} µg to {ctx.optimizedDoseUg} µg."
            )
        else:
            spoken = (
                f"Your {ctx.personaName} baseline in {ctx.cityName} is {ctx.baselineDoseUg} µg "
                f"against a {ctx.dailyBudgetTargetUg} µg budget. "
                f"Applying the top swaps centered on the {ctx.cleanestWindow.label} window "
                f"cuts exposure by {ctx.savingsPercent}% down to {ctx.optimizedDoseUg} µg."
            )
        summary_points = [
            f"Cleanest outdoor/vent window: {ctx.cleanestWindow.label} ({ctx.cleanestWindow.avgPm25} µg/m³)",
            (
                f"Daily dose impact: {ctx.baselineDoseUg} µg → {ctx.optimizedDoseUg} µg "
                f"(−{ctx.savingsPercent}% · ~{base_cigs} → {opt_cigs} cig eq.)"
            ),
        ]

    return CoachStructuredResponse(
        language=lang,
        spokenReply=spoken,
        summaryPoints=summary_points,
        highlightedSwaps=highlighted,
        groundedNumbersCited=cited,
        source="deterministic-grounded",
    )


COACH_SYSTEM_PROMPT = (
    "You are the Personal Air Budget Schedule Coach. "
    "RULES: "
    "1) NEVER invent or recalculate PM2.5 numbers; cite ONLY numbers present in the provided pre-computed JSON. "
    "2) If isAllDaySevere is true, recommend indoor substitution instead of outdoor rescheduling. "
    "3) Detect whether the user spoke in English, Hindi, or Hinglish and reply in the SAME style "
    "in 2-3 short spoken sentences. "
    "4) Return strict JSON matching the schema."
)

COACH_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "language": {"type": "STRING", "enum": ["en", "hi", "hinglish"]},
        "spokenReply": {"type": "STRING"},
        "summaryPoints": {"type": "ARRAY", "items": {"type": "STRING"}},
        "groundedNumbersCited": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["language", "spokenReply", "summaryPoints", "groundedNumbersCited"],
}


def ask_gemini_coach(
    question: str,
    ctx: CoachContextPayload,
    gemini_api_key: Optional[str] = None,
) -> CoachStructuredResponse:
    """
    Strictly grounded Gemini Coach:
    - Never asks Gemini to calculate PM2.5 exposure; passes pre-computed JSON summary.
    - Enforces JSON structured output.
    - Detects English / Hindi / Hinglish and matches spoken register.
    - Falls back cleanly to deterministic grounded engine if no key or quota issue.
    """
    api_key = (gemini_api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return build_deterministic_grounded_reply(question, ctx)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        lang_hint = detect_language(question)
        user_prompt = (
            f"Detected user style hint: {lang_hint}\n"
            f"User question: {question}\n\n"
            f"Pre-computed schedule JSON:\n{ctx.model_dump_json(indent=2)}"
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=COACH_SYSTEM_PROMPT,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=COACH_RESPONSE_SCHEMA,
            ),
        )
        parsed = json.loads(response.text or "{}")
        fallback = build_deterministic_grounded_reply(question, ctx)
        lang_val = parsed.get("language")
        if lang_val not in ("en", "hi", "hinglish"):
            lang_val = fallback.language
        spoken_val = (parsed.get("spokenReply") or "").strip() or fallback.spokenReply
        summary_val = parsed.get("summaryPoints") or fallback.summaryPoints
        cited_val = parsed.get("groundedNumbersCited") or fallback.groundedNumbersCited
        return CoachStructuredResponse(
            language=lang_val,
            spokenReply=spoken_val,
            summaryPoints=summary_val,
            highlightedSwaps=fallback.highlightedSwaps,
            groundedNumbersCited=cited_val,
            source="gemini",
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, OSError) as exc:
        logger.warning("Gemini API fallback triggered: %s", exc)
        return build_deterministic_grounded_reply(question, ctx)
    except Exception as exc:  # noqa: BLE001 - network/SDK errors fall back safely
        logger.warning("Unexpected Gemini client error; using deterministic fallback: %s", exc)
        return build_deterministic_grounded_reply(question, ctx)
