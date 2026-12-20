from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from app.engine.transcript_corpus import EARNINGS_CORPUS, EARNINGS_MAP


def compute_gaap_bridge(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deterministic Python GAAP -> Non-GAAP Adjusted EBITDA reconciliation.
    Zero LLM arithmetic: guarantees exact unit ($M) and percentage integrity.
    """
    p_op = float(inputs["prior_gaap_op_inc_m"])
    c_op = float(inputs["curr_gaap_op_inc_m"])
    p_da = float(inputs["prior_da_m"])
    c_da = float(inputs["curr_da_m"])
    p_ab = float(inputs["prior_addback_m"])
    c_ab = float(inputs["curr_addback_m"])

    p_ebitda = round(p_op + p_da + p_ab, 2)
    c_ebitda = round(c_op + c_da + c_ab, 2)

    def pct_delta(curr: float, prior: float) -> float:
        if abs(prior) < 1e-9:
            return 0.0
        return round(((curr - prior) / abs(prior)) * 100.0, 1)

    rows = [
        {
            "label": "GAAP Operating Income",
            "prior_m": p_op,
            "curr_m": c_op,
            "qoq_pct": pct_delta(c_op, p_op),
            "is_total": False,
        },
        {
            "label": "D&A Addback",
            "prior_m": p_da,
            "curr_m": c_da,
            "qoq_pct": pct_delta(c_da, p_da),
            "is_total": False,
        },
        {
            "label": inputs["addback_label"],
            "prior_m": p_ab,
            "curr_m": c_ab,
            "qoq_pct": pct_delta(c_ab, p_ab),
            "is_total": False,
        },
        {
            "label": "Adjusted EBITDA (Non-GAAP)",
            "prior_m": p_ebitda,
            "curr_m": c_ebitda,
            "qoq_pct": pct_delta(c_ebitda, p_ebitda),
            "is_total": True,
        },
    ]

    addback_share_pct = round((c_ab / max(c_ebitda, 1.0)) * 100.0, 2)
    py_expr = (
        f"adj_ebitda_m = {c_op:.0f} + {c_da:.0f} + {c_ab:.0f}  "
        f"# = ${c_ebitda:,.0f}M (Non-GAAP addbacks = {addback_share_pct:.1f}% of Adj. EBITDA)"
    )

    return {
        "unit": "USD_MILLIONS",
        "prior_adj_ebitda_m": p_ebitda,
        "curr_adj_ebitda_m": c_ebitda,
        "qoq_adj_ebitda_pct": pct_delta(c_ebitda, p_ebitda),
        "addback_share_pct": addback_share_pct,
        "python_verification_expr": py_expr,
        "rows": rows,
    }


def evaluate_issuer_signal(ticker: str) -> Dict[str, Any]:
    if ticker not in EARNINGS_MAP:
        raise ValueError(f"Unknown ticker '{ticker}'.")
    raw = EARNINGS_MAP[ticker]
    bridge = compute_gaap_bridge(raw["bridge_inputs"])

    quotes = []
    for q in raw["quotes"]:
        checksum = hashlib.sha256(f"{raw['ticker']}|{q['id']}|{q['text']}".encode("utf-8")).hexdigest()[:12]
        quotes.append({**q, "checksum": checksum})

    return {
        "ticker": raw["ticker"],
        "name": raw["name"],
        "sector": raw["sector"],
        "quarter": raw["quarter"],
        "prior_quarter": raw["prior_quarter"],
        "drift_5d_pct": raw["drift_5d_pct"],
        "restricted": raw["restricted"],
        "rubric": raw["rubric"],
        "bridge": bridge,
        "quotes": quotes,
    }


def build_earnings_universe(include_restricted: bool = False) -> Dict[str, Any]:
    issuers: List[Dict[str, Any]] = []
    for item in EARNINGS_CORPUS:
        if item["restricted"] and not include_restricted:
            # Expose metadata stub only (zero restricted numbers or quotes leaked to public role)
            issuers.append(
                {
                    "ticker": item["ticker"],
                    "name": item["name"],
                    "sector": item["sector"],
                    "quarter": "RESTRICTED",
                    "prior_quarter": "RESTRICTED",
                    "drift_5d_pct": None,
                    "restricted": True,
                    "locked": True,
                    "rubric": None,
                    "bridge": None,
                    "quotes": [],
                }
            )
        else:
            ev = evaluate_issuer_signal(item["ticker"])
            ev["locked"] = False
            issuers.append(ev)
    return {
        "issuer_count": len(issuers),
        "zero_data_retention": True,
        "data_source": "Deterministic Python GAAP/Non-GAAP Bridge & Structured Transcript Corpus",
        "issuers": issuers,
    }
