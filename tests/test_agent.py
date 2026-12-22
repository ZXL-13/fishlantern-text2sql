# -*- coding: utf-8 -*-
from app.agent import Text2SQLAgent
from app.llm import LLMConfig, LLMError


class DummyLLM:
    """按剧本返回 SQL，用来测“校验拦截 → 修复一次”这条路径。"""

    def __init__(self, first_sql: str, fixed_sql: str = ""):
        self.config = LLMConfig(api_key="sk-test")
        self.first_sql = first_sql
        self.fixed_sql = fixed_sql
        self.repair_calls = 0

    def generate_sql(self, question):
        return self.first_sql, self.first_sql

    def repair_sql(self, question, sql, error):
        self.repair_calls += 1
        return self.fixed_sql, self.fixed_sql

    def summarize(self, question, sql, table):
        return "（测试摘要）"


class BrokenLLM:
    config = LLMConfig(api_key="sk-test")

    def generate_sql(self, question):
        raise LLMError("模拟网络失败")

    def repair_sql(self, question, sql, error):
        raise LLMError("模拟网络失败")

    def summarize(self, question, sql, table):
        raise LLMError("模拟网络失败")


def test_mock_mode_answers(db_path):
    turn = Text2SQLAgent(db_path=db_path, enable_llm=False).ask("抖音评论数最多的前 5 个省份")
    assert turn.mode == "mock" and turn.df is not None and not turn.df.empty
    assert turn.guard.ok


def test_guard_rejection_then_repair(db_path):
    llm = DummyLLM("DROP TABLE weibo_posts",
                   "SELECT ip_region, COUNT(*) AS c FROM douyin_comments "
                   "WHERE ip_region IS NOT NULL GROUP BY ip_region ORDER BY c DESC LIMIT 5")
    turn = Text2SQLAgent(db_path=db_path, llm=llm).ask("抖音评论数最多的前 5 个省份")
    assert llm.repair_calls == 1 and turn.retries == 1 and turn.repaired
    assert turn.mode == "llm" and turn.df is not None and len(turn.df) == 5


def test_repair_still_bad_falls_back(db_path):
    llm = DummyLLM("SELECT * FROM users", "SELECT * FROM users")
    turn = Text2SQLAgent(db_path=db_path, llm=llm).ask("随便问问")
    assert turn.mode == "mock" and turn.df is not None
    assert "未通过" in turn.fallback_reason


def test_llm_failure_falls_back(db_path):
    turn = Text2SQLAgent(db_path=db_path, llm=BrokenLLM()).ask("评分最高的 5 家民宿")
    assert turn.mode == "mock" and turn.df is not None
    assert "模型调用失败" in turn.fallback_reason


def test_unknown_question_gets_overview(db_path):
    turn = Text2SQLAgent(db_path=db_path, enable_llm=False).ask("明天天气怎么样")
    assert turn.df is not None and not turn.df.empty


def test_trace_is_recorded(db_path):
    turn = Text2SQLAgent(db_path=db_path, enable_llm=False).ask("各平台评论数")
    assert any("校验通过" in s for s in turn.trace)
