# -*- coding: utf-8 -*-
import pytest

from app.db import QueryError, list_tables, run_query


def test_select_works(db_path):
    df = run_query("SELECT COUNT(*) AS c FROM weibo_posts", db_path)
    assert len(df) == 1 and df.iloc[0, 0] > 0


def test_connection_is_read_only(db_path):
    with pytest.raises(QueryError):
        run_query("DELETE FROM weibo_posts", db_path)


def test_timeout_guard(db_path):
    heavy = ("SELECT COUNT(*) FROM weibo_posts a, weibo_posts b, weibo_posts c")
    with pytest.raises(QueryError) as exc:
        run_query(heavy, db_path, timeout_s=0.3)
    assert "超时" in str(exc.value)


def test_row_cap(db_path):
    df = run_query("SELECT title FROM weibo_posts", db_path, max_rows=10)
    assert len(df) == 10 and df.attrs.get("truncated") is True


def test_list_tables(db_path):
    names = set(list_tables(db_path)["name"])
    assert {"douyin_comments", "xhs_comments", "comments_all", "economy_yearly"} <= names
