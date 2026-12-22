# -*- coding: utf-8 -*-
"""只读执行层：连接用 mode=ro 打开，再加一个基于 progress handler 的超时闸门。"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pandas as pd

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "sample.db"


class QueryError(Exception):
    """SQL 执行失败（语法错、字段不存在、超时等）。"""


def resolve_db(path: str | Path | None = None) -> Path:
    """优先用显式路径；否则找 data/fishlantern.db（全量），再退回 data/sample.db。"""
    if path:
        return Path(path)
    full = DEFAULT_DB.parent / "fishlantern.db"
    return full if full.exists() else DEFAULT_DB


def run_query(sql: str, db_path: str | Path | None = None, timeout_s: float = 3.0,
              max_rows: int = 1000) -> pd.DataFrame:
    """执行一条只读 SQL，返回 DataFrame。

    - 连接以 file:...?mode=ro 打开，任何写操作都会直接报错；
    - progress handler 每 10000 个 VM 指令检查一次耗时，超时抛 QueryError；
    - 结果超过 max_rows 时截断，并在 df.attrs 里标记 truncated。
    """
    path = resolve_db(db_path)
    if not path.exists():
        raise QueryError(f"数据库文件不存在：{path}")

    deadline = time.perf_counter() + timeout_s

    def _guard():
        return 1 if time.perf_counter() > deadline else 0

    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=timeout_s)
    try:
        con.set_progress_handler(_guard, 10000)
        df = pd.read_sql_query(sql, con)
    except (sqlite3.Error, pd.errors.DatabaseError) as exc:
        msg = str(exc)
        if "interrupted" in msg.lower():
            raise QueryError(f"查询超时（超过 {timeout_s:.1f} 秒），已中止。") from exc
        raise QueryError(msg) from exc
    finally:
        con.close()

    if len(df) > max_rows:
        df = df.head(max_rows)
        df.attrs["truncated"] = True
    return df


def list_tables(db_path: str | Path | None = None) -> pd.DataFrame:
    """列出库里有哪些表和视图（给界面和文档用，不走模型）。"""
    sql = (
        "SELECT name, type FROM sqlite_master "
        "WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
    )
    return run_query(sql, db_path, timeout_s=5.0)
