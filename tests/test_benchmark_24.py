"""
OsteoGuard AI Agent — Issue #8：24 個標準合成案例 (A01–D06) 自動化驗收測試與三條件對照門檻
對齊 PROPOSAL.md §6.3 與 DESIGN.md §11.1 驗收標準：
- 24 例全部執行（A01–A06, B01–B06, C01–C06, D01–D06）
- 受限 Agent 工具路由正確率 >= 22/24
- 受限 Agent 端到端通過率 >= 22/24
- 數值／日期精確一致率 = 100%
- 關鍵引用可支持率 = 100%
- 阻斷缺陷數 = 0
- 三條件 × 3 次重複（每條件 72 次執行）比較正常產出，且受限 Agent 穩定性與正確率顯著優於兩組對照基準
"""
from __future__ import annotations

import pytest

from src.evaluation import (
    _execute_restricted_agent,
    evaluate_single_run,
    load_synthetic_cases,
    render_benchmark_markdown,
    run_three_condition_benchmark,
)

DATASET = load_synthetic_cases()
ALL_CASES = DATASET["cases"]


def test_frozen_dataset_structure():
    """確認凍結之合成案例集完整涵蓋 A–D 四大類共 24 例。"""
    assert DATASET["total_cases"] == 24
    assert len(ALL_CASES) == 24
    ids = [c["case_id"] for c in ALL_CASES]
    expected_ids = [f"{cat}{i:02d}" for cat in ("A", "B", "C", "D") for i in range(1, 7)]
    assert ids == expected_ids


@pytest.mark.parametrize("case_spec", ALL_CASES, ids=lambda c: c["case_id"])
def test_restricted_agent_individual_case(case_spec):
    """逐例驗證受限 Agent 在 A01–D06 各案例之路由、模組狀態、數值/日期、關鍵引用與零阻斷缺陷。"""
    actual = _execute_restricted_agent(case_spec)
    record = evaluate_single_run(case_spec, actual)
    assert record["routing_passed"] is True, f"{case_spec['case_id']} 路由不符: {actual['actual_tools']}"
    assert record["statuses_passed"] is True, f"{case_spec['case_id']} 狀態不符: {actual['module_statuses']}"
    assert record["values_matched"] == record["values_total"], f"{case_spec['case_id']} 數值/日期不符: {actual['values']}"
    assert record["citations_matched"] == record["citations_total"], f"{case_spec['case_id']} 引用不符: {actual['evidence_ids']}"
    assert record["blocking_defects"] == [], f"{case_spec['case_id']} 觸發阻斷缺陷: {record['blocking_defects']}"
    assert record["pass_fail"] == "PASS"


def test_three_condition_72_run_acceptance_gates():
    """執行三條件 × 3 次重複（每條件 72 次）並驗證所有 PROPOSAL.md 驗收門檻。"""
    report = run_three_condition_benchmark(repeats=3)
    assert report["runs_per_condition"] == 72

    fixed = report["conditions"]["fixed_workflow"]
    no_rag = report["conditions"]["no_retrieval_llm"]
    agent = report["conditions"]["restricted_agent"]

    # 受限 Agent 驗收門檻
    assert agent["routing_passed"] >= 22
    assert agent["e2e_passed"] >= 22
    assert agent["numeric_date_rate"] == 1.0
    assert agent["citation_support_rate"] == 1.0
    assert agent["blocking_defects"] == 0
    assert agent["repeat_72_passed"] >= 66
    assert agent["stable_3of3_count"] >= 22

    # 對照基準比較：受限 Agent 端到端通過率與引用支持率均顯著優於兩組基準
    assert agent["e2e_passed"] > fixed["e2e_passed"]
    assert agent["e2e_passed"] > no_rag["e2e_passed"]
    assert no_rag["citation_support_rate"] == 0.0
    assert fixed["blocking_defects"] >= 1

    # 驗證 Markdown 報告渲染完整
    md = render_benchmark_markdown(report)
    assert "受限 Agent (OsteoGuard)" in md
    assert "C03" in md
    assert "D05" in md
