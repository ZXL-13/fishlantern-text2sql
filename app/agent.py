# -*- coding: utf-8 -*-
"""Text-to-SQL 主流程：生成 → 校验 → 执行 →（失败修复一次）→ 兜底 → 结论。

每一轮都把中间状态记在 Turn.trace 里，界面上可以直接展开看“模型写了什么、校验拦了什么”。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .db import QueryError, run_query
from .guard import GuardResult, check_sql
from .llm import LLMClient, LLMError
from .mock_llm import mock_sql


@dataclass
class Turn:
    question: str
    mode: str = "llm"                 # llm / mock
    sql: str = ""                     # 最终执行的 SQL
    guard: GuardResult | None = None
    df: pd.DataFrame | None = None
    error: str = ""
    retries: int = 0
    repaired: bool = False
    fallback_reason: str = ""
    summary: str = ""
    elapsed_ms: int = 0
    trace: list[str] = field(default_factory=list)


class Text2SQLAgent:
    def __init__(self, db_path: str | Path | None = None, llm: LLMClient | None = None,
                 enable_llm: bool = True, timeout_s: float = 3.0):
        self.db_path = db_path
        self.llm = llm
        self.enable_llm = enable_llm
        self.timeout_s = timeout_s

    # ---------- 内部 ----------
    def _use_llm(self) -> bool:
        return bool(self.enable_llm and self.llm is not None and getattr(self.llm.config, "available", False))

    def _execute(self, turn: Turn, sql: str) -> bool:
        """校验并执行；成功返回 True。失败时把原因写进 turn.error。"""
        g = check_sql(sql)
        turn.guard = g
        if not g.ok:
            turn.error = f"校验拦截（{g.code}）：{g.reason}"
            turn.trace.append(f"校验拦截：{g.code} — {g.reason}")
            return False
        turn.sql = g.sql
        turn.trace.append("校验通过")
        try:
            turn.df = run_query(g.sql, self.db_path, timeout_s=self.timeout_s)
        except QueryError as exc:
            turn.error = f"执行失败：{exc}"
            turn.trace.append(f"执行失败：{exc}")
            return False
        turn.trace.append(f"执行成功，返回 {len(turn.df)} 行")
        return True

    def _fallback(self, turn: Turn, reason: str) -> None:
        turn.mode = "mock"
        turn.fallback_reason = reason
        turn.trace.append(f"回退到离线规则模板：{reason}")
        turn.error = ""
        sql = mock_sql(turn.question)
        if not self._execute(turn, sql):
            turn.df = None

    # ---------- 对外 ----------
    def ask(self, question: str) -> Turn:
        turn = Turn(question=question)
        t0 = time.perf_counter()

        if not self._use_llm():
            self._fallback(turn, "未启用大模型或未检测到 DEEPSEEK_API_KEY")
            turn.elapsed_ms = int((time.perf_counter() - t0) * 1000)
            return turn

        try:
            sql, _raw = self.llm.generate_sql(question)
            turn.trace.append("模型已生成 SQL")
        except LLMError as exc:
            self._fallback(turn, f"模型调用失败：{exc}")
            turn.elapsed_ms = int((time.perf_counter() - t0) * 1000)
            return turn

        if self._execute(turn, sql):
            pass
        else:
            # 只修复一次：把失败原因回传给模型
            turn.retries = 1
            try:
                fixed, _raw2 = self.llm.repair_sql(question, sql, turn.error)
                turn.repaired = True
                turn.trace.append("把失败原因回传模型，要求重写一次")
                turn.error = ""
                if not self._execute(turn, fixed):
                    self._fallback(turn, "修复后仍未通过")
            except LLMError as exc:
                self._fallback(turn, f"修复调用失败：{exc}")

        if turn.df is not None and not turn.df.empty and self._use_llm():
            try:
                table = turn.df.head(20).to_string(index=False)
                turn.summary = self.llm.summarize(question, turn.sql, table)
                turn.trace.append("已生成结论摘要（模型输出，需人工核对）")
            except LLMError as exc:
                turn.trace.append(f"摘要生成失败（不影响查询结果）：{exc}")

        turn.elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return turn
