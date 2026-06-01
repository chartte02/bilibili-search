# CLAUDE.md — bilibili-search 项目

## 项目定位

B 站视频搜索与智能推荐工具。在对话中根据自然语言描述的需求，精确搜索、匹配并推荐 B 站视频。

纯标准库 Python 实现，零外部依赖。通过 Claude Code Skill 机制集成到对话中。

## 命令

```bash
pixi run python -m bilibili_search --check          # 环境检查
pixi run python -m bilibili_search search "<关键词>"  # 搜索视频
pixi run python -m bilibili_search info <bvid>       # 视频详情
pixi run python -m bilibili_search comments <bvid>   # 获取评论
pixi run python -m bilibili_search recommend "<描述>" --json  # 智能推荐
```

## 技能体系

本项目包含以下技能：

### bilibili-search（本项目核心技能）
触发条件：B站搜索、找视频、视频推荐、Bilibili 搜索、备考找视频、学习资料搜索、搜B站、B站找课
工作流程：意图分析 → 多关键词搜索 → 获取视频详情 → 评论分析 → 评分排序 → 推荐输出

### bilibili-subtitle（辅助技能，可选）
触发条件：Bilibili URL、BV ID、提取字幕、视频摘要
用于深度内容分析：提取字幕、AI 摘要。不可用时自动降级。

## 用户偏好

### 当前学习场景
- 科目：信号与系统
- 目标：期末备考
- 教材：吴大正版

### 内容风格偏好
*（用户收藏视频后自动更新）*
- 偏好内容风格：待积累
- 不依赖 UP 主加权，聚焦内容风格匹配

### 搜索策略
- 自动生成 2-4 组关键词（宽泛→精确）
- 偏好匹配的视频 +30% 权重
- 风格关键词自动追加到搜索中

## 记忆文件

项目记忆存储在 `memory/` 目录下：
- `memory/bilibili_favorites.md` — 收藏视频清单
- `memory/bilibili_preferences.md` — 内容风格偏好推导

每次对话开始时应读取这些文件。用户收藏视频或表达偏好时，主动更新这些文件。

## 用户交互约定

- 使用中文交流
- 每条消息前加 emoji
- 结尾加"嘻嘻~"
- 推荐结果先在对话中展示摘要，用户说「整理报告」或「打开面板」时生成 HTML
