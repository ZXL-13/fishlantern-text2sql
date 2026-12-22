# -*- coding: utf-8 -*-
"""离线兜底：没有 Key 或模型失败时，用关键词规则给出预设 SQL。

它不理解复杂问题，只保证“页面还能演示、链路还能走通”，
所以覆盖的是最典型的十几类问题；命中不了就返回一张总览表。
"""
from __future__ import annotations

import re

RULES: list[tuple[str, str]] = [
    (r"省份|地区|ip|哪里的人",
     "SELECT ip_region, COUNT(*) AS comment_cnt FROM douyin_comments "
     "WHERE ip_region IS NOT NULL GROUP BY ip_region ORDER BY comment_cnt DESC LIMIT 10"),
    (r"各平台|平台对比|抖音.*小红书.*评论",
     "SELECT platform, COUNT(*) AS comment_cnt FROM comments_all GROUP BY platform ORDER BY comment_cnt DESC"),
    (r"按月|每月|月份",
     "SELECT substr(comment_time,1,7) AS month, COUNT(*) AS comment_cnt FROM comments_all "
     "WHERE comment_time IS NOT NULL GROUP BY month ORDER BY month"),
    (r"民宿.*(评分|打分)|评分最高",
     "SELECT name, rating, price_median, region FROM homestays WHERE rating IS NOT NULL "
     "ORDER BY rating DESC LIMIT 5"),
    (r"质量系数",
     "SELECT name, quality_index, price_median, review_count FROM homestays "
     "WHERE quality_index IS NOT NULL ORDER BY quality_index DESC LIMIT 5"),
    (r"民宿",
     "SELECT region, COUNT(*) AS cnt, ROUND(AVG(price_median),1) AS avg_price FROM homestays "
     "WHERE price_median IS NOT NULL GROUP BY region ORDER BY cnt DESC"),
    (r"游客|旅游收入|增加值|经济",
     "SELECT region, indicator, year, value, unit FROM economy_yearly "
     "WHERE year >= 2019 ORDER BY region, indicator, year"),
    (r"b站|b 站|哔哩|播放",
     "SELECT title, view_count, comment_count FROM bilibili_videos "
     "WHERE view_count IS NOT NULL ORDER BY view_count DESC LIMIT 5"),
    (r"微博",
     "SELECT COUNT(*) AS records, COUNT(DISTINCT title) AS distinct_posts, "
     "SUM(repost_count) AS repost_sum, SUM(comment_count) AS comment_sum, SUM(like_count) AS like_sum "
     "FROM weibo_posts"),
    (r"淘宝|拼多多|电商|文创|销量",
     "SELECT platform, COUNT(*) AS products, ROUND(AVG(price_median),1) AS avg_price, "
     "SUM(monthly_sales) AS sales_sum FROM ecommerce_products GROUP BY platform"),
    (r"笔记|小红书.*(收藏|点赞)",
     "SELECT title, like_count, favorite_count, comment_count FROM xhs_notes "
     "ORDER BY favorite_count DESC LIMIT 5"),
    (r"视频",
     "SELECT description, like_count, comment_count, share_count FROM douyin_videos "
     "ORDER BY share_count DESC LIMIT 5"),
    (r"汇总|三大平台",
     "SELECT platform, like_count, comment_count, share_count, favorite_count FROM platform_totals"),
    (r"主成分|载荷",
     "SELECT variable, pc1_loading, pc2_loading FROM pca_loadings ORDER BY pc1_loading DESC"),
    (r"政策|新闻",
     "SELECT region, content, note FROM policy_notes LIMIT 10"),
]

FALLBACK = (
    "SELECT platform, COUNT(*) AS comment_cnt, SUM(like_count) AS like_sum "
    "FROM comments_all GROUP BY platform ORDER BY comment_cnt DESC"
)


def mock_sql(question: str) -> str:
    q = (question or "").lower()
    for pattern, sql in RULES:
        if re.search(pattern, q):
            return sql
    return FALLBACK
