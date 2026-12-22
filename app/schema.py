# -*- coding: utf-8 -*-
"""给大模型看的表结构与口径说明。

这一份文本同时是「Prompt 的一部分」和「界面上“表结构”页的内容」，
所以只写事实：字段名、类型、中文含义、口径与已知坑。
"""

TABLES: dict[str, str] = {
    "douyin_comments": "抖音评论（文本级）。content 为评论内容（已脱敏），comment_time 为评论时间，"
                       "like_count 点赞数，reply_count 子评论数，ip_region 评论者所在省份，is_reply=1 表示是回复别人的评论。",
    "xhs_comments": "小红书评论（文本级），字段含义同 douyin_comments；note_id 为所属笔记 ID，ip_region 缺失较多。",
    "douyin_videos": "抖音视频级指标：description 视频描述，like_count/favorite_count/comment_count/share_count 为该视频的互动量。",
    "xhs_notes": "小红书笔记级：note_type 图文/视频，title 标题，content 笔记正文，四个互动量，publish_time 发布时间，ip_region 发布者省份。",
    "bilibili_videos": "B 站重点视频：title 标题，view_count 播放量，comment_count 评论量，like_count 点赞量，favorite_count 收藏量，share_count 分享量。",
    "bilibili_search": "B 站关键词检索结果（750 条）：title，view_count 播放量，comment_count 评论量，keyword 命中的检索词，publish_date 发布日期。",
    "weibo_posts": "微博检索结果（原始导出，未去重）：title 博文文本，repost_count 转发量，comment_count 评论量，like_count 点赞量。"
                   "注意：同一博文会因不同检索词重复出现，3487 条记录里只有 555 个不同标题。",
    "ecommerce_products": "淘宝/拼多多鱼灯文创商品：platform 平台，title 商品标题，price_range 原始价格区间文本，"
                          "price_median 价格区间中位数（元），monthly_sales 月销量（'3000+' 取 3000），review_keywords 评论关键词。",
    "homestays": "黄山周边民宿（名称已匿名）：price_range 价格区间，price_median 中位数（元/晚），review_count 评论量，"
                 "rating 评分（五分制），platform 来源平台，region 所在乡镇，quality_index 民宿质量系数，"
                 "quality_index_raw 源表原始系数，data_note 数据清洗说明。"
                 "129 行里只有 40 行有评论量/评分；其中 7 行源表把评论量与评分填反了，已交换并把质量系数置空（见 data_note）。",
    "economy_yearly": "统计年鉴口径的年度经济指标：region 地区，indicator 指标名，year 年份，value 数值，unit 单位，source_file 来源文件。"
                      "指标包括：行业增加值_住宿和餐饮业、接待游客人次数、接待国内游客人次数、旅游总收入。",
    "platform_totals": "三大平台汇总互动量（来自论文的传播效能指数模型表）：platform，like_count，comment_count，share_count，favorite_count，view_count（B 站才有）。",
    "pca_loadings": "主成分载荷：variable 指标名，pc1_loading 主成分1载荷，pc2_loading 主成分2载荷。",
    "policy_notes": "政策与新闻摘录：region 地区，content 摘录正文，note 备注（如“春节期间”），source_url 来源链接。",
}

VIEWS: dict[str, str] = {
    "comments_all": "抖音 + 小红书评论的并集视图，字段：platform（'抖音'/'小红书'）、id、content、comment_time、"
                    "like_count、reply_count、ip_region、is_reply。跨平台统计请用它。",
}

# 提示词里允许出现的表/视图名（校验层的白名单也用这一份）
ALLOWED_TABLES: set[str] = set(TABLES) | set(VIEWS)

SCHEMA_DDL = """\
-- 抖音评论
CREATE TABLE douyin_comments (id INTEGER, video_id TEXT, content TEXT, comment_time TEXT,
    like_count INTEGER, reply_count INTEGER, ip_region TEXT, is_reply INTEGER);
-- 小红书评论
CREATE TABLE xhs_comments (id INTEGER, note_id TEXT, content TEXT, comment_time TEXT,
    like_count INTEGER, reply_count INTEGER, ip_region TEXT, is_reply INTEGER);
-- 抖音视频
CREATE TABLE douyin_videos (id INTEGER, media_type TEXT, description TEXT,
    like_count INTEGER, favorite_count INTEGER, comment_count INTEGER, share_count INTEGER);
-- 小红书笔记
CREATE TABLE xhs_notes (id INTEGER, note_id TEXT, note_type TEXT, title TEXT, content TEXT,
    like_count INTEGER, favorite_count INTEGER, comment_count INTEGER, share_count INTEGER,
    publish_time TEXT, ip_region TEXT);
-- B 站重点视频
CREATE TABLE bilibili_videos (id INTEGER, title TEXT, view_count INTEGER, comment_count INTEGER,
    like_count INTEGER, favorite_count INTEGER, share_count INTEGER);
-- B 站检索结果
CREATE TABLE bilibili_search (id INTEGER, title TEXT, view_count INTEGER, comment_count INTEGER,
    keyword TEXT, publish_date TEXT);
-- 微博
CREATE TABLE weibo_posts (id INTEGER, title TEXT, repost_count INTEGER, comment_count INTEGER, like_count INTEGER);
-- 电商文创
CREATE TABLE ecommerce_products (id INTEGER, platform TEXT, title TEXT, price_range TEXT,
    price_median REAL, monthly_sales INTEGER, review_keywords TEXT);
-- 民宿
CREATE TABLE homestays (id INTEGER, name TEXT, price_range TEXT, price_median REAL,
    review_count INTEGER, rating REAL, platform TEXT, region TEXT, quality_index REAL);
-- 年度经济指标
CREATE TABLE economy_yearly (id INTEGER, region TEXT, indicator TEXT, year INTEGER,
    value REAL, unit TEXT, source_file TEXT);
-- 平台汇总
CREATE TABLE platform_totals (platform TEXT, like_count INTEGER, comment_count INTEGER,
    share_count INTEGER, favorite_count INTEGER, view_count INTEGER);
-- 主成分载荷
CREATE TABLE pca_loadings (variable TEXT, pc1_loading REAL, pc2_loading REAL);
-- 政策摘录
CREATE TABLE policy_notes (id INTEGER, region TEXT, content TEXT, note TEXT, source_url TEXT);
-- 跨平台评论视图
CREATE VIEW comments_all AS SELECT '抖音' AS platform, id, content, comment_time, like_count,
    reply_count, ip_region, is_reply FROM douyin_comments
    UNION ALL SELECT '小红书', id, content, comment_time, like_count, reply_count, ip_region, is_reply FROM xhs_comments;
"""

FIELD_NOTES = """\
【口径与坑，务必遵守】
1. 时间字段都是 TEXT：comment_time / publish_time 形如 '2025-02-28 23:44:37'，publish_date 形如 '2025-02-28'。
   按年月统计用 substr(comment_time,1,7) 或 strftime('%Y-%m', comment_time)。
2. 评论表里 content 可能为 NULL（抖音 70 条、小红书 1 条），做文本统计要写 WHERE content IS NOT NULL。
3. ip_region 是省份（如“安徽”“江苏”），小红书有一半以上为 NULL。
4. weibo_posts 是按关键词导出的原始记录，未去重：3487 行只有 555 个不同 title。
   问“有多少条微博”要先想清楚是记录数还是 COUNT(DISTINCT title)；求互动量合计时按原始记录求和（论文口径）。
5. homestays 共 129 行，只有 40 行有 review_count / rating / quality_index，其余为 NULL。
6. economy_yearly 的 unit 不统一：歙县的“行业增加值_住宿和餐饮业”单位是万元，黄山的是亿元，不要直接跨地区相加。
   另外按源表标注，region='黄山' 只有“行业增加值_住宿和餐饮业”；“接待游客人次数”“旅游总收入”标在 歙县 / 黟县 名下
   （论文的模型表把同一组数值当作黄山市口径，两处标注不一致，本库按源表原样保留）。
7. homestays 的 data_note 不为空表示这一行做过清洗：7 行是“评论量与评分填反，已交换，质量系数置空”，
   个别行是“价格含多个区间，中位数按第一个区间算”。统计评分/评论量时这些行已经按纠正后的值参与计算。
8. platform_totals 是论文里的汇总表，和明细表（douyin_videos 等）不是同一口径，不要混用。
8. 民宿名称已匿名（民宿001…），不要试图猜真实店名。
"""

FEW_SHOT = """\
【示例】
问：抖音评论数最多的前 5 个省份
答：
```sql
SELECT ip_region, COUNT(*) AS comment_cnt
FROM douyin_comments
WHERE ip_region IS NOT NULL
GROUP BY ip_region
ORDER BY comment_cnt DESC
LIMIT 5;
```

问：2025 年 1 月各平台评论数
答：
```sql
SELECT platform, COUNT(*) AS comment_cnt
FROM comments_all
WHERE substr(comment_time, 1, 7) = '2025-01'
GROUP BY platform
ORDER BY comment_cnt DESC;
```

问：2023 年黄山接待游客人次数
答：
```sql
SELECT year, value, unit
FROM economy_yearly
WHERE region = '黄山' AND indicator = '接待游客人次数' AND year = 2023;
```
"""


def schema_prompt() -> str:
    """拼成给模型的表结构说明。"""
    lines = ["【可用表与视图】"]
    for name, desc in {**TABLES, **VIEWS}.items():
        lines.append(f"- {name}：{desc}")
    lines.append("")
    lines.append("【建表语句】")
    lines.append(SCHEMA_DDL)
    lines.append(FIELD_NOTES)
    lines.append(FEW_SHOT)
    return "\n".join(lines)


SYSTEM_PROMPT = """你是「黄山鱼灯传播效能数据库」的自然语言转 SQL 助手。
你的唯一任务：把用户的中文问题写成一条可以在 SQLite 上直接执行的只读 SQL。

【硬性规则】
1. 只输出一条 SQL，放在 ```sql 代码块里，不要解释、不要多余文字。
2. 只能 SELECT（或 WITH ... SELECT）。禁止 INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/ATTACH/PRAGMA/REPLACE。
3. 只能使用下面列出的表和视图，字段名必须与建表语句完全一致，绝不能编造字段。
4. 不要查询 sqlite_master、sqlite_schema 等系统表。
5. 聚合结果要给列起中文或英文别名（如 comment_cnt），便于阅读。
6. 除“前 N”“最高/最低 N”这类问题外，默认加上 LIMIT 200。
8. 只 SELECT 回答问题所必需的列：问“有多少条”就给一个计数列，问“前 5 个省份”就只给省份和数量，
   不要把无关字段（链接、ID、正文、其它指标）一并查出来。
7. 如果问题无法用这些表回答（例如问真实店名、问未来数据），输出：
   ```sql
   SELECT '无法回答：该问题超出本库数据范围' AS message;
   ```

""" + schema_prompt()


REPAIR_PROMPT = """上一条 SQL 没能通过校验或执行失败，请修正后重新输出一条 SQL。

【原问题】
{question}

【上一条 SQL】
```sql
{sql}
```

【失败原因】
{error}

只输出修正后的 SQL，放在 ```sql 代码块里。仍然只能是只读 SELECT，且只能使用给定表和字段。
"""


SUMMARY_PROMPT = """下面是用户问题和 SQL 查询结果，请用两句中文给出结论。
要求：只描述数据里能看出的事实，不要编造原因或建议；数值要写清口径（例如“按评论记录数”）。

【问题】
{question}

【SQL】
{sql}

【结果（前 20 行）】
{table}
"""
