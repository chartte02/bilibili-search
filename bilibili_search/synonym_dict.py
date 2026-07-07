"""同义词映射表 — 支持中英文混合匹配。

用于搜索引擎扩展和兴趣匹配。规范词 -> 变体列表。
"""

# ─── 学科/领域 ───

SYNONYM_MAP: dict[str, list[str]] = {
    # AI / 机器学习
    "机器学习": ["机器学习", "machine learning", "ML", "统计学习"],
    "深度学习": ["深度学习", "deep learning", "DL", "神经网络", "neural network"],
    "自然语言处理": ["自然语言处理", "NLP", "natural language processing", "文本处理"],
    "计算机视觉": ["计算机视觉", "CV", "computer vision", "图像识别", "视觉"],
    "强化学习": ["强化学习", "reinforcement learning", "RL"],
    "大模型": ["大模型", "LLM", "large language model", "大语言模型", "基础模型", "foundation model"],

    # Agent / AI 应用
    "AI Agent": ["AI Agent", "智能体", "agent", "AI 代理", "人工智能代理", "LLM Agent"],
    "多智能体": ["多智能体", "multi-agent", "多 Agent", "Agent 协作"],
    "MCP": ["MCP", "Model Context Protocol", "模型上下文协议"],
    "RAG": ["RAG", "检索增强生成", "retrieval augmented generation"],
    "Claude Code": ["Claude Code", "claude code", "Claude CLI"],
    "提示工程": ["提示工程", "prompt engineering", "提示词", "prompt"],

    # 推荐系统
    "推荐系统": ["推荐系统", "推荐算法", "recommendation system", "个性化推荐", "recommender"],
    "协同过滤": ["协同过滤", "collaborative filtering", "CF"],
    "用户画像": ["用户画像", "user profile", "用户建模", "user modeling"],

    # 编程/开发
    "Python": ["Python", "python", "py"],
    "编程": ["编程", "programming", "coding", "开发", "代码"],
    "全栈": ["全栈", "full stack", "前后端"],

    # 数学
    "高等数学": ["高等数学", "高数", "advanced math", "微积分", "calculus"],
    "线性代数": ["线性代数", "线代", "linear algebra"],
    "概率论": ["概率论", "概率统计", "概率", "probability", "statistics"],

    # 难度级别
    "入门": ["入门", "零基础", "beginner", "新手", "小白", "初学者", "tutorial"],
    "进阶": ["进阶", "高级", "advanced", "深入", "精通"],
    "实战": ["实战", "项目", "project", "hands-on", "实践", "动手", "实操"],

    # 内容类型
    "教程": ["教程", "tutorial", "课程", "course", "教学", "讲解"],
    "论文": ["论文", "paper", "学术", "research"],
    "面试": ["面试", "interview", "求职", "八股文"],
}

# 反转索引：变体 -> 规范词（自动构建）
_reverse_index: dict[str, str] | None = None


def build_reverse_index() -> dict[str, str]:
    """构建反转索引：变体 -> 规范词。"""
    global _reverse_index
    if _reverse_index is not None:
        return _reverse_index
    ri: dict[str, str] = {}
    for canonical, variants in SYNONYM_MAP.items():
        for variant in variants:
            ri[variant.lower()] = canonical
    _reverse_index = ri
    return ri


def resolve_synonym(word: str) -> str:
    """将变体映射到规范形式。若无匹配则返回原词。"""
    ri = build_reverse_index()
    return ri.get(word.lower(), word)


def get_all_variants(canonical: str) -> list[str]:
    """获取规范词的所有变体（含规范词本身）。"""
    return SYNONYM_MAP.get(canonical, [canonical])


def expand_query(keywords: list[str]) -> list[str]:
    """扩展查询关键词列表，加入同义词变体。

    每个关键词最多取前 3 个变体，避免查询过长。
    """
    expanded: list[str] = []
    for kw in keywords:
        canonical = resolve_synonym(kw)
        variants = get_all_variants(canonical)
        # 取前 3 个变体
        expanded.extend(variants[:3])
    # 去重并保持顺序
    seen: set[str] = set()
    result: list[str] = []
    for w in expanded:
        if w.lower() not in seen:
            seen.add(w.lower())
            result.append(w)
    return result
