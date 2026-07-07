---
name: bilibili-search
description: 在 Bilibili 根据自然语言描述精确搜索和推荐视频。触发条件：B站搜索、找视频、视频推荐、Bilibili 搜索、精确查找B站内容、备考找视频、学习资料搜索、搜B站、B站找课、在B站搜等请求。
user-invocable: true
---

# Bilibili 视频搜索与智能推荐 v2

根据用户需求描述，在 Bilibili 精确搜索、匹配并推荐视频。v2 新增：用户画像个性化、兴趣引擎、LLM语义分析、Agent多轮搜索。

## 工作流程

### 第 1 步：意图分析（Claude 处理）

解析用户需求，提取：
- **主题/知识领域**：用户想学什么？
- **内容类型偏好**：教程/讲解/例题/实操/复习/总结？
- **难度级别**：入门/进阶/专业？
- **时长偏好**：短视频/长视频/系列课程？
- **特殊需求**：需字幕？需实战？

### 第 2 步：搜索策略（v2 增强）

生成 2-4 组搜索关键词，从广泛到精确。**v2 新增同义词自动扩展**：
- 原始关键词 + 同义词变体（如 "高数" 自动扩展为 "高等数学"）
- 中英文混合匹配（"机器学习" ↔ "machine learning"）

### 第 3 步：获取视频详情

对候选视频批量获取元数据、统计数据和字幕可用性。**v2 新增**：412风控自动回退、字幕文本直取。

### 第 4 步：评论分析（v2 增强）

- **浅层分析**：关键词密度 + 正面比例 + 代表性评论
- **LLM语义分析**（可选）：情感倾向 + 相关度评分 + 要点提取

### 第 5 步：评分与排序（v2 8维）

| 维度 | 权重 | 说明 |
|------|------|------|
| 内容相关性 | 25% | 标题/描述/标签匹配（含同义词） |
| 用户参与度 | 15% | 播放/点赞/投币/收藏（分区自适应） |
| 评论质量 | 10% | 正面比例 + 关键词 + LLM语义 |
| 内容质量 | 15% | 字幕摘要分析（深度分析时） |
| 时效性 | 8% | 发布时间衰减（半年内满分） |
| 信号冗余度 | 5% | 跨多组关键词命中次数 |
| **兴趣匹配度** | 12% | 🆕 基于用户画像的个人化评分 |
| **语义相关性** | 10% | 🆕 LLM评论语义分析 |

无深度分析时自动降级，权重重新分配。

### 第 6 步：深度内容分析（可选）

对排名前 3 的视频调用 `bilibili-subtitle` 技能提取字幕并生成 AI 摘要。

### 第 7 步：生成推荐

结构化输出推荐结果，包含评分细分、推荐理由、内容摘要。**v2 新增**：兴趣匹配细分、画像反馈信号。

## 快速参考

| 操作 | 命令 |
|------|------|
| 环境检查 | `pixi run python -m bilibili_search --check` |
| 搜索 | `pixi run python -m bilibili_search search "<关键词>" --json` |
| 视频信息 | `pixi run python -m bilibili_search info "<bvid>" --json` |
| 评论 | `pixi run python -m bilibili_search comments "<bvid>" --json` |
| 推荐 | `pixi run python -m bilibili_search recommend "<描述>" --json` |
| 个性化推荐 🆕 | `pixi run python -m bilibili_search recommend "<描述>" --profile --json` |
| Agent多轮搜索 🆕 | `pixi run python -m bilibili_search agent-search "<描述>" --json` |
| 用户画像 🆕 | `pixi run python -m bilibili_search profile` |

## v2 新增能力

### 用户画像系统

- 自动从搜索query中提取兴趣信号（权重 +0.15/次）
- 指数衰减：7天未接触的兴趣权重自动衰减5%
- 画像持久化到 `~/.claude/bilibili_profile.json`
- `--profile` 选项启用个性化推荐

### 同义词匹配

- 内置80+组中英混合同义词（"高数"↔"高等数学"↔"advanced math"）
- 搜索和评分阶段均自动使用

### LLM 语义分析（可选）

- 评论情感分析：positive/negative/neutral/mixed
- 内容质量评估：基于字幕文本的语义相关性
- 查询分解：模糊需求→精确子查询（Agent模式）
- 需配置 `OPENAI_API_KEY` 或 `--api-key` 参数

### Agent 多轮搜索

- 自动拆解复杂需求为多个搜索子目标
- 串行多轮搜索，跨轮去重
- `agent-search` 子命令一键使用

## 集成

- **bilibili-subtitle**：用于深度内容分析（提取字幕并生成摘要），不可用时自动降级
- **WBI 签名**：自动处理，密钥缓存 24 小时，签名过期自动刷新重试
- **LLM（OpenAI SDK）**：可选，用于评论语义分析和查询分解

## 注意事项

- 核心依赖：Python 3.11+、openai、httpx
- 搜索 API 需要 WBI 签名，首次使用会自动获取并缓存密钥
- 字幕获取支持 412 风控自动回退
- bilibili-subtitle 深度分析较慢（每个视频约 30-120 秒），建议仅对前 2-3 个候选使用
- LLM 语义分析为可选功能，无 API Key 时自动降级
