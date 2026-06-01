# bilibili-search

Bilibili 视频搜索与智能推荐 — Claude Code 技能。

根据自然语言描述的学习需求，在 B 站精确搜索、匹配并推荐视频。

## 安装

```bash
cd project/bilibili-search
bash install.sh
```

## 依赖

- Python 3.11+
- pixi 包管理器
- 零外部 Python 依赖（纯标准库）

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

# 智能推荐
pixi run python -m bilibili_search recommend "高数期末考试复习" \
  --keywords "高等数学 期末,高数 例题 讲解" \
  --max-results 10 --json
```

## 可选：深度内容分析

安装 [bilibili-subtitle](https://github.com/HamsteRider-m/bilibili-subtitle) 后可使用 `--deep N` 参数对前 N 个候选项进行字幕提取和 AI 摘要。

## 项目结构

```
bilibili-search/
├── SKILL.md              # Claude Code 技能定义
├── README.md
├── pixi.toml             # Pixi 环境
├── pyproject.toml
├── install.sh
├── bilibili_search/
│   ├── __init__.py
│   ├── __main__.py       # CLI 入口
│   ├── wbi_sign.py       # WBI 签名
│   ├── search.py         # 搜索 API
│   ├── video_info.py     # 视频信息 API
│   ├── comments.py       # 评论 API
│   ├── ranker.py         # 排序引擎
│   ├── recommend.py      # 推荐编排
│   ├── contract.py       # bilibili-subtitle 集成
│   ├── errors.py         # 错误分类
│   └── cache.py          # 缓存
├── references/
│   ├── api.md
│   └── wbi.md
├── schemas/
│   └── recommendation_schema.json
├── tests/
├── docs/
│   └── optimization-plan.md  # 优化方案
└── reports/
    └── 信号与系统-期末备考-20260530.html  # 示例 HTML 面板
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
| 字幕文本 | BBDown + bilibili-subtitle | 人工字幕、AI 生成字幕、ASR 语音转文字 |
| 观众反馈 | 评论 API | 评论文本、点赞数、回复数 |
| UP 主信息 | 视频信息 API | UP 主名称、粉丝数 |

### ❌ 当前无法获取的

| 数据层 | 说明 |
|--------|------|
| 视频画面（视觉内容） | 无法分析 PPT 图表、黑板板书、公式推导过程、动画演示 |
| 弹幕语义 | 弹幕 API 可用但返回 Protobuf 格式，尚未实现 |
| 视频帧级分析 | 无帧抽取 + 多模态理解能力 |
| UP 主历史内容 | 无法跨视频做 UP 主的内容风格一致性分析 |

**核心局限**：目前只能分析视频的**语言层**（人说的话 + 观众反馈），无法分析**视觉层**（黑板上写了什么、PPT 长什么样）。对于数学/工程类课程，板书和图表往往承载了关键的推导过程，这是当前推荐系统无法获取的信息。

### 对推荐准确度的影响

- 对于以口头讲解为主的课程（文史哲、编程教学），字幕分析已经足够
- 对于依赖板书/图示的课程（数理化、电路、信号与系统），缺少视觉层意味着无法评估板书质量和图示清晰度
- 当前推荐评分主要依赖元数据信号（播放量、点赞、评论关键词），内容层面的判断仍需要用户自己点进去看

## 未来扩展计划

### 📋 短期（可近期实现）

| 功能 | 描述 | 复杂度 |
|------|------|--------|
| 弹幕分析 | 接入弹幕 API，解析 Protobuf，分析弹幕情感和知识密度 | 低 |
| 搜索结果二次过滤 | 对低播放量/低质量结果自动过滤，提升推荐精度 | 低 |
| 按分区筛选 | 支持按 B 站内容分区（知识、科技、公开课等）筛选 | 低 |
| CLI 结果导出 | `--output html` 直接生成 HTML 面板报告 | 低 |

### 🎯 中期（需要一定开发）

| 功能 | 描述 | 复杂度 |
|------|------|--------|
| 用户风格记忆持久化 | 将 HTML 面板中的 localStorage 收藏数据同步到 Claude 的 memory 系统 | 中 |
| 跨会话收藏同步 | 不同科目/时间的收藏统一管理，支持导出/导入 | 中 |
| 视频内容大纲生成 | 从字幕 + 章节信息自动生成知识点大纲和时间戳索引 | 中 |
| 相似视频推荐 | 基于标签和弹幕构建视频内容向量，做相似推荐 | 中 |

### 🚀 长期（需要更多基础设施）

| 功能 | 描述 | 复杂度 |
|------|------|--------|
| 视频帧抽取 + 多模态分析 | 关键帧截图 → Claude Vision 分析画面内容（板书质量、图表清晰度、PPT 设计） | 高 |
| 知识点图谱构建 | 从多个视频字幕中提取知识点，构建课程知识图谱 | 高 |
| 学习进度追踪 | 记录用户学习进度，推荐下一个知识点 | 高 |
| 跨平台内容聚合 | 同时搜索 B 站、慕课、YouTube，跨平台推荐 | 高 |

## 技能触发

在 Claude Code 对话中，当用户表达以下需求时自动触发：
- "在B站搜一下..."
- "帮我找B站上..."
- "B站有没有讲..."
- "视频推荐..."
- "备考找视频..."
