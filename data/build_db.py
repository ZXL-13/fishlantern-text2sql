# -*- coding: utf-8 -*-
"""把统计建模比赛保留的原始数据整理成一个只读可查的 SQLite 库。

用法：
    python data/build_db.py --src "D:/比赛/统计建模大赛" --out data/fishlantern.db
    python data/build_db.py --src "D:/比赛/统计建模大赛" --out data/sample.db --sample-comments 600

设计要点
1. 只保留分析需要的字段；用户标识、主页链接、联系方式一律不落库。
2. 文本里的手机号、邮箱、链接、@昵称做脱敏，避免把可定位到人的信息带进仓库。
3. 民宿名称改为“民宿001”这类匿名编号，保留价格、评分、评论量等可分析字段。
4. 口径以原始表格的标注为准（地区/单位/来源照抄），不做主观修正。
"""
from __future__ import annotations

import argparse
import os
import random
import re
import sqlite3
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------- 工具函数

URL_RE = re.compile(r"https?://\S+|www\.\S+")
PHONE_RE = re.compile(r"1[3-9]\d{9}")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
LONG_DIGITS_RE = re.compile(r"\d{7,}")
AT_RE = re.compile(r"@[\w\-\u4e00-\u9fa5]{1,20}")
WECHAT_RE = re.compile(r"(?:微信|VX|vx|v|威信)\s*[:：]?\s*[A-Za-z0-9_-]{5,20}")


def mask(text) -> str | None:
    """对公开文本做脱敏：链接、手机号、邮箱、长数字串、@昵称、疑似微信号。"""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    s = str(text).strip()
    if not s:
        return None
    s = URL_RE.sub("[链接]", s)
    s = EMAIL_RE.sub("[邮箱]", s)
    s = PHONE_RE.sub("[手机号]", s)
    s = WECHAT_RE.sub("[联系方式]", s)
    s = LONG_DIGITS_RE.sub("[数字]", s)
    s = AT_RE.sub("@用户", s)
    return s


def num(x):
    """把 '3.6万' '3000+' '1,700' 这类写法转成数字，解析不了返回 None。"""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "").replace("＋", "+")
    if not s or s in {"-", "转发", "nan", "None"}:
        return None
    m = re.search(r"(\d+\.?\d*)\s*(万)?", s)
    if not m:
        return None
    val = float(m.group(1))
    if m.group(2):
        val *= 10000
    return val


def parse_range_median(x):
    """'300-480' -> 390；'148-288/588' -> 218；'2999' -> 2999。"""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    s = str(x)
    parts = re.findall(r"\d+\.?\d*", s)
    if not parts:
        return None
    vals = [float(p) for p in parts]
    if len(vals) >= 2:
        return round((vals[0] + vals[1]) / 2, 2)
    return vals[0]


def quality_index(x):
    """民宿质量系数列是一串算式，取最后一个 ≈ 后的数值。"""
    if not isinstance(x, str):
        return None
    m = re.findall(r"≈\s*([0-9]+\.?[0-9]*)", x)
    return float(m[-1]) if m else None


def to_date(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    ts = pd.to_datetime(x, errors="coerce")
    if pd.isna(ts):
        return None
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def bilibili_date(x, default_year=2025):
    """B 站搜索结果的时间形如 '· 2024-3-2' 或 '· 2-19'（缺年份按采集年补）。"""
    if not isinstance(x, str):
        return None
    s = x.replace("·", "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{1,2})-(\d{1,2})$", s)
    if m:
        return f"{default_year}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return None


def read(src: Path, name: str, sheet=0) -> pd.DataFrame:
    path = src / name
    if not path.exists():
        raise FileNotFoundError(f"缺少原始文件：{path}")
    return pd.read_excel(path, sheet_name=sheet)


# ---------------------------------------------------------------- 各表构建

def build_douyin_comments(src: Path) -> pd.DataFrame:
    df = read(src, "【社媒助手】抖音-批量导出视频评论-20250306_201610.xlsx")
    out = pd.DataFrame({
        "video_id": df["视频ID"].astype(str),
        "content": df["评论内容"].map(mask),
        "comment_time": df["评论时间"].map(to_date),
        "like_count": df["点赞数"].map(num),
        "reply_count": df["子评论数"].map(num),
        "ip_region": df["IP地址"].astype(str).str.strip().replace({"nan": None, "": None}),
        "is_reply": (df["一级评论ID"].astype(str) != "-").astype(int),
    })
    return out.drop_duplicates(subset=["video_id", "content", "comment_time"]).reset_index(drop=True)


def build_xhs_comments(src: Path) -> pd.DataFrame:
    frames = []
    main = read(src, "【社媒助手】小红书-批量导出笔记评论-20250306_202331.xlsx")
    extra = read(src, "【社媒助手】小红书-批量导出笔记评论-20250307_122044.xlsx")
    for df in (main, extra):
        if "评论ID" not in df.columns:
            df = df.copy()
            df["评论ID"] = None
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    # 去重键用原始用户标识（不落库，只用于判重）
    key = (
        df["用户ID"].astype(str) + "|" + df["评论内容"].astype(str) + "|" + df["评论时间"].astype(str)
    )
    df = df.assign(_key=key).drop_duplicates(subset=["_key"])
    out = pd.DataFrame({
        "note_id": df["笔记ID"].astype(str) if "笔记ID" in df.columns else None,
        "content": df["评论内容"].map(mask),
        "comment_time": df["评论时间"].map(to_date),
        "like_count": df["点赞数"].map(num),
        "reply_count": df["子评论数"].map(num),
        "ip_region": df["IP地址"].astype(str).str.strip().replace({"nan": None, "": None}),
        "is_reply": df["一级评论ID"].notna().astype(int),
    })
    out.loc[out["note_id"].isin(["nan", "None"]), "note_id"] = None
    return out.reset_index(drop=True)


def build_douyin_videos(src: Path) -> pd.DataFrame:
    df = read(src, "【社媒助手】抖音-根据视频链接导出视频数据-20250306_200629.xlsx")
    return pd.DataFrame({
        "media_type": df["媒体类型"].astype(str).str.strip(),
        "description": df["视频描述"].map(mask),
        "like_count": df["点赞数"].map(num),
        "favorite_count": df["收藏数"].map(num),
        "comment_count": df["评论数"].map(num),
        "share_count": df["分享数"].map(num),
    })


def build_xhs_notes(src: Path) -> pd.DataFrame:
    df = read(src, "【社媒助手】小红书-根据笔记链接导出笔记数据-20250306_201822.xlsx")
    return pd.DataFrame({
        "note_id": df["笔记ID"].astype(str),
        "note_type": df["笔记类型"].astype(str).str.strip(),
        "title": df["笔记标题"].map(mask),
        "content": df["笔记详情"].map(mask),
        "like_count": df["点赞数"].map(num),
        "favorite_count": df["收藏数"].map(num),
        "comment_count": df["评论数"].map(num),
        "share_count": df["分享数"].map(num),
        "publish_time": df["发布时间"].map(to_date),
        "ip_region": df["IP地址"].astype(str).str.strip().replace({"nan": None, "": None}),
    }).drop_duplicates(subset=["note_id"]).reset_index(drop=True)


def build_bilibili_videos(src: Path) -> pd.DataFrame:
    df = read(src, "b站.xlsx")
    return pd.DataFrame({
        "title": df["题目简介"].map(mask),
        "view_count": df["播放量"].map(num),
        "comment_count": df["评论量"].map(num),
        "like_count": df["点赞量"].map(num),
        "favorite_count": df["收藏量"].map(num),
        "share_count": df["分享量"].map(num),
    })


def build_bilibili_search(src: Path) -> pd.DataFrame:
    df = read(src, "瞻淇鱼灯-哔哩哔哩_bilibili.xlsx")
    return pd.DataFrame({
        "title": df["标题"].map(mask),
        "view_count": df["播放量"].map(num),
        "comment_count": df["评论量"].map(num),
        "keyword": df["关键词"].astype(str).str.strip().replace({"nan": None}),
        "publish_date": df["时间"].map(bilibili_date),
    })


def build_weibo_posts(src: Path) -> pd.DataFrame:
    df = read(src, "微博转发量评论量点赞量数据—zrj.xlsx")
    return pd.DataFrame({
        "title": df["标题"].map(mask),
        "repost_count": df["转发量"].map(num),
        "comment_count": df["评论里"].map(num),
        "like_count": df["点赞"].map(num),
    })


def build_ecommerce(src: Path) -> pd.DataFrame:
    df = read(src, "淘宝文创.xlsx")
    df = df[df["商品标题"].notna()]  # 原表末尾有 10 行空行
    return pd.DataFrame({
        "platform": df["平台"].astype(str).str.strip(),
        "title": df["商品标题"].map(mask),
        "price_range": df["价格（元）"].astype(str).str.strip(),
        "price_median": df["价格（元）"].map(parse_range_median),
        "monthly_sales": df["月销量"].map(num),
        "review_keywords": df["评论关键词"].map(mask),
    })


def build_homestays(src: Path) -> pd.DataFrame:
    """民宿表：名称匿名化，并处理源表里两处已知的脏数据。

    1. 序号 34-40 这 7 行，源表的“评论量”和“评分（五分制）”两列填反了
       （评论量列里是 4.8/5.0，评分列里是 255/1883 这种评论数）。
       判定规则：评论量 <= 5 且评分 > 5 → 视为填反，交换回来。
       这 7 行的质量系数在源表里也是按错列算出来的，所以 quality_index 置空，
       原始值保留在 quality_index_raw 里，data_note 写明原因。
    2. 序号 37 的价格是 "220-370/1700（独栋）"，中位数按前一个区间 220-370 计算。
    """
    stat = read(src, "新建文件夹 (2)/民宿统计.xlsx")
    coef = read(src, "民宿质量系数.xlsx")
    coef_map = {int(r["序号"]): quality_index(r["质量系数"]) for _, r in coef.iterrows()}
    rows = []
    for _, r in stat.iterrows():
        idx = int(r["序号"])
        review_count = num(r["评论量"])
        rating = num(r["评分（五分制）"])
        notes = []
        swapped = (review_count is not None and rating is not None
                   and review_count <= 5 and rating > 5)
        if swapped:
            review_count, rating = rating, review_count
            notes.append("源表评论量与评分两列填反，已交换；质量系数按错列计算，故置空")
        price_text = str(r["价格区间（元/晚）"]).strip() if pd.notna(r["价格区间（元/晚）"]) else None
        if price_text and ("/" in price_text or "独栋" in price_text):
            notes.append("价格含多个区间或独栋价，中位数按第一个区间计算")
        raw_q = coef_map.get(idx)
        rows.append({
            "name": f"民宿{idx:03d}",
            "price_range": price_text,
            "price_median": parse_range_median(r["价格区间（元/晚）"]),
            "review_count": review_count,
            "rating": rating,
            "platform": str(r["来源平台"]).strip() if pd.notna(r["来源平台"]) else None,
            "region": str(r["地理位置"]).strip() if pd.notna(r["地理位置"]) else None,
            "quality_index": None if swapped else raw_q,
            "quality_index_raw": raw_q,
            "data_note": "；".join(notes) if notes else None,
        })
    return pd.DataFrame(rows)


def build_economy(src: Path) -> pd.DataFrame:
    """CEIdata 导出表：前 5 行是元信息，之后每行是 年份 + 各序列数值。"""
    rows = []

    def parse_series(path: Path, sheet="序列数据"):
        df = pd.read_excel(path, sheet_name=sheet, header=None)
        meta = {}
        for i in range(len(df)):
            key = str(df.iloc[i, 0]).strip()
            if key in {"指标", "地区", "单位", "频度"}:
                meta[key] = [df.iloc[i, j] for j in range(1, df.shape[1])]
        for i in range(len(df)):
            first = str(df.iloc[i, 0]).strip()
            if not re.fullmatch(r"\d{4}", first):
                continue
            for j in range(1, df.shape[1]):
                val = df.iloc[i, j]
                if pd.isna(val):
                    continue
                rows.append({
                    "region": str(meta["地区"][j - 1]).strip(),
                    "indicator": str(meta["指标"][j - 1]).strip(),
                    "year": int(first),
                    "value": float(val),
                    "unit": str(meta["单位"][j - 1]).strip(),
                    "source_file": path.name,
                })

    for name in [
        "CEIdata_数据文件_歙县_行业增加值_住宿和餐饮业.xlsx",
        "CEIdata_数据文件_黄山_行业增加值_住宿和餐饮业.xlsx",
        "歙县_接待游客人次数.xlsx",
        "新建文件夹 (2)/黟县行业增加值_住宿和餐饮业.xlsx",
    ]:
        parse_series(src / name)
    return pd.DataFrame(rows)


def build_platform_totals(src: Path) -> pd.DataFrame:
    df = read(src, "传播效能指数模型 (1).xlsx")
    df = df[df["平台"].isin(["抖音", "小红书", "b站"])]
    return pd.DataFrame({
        "platform": df["平台"].str.replace("b站", "B站"),
        "like_count": df["点赞量"].map(num),
        "comment_count": df["评论量"].map(num),
        "share_count": df["分享量"].map(num),
        "favorite_count": df["收藏量"].map(num),
        "view_count": df["播放量（b站"].map(num),
    }).reset_index(drop=True)


def build_pca(src: Path) -> pd.DataFrame:
    df = pd.read_excel(src / "新建文件夹 (2)/工作簿1.xlsx", sheet_name="Sheet1")
    return pd.DataFrame({
        "variable": df["变量"].astype(str).str.strip(),
        "pc1_loading": df["主成分 1（PC1）"].map(num),
        "pc2_loading": df["主成分 2（PC2）"].map(num),
    })


def build_policy_notes(src: Path) -> pd.DataFrame:
    df = read(src, "政府文献.xlsx")
    return pd.DataFrame({
        "region": df["地域名"].astype(str).str.strip().replace({"nan": None}),
        "content": df[" 内容"].map(mask),
        "note": df["备注"].astype(str).str.strip().replace({"nan": None, "，": None}),
        "source_url": df["来源"].astype(str).str.strip().replace({"nan": None}),
    })


# ---------------------------------------------------------------- 写库

SCHEMA = """
CREATE TABLE douyin_comments (
    id INTEGER PRIMARY KEY,
    video_id TEXT,
    content TEXT,
    comment_time TEXT,
    like_count INTEGER,
    reply_count INTEGER,
    ip_region TEXT,
    is_reply INTEGER
);
CREATE TABLE xhs_comments (
    id INTEGER PRIMARY KEY,
    note_id TEXT,
    content TEXT,
    comment_time TEXT,
    like_count INTEGER,
    reply_count INTEGER,
    ip_region TEXT,
    is_reply INTEGER
);
CREATE TABLE douyin_videos (
    id INTEGER PRIMARY KEY,
    media_type TEXT,
    description TEXT,
    like_count INTEGER,
    favorite_count INTEGER,
    comment_count INTEGER,
    share_count INTEGER
);
CREATE TABLE xhs_notes (
    id INTEGER PRIMARY KEY,
    note_id TEXT,
    note_type TEXT,
    title TEXT,
    content TEXT,
    like_count INTEGER,
    favorite_count INTEGER,
    comment_count INTEGER,
    share_count INTEGER,
    publish_time TEXT,
    ip_region TEXT
);
CREATE TABLE bilibili_videos (
    id INTEGER PRIMARY KEY,
    title TEXT,
    view_count INTEGER,
    comment_count INTEGER,
    like_count INTEGER,
    favorite_count INTEGER,
    share_count INTEGER
);
CREATE TABLE bilibili_search (
    id INTEGER PRIMARY KEY,
    title TEXT,
    view_count INTEGER,
    comment_count INTEGER,
    keyword TEXT,
    publish_date TEXT
);
CREATE TABLE weibo_posts (
    id INTEGER PRIMARY KEY,
    title TEXT,
    repost_count INTEGER,
    comment_count INTEGER,
    like_count INTEGER
);
CREATE TABLE ecommerce_products (
    id INTEGER PRIMARY KEY,
    platform TEXT,
    title TEXT,
    price_range TEXT,
    price_median REAL,
    monthly_sales INTEGER,
    review_keywords TEXT
);
CREATE TABLE homestays (
    id INTEGER PRIMARY KEY,
    name TEXT,
    price_range TEXT,
    price_median REAL,
    review_count INTEGER,
    rating REAL,
    platform TEXT,
    region TEXT,
    quality_index REAL,
    quality_index_raw REAL,
    data_note TEXT
);
CREATE TABLE economy_yearly (
    id INTEGER PRIMARY KEY,
    region TEXT,
    indicator TEXT,
    year INTEGER,
    value REAL,
    unit TEXT,
    source_file TEXT
);
CREATE TABLE platform_totals (
    platform TEXT PRIMARY KEY,
    like_count INTEGER,
    comment_count INTEGER,
    share_count INTEGER,
    favorite_count INTEGER,
    view_count INTEGER
);
CREATE TABLE pca_loadings (
    variable TEXT PRIMARY KEY,
    pc1_loading REAL,
    pc2_loading REAL
);
CREATE TABLE policy_notes (
    id INTEGER PRIMARY KEY,
    region TEXT,
    content TEXT,
    note TEXT,
    source_url TEXT
);
CREATE VIEW comments_all AS
    SELECT '抖音' AS platform, id, content, comment_time, like_count, reply_count, ip_region, is_reply
    FROM douyin_comments
    UNION ALL
    SELECT '小红书' AS platform, id, content, comment_time, like_count, reply_count, ip_region, is_reply
    FROM xhs_comments;
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.getenv("FISHLANTERN_SRC", "D:/比赛/统计建模大赛"))
    ap.add_argument("--out", default="data/fishlantern.db")
    ap.add_argument("--sample-comments", type=int, default=0,
                    help="每个平台只保留 N 条评论（用于仓库里的脱敏样例库），0 表示全量")
    args = ap.parse_args()

    src = Path(args.src)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    tables = {
        "douyin_comments": build_douyin_comments(src),
        "xhs_comments": build_xhs_comments(src),
        "douyin_videos": build_douyin_videos(src),
        "xhs_notes": build_xhs_notes(src),
        "bilibili_videos": build_bilibili_videos(src),
        "bilibili_search": build_bilibili_search(src),
        "weibo_posts": build_weibo_posts(src),
        "ecommerce_products": build_ecommerce(src),
        "homestays": build_homestays(src),
        "economy_yearly": build_economy(src),
        "platform_totals": build_platform_totals(src),
        "pca_loadings": build_pca(src),
        "policy_notes": build_policy_notes(src),
    }

    if args.sample_comments:
        rnd = random.Random(42)
        for name in ("douyin_comments", "xhs_comments"):
            df = tables[name]
            if len(df) > args.sample_comments:
                idx = sorted(rnd.sample(range(len(df)), args.sample_comments))
                tables[name] = df.iloc[idx].reset_index(drop=True)

    con = sqlite3.connect(out)
    con.executescript(SCHEMA)
    for name, df in tables.items():
        df.to_sql(name, con, if_exists="append", index=False)
    con.executescript(
        "CREATE INDEX idx_dy_time ON douyin_comments(comment_time);"
        "CREATE INDEX idx_xhs_time ON xhs_comments(comment_time);"
        "CREATE INDEX idx_dy_ip ON douyin_comments(ip_region);"
        "CREATE INDEX idx_xhs_ip ON xhs_comments(ip_region);"
        "CREATE INDEX idx_eco ON economy_yearly(region, indicator, year);"
    )
    con.commit()

    print(f"写入 {out} （{out.stat().st_size/1024:.0f} KB）")
    for name, df in tables.items():
        print(f"  {name:22s} {len(df):6d} 行")
    con.close()


if __name__ == "__main__":
    main()
