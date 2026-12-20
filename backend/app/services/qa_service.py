from __future__ import annotations

import hmac
import time
from typing import Any, Dict

from openai import OpenAI

from app.config import settings


def verify_access_code(submitted: str) -> bool:
    expected = settings.brief_access_code.strip()
    if not expected:
        return True
    return hmac.compare_digest(submitted.strip(), expected)


def _deterministic_answer(issuer: Dict[str, Any], question: str, latency_ms: int) -> Dict[str, Any]:
    b = issuer["bridge"]
    q0 = issuer["quotes"][0] if issuer["quotes"] else None
    quote_line = f"[{q0['id']}] {q0['speaker']}: {q0['reason']}" if q0 else "No scored transcript quotes."
    ans = (
        f"Deterministic Grounded Summary ({issuer['name']}, {issuer['quarter']}): "
        f"Adjusted EBITDA reconciled to ${b['curr_adj_ebitda_m']:,.0f}M ({b['qoq_adj_ebitda_pct']:+.1f}% QoQ; "
        f"Non-GAAP addbacks = {b['addback_share_pct']:.1f}% of Adj. EBITDA). "
        f"Guidance tone scored {issuer['rubric']['guidance_tone']}/10 and CFO hedging {issuer['rubric']['cfo_hedging']}/10.\n\n"
        f"Evidence: {quote_line}"
    )
    return {
        "source": "deterministic_fallback",
        "answer": ans,
        "latency_ms": latency_ms,
        "estimated_cost_usd": 0.0,
    }


def answer_transcript_question(issuer: Dict[str, Any], question: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    if not settings.openai_api_key:
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        return _deterministic_answer(issuer, question, ms)

    b = issuer["bridge"]
    quotes_txt = "\n".join(
        f"[{q['id']}] ({q['speaker']}, {q['tag']}): \"{q['text']}\" | Note: {q['reason']}"
        for q in issuer["quotes"]
    )
    prompt = (
        "You are an institutional earnings-call surveillance analyst operating under zero-data-retention policy. "
        "NEVER perform new arithmetic; quote ONLY the pre-verified Python GAAP/Non-GAAP figures below in $M. "
        "Cite quote IDs in brackets (e.g. [DE-Q4-01]). No em-dashes. Under 130 words.\n\n"
        f"Issuer: {issuer['name']} ({issuer['ticker']}) | Quarter: {issuer['quarter']} (vs {issuer['prior_quarter']})\n"
        f"Pre-Verified Adjusted EBITDA: ${b['curr_adj_ebitda_m']:,.0f}M (QoQ {b['qoq_adj_ebitda_pct']:+.1f}%, "
        f"Prior ${b['prior_adj_ebitda_m']:,.0f}M, Non-GAAP addbacks {b['addback_share_pct']:.1f}%)\n"
        f"Rubric: Guidance Tone {issuer['rubric']['guidance_tone']}/10, CFO Hedging {issuer['rubric']['cfo_hedging']}/10, "
        f"Q&A Evasiveness {issuer['rubric']['qa_evasiveness']}/10\n"
        f"Quotes:\n{quotes_txt}\n\n"
        f"Question: {question}"
    )

    try:
        client = OpenAI(api_key=settings.openai_api_key)
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "Strict citation-grounded analyst. Zero arithmetic fabrication."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.15,
            max_tokens=260,
        )
        text = (resp.choices[0].message.content or "").strip()
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        tokens = getattr(resp.usage, "total_tokens", 420) if resp.usage else 420
        est_cost = round((tokens / 1_000_000) * 0.35, 5)
        if text:
            return {
                "source": "live",
                "answer": text,
                "latency_ms": ms,
                "estimated_cost_usd": est_cost,
            }
    except Exception:
        pass

    ms = max(1, int((time.perf_counter() - t0) * 1000))
    return _deterministic_answer(issuer, question, ms)
