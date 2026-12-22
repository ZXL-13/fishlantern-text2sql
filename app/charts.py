# -*- coding: utf-8 -*-
"""根据结果表自动挑一种图表；挑不出就只展示表格。"""
from __future__ import annotations

import pandas as pd

DATE_HINTS = ("date", "time", "month", "year", "日期", "时间", "月份", "年份")


def pick_chart(df: pd.DataFrame) -> dict | None:
    """返回 {'kind': 'bar'|'line', 'x': 列名, 'y': 列名}；不适合画图时返回 None。"""
    if df is None or df.empty or len(df) > 40 or df.shape[1] < 2:
        return None

    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    text = [c for c in df.columns if c not in numeric]
    if not numeric:
        return None
    y = numeric[0]
    if not text:
        return None
    x = text[0]

    if any(h in str(x).lower() for h in DATE_HINTS):
        return {"kind": "line", "x": x, "y": y}
    if len(df) <= 20:
        return {"kind": "bar", "x": x, "y": y}
    return None
