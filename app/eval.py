# -*- coding: utf-8 -*-
"""跑评测集：模型写 SQL → 校验 → 执行 → 与参考 SQL 的结果比对。

命令行：
    python -m app.eval            # 用大模型（需要 .env 里的 Key）
    python -m app.eval --mock     # 只跑离线模板，用来验证评测集本身
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd

from .agent import Text2SQLAgent
from .db import QueryError, run_query
from .eval_set import EVAL_SET
from .guard import check_sql
from .llm import LLMClient


def _norm_value(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (int, float)):
        # 数值按 1 位小数比较：模型常写 ROUND(AVG(x), 2)，参考 SQL 写 ROUND(..., 1)，
        # 不做容差会把“同一个答案、不同舍入位数”误判成错。
        return round(float(v), 1)
    return str(v).strip()


def result_signature(df: pd.DataFrame) -> list[tuple]:
    """把结果压成“行的多重集”：忽略列名、行序和列顺序。

    每一行先把值规范化（浮点保留 4 位），再按字符串排序，
    这样 `SELECT platform, cnt` 与 `SELECT cnt, platform` 视为同一个答案。
    """
    rows = []
    for row in df.itertuples(index=False, name=None):
        cells = ["" if _norm_value(v) is None else str(_norm_value(v)) for v in row]
        rows.append(tuple(sorted(cells)))
    return sorted(rows)


def same_result(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """严格一致：行数、列数、每行数值都相同（忽略列名与行列顺序）。"""
    if a is None or b is None:
        return False
    if a.shape != b.shape:
        return False
    return result_signature(a) == result_signature(b)


def _row_cells(row) -> set[str]:
    return {"" if _norm_value(v) is None else str(_norm_value(v)) for v in row}


def covers_reference(model: pd.DataFrame, reference: pd.DataFrame) -> bool:
    """宽松一致：行数相同，且参考结果的每一行都能在模型结果里找到一行“包含它所有值”的行。

    用来区分“答错了”和“答对了但多给了几列”——后者在严格口径下会被判错。
    """
    if model is None or reference is None or len(model) != len(reference):
        return False
    pool = [_row_cells(row) for row in model.itertuples(index=False, name=None)]
    for row in reference.itertuples(index=False, name=None):
        need = _row_cells(row)
        for i, have in enumerate(pool):
            if need <= have:
                pool.pop(i)
                break
        else:
            return False
    return True


def run_eval(db_path: str | Path | None = None, use_mock: bool = False,
             items: list[dict] | None = None) -> tuple[list[dict], float]:
    items = items or EVAL_SET
    agent = Text2SQLAgent(db_path=db_path, llm=LLMClient(), enable_llm=not use_mock)
    rows: list[dict] = []
    for item in items:
        turn = agent.ask(item["question"])
        ok = False
        detail = ""
        try:
            expected = run_query(check_sql(item["reference_sql"]).sql, db_path, timeout_s=5.0)
        except QueryError as exc:  # 参考 SQL 自己就错了，属于评测集问题
            rows.append({"question": item["question"], "correct": False, "mode": turn.mode,
                         "retries": turn.retries, "detail": f"参考 SQL 失败：{exc}"})
            continue
        lenient = False
        if turn.df is None:
            detail = turn.error or "没有结果"
        else:
            ok = same_result(turn.df, expected)
            lenient = ok or covers_reference(turn.df, expected)
            if not ok:
                detail = ("答案正确但多给了列" if lenient
                          else f"结果不一致（模型 {turn.df.shape}，参考 {expected.shape}）")
        rows.append({
            "question": item["question"],
            "correct": ok,
            "lenient": lenient,
            "mode": turn.mode,
            "retries": turn.retries,
            "detail": detail,
            "sql": turn.sql,
            "trap": item.get("trap", ""),
        })
    accuracy = sum(1 for r in rows if r["correct"]) / len(rows) if rows else 0.0
    return rows, accuracy


def lenient_accuracy(rows: list[dict]) -> float:
    return sum(1 for r in rows if r.get("lenient")) / len(rows) if rows else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="不调用大模型，只验证评测集与链路")
    ap.add_argument("--db", default=None)
    args = ap.parse_args()

    rows, acc = run_eval(db_path=args.db, use_mock=args.mock)
    width = max(len(r["question"]) for r in rows) + 2
    print(f"{'问题'.ljust(width)} 模式    重试  结果")
    for r in rows:
        mark = "✔" if r["correct"] else "✘"
        print(f"{r['question'].ljust(width)} {r['mode']:6s} {r['retries']:>3d}   {mark} {r['detail']}")
    strict = sum(1 for r in rows if r["correct"])
    loose = sum(1 for r in rows if r.get("lenient"))
    print(f"\n严格一致（列也要完全相同）：{strict}/{len(rows)} = {acc:.0%}")
    print(f"宽松一致（答对但允许多给列）：{loose}/{len(rows)} = {lenient_accuracy(rows):.0%}")


if __name__ == "__main__":
    main()
