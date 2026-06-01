---
name: bilibili-search
description: 在 Bilibili 根据自然语言描述精确搜索和推荐视频。触发条件：B站搜索、找视频、视频推荐、Bilibili 搜索、精确查找B站内容、备考找视频、学习资料搜索、搜B站、B站找课、在B站搜等请求。
user-invocable: true
---

# Bilibili 视频搜索与智能推荐

根据用户需求描述，在 Bilibili 精确搜索、匹配并推荐视频。结合视频元数据、评论分析和字幕摘要进行多维度评分。

## 工作流程

### 第 1 步：意图分析（Claude 处理）

解析用户需求，提取：
- **主题/知识领域**：用户想学什么？
- **内容类型偏好**：教程/讲解/例题/实操/复习/总结？
- **难度级别**：入门/进阶/考研/期末？
- **时长偏好**：短视频/长视频/系列课程？
- **特殊需求**：需字幕？需例题？需实战？

### 第 2 步：搜索策略

生成 2-4 组搜索关键词，从广泛到精确：
- 第 1 轮：宽泛主题关键词（如 "高等数学"）
- 第 2 轮：加修饰词（如 "高数 期末 复习 知识点"）
- 第 3 轮：特定知识点（如 "高数 极限 例题 讲解"）

可以用不同排序方式（totalrank + click）各搜一轮。

### 第 3 步：获取视频详情

对候选视频批量获取：
- 标题、简介、标签、时长、分区
- 播放量、点赞、投币、收藏、评论数
- 字幕可用性（是否有人工字幕/AI字幕）

### 第 4 步：评论分析

获取热门候选的评论，分析：
- 评论中与用户需求相关的关键词提及密度
- 高赞评论作为质量信号
- 代表性的正面评论作为推荐依据

### 第 5 步：评分与排序

多维度评分（0.0-1.0）：

| 维度 | 权重 | 说明 |
|------|------|------|
| 内容相关性 | 30% | 标题/描述/标签与关键词匹配度 |
| 用户参与度 | 20% | 播放/点赞/投币/收藏的对数综合得分 |
| 评论质量 | 15% | 正面评论比例 + 关键词密度 |
| 内容质量 | 20% | 字幕摘要分析结果（需深度分析） |
| 时效性 | 10% | 发布时间衰减（半年内满分） |
| 信号冗余度 | 5% | 跨多组关键词被命中的次数 |

无深度分析时自动降级，权重重新分配。

### 第 6 步：深度内容分析（可选）

对排名前 3 的视频调用 `bilibili-subtitle` 技能：
- 提取字幕并生成 AI 摘要
- 获得内容质量信号反馈到评分中
- 提供内容要点给用户

### 第 7 步：生成推荐

结构化输出推荐结果，包含：
- 视频信息（标题、UP主、链接、时长）
- 评分和分维度得分
- 推荐理由
- 内容摘要（如有深度分析）

## 快速参考

| 操作 | 命令 |
|------|------|
| 搜索 | `pixi run python -m bilibili_search search "<关键词>" --json` |
| 视频信息 | `pixi run python -m bilibili_search info "<bvid>" --json` |
| 评论 | `pixi run python -m bilibili_search comments "<bvid>" --json` |
| 推荐 | `pixi run python -m bilibili_search recommend "<描述>" --json` |
| 环境检查 | `pixi run python -m bilibili_search --check` |

## 推荐命令示例

```bash
# 基本推荐（仅元数据评分）
pixi run python -m bilibili_search recommend "高数期末考试复习 知识点讲解 例题" \
  --keywords "高等数学 期末,高数 例题 讲解,高数 知识点 总结" \
  --max-results 10 --json

# 带深度分析（分析前 3 个候选的字幕内容）
pixi run python -m bilibili_search recommend "线性代数 考研 基础课" \
  --keywords "线性代数 考研,线代 基础 精讲,线性代数 零基础" \
  --deep 3 --max-results 5 --json
```

## 输出格式

```json
{
  "query": "用户原始查询",
  "search_keywords": ["关键词1", "关键词2"],
  "total_candidates": 45,
  "recommendations": [
    {
      "rank": 1,
      "bvid": "BV1xx411c7mD",
      "title": "视频标题",
      "author": "UP主名",
      "duration_seconds": 1800,
      "duration_display": "30:00",
      "play_count": 500000,
      "like_count": 12000,
      "comment_count": 800,
      "pubdate_display": "2025-12-15",
      "has_subtitle": true,
      "score": 0.92,
      "breakdown": {
        "relevance": 0.95,
        "popularity": 0.88,
        "comment_quality": 0.90,
        "content_quality": 0.91,
        "freshness": 0.85
      },
      "why_recommend": ["标题与需求高度匹配", "高热度视频", "有字幕"],
      "url": "https://www.bilibili.com/video/BV1xx411c7mD",
      "content_summary": { ... }
    }
  ],
  "generated_at": "2026-05-30 12:00:00"
}
```

## 集成

- **bilibili-subtitle**：用于深度内容分析（提取字幕并生成摘要），不可用时自动降级
- **WBI 签名**：自动处理，密钥缓存 24 小时，签名过期自动刷新重试

## 注意事项

- 纯标准库实现，零外部 Python 依赖，仅需 Python 3.11+
- 搜索 API 需要 WBI 签名，首次使用会自动获取并缓存密钥
- 评论分析为浅层关键词统计，深度语义判断由 Claude 完成
- bilibili-subtitle 深度分析较慢（每个视频约 30-120 秒），建议仅对前 2-3 个候选使用
