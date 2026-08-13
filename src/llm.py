"""
LLM provider abstraction: Groq first, Gemini fallback. Both free tiers.

Constraints from PROJECT.md section 3: temperature=0.1, JSON mode, and the
system prompt states the no-invention rule so the model returns "unknown"
rather than guessing.
"""

import json
import logging
import os
import re
from typing import Optional

import requests

from src.cache import Cache

log = logging.getLogger("exhibitor_intel")

GROQ_KEY = os.getenv("GROQ_API_KEY")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

SYSTEM_PROMPT = """You are a B2B market research analyst. You read a company's website text and output structured firmographic data.

Rules:
- Output ONLY valid JSON. No markdown, no backticks, no preamble.
- If a field cannot be determined from the text, use "unknown". Never invent facts.
- revenue_band_estimate must be a rough band ("<$1M", "$1-10M", "$10-50M", "$50-250M", "$250M+", "unknown") and is an INFERENCE from signals like employee count, global offices, and customer logos — not a verified figure.
- confidence must be "high", "medium", or "low" based on how much usable text you were given.
"""

USER_TEMPLATE = """Company name: {name}
Website: {website}
Website text:
\"\"\"{text}\"\"\"

Our ICP (score fit against this): {icp}

Return JSON with exactly these keys:
industry, sub_industry, what_they_do, products, company_size_signal,
revenue_band_estimate, hq_location, tech_signals, icp_fit_score, why_a_lead, confidence

- what_they_do: one sentence, plain English
- products: comma-separated list, max 5
- company_size_signal: e.g. "50-200 employees (careers page)", or "unknown"
- tech_signals: any CAD/PLM/simulation/ERP/cloud tools mentioned, else "unknown"
- icp_fit_score: integer 0-100 for fit against our ICP
- why_a_lead: one sentence on why they are or are not worth contacting
"""


def call_groq(system: str, user: str) -> Optional[str]:
    if not GROQ_KEY:
        return None
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}",
                     "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
            timeout=60,
        )
        if r.status_code == 429:
            log.info("groq rate limited, falling back to gemini")
            return None
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        log.warning("groq error: %s", e)
        return None


def call_gemini(system: str, user: str) -> Optional[str]:
    if not GEMINI_KEY:
        return None
    try:
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={GEMINI_KEY}",
            json={
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.1,
                                      "responseMimeType": "application/json"},
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        log.warning("gemini error: %s", e)
        return None


def classify(name: str, website: str, text: str, icp: str,
             cache: Optional[Cache] = None) -> dict:
    """Try Groq, fall back to Gemini. Cache-first. Never crash the pipeline."""
    cache_key = None
    if cache is not None:
        cache_key = Cache.llm_key(name, website, icp, text)
        cached = cache.get_llm(cache_key)
        if cached is not None:
            return cached

    user = USER_TEMPLATE.format(name=name, website=website or "unknown",
                                 text=text[:6000], icp=icp)
    raw = call_groq(SYSTEM_PROMPT, user) or call_gemini(SYSTEM_PROMPT, user)
    if not raw:
        return {}
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        log.warning("bad JSON from LLM for %s", name)
        return {}

    if cache is not None and cache_key is not None:
        cache.set_llm(cache_key, data)
    return data
