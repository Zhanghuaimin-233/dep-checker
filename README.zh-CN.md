# dep-checker

[English](README.md) | 中文

跨平台 AI agent skill 依赖扫描器。支持 Claude Code、Codex、OpenCode、OpenClaw 及任何使用文件定义 skill 的 agent。

## 功能

扫描 skill 的所有依赖 — CLI 工具、运行时、npm/pip 包、MCP 服务器 — 并与本机环境比对，报告已安装、缺失、过时的依赖。

### 五层扫描

| 层级 | 检测来源 | 说明 |
|------|---------|------|
| 1. Frontmatter | SKILL.md YAML 头 | `compatibility`、`dependencies` 字段 |
| 2. 代码块 | markdown 中的 bash 代码块 | 命令行工具调用，匹配 25+ 已知工具字典 |
| 3. 脚本文件 | `scripts/` 目录 | shebang 行、JS/TS import、Python import、package.json、requirements.txt |
| 4. MCP 引用 | 指令文件中的 `mcp__<name>__` | MCP 服务器引用 |
| 5. 文件扩展名 | 目录中所有文件 | `.py` → Python、`.ts` → Node、`.go` → Go、`.rs` → Rust |

### 智能修正

- Windows 上 `python3` 自动回退到 `python`
- Python import 名映射到 pip 包名（`yaml` → `pyyaml`、`cv2` → `opencv-python`、`PIL` → `Pillow` 等 16 组）
- 根据当前平台（Windows/macOS/Linux）提供对应的安装建议

## 使用

```bash
# 扫描单个 skill
python scan_deps.py /path/to/skill

# 扫描所有已安装的 skill（自动探测各 agent 目录）
python scan_deps.py --all

# 探测本机有哪些 agent 的 skill 目录
python scan_deps.py --detect

# 指定自定义目录扫描
python scan_deps.py --all --skills-dir /path/to/skills
```

### `--detect` 输出示例

```json
{
  "detected": [
    { "agent": "claude-code", "path": "~/.claude/skills", "skill_count": 8 }
  ]
}
```

### 扫描报告示例

```json
{
  "name": "node",
  "type": "cli",
  "sources": ["bash block in SKILL.md", "shebang in cdp-proxy.mjs"],
  "installed": true,
  "installed_version": "24.15.0",
  "install_hint": "winget install OpenJS.NodeJS"
}
```

## 支持的 Agent

| Agent | Skill 目录 |
|-------|-----------|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.codex/agents/` |
| OpenCode | `~/.opencode/skills/` |
| OpenClaw | `~/.openclaw/skills/` |

其他 agent 可通过 `--skills-dir` 手动指定目录。

## 环境要求

- Python 3.8+
- 零外部依赖（仅使用标准库）

## 安装

```bash
git clone https://github.com/Zhanghuaimin-233/dep-checker.git
```

或直接下载 `scripts/scan_deps.py` 单文件使用。

## 许可证

MIT
