# -*- coding: utf-8 -*-
from app.db import run_query
from app.eval import run_eval, same_result
from app.eval_set import EVAL_SET
from app.guard import check_sql


def test_reference_sql_all_pass_guard_and_run(db_path):
    for item in EVAL_SET:
        g = check_sql(item["reference_sql"])
        assert g.ok, f"{item['question']} 参考 SQL 未过校验：{g.reason}"
        df = run_query(g.sql, db_path, timeout_s=5.0)
        assert not df.empty, f"{item['question']} 参考 SQL 没有返回数据"


def test_same_result_ignores_column_names_and_order():
    import pandas as pd

    a = pd.DataFrame({"x": [1, 2], "y": ["a", "b"]})
    b = pd.DataFrame({"col1": ["b", "a"], "col2": [2, 1]})
    assert same_result(a, b)
    c = pd.DataFrame({"x": [1, 2], "y": ["a", "c"]})
    assert not same_result(a, c)


def test_run_eval_mock_returns_rows(db_path):
    rows, acc = run_eval(db_path=db_path, use_mock=True, items=EVAL_SET[:3])
    assert len(rows) == 3 and 0.0 <= acc <= 1.0
    assert all("question" in r and "correct" in r for r in rows)
