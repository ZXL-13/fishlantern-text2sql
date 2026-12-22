# -*- coding: utf-8 -*-
"""快速验证 Key 是否可用：python -m app.check_llm"""
from __future__ import annotations

from .db import resolve_db, run_query
from .llm import LLMClient, LLMError


def main() -> None:
    cfg = LLMClient().config
    print(f"model={cfg.model} base_url={cfg.base_url} key={'已配置' if cfg.available else '未配置'}")
    if not cfg.available:
        print("请在项目根目录创建 .env，写入 DEEPSEEK_API_KEY=sk-...")
        return
    client = LLMClient()
    question = "抖音评论数最多的前 3 个省份"
    try:
        sql, raw = client.generate_sql(question)
    except LLMError as exc:
        print("调用失败：", exc)
        return
    print("问题：", question)
    print("模型输出：\n", raw.strip()[:400])
    print("提取到的 SQL：\n", sql)
    df = run_query(sql, resolve_db())
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
