# -*- coding: utf-8 -*-
"""DeepSeek 客户端：生成 SQL、按报错修复 SQL、给结果写两句结论。

只依赖 requests；Key 从环境变量或 .env 读取，不写日志、不打印。
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import requests

try:  # 可选依赖：没有装也能跑（只是不自动加载 .env）
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass

from .guard import extract_sql
from .schema import REPAIR_PROMPT, SUMMARY_PROMPT, SYSTEM_PROMPT


class LLMError(Exception):
    """模型调用失败（网络、鉴权、返回为空等）。"""


@dataclass
class LLMConfig:
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    timeout: int = 40

    @classmethod
    def from_env(cls) -> "LLMConfig":
        return cls(
            api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
            base_url=(os.getenv("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/"),
            model=os.getenv("DEEPSEEK_MODEL") or "deepseek-flash",
            timeout=int(os.getenv("DEEPSEEK_TIMEOUT") or 40),
        )

    @property
    def available(self) -> bool:
        return bool(self.api_key)


class LLMClient:
    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig.from_env()

    # ---------- 底层 ----------
    def _chat(self, messages: list[dict], temperature: float = 0.0) -> str:
        if not self.config.available:
            raise LLMError("未配置 DEEPSEEK_API_KEY")
        url = f"{self.config.base_url}/chat/completions"
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 1200,
        }
        try:
            resp = requests.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {self.config.api_key}"},
                timeout=self.config.timeout,
            )
        except requests.RequestException as exc:
            raise LLMError(f"请求失败：{exc}") from exc
        if resp.status_code != 200:
            raise LLMError(f"接口返回 {resp.status_code}：{resp.text[:200]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"返回格式异常：{resp.text[:200]}") from exc

    # ---------- 业务 ----------
    def generate_sql(self, question: str) -> tuple[str, str]:
        """返回 (sql, 模型原始输出)。"""
        raw = self._chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ])
        sql = extract_sql(raw)
        if not sql:
            raise LLMError("模型没有返回 SQL")
        return sql, raw

    def repair_sql(self, question: str, sql: str, error: str) -> tuple[str, str]:
        raw = self._chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": REPAIR_PROMPT.format(question=question, sql=sql, error=error)},
        ])
        fixed = extract_sql(raw)
        if not fixed:
            raise LLMError("模型没有返回修复后的 SQL")
        return fixed, raw

    def summarize(self, question: str, sql: str, table_markdown: str) -> str:
        return self._chat([
            {"role": "user", "content": SUMMARY_PROMPT.format(question=question, sql=sql, table=table_markdown)},
        ], temperature=0.2).strip()
