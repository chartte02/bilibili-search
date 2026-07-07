"""Agent 多轮搜索循环 — 拆解复杂需求 → 多轮搜索 → 汇总推荐。

借鉴 bilibili_learning_bot brain/_brain_loop.py 和 services/agent_service.py。
"""

import time
from dataclasses import dataclass, field
from pathlib import Path

from .search import SearchResult
from .video_info import VideoDetail
from .profile import UserProfile


@dataclass
class AgentGoal:
    """高层用户意图，拆解为子目标。"""
    description: str = ""
    sub_goals: list[str] = field(default_factory=list)
    context: dict = field(default_factory=dict)


@dataclass
class AgentPlan:
    """单个子目标的搜索执行计划。"""
    keywords: list[str] = field(default_factory=list)
    order: str = "totalrank"
    expected_count: int = 10
    filters: dict = field(default_factory=dict)


@dataclass
class AgentRound:
    """单轮搜索结果。"""
    plan: AgentPlan = field(default_factory=AgentPlan)
    results: list[SearchResult] = field(default_factory=list)
    candidates: list[VideoDetail] = field(default_factory=list)
    insights: str = ""


class SearchAgent:
    """多轮 B站搜索 Agent。

    工作流程：
    1. plan() — Claude/LM 将模糊查询拆解为 2-3 个 AgentPlan
    2. execute() — 串行执行每轮搜索（尊重 B站 API 限流）
    3. synthesize() — 跨轮去重、交叉排序、生成汇总
    """

    def __init__(self, profile: UserProfile | None = None):
        self._profile = profile
        self._seen_bvids: set[str] = set()

    def plan(self, query: str) -> tuple[AgentGoal, list[AgentPlan]]:
        """根据用户需求生成搜索计划。

        plan() 是 Claude 的"钩子"——Claude Code 理解 query 后调用此方法。
        当前提供默认的单轮计划，Claude 可以在对话中覆盖。
        """
        goal = AgentGoal(
            description=query,
            sub_goals=[query],
            context={"original_query": query},
        )

        # 默认策略：生成 2 组关键词（宽泛 + 精确）
        plans = [
            AgentPlan(
                keywords=[query],
                order="totalrank",
                expected_count=10,
            ),
        ]

        # 尝试扩展关键词
        try:
            from .synonym_dict import expand_query
            expanded = expand_query([query])
            if len(expanded) > 3:
                plans.append(AgentPlan(
                    keywords=expanded[:5],
                    order="click",
                    expected_count=5,
                ))
        except Exception:
            pass

        return goal, plans

    def execute(
        self,
        plans: list[AgentPlan],
        recommend_func=None,
        max_results: int = 10,
    ) -> list[AgentRound]:
        """串行执行多轮搜索。

        Args:
            plans: 搜索计划列表
            recommend_func: recommend() 函数引用（避免循环导入）
            max_results: 每轮最大结果数

        Returns:
            AgentRound 列表
        """
        if recommend_func is None:
            from .recommend import recommend
            recommend_func = recommend

        rounds: list[AgentRound] = []
        for i, plan in enumerate(plans):
            try:
                report = recommend_func(
                    query=plan.keywords[0] if plan.keywords else "测试",
                    keywords=plan.keywords,
                    max_results=max_results,
                    profile=self._profile,
                )

                # 收集 BV 号用于去重
                for rec in report.recommendations:
                    self._seen_bvids.add(rec.get("bvid", ""))

                agent_round = AgentRound(
                    plan=plan,
                    insights=f"第 {i+1}/{len(plans)} 轮: "
                             f"候选 {report.total_candidates} → "
                             f"推荐 {len(report.recommendations)} 个",
                )
                rounds.append(agent_round)

            except Exception as e:
                agent_round = AgentRound(
                    plan=plan,
                    insights=f"第 {i+1}/{len(plans)} 轮失败: {e}",
                )
                rounds.append(agent_round)

            # 避免 API 限流
            if i < len(plans) - 1:
                time.sleep(1)

        return rounds

    def synthesize(
        self,
        rounds: list[AgentRound],
        original_query: str,
    ) -> dict:
        """汇总多轮搜索为统一推荐结果。"""
        all_insights = [r.insights for r in rounds if r.insights]
        successful_rounds = [r for r in rounds if r.insights and "失败" not in r.insights]

        return {
            "query": original_query,
            "total_rounds": len(rounds),
            "successful_rounds": len(successful_rounds),
            "unique_videos_seen": len(self._seen_bvids),
            "round_insights": all_insights,
            "agent_profile_applied": self._profile is not None,
        }

    async def search(
        self,
        query: str,
        max_rounds: int = 3,
        recommend_func=None,
    ) -> tuple[list[AgentRound], dict]:
        """完整 Agent 搜索 = plan → execute → synthesize。"""
        goal, plans = self.plan(query)
        # 限制最大轮数
        plans = plans[:max_rounds]
        rounds = self.execute(plans, recommend_func=recommend_func)
        summary = self.synthesize(rounds, query)
        return rounds, summary
