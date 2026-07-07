# bilibili-search v2

Bilibili 视频搜索与智能推荐 — Claude Code 技能。

根据自然语言描述的学习需求，在 B 站精确搜索、匹配并推荐视频。
v2 新增：用户画像个性化、兴趣引擎、LLM语义分析、Agent多轮搜索。

## 参考与致谢

本项目的用户画像引擎、兴趣评分策略、Agent多轮搜索循环等设计，
参考了 [xiaoyaya191/bilibili_learning_bot](https://github.com/xiaoyaya191/bilibili_learning_bot)
（v3.0.1, MIT License）的优秀架构——一个能让 AI 替你管 B 站的全功能学习机器人。

## 安装

```bash
cd project/bilibili-search
bash install.sh
```

## 依赖

- Python 3.11+
- pixi 包管理器
- openai >= 1.0.0（可选，LLM语义分析）
- httpx >= 0.27.0

## 使用

```bash
# 环境检查
pixi run python -m bilibili_search --check

# 搜索视频
pixi run python -m bilibili_search search "高等数学"

# 获取视频详情
pixi run python -m bilibili_search info BV1xx411c7mD

# 获取评论
pixi run python -m bilibili_search comments BV1xx411c7mD

# 智能推荐（v1兼容）
pixi run python -m bilibili_search recommend "高数期末考试复习" \
  --keywords "高等数学 期末,高数 例题 讲解" \
  --max-results 10 --json

# 🆕 个性化推荐（v2，启用用户画像 + LLM语义）
pixi run python -m bilibili_search recommend "Agent开发教程" \
  --profile --use-llm --json

# 🆕 Agent 多轮搜索（v2）
pixi run python -m bilibili_search agent-search "系统学习推荐系统和多Agent协作"

# 🆕 查看用户画像（v2）
pixi run python -m bilibili_search profile
```

## v2 新能力

| 能力 | 说明 |
|------|------|
| 🧠 **用户画像** | 自动积累兴趣信号 + 指数衰减，持久化到 `~/.claude/bilibili_profile.json` |
| 🎯 **兴趣评分** | 4策略增强：精确匹配 + 同义词 + 探索加成 + 排除惩罚 |
| 📝 **同义词匹配** | 80+组中英文同义词（"高数"↔"高等数学"↔"advanced math"） |
| 🤖 **LLM语义分析** | 评论情感分析 + 内容质量评估 + 查询分解（需 OpenAI API Key） |
| 🔁 **Agent多轮搜索** | 复杂需求自动拆解→多轮搜索→跨轮去重汇总 |
| 📺 **字幕鲁棒获取** | 412风控自动回退链（player/wbi/v2 → player/v2 → AI字幕检测） |
| 📊 **8维评分** | 新增 interest_match + semantic_relevance 维度，分区自适应流行度权重 |

## 可选：深度内容分析

安装 [bilibili-subtitle](https://github.com/HamsteRider-m/bilibili-subtitle) 后可使用 `--deep N` 参数对前 N 个候选项进行字幕提取和 AI 摘要。

## 项目结构

```
bilibili-search/
├── SKILL.md                 # Claude Code 技能定义
├── README.md
├── pixi.toml                # Pixi 环境
├── pyproject.toml
├── install.sh
├── bilibili_search/
│   ├── __init__.py          # v2.0.0
│   ├── __main__.py          # CLI 入口（6个子命令）
│   ├── wbi_sign.py          # WBI 签名
│   ├── search.py            # 搜索 API（含同义词扩展）
│   ├── video_info.py        # 视频信息 API（412字幕回退）
│   ├── comments.py          # 评论 API（LLM语义增强）
│   ├── ranker.py            # 8维评分引擎
│   ├── recommend.py         # 推荐编排器
│   ├── contract.py          # bilibili-subtitle 集成
│   ├── subtitles.py         # 🆕 字幕获取（412回退链）
│   ├── profile.py           # 🆕 用户画像引擎
│   ├── interest_engine.py   # 🆕 4策略兴趣评分
│   ├── llm_service.py       # 🆕 LLM统一接口
│   ├── agent_loop.py        # 🆕 Agent多轮搜索
│   ├── synonym_dict.py      # 🆕 同义词映射表
│   ├── errors.py            # 错误分类
│   └── cache.py             # 缓存
├── references/
│   ├── api.md
│   └── wbi.md
├── schemas/
│   └── recommendation_schema.json
└── tests/
```

## 技能触发

在 Claude Code 对话中，当用户表达以下需求时自动触发：
- "在B站搜一下..."
- "帮我找B站上..."
- "B站有没有讲..."
- "视频推荐..."
- "备考找视频..."

## 当前能力边界

### ✅ 能获取的

| 数据层 | 来源 | 说明 |
|--------|------|------|
| 视频元数据 | B站搜索/信息 API | 标题、简介、标签、时长、分区、播放量、点赞、投币、收藏、分享、发布时间 |
| 字幕文本 | 直取或 bilibili-subtitle | 人工字幕、AI 生成字幕、412风控自动回退 |
| 观众反馈 | 评论 API | 评论文本、点赞数、回复数、LLM语义情感 |
| UP 主信息 | 视频信息 API | UP 主名称、UID |
| 用户画像 | 本地 JSON | 兴趣权重、搜索历史、收藏视频（跨会话持久化） |

### ❌ 当前无法获取的

| 数据层 | 说明 |
|--------|------|
| 视频画面（视觉内容） | 无法分析 PPT 图表、黑板板书、公式推导过程、动画演示 |
| 弹幕语义 | 弹幕 API 可用但返回 Protobuf 格式，尚未实现 |
| 视频帧级分析 | 无帧抽取 + 多模态理解能力 |
| UP 主历史内容 | 无法跨视频做 UP 主的内容风格一致性分析 |

**核心局限**：目前只能分析视频的**语言层**（人说的话 + 观众反馈），无法分析**视觉层**。对于数学/工程类课程，板书和图表往往承载了关键的推导过程。
