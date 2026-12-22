# -*- coding: utf-8 -*-
"""评测集：15 个问题 + 人工写的参考 SQL。

判定方式不看 SQL 文本，只看执行结果是否与参考 SQL 一致（行数、列数、数值多重集）。
这样既容忍不同的写法，也能抓住“写对了语法、答错了问题”的情况。
"""

EVAL_SET: list[dict] = [
    {
        "question": "抖音评论数最多的前 5 个省份",
        "reference_sql": "SELECT ip_region, COUNT(*) AS comment_cnt FROM douyin_comments "
                         "WHERE ip_region IS NOT NULL GROUP BY ip_region ORDER BY comment_cnt DESC LIMIT 5",
        "trap": "要过滤 ip_region 为空的记录",
    },
    {
        "question": "抖音和小红书各有多少条评论",
        "reference_sql": "SELECT platform, COUNT(*) AS comment_cnt FROM comments_all "
                         "GROUP BY platform ORDER BY comment_cnt DESC",
        "trap": "应该用跨平台视图 comments_all，而不是只查一张表",
    },
    {
        "question": "抖音评论里点赞数最高的 5 条评论是什么",
        "reference_sql": "SELECT content, like_count FROM douyin_comments "
                         "WHERE content IS NOT NULL ORDER BY like_count DESC LIMIT 5",
        "trap": "content 可能为 NULL，取前 5 时要过滤",
    },
    {
        "question": "小红书评论里提到“鱼灯”的有多少条",
        "reference_sql": "SELECT COUNT(*) AS cnt FROM xhs_comments WHERE content LIKE '%鱼灯%'",
        "trap": "模糊匹配要写 LIKE '%鱼灯%'",
    },
    {
        "question": "2023 年歙县接待游客人次数是多少",
        "reference_sql": "SELECT year, value, unit FROM economy_yearly "
                         "WHERE region = '歙县' AND indicator = '接待游客人次数' AND year = 2023",
        "trap": "地区和指标名要写准；源表里“黄山”只有行业增加值，游客与收入标注在歙县/黟县名下",
    },
    {
        "question": "黄山市住宿和餐饮业增加值 2019 到 2023 年各是多少",
        "reference_sql": "SELECT year, value, unit FROM economy_yearly "
                         "WHERE region = '黄山' AND indicator = '行业增加值_住宿和餐饮业' "
                         "AND year BETWEEN 2019 AND 2023 ORDER BY year",
        "trap": "指标名是“行业增加值_住宿和餐饮业”",
    },
    {
        "question": "评分最高的 5 家民宿",
        "reference_sql": "SELECT name, rating FROM homestays "
                         "WHERE rating IS NOT NULL ORDER BY rating DESC LIMIT 5",
        "trap": "129 行里只有 40 行有评分，必须过滤 NULL；另外有 7 行源表把评分和评论量填反了，库里已纠正",
    },
    {
        "question": "民宿质量系数最高的前 3 家",
        "reference_sql": "SELECT name, quality_index FROM homestays "
                         "WHERE quality_index IS NOT NULL ORDER BY quality_index DESC LIMIT 3",
        "trap": "质量系数只有 40 行有值",
    },
    {
        "question": "B 站播放量最高的 5 个视频",
        "reference_sql": "SELECT title, view_count FROM bilibili_videos "
                         "ORDER BY view_count DESC LIMIT 5",
        "trap": "区分 bilibili_videos（重点视频）和 bilibili_search（检索结果）",
    },
    {
        "question": "微博里一共有多少条不同的博文",
        "reference_sql": "SELECT COUNT(DISTINCT title) AS distinct_posts FROM weibo_posts",
        "trap": "原始导出有重复，必须 COUNT(DISTINCT title)",
    },
    {
        "question": "微博的转发量、评论量、点赞量合计分别是多少",
        "reference_sql": "SELECT SUM(repost_count) AS repost_sum, SUM(comment_count) AS comment_sum, "
                         "SUM(like_count) AS like_sum FROM weibo_posts",
        "trap": "按原始记录求和（论文口径），不要先去重",
    },
    {
        "question": "淘宝和拼多多各有多少个商品，平均价格中位数是多少",
        "reference_sql": "SELECT platform, COUNT(*) AS products, ROUND(AVG(price_median), 1) AS avg_price "
                         "FROM ecommerce_products GROUP BY platform",
        "trap": "价格要用 price_median 而不是 price_range 文本",
    },
    {
        "question": "小红书收藏数最高的 5 篇笔记",
        "reference_sql": "SELECT title, favorite_count FROM xhs_notes "
                         "ORDER BY favorite_count DESC LIMIT 5",
        "trap": "收藏数是 favorite_count，不是 like_count",
    },
    {
        "question": "三大平台汇总的评论量分别是多少",
        "reference_sql": "SELECT platform, comment_count FROM platform_totals ORDER BY comment_count DESC",
        "trap": "要的是汇总表 platform_totals，不是明细表",
    },
    {
        "question": "评论里提到“商业化”的有多少条",
        "reference_sql": "SELECT COUNT(*) AS cnt FROM comments_all WHERE content LIKE '%商业化%'",
        "trap": "跨平台问题应该用 comments_all",
    },
]
