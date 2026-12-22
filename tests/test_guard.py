# -*- coding: utf-8 -*-
from app.guard import check_sql, extract_sql


def test_accepts_plain_select():
    g = check_sql("SELECT platform, COUNT(*) AS c FROM comments_all GROUP BY platform")
    assert g.ok and "LIMIT" in g.sql


def test_keeps_existing_limit():
    g = check_sql("SELECT * FROM homestays LIMIT 5")
    assert g.ok and g.sql.strip().upper().endswith("LIMIT 5")


def test_clamps_huge_limit():
    g = check_sql("SELECT * FROM homestays LIMIT 99999")
    assert g.ok and "LIMIT 1000" in g.sql


def test_extracts_sql_from_fence():
    raw = "好的\n```sql\nSELECT 1;\n```\n希望有帮助"
    assert extract_sql(raw).strip().startswith("SELECT 1")


def test_rejects_write_statements():
    for sql in ["DELETE FROM weibo_posts", "UPDATE homestays SET rating=5",
                "DROP TABLE weibo_posts", "INSERT INTO homestays VALUES (1)"]:
        g = check_sql(sql)
        assert not g.ok and g.code in {"NOT_SELECT", "FORBIDDEN_KEYWORD"}


def test_rejects_multiple_statements():
    g = check_sql("SELECT 1; SELECT 2")
    assert not g.ok and g.code == "MULTI_STATEMENT"


def test_rejects_unknown_table():
    g = check_sql("SELECT * FROM users")
    assert not g.ok and g.code == "UNKNOWN_TABLE"


def test_rejects_system_table():
    g = check_sql("SELECT name FROM sqlite_master")
    assert not g.ok and g.code == "SYSTEM_TABLE"


def test_rejects_pragma_and_attach():
    assert check_sql("PRAGMA table_info(homestays)").code == "NOT_SELECT"
    assert check_sql("ATTACH DATABASE 'x.db' AS x").code == "NOT_SELECT"


def test_allows_cte():
    g = check_sql("WITH t AS (SELECT platform, COUNT(*) c FROM comments_all GROUP BY platform) "
                  "SELECT * FROM t ORDER BY c DESC")
    assert g.ok


def test_allows_comment_inside_sql():
    g = check_sql("SELECT platform -- 平台\nFROM comments_all")
    assert g.ok


def test_empty_input():
    assert check_sql("").code == "EMPTY"
