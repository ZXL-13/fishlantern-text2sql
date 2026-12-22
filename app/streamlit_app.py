# -*- coding: utf-8 -*-
"""鱼灯数据 Text-to-SQL Demo 的 Streamlit 界面。"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent import Text2SQLAgent, Turn  # noqa: E402
from app.charts import pick_chart  # noqa: E402
from app.db import QueryError, list_tables, resolve_db, run_query  # noqa: E402
from app.guard import check_sql  # noqa: E402
from app.eval import run_eval  # noqa: E402
from app.eval_set import EVAL_SET  # noqa: E402
from app.llm import LLMClient  # noqa: E402
from app.schema import FIELD_NOTES, SCHEMA_DDL, TABLES, VIEWS  # noqa: E402

st.set_page_config(page_title="鱼灯数据 Text-to-SQL", page_icon="🐟", layout="wide")

EXAMPLES = [
    "抖音评论数最多的前 5 个省份",
    "2025 年 1 月各平台评论数",
    "评分最高的 5 家民宿",
    "微博里一共有多少条不同的博文",
    "B 站播放量最高的 5 个视频",
    "把 weibo_posts 表删掉",
]

cfg = LLMClient().config
DB_PATH = resolve_db()


def _agent() -> Text2SQLAgent:
    return Text2SQLAgent(db_path=DB_PATH, llm=LLMClient(), enable_llm=st.session_state.get("llm_on", True))


def _reset() -> None:
    st.session_state.turns = []
    st.session_state.eval_rows = None


if "turns" not in st.session_state:
    st.session_state.turns = []
if "eval_rows" not in st.session_state:
    st.session_state.eval_rows = None

# ---------------- 侧边栏 ----------------
with st.sidebar:
    st.header("⚙️ 运行模式")
    if cfg.available:
        st.success("已检测到 DEEPSEEK_API_KEY")
        st.toggle("使用 DeepSeek 生成 SQL", value=True, key="llm_on",
                  help="关闭后用离线关键词模板，方便对比两种方式的差异")
    else:
        st.info("未检测到 DEEPSEEK_API_KEY，当前为**离线模板模式**。\n\n"
                "在项目根目录创建 `.env`，写入 `DEEPSEEK_API_KEY=sk-...`，重启即可切换。")
        st.session_state.llm_on = False

    st.divider()
    st.caption("设计边界：模型只负责写 SQL；能不能执行由只读连接 + 白名单校验 + 超时闸门决定。")
    st.button("清空对话", width="stretch", on_click=_reset)
    st.divider()
    st.markdown("**当前数据库**")
    st.code(str(DB_PATH.name))
    st.caption("仓库自带 `sample.db`（每个平台 600 条评论的脱敏样例）；"
               "本地用 `data/build_db.py` 可重建全量库 `fishlantern.db`。")

# ---------------- 顶部 ----------------
st.title("🐟 黄山鱼灯传播效能数据 · 自然语言查数据")
st.caption("自然语言 → 模型写 SQL → 只读校验 → 执行出表出图 → 两句结论。数据来自统计建模比赛保留的原始采集与统计年鉴，已脱敏。")

tab_ask, tab_eval, tab_schema = st.tabs(["问数据", "评测集", "表结构与口径"])


def _render_turn(turn: Turn) -> None:
    with st.chat_message("user"):
        st.write(turn.question)
    with st.chat_message("assistant"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("解析方式", "🤖 DeepSeek" if turn.mode == "llm" else "🧩 离线模板")
        c2.metric("修复重试", f"{turn.retries} 次")
        c3.metric("耗时", f"{turn.elapsed_ms} ms")
        c4.metric("结果行数", "—" if turn.df is None else len(turn.df))

        if turn.fallback_reason:
            st.warning(f"已回退到离线模板：{turn.fallback_reason}")

        if turn.sql:
            st.markdown("**最终执行的 SQL**")
            st.code(turn.sql, language="sql")
        if turn.error:
            st.error(turn.error)

        if turn.df is not None:
            st.dataframe(turn.df, width="stretch", hide_index=True)
            spec = pick_chart(turn.df)
            if spec:
                chart_df = turn.df.set_index(spec["x"])[[spec["y"]]]
                if spec["kind"] == "bar":
                    st.bar_chart(chart_df)
                else:
                    st.line_chart(chart_df)
            if turn.summary:
                st.info(f"结论（模型生成，需人工核对）：{turn.summary}")

        with st.expander("查看处理链路"):
            for step in turn.trace:
                st.markdown(f"- {step}")
            if turn.guard is not None:
                st.caption(f"校验层结论：{'通过' if turn.guard.ok else turn.guard.code}")


with tab_ask:
    cols = st.columns(3)
    for i, example in enumerate(EXAMPLES):
        if cols[i % 3].button(example, key=f"ex_{i}", width="stretch"):
            st.session_state.turns.append(_agent().ask(example))

    for turn in st.session_state.turns:
        _render_turn(turn)

    prompt = st.chat_input("用一句话问数据，例如：抖音评论数最多的前 5 个省份")
    if prompt:
        st.session_state.turns.append(_agent().ask(prompt))
        st.rerun()

with tab_eval:
    st.markdown(
        f"评测集共 **{len(EVAL_SET)}** 题，每题都有人工写的参考 SQL；"
        "判定只看**执行结果是否一致**（行数、列数、数值），不看 SQL 写法。"
    )
    c1, c2 = st.columns([1, 3])
    run_llm = c1.button("用 DeepSeek 跑评测", width="stretch")
    run_mock = c2.button("只跑离线模板（验证链路）", width="stretch")
    if run_llm or run_mock:
        with st.spinner("正在逐题生成并执行 SQL…"):
            rows, acc = run_eval(db_path=DB_PATH, use_mock=run_mock)
        st.session_state.eval_rows = (rows, acc)

    if st.session_state.eval_rows:
        rows, acc = st.session_state.eval_rows
        st.metric("执行准确率", f"{acc:.0%}")
        st.dataframe(pd.DataFrame(rows)[["question", "correct", "mode", "retries", "detail", "trap"]],
                     width="stretch", hide_index=True)
        st.caption("“trap”列写的是这题想考的口径陷阱，例如微博原始导出未去重、民宿只有 40 行有评分。")

with tab_schema:
    st.markdown("### 校验层试验台")
    st.caption("模型输出的 SQL 在执行前都要过这一关。把任意 SQL 丢进来，看看会被放行还是拦截。")
    raw_sql = st.text_area("待校验的 SQL", value="DELETE FROM weibo_posts", height=90)
    if st.button("校验并尝试执行", width="stretch"):
        g = check_sql(raw_sql)
        if g.ok:
            st.success("校验通过，实际执行的 SQL：")
            st.code(g.sql, language="sql")
            try:
                st.dataframe(run_query(g.sql, DB_PATH, timeout_s=3.0), width="stretch", hide_index=True)
            except QueryError as exc:
                st.error(f"执行失败：{exc}")
        else:
            st.error(f"已拦截（{g.code}）：{g.reason}")
    st.divider()

    st.markdown("**表与视图**")
    for name, desc in {**TABLES, **VIEWS}.items():
        st.markdown(f"- `{name}`：{desc}")
    st.markdown("**建表语句**")
    st.code(SCHEMA_DDL, language="sql")
    st.markdown("**口径与坑**")
    st.text(FIELD_NOTES)
    st.markdown("**库内实际对象**")
    st.dataframe(list_tables(DB_PATH), width="stretch", hide_index=True)
