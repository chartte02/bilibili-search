#!/bin/bash
# bilibili-search 技能安装脚本
# 用法：bash install.sh

set -e

SKILL_NAME="bilibili-search"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== 安装 ${SKILL_NAME} ==="
echo ""

# 1. 检查 Python 版本
echo "📋 检查 Python 版本..."
PYTHON_VERSION=$(python --version 2>&1 | grep -oP '\d+\.\d+' | head -1)
if [ -z "$PYTHON_VERSION" ]; then
    echo "❌ 未找到 Python，请安装 Python 3.11+"
    exit 1
fi

echo "   Python 版本: $PYTHON_VERSION"

# 2. 检查 pixi
echo "📋 检查 pixi..."
if ! command -v pixi &> /dev/null; then
    echo "❌ 未找到 pixi，请先安装 pixi: https://pixi.sh"
    exit 1
fi
echo "   ✅ pixi 已安装"

# 3. 安装环境
echo "📦 安装 Python 环境..."
cd "$SCRIPT_DIR"
pixi install

echo ""

# 4. 创建技能符号链接
SKILLS_DIR="$HOME/.claude/skills"
if [ -d "$SKILLS_DIR" ]; then
    LINK_PATH="$SKILLS_DIR/${SKILL_NAME}"
    if [ -L "$LINK_PATH" ]; then
        rm "$LINK_PATH"
    fi
    ln -s "$SCRIPT_DIR" "$LINK_PATH"
    echo "🔗 已创建符号链接: $LINK_PATH -> $SCRIPT_DIR"
fi

# 5. 检查 bilibili-subtitle 可用性
echo ""
echo "📋 检查 bilibili-subtitle..."
SUBTITLE_DIR="$HOME/.agents/skills/bilibili-subtitle"
if [ -d "$SUBTITLE_DIR" ]; then
    echo "   ✅ bilibili-subtitle 已安装（深度内容分析可用）"
else
    echo "   ⚠️  bilibili-subtitle 未安装（深度内容分析不可用）"
    echo "   安装方法: 参考 https://github.com/HamsteRider-m/bilibili-subtitle"
fi

echo ""
echo "=== 安装完成 ==="
echo ""
echo "验证安装: cd $SCRIPT_DIR && pixi run python -m bilibili_search --check"
