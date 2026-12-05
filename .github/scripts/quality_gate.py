#!/usr/bin/env python3
"""Allure 结果质量门禁：通过率低于阈值时以非 0 退出码结束，使 CI 失败。"""

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Allure test pass rate")
    parser.add_argument("--threshold", type=float, default=0.90,
                        help="minimum pass rate, e.g. 0.90 (default: 0.90)")
    parser.add_argument("--results", default="allure-results",
                        help="path to the allure-results directory")
    args = parser.parse_args()

    result_files = sorted(Path(args.results).glob("*-result.json"))
    if not result_files:
        print(f"[quality-gate] No Allure result files found in {args.results!r}")
        return 1

    counts: dict[str, int] = {}
    for path in result_files:
        try:
            status = json.loads(path.read_text(encoding="utf-8")).get("status", "unknown")
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[quality-gate] Failed to read {path}: {exc}")
            return 1
        counts[status] = counts.get(status, 0) + 1

    total = sum(counts.values())
    passed = counts.get("passed", 0)
    rate = passed / total if total else 0.0

    print(f"[quality-gate] cases={total} passed={passed} "
          f"rate={rate:.2%} threshold={args.threshold:.2%}")
    print(f"[quality-gate] breakdown: {counts}")

    if rate < args.threshold:
        print("[quality-gate] FAILED: pass rate below threshold")
        return 1

    print("[quality-gate] PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
