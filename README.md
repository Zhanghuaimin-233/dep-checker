# dep-checker

English | [中文](README.zh-CN.md)

Cross-platform skill dependency scanner for AI agent skills. Works with Claude Code, Codex, OpenCode, OpenClaw, and any agent that uses file-based skills.

## What it does

Scans a skill's files for all dependencies it requires — CLI tools, runtimes, npm/pip packages, MCP servers — and checks each one against the local system. Reports what's installed, what's missing, and what's outdated.

## Usage

```bash
# Scan a single skill
python scan_deps.py /path/to/skill

# Scan all skills (auto-detect agent directories)
python scan_deps.py --all

# Detect agent skill directories on this machine
python scan_deps.py --detect

# Scan a custom skills directory
python scan_deps.py --all --skills-dir /path/to/skills
```

## Detection

The scanner checks 5 layers:

1. **Frontmatter** — `compatibility`, `dependencies` fields
2. **Bash code blocks** — CLI tool invocations in markdown
3. **Script files** — shebangs, JS/TS imports, Python imports, package.json, requirements.txt
4. **MCP server references** — `mcp__<server>__` patterns
5. **File extensions** — `.py` → Python, `.ts` → Node, etc.

## Requirements

- Python 3.8+
- No external dependencies (stdlib only)

## Supported Agents

| Agent | Skill Directory |
|-------|----------------|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.codex/agents/` |
| OpenCode | `~/.opencode/skills/` |
| OpenClaw | `~/.openclaw/skills/` |

## License

MIT
