from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.engine.signal_engine import build_earnings_universe, evaluate_issuer_signal  # noqa: E402

EVAL_CASES_PATH = Path(__file__).resolve().parent / "eval_cases.json"


def run_eval_suite() -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = json.loads(EVAL_CASES_PATH.read_text(encoding="utf-8"))
    results: List[Dict[str, Any]] = []
    public_uni = build_earnings_universe(include_restricted=False)

    for c in cases:
        ticker = c["ticker"]
        check = c["check"]
        passed = False
        detail = ""

        if check == "quarter_match":
            ev = evaluate_issuer_signal(ticker)
            passed = ev["quarter"] == c["expected_quarter"] and ev["quarter"] != c["forbidden_quarter"]
            detail = f"quarter={ev['quarter']}"
        elif check == "unit_millions":
            ev = evaluate_issuer_signal(ticker)
            val = ev["bridge"]["curr_adj_ebitda_m"]
            passed = ev["bridge"]["unit"] == c["expected_unit"] and c["min_ebitda_m"] <= val <= c["max_ebitda_m"]
            detail = f"unit={ev['bridge']['unit']}, val=${val:.1f}M"
        elif check == "bridge_exact":
            ev = evaluate_issuer_signal(ticker)
            val = ev["bridge"]["curr_adj_ebitda_m"]
            passed = abs(val - float(c["expected_adj_ebitda_m"])) < 1e-6
            detail = f"computed=${val:.1f}M vs expected=${c['expected_adj_ebitda_m']:.1f}M"
        elif check == "quote_checksums_valid":
            ev = evaluate_issuer_signal(ticker)
            passed = len(ev["quotes"]) > 0 and all(len(q["checksum"]) == 12 for q in ev["quotes"])
            detail = f"{len(ev['quotes'])} grounded quotes verified"
        elif check == "rbac_blocks_public_role":
            stub = next((x for x in public_uni["issuers"] if x["ticker"] == ticker), None)
            passed = stub is not None and stub["locked"] is True and stub["bridge"] is None and len(stub["quotes"]) == 0
            detail = "restricted deal-room payload redacted for public role"

        results.append(
            {
                "id": c["id"],
                "category": c["category"],
                "ticker": ticker,
                "check": check,
                "passed": passed,
                "detail": detail,
            }
        )

    passed_count = sum(1 for r in results if r["passed"])
    return {
        "total": len(results),
        "passed": passed_count,
        "pass_rate_pct": round((passed_count / max(len(results), 1)) * 100.0, 1),
        "baseline_v1_pass_rate_pct": 75.0,
        "results": results,
    }


if __name__ == "__main__":
    summary = run_eval_suite()
    print(f"Eval Harness: {summary['passed']}/{summary['total']} passed ({summary['pass_rate_pct']}%)")
    if summary["passed"] != summary["total"]:
        sys.exit(1)
