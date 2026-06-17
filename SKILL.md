---
name: dep-checker
description: >
  Cross-platform skill dependency scanner. Works with Claude Code,
  Codex, OpenCode, OpenClaw, and any agent that uses file-based skills.
  Scan a skill for dependencies and verify they are installed locally.
  Shows what a skill needs before installing it.
  TRIGGER when: user pastes a skill install command (e.g. "npx skills add
  owner/repo@skill"), a GitHub/git URL to a skill repo, says "install
  skill" or "add skill", asks about dependencies ("check dependencies",
  "what does this skill need", "missing dependencies", "skill deps"),
  or when a skill fails and the cause might be missing dependencies.
  Also trigger after find-skills locates a skill and the user confirms
  they want to install — always run dep-checker BEFORE the actual install.
  Even if the user pastes a raw install command directly without going
  through find-skills, intercept it and run the pre-install scan first.
---

# Dependency Checker

Cross-platform pre-install dependency scanner for AI agent skills.
Works with Claude Code, Codex, OpenCode, OpenClaw, and any agent that
uses file-based skill definitions (markdown instructions + scripts).

Scans a skill's files for every dependency it requires — CLI tools,
runtimes, npm/pip packages, MCP servers — and checks each one against
the local system.

**Primary purpose:** run before installing a skill so the user sees a
clear "what you'll need" report before committing.

## When to Use

- **Direct install command:** User pastes `npx skills add ...` or a
  git/GitHub URL — intercept, scan first, then install.
- **find-skills integration:** After find-skills locates a skill and the
  user says yes, run dep-checker *before* `npx skills add`.
- **Post-install audit:** When a skill errors out and you suspect
  missing dependencies.
- **Bulk scan:** Periodic health check on all installed skills.
- **Team handoff:** Before sharing a skill with teammates.

## Integration with find-skills

The recommended flow when a user asks to find and install a skill:

```
User: "find me a skill for X"
  ↓
find-skills → searches, presents options
  ↓
User: "install it"
  ↓
dep-checker → scan the skill source BEFORE installing
  ↓
  ┌─────────────────────────────────────────┐
  │ Dependencies for "react-best-practices": │
  │   [OK]      node >=18      → 24.15.0    │
  │   [OK]      npm >=9        → 11.12.1    │
  │   [MISSING] playwright     → not found  │
  │                                         │
  │ 2 of 3 dependencies satisfied.           │
  │ Install missing deps first? [Y/n]       │
  └─────────────────────────────────────────┘
  ↓
User confirms → install deps → then npx skills add
```

### How to Trigger This Flow

When find-skills presents a skill and the user wants to install:

1. **Clone to temp** — download the skill repo to a temp directory
   without installing it:
   ```bash
   # For GitHub-based skills
   git clone --depth 1 --filter=blob:none --sparse \
     https://github.com/<owner>/<repo> /tmp/dep-scan-<skill>
   cd /tmp/dep-scan-<skill> && git sparse-checkout set <skill-path>
   ```

2. **Run the scanner** on the temp directory:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/scan_deps.py" "/tmp/dep-scan-<skill>/<skill-path>"
   ```

3. **Show the report** — present the dependency table to the user.

4. **Offer choices:**
   - Install missing dependencies, then install the skill
   - Install the skill anyway (deps might be optional)
   - Cancel

5. **Clean up** the temp directory after:
   ```bash
   rm -rf /tmp/dep-scan-<skill>
   ```

If git clone fails (repo not accessible, network issue), skip the
pre-scan and tell the user — don't block the install.

## Direct Install Command / URL

When a user pastes a skill install command or repo URL directly
(without going through find-skills), intercept it and scan first.

### Recognize These Patterns

```
npx skills add owner/repo@skill-name
npx skills add owner/repo
https://github.com/owner/repo
https://github.com/owner/repo/tree/main/skills/skill-name
git clone https://github.com/owner/repo.git
```

### Flow

1. **Parse the source** — extract `owner/repo` and optional `skill-path`
   from the command or URL.

2. **Clone to temp** (same as find-skills flow):
   ```bash
   git clone --depth 1 --filter=blob:none --sparse \
     https://github.com/<owner>/<repo> /tmp/dep-scan-<skill>
   cd /tmp/dep-scan-<skill> && git sparse-checkout set <skill-path>
   ```

3. **Scan** the cloned directory:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/scan_deps.py" "/tmp/dep-scan-<skill>/<skill-path>"
   ```

4. **Show the report** and ask:
   - "Install missing deps first, then install the skill?"
   - "Skip check and install anyway?"
   - "Cancel?"

5. **Proceed** based on user choice. Clean up temp dir after.

6. **If clone fails** (private repo, network error), tell the user and
   offer to run the install command directly without pre-scanning.

### Example

```
User: npx skills add vercel-labs/agent-skills@react-best-practices

Agent: Before installing, let me check what this skill needs...

Dependencies for "react-best-practices":
  [OK]      node >=18    → 24.15.0
  [OK]      npm >=9      → 11.12.1
  [MISSING] playwright   → not found

1 missing dependency. Install playwright first? [Y/n]
```

## Standalone Usage

The scanner is a standalone Python script (zero external deps, stdlib
only). Any agent or user can call it directly:

### Detect Agent Platforms
```bash
python scan_deps.py --detect
```
Auto-discovers skill directories for Claude Code, Codex, OpenCode,
OpenClaw on the current machine.

### Scan a Single Skill
```bash
python scan_deps.py "<skill-directory>"
```

### Scan All Skills (All Detected Agents)
```bash
python scan_deps.py --all
```

### Scan a Custom Skills Directory
```bash
python scan_deps.py --all --skills-dir "/path/to/skills"
```

For Claude Code users, the path is:
```bash
python "${CLAUDE_SKILL_DIR}/scripts/scan_deps.py" --all
```

## Reading the Report

The scanner outputs JSON. Each entry:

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

Group into three buckets for the user:

| Bucket | Meaning | Action |
|--------|---------|--------|
| Found & OK | Installed, version OK | No action |
| Found & outdated | Installed but old | Suggest upgrade |
| Missing | Not on PATH | Offer to install |

## Offering to Install Dependencies

For missing/outdated deps, use the platform-appropriate package manager:

| Platform | Managers (try in order) |
|----------|------------------------|
| Windows  | `winget`, `scoop`, `chocolatey` |
| macOS    | `brew` |
| Linux    | `apt`, `dnf`, `pacman` |

Only suggest commands the system actually has. Always ask the user
before running any install command — never auto-install.

## Detection Rules

The scanner checks these sources, in order:

### 1. Frontmatter Fields
- `compatibility` — declared tool/runtime requirements
- `dependencies` — explicit package list
- `metadata.requires` — nested requirements

### 2. Bash Code Blocks
Extract tool invocations from fenced code blocks. Match against a
dictionary of 25+ known CLI tools with platform-specific install hints.

### 3. Script Files (`scripts/`)
- Shebangs (`#!/usr/bin/env node`)
- JS/TS imports (`import ... from 'pkg'`, `require('pkg')`)
- Python imports (`import pkg`, `from pkg import ...`)
- `package.json` dependencies
- `requirements.txt` entries

### 4. MCP Server References
Patterns like `mcp__<server>__` in code or frontmatter.

### 5. Implicit Runtime Hints
File extensions → required runtime (`.py` → Python, `.ts` → Node, etc.)

## Notes

- The scanner is heuristic — it catches common patterns but may miss
  exotic setups. When in doubt, read the skill's README.
- Windows `python3` automatically falls back to `python`.
- Python import names are mapped to pip package names
  (`yaml` → `pyyaml`, `cv2` → `opencv-python`, etc.).
- For pre-install scans of remote skills, the temp clone is shallow
  and sparse — it downloads minimal data.
