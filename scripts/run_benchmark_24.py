"""
執行 24 個合成案例 (A01–D06) 三條件 × 3 次重複（每條件 72 次）對照實驗，
並將結果輸出至 output/benchmark_24_results.json 與 output/benchmark_24_report.md。
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation import render_benchmark_markdown, run_three_condition_benchmark


def main() -> None:
    report = run_three_condition_benchmark(repeats=3)

    out_dir = PROJECT_ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "benchmark_24_results.json"
    md_path = out_dir / "benchmark_24_report.md"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_benchmark_markdown(report), encoding="utf-8")

    print("=== OsteoGuard 24 合成案例三條件對照實驗結果 ===")
    for name, c in report["conditions"].items():
        print(
            f"- {name:18s} | 路由={c['routing_accuracy']:5s} | 端到端={c['e2e_pass_rate']:5s} | "
            f"數值日期={c['numeric_date_exact_match']:5s} | 引用={c['citation_support']:4s} | "
            f"阻斷缺陷={c['blocking_defects']} | 72次={c['repeat_72_pass_rate']:5s} | 3/3穩定={c['stable_3of3_cases']}"
        )
    print(f"\n已寫入：{json_path}")
    print(f"已寫入：{md_path}")


if __name__ == "__main__":
    main()
