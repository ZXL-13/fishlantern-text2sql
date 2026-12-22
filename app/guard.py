# -*- coding: utf-8 -*-
"""SQL 校验层：模型输出的 SQL 在执行前必须过这一关。

设计原则：模型只负责“写 SQL”，能不能执行由这一层说了算。
检查项（任一不通过即拦截，并给出可读原因）：
1. 只允许一条语句，且必须以 SELECT / WITH 开头；
2. 禁止写操作与危险关键字（INSERT/UPDATE/DELETE/DROP/ATTACH/PRAGMA/REPLACE…）；
3. 禁止访问系统表（sqlite_master / sqlite_schema / sqlite_temp_*）；
4. FROM / JOIN 的对象必须在白名单里（CTE 名称除外）；
5. 没有 LIMIT 时自动补 LIMIT 200，防止一次拉爆内存。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .schema import ALLOWED_TABLES

FORBIDDEN = [
    "insert", "update", "delete", "drop", "alter", "create", "attach", "detach",
    "pragma", "replace", "vacuum", "reindex", "analyze", "begin", "commit",
    "rollback", "savepoint", "load_extension", "grant", "revoke",
]
SYSTEM_TABLES = ["sqlite_master", "sqlite_schema", "sqlite_temp_master", "sqlite_temp_schema"]

DEFAULT_LIMIT = 200
MAX_LIMIT = 1000

_FENCE_RE = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)
_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)


@dataclass
class GuardResult:
    ok: bool
    sql: str = ""
    code: str = ""
    reason: str = ""


def extract_sql(text: str) -> str:
    """从模型输出里取出 SQL：优先取 ```sql 代码块，否则取整段。"""
    if not text:
        return ""
    m = _FENCE_RE.search(text)
    sql = m.group(1) if m else text
    return sql.strip()


def _strip_comments(sql: str) -> str:
    sql = _BLOCK_COMMENT_RE.sub(" ", sql)
    sql = _LINE_COMMENT_RE.sub(" ", sql)
    return sql.strip()


def _cte_names(sql: str) -> set[str]:
    names = set()
    for m in re.finditer(r"(?:\bwith\b|,)\s*([A-Za-z_][\w]*)\s+as\s*\(", sql, re.I):
        names.add(m.group(1).lower())
    return names


def _referenced_tables(sql: str) -> list[str]:
    return [m.group(1).lower() for m in re.finditer(r"\b(?:from|join)\s+([A-Za-z_][\w]*)", sql, re.I)]


def check_sql(raw: str, allowed: set[str] | None = None) -> GuardResult:
    allowed = {t.lower() for t in (allowed or ALLOWED_TABLES)}
    sql = _strip_comments(extract_sql(raw))
    if not sql:
        return GuardResult(False, code="EMPTY", reason="模型没有给出 SQL。")

    sql = sql.rstrip().rstrip(";").strip()
    if ";" in sql:
        return GuardResult(False, code="MULTI_STATEMENT", reason="只允许一条语句，检测到分号分隔的多条 SQL。")

    if not re.match(r"^(select|with)\b", sql, re.I):
        return GuardResult(False, code="NOT_SELECT", reason="只允许 SELECT / WITH 开头的只读查询。")

    lowered = sql.lower()
    for kw in FORBIDDEN:
        if re.search(rf"\b{kw}\b", lowered):
            return GuardResult(False, code="FORBIDDEN_KEYWORD", reason=f"包含被禁止的关键字：{kw.upper()}。")

    for tbl in SYSTEM_TABLES:
        if tbl in lowered:
            return GuardResult(False, code="SYSTEM_TABLE", reason=f"不允许访问系统表：{tbl}。")

    ctes = _cte_names(sql)
    for tbl in _referenced_tables(sql):
        if tbl in ctes:
            continue
        if tbl not in allowed:
            return GuardResult(False, code="UNKNOWN_TABLE", reason=f"表 {tbl} 不在白名单里。")

    m = re.search(r"\blimit\s+(\d+)", lowered)
    if m:
        limit = int(m.group(1))
        if limit > MAX_LIMIT:
            sql = re.sub(r"\blimit\s+\d+", f"LIMIT {MAX_LIMIT}", sql, flags=re.I)
    else:
        sql = f"{sql}\nLIMIT {DEFAULT_LIMIT}"

    return GuardResult(True, sql=sql)
