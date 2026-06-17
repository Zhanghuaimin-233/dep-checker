#!/usr/bin/env python3
"""
Scan an AI agent skill/plugin for dependencies and check local availability.

Works with: Claude Code, Codex, OpenCode, OpenClaw, and any agent that
uses file-based skill definitions (markdown instructions + scripts).

Usage:
  python scan_deps.py <skill-dir>              Scan one skill
  python scan_deps.py --all                    Scan ~/.claude/skills/
  python scan_deps.py --all --skills-dir PATH  Scan a custom skills directory
  python scan_deps.py --detect                 Auto-detect agent skill dirs
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ── Known CLI tools ──────────────────────────────────────────────────
# Maps command name → (description, install_hint per platform)
KNOWN_TOOLS = {
    "node": ("Node.js runtime", "winget install OpenJS.NodeJS", "brew install node", "sudo apt install nodejs"),
    "npm": ("Node package manager", "comes with Node.js", "comes with Node.js", "sudo apt install npm"),
    "npx": ("Node package executor", "comes with npm", "comes with npm", "comes with npm"),
    "python": ("Python interpreter", "winget install Python.Python.3", "brew install python3", "sudo apt install python3"),
    "python3": ("Python 3 interpreter", "winget install Python.Python.3", "brew install python3", "sudo apt install python3"),
    "pip": ("Python package installer", "python -m ensurepip", "python3 -m ensurepip", "sudo apt install python3-pip"),
    "pip3": ("Python 3 package installer", "python -m ensurepip", "python3 -m ensurepip", "sudo apt install python3-pip"),
    "git": ("Git VCS", "winget install Git.Git", "brew install git", "sudo apt install git"),
    "gh": ("GitHub CLI", "winget install GitHub.cli", "brew install gh", "sudo apt install gh"),
    "docker": ("Docker", "winget install Docker.DockerDesktop", "brew install --cask docker", "sudo apt install docker.io"),
    "cargo": ("Rust package manager", "winget install Rustlang.Rustup", "brew install rust", "sudo apt install cargo"),
    "go": ("Go compiler", "winget install GoLang.Go", "brew install go", "sudo apt install golang-go"),
    "java": ("Java runtime", "winget install EclipseAdoptium.Temurin.21.JDK", "brew install openjdk", "sudo apt install default-jdk"),
    "ffmpeg": ("FFmpeg media tool", "winget install Gyan.FFmpeg", "brew install ffmpeg", "sudo apt install ffmpeg"),
    "curl": ("HTTP client", "built-in on Windows 10+", "built-in", "sudo apt install curl"),
    "wget": ("File downloader", "winget install GNU.WGet2", "brew install wget", "sudo apt install wget"),
    "rg": ("ripgrep fast search", "winget install BurntSushi.ripgrep.MSVC", "brew install ripgrep", "sudo apt install ripgrep"),
    "jq": ("JSON processor", "winget install jqlang.jq", "brew install jq", "sudo apt install jq"),
    "make": ("Build automation", "comes with MinGW/MSYS2", "comes with Xcode CLI tools", "sudo apt install make"),
    "cmake": ("CMake build system", "winget install Kitware.CMake", "brew install cmake", "sudo apt install cmake"),
    "uv": ("Python package installer (fast)", "pip install uv", "brew install uv", "pip install uv"),
    "pnpm": ("Fast npm alternative", "npm install -g pnpm", "brew install pnpm", "npm install -g pnpm"),
    "yarn": ("Node package manager", "npm install -g yarn", "brew install yarn", "npm install -g yarn"),
    "bun": ("JS runtime + bundler", "winget install Oven-sh.Bun", "brew install bun", "curl -fsSL https://bun.sh/install | bash"),
    "deno": ("JS/TS runtime", "winget install DenoLand.Deno", "brew install deno", "curl -fsSL https://deno.land/install.sh | sh"),
    "rustc": ("Rust compiler", "winget install Rustlang.Rustup", "brew install rust", "sudo apt install rustc"),
    "chrome": ("Google Chrome", "winget install Google.Chrome", "brew install --cask google-chrome", "sudo apt install google-chrome-stable"),
    "chromium": ("Chromium browser", "winget install Chromium.Chromium", "brew install --cask chromium", "sudo apt install chromium-browser"),
}

# Python stdlib modules to exclude from import scanning
PYTHON_STDLIB = {
    "abc", "aifc", "argparse", "array", "ast", "asynchat", "asyncio", "asyncore",
    "atexit", "base64", "bdb", "binascii", "binhex", "bisect", "builtins",
    "calendar", "cgi", "cgitb", "chunk", "cmath", "cmd", "code", "codecs",
    "codeop", "collections", "colorsys", "compileall", "concurrent", "configparser",
    "contextlib", "contextvars", "copy", "copyreg", "cProfile", "crypt", "csv",
    "ctypes", "curses", "dataclasses", "datetime", "dbm", "decimal", "difflib",
    "dis", "distutils", "doctest", "email", "encodings", "enum", "errno",
    "faulthandler", "fcntl", "filecmp", "fileinput", "fnmatch", "fractions",
    "ftplib", "functools", "gc", "getopt", "getpass", "gettext", "glob", "grp",
    "gzip", "hashlib", "heapq", "hmac", "html", "http", "idlelib", "imaplib",
    "imghdr", "imp", "importlib", "inspect", "io", "ipaddress", "itertools",
    "json", "keyword", "lib2to3", "linecache", "locale", "logging", "lzma",
    "mailbox", "mailcap", "marshal", "math", "mimetypes", "mmap", "modulefinder",
    "multiprocessing", "netrc", "nis", "nntplib", "numbers", "operator", "optparse",
    "os", "ossaudiodev", "pathlib", "pdb", "pickle", "pickletools", "pipes",
    "pkgutil", "platform", "plistlib", "poplib", "posix", "posixpath", "pprint",
    "profile", "pstats", "pty", "pwd", "py_compile", "pyclbr", "pydoc",
    "queue", "quopri", "random", "re", "readline", "reprlib", "resource",
    "rlcompleter", "runpy", "sched", "secrets", "select", "selectors", "shelve",
    "shlex", "shutil", "signal", "site", "smtpd", "smtplib", "sndhdr", "socket",
    "socketserver", "spwd", "sqlite3", "sre_compile", "sre_constants", "sre_parse",
    "ssl", "stat", "statistics", "string", "stringprep", "struct", "subprocess",
    "sunau", "symtable", "sys", "sysconfig", "syslog", "tabnanny", "tarfile",
    "telnetlib", "tempfile", "termios", "test", "textwrap", "threading", "time",
    "timeit", "tkinter", "token", "tokenize", "tomllib", "trace", "traceback",
    "tracemalloc", "tty", "turtle", "turtledemo", "types", "typing",
    "unicodedata", "unittest", "urllib", "uu", "uuid", "venv", "warnings",
    "wave", "weakref", "webbrowser", "winreg", "winsound", "wsgiref", "xdrlib",
    "xml", "xmlrpc", "zipapp", "zipfile", "zipimport", "zlib",
    # common internal/re-exported
    "_thread", "__future__", "typing_extensions",
}

# JS/TS built-in modules to exclude
JS_BUILTINS = {
    "fs", "path", "os", "http", "https", "net", "tls", "crypto", "stream",
    "buffer", "url", "querystring", "util", "events", "child_process",
    "cluster", "dgram", "dns", "domain", "perf_hooks", "process", "punycode",
    "readline", "repl", "string_decoder", "timers", "tty", "v8", "vm", "worker_threads",
    "zlib", "assert", "async_hooks", "diagnostics_channel", "inspector", "module",
    "trace_events", "wasi", "node:", "fs/promises", "path/posix", "path/win32",
    "readline/promises", "stream/promises", "stream/web", "timers/promises",
    "util/types", "test", "sea", "sqlite",
}


def detect_platform():
    """Detect OS and available package managers."""
    if sys.platform == "win32":
        pm = None
        for candidate in ["winget", "scoop", "choco"]:
            if shutil.which(candidate):
                pm = candidate
                break
        return "windows", pm
    elif sys.platform == "darwin":
        return "macos", "brew" if shutil.which("brew") else None
    else:
        pm = None
        for candidate in ["apt", "dnf", "pacman"]:
            if shutil.which(candidate):
                pm = candidate
                break
        return "linux", pm


def get_install_hint(tool_name):
    """Get platform-appropriate install hint for a tool."""
    info = KNOWN_TOOLS.get(tool_name)
    if not info:
        return None
    platform, _ = detect_platform()
    _, win, mac, linux = info
    if platform == "windows":
        return win
    elif platform == "macos":
        return mac
    return linux


# Python import name → actual pip package name
PIP_NAME_MAP = {
    "yaml": "pyyaml",
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "usb": "pyusb",
    "serial": "pyserial",
    "gi": "PyGObject",
    "wx": "wxPython",
    "attr": "attrs",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "magic": "python-magic",
    "lxml": "lxml",
    "Bio": "biopython",
    "git": "GitPython",
    "dotenv": "python-dotenv",
}

# Windows: python3 doesn't exist, fallback to python
_WINDOWS_TOOL_FALLBACKS = {
    "python3": "python",
    "pip3": "pip",
}


def check_tool_installed(name):
    """Check if a CLI tool is on PATH. Returns version string or None."""
    actual_name = name
    if sys.platform == "win32" and name in _WINDOWS_TOOL_FALLBACKS:
        actual_name = _WINDOWS_TOOL_FALLBACKS[name]
    path = shutil.which(actual_name)
    if not path:
        return None
    # Try common version flags
    for flag in ["--version", "-v", "version", "-V"]:
        try:
            r = subprocess.run(
                [actual_name, flag],
                capture_output=True, text=True, timeout=5,
                shell=(sys.platform == "win32"),
            )
            output = (r.stdout + r.stderr).strip()
            if output:
                first_line = output.split("\n")[0].strip()
                # Extract version number
                m = re.search(r"(\d+\.\d+[\.\d]*)", first_line)
                if m:
                    return m.group(1)
                return first_line[:80]
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            continue
    return "installed (version unknown)"


def parse_frontmatter(text):
    """Extract YAML frontmatter from SKILL.md content."""
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return {}
    raw = m.group(1)
    result = {}
    # Simple key extraction (not full YAML parser to avoid dependency)
    for line in raw.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if val:
                result[key] = val
    return result


def extract_bash_blocks(text):
    """Extract all bash/sh code blocks from markdown."""
    pattern = r"```(?:bash|sh|shell|powershell|cmd|zsh)\s*\n(.*?)```"
    return re.findall(pattern, text, re.DOTALL | re.IGNORECASE)


def extract_commands_from_bash(code):
    """Extract CLI tool names from bash code."""
    tools = set()
    for line in code.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Remove env var assignments at start
        line = re.sub(r"^\w+=\S+\s+", "", line)
        # Extract first word (the command)
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        # Strip path prefix
        cmd = os.path.basename(cmd)
        # Strip extensions
        cmd = re.sub(r"\.(exe|cmd|bat|ps1)$", "", cmd, flags=re.IGNORECASE)
        if cmd in KNOWN_TOOLS:
            tools.add(cmd)
        # Check for npx/pnpm dlx/yarn dlx patterns
        # Only treat as package if it looks like a scoped or multi-char package name,
        # not a subcommand like "skills", "init", "create-", etc.
        if cmd in ("npx", "pnpm", "yarn") and len(parts) > 1:
            pkg = parts[1].lstrip("-")
            if not pkg.startswith("-") and pkg not in ("dlx", "exec", "create", "init"):
                # Only if it looks like a package name (has @, hyphen, or is long)
                if pkg.startswith("@") or "-" in pkg or len(pkg) > 6:
                    tools.add(f"npm:{pkg}")
    return tools


def scan_js_imports(filepath):
    """Scan JS/TS file for import/require statements."""
    deps = set()
    try:
        text = Path(filepath).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return deps
    # import ... from 'pkg'
    for m in re.finditer(r"""(?:import|from)\s+.*?['"]([^'".][^'"]*?)['"]""", text):
        pkg = m.group(1)
        # Skip relative imports and builtins
        if pkg.startswith(".") or pkg.startswith("node:"):
            continue
        # Get package name (handle scoped packages)
        parts = pkg.split("/")
        name = parts[0] if not parts[0].startswith("@") else "/".join(parts[:2])
        if name not in JS_BUILTINS:
            deps.add(f"npm:{name}")
    # require('pkg')
    for m in re.finditer(r"""require\(\s*['"]([^'".][^'"]*?)['"]""", text):
        pkg = m.group(1)
        if pkg.startswith(".") or pkg.startswith("node:"):
            continue
        parts = pkg.split("/")
        name = parts[0] if not parts[0].startswith("@") else "/".join(parts[:2])
        if name not in JS_BUILTINS:
            deps.add(f"npm:{name}")
    return deps


def scan_python_imports(filepath):
    """Scan Python file for import statements."""
    deps = set()
    try:
        text = Path(filepath).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return deps
    for line in text.split("\n"):
        line = line.strip()
        # import pkg
        m = re.match(r"^import\s+(\w+)", line)
        if m:
            name = m.group(1)
            if name not in PYTHON_STDLIB:
                pip_name = PIP_NAME_MAP.get(name, name)
                deps.add(f"pip:{pip_name}")
        # from pkg import ...
        m = re.match(r"^from\s+(\w+)\s+import", line)
        if m:
            name = m.group(1)
            if name not in PYTHON_STDLIB:
                pip_name = PIP_NAME_MAP.get(name, name)
                deps.add(f"pip:{pip_name}")
    return deps


def scan_package_json(skill_dir):
    """Scan package.json for dependencies."""
    deps = set()
    pj = Path(skill_dir) / "package.json"
    if not pj.exists():
        return deps
    try:
        data = json.loads(pj.read_text(encoding="utf-8"))
        for section in ("dependencies", "devDependencies", "peerDependencies"):
            for pkg in data.get(section, {}):
                deps.add(f"npm:{pkg}")
    except (json.JSONDecodeError, OSError):
        pass
    return deps


def scan_requirements_txt(skill_dir):
    """Scan requirements.txt for Python dependencies."""
    deps = set()
    for name in ("requirements.txt", "requirements-dev.txt"):
        p = Path(skill_dir) / name
        if not p.exists():
            continue
        try:
            for line in p.read_text(encoding="utf-8").split("\n"):
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("-"):
                    continue
                # Strip version specifiers
                pkg = re.split(r"[>=<!~\[]", line)[0].strip()
                if pkg:
                    deps.add(f"pip:{pkg}")
        except OSError:
            pass
    return deps


# Instruction file names used by different agents
INSTRUCTION_FILES = [
    "SKILL.md",          # Claude Code, OpenClaw
    "AGENT.md",          # Codex
    "INSTRUCTIONS.md",   # Generic
    "instructions.md",   # Generic (lowercase)
    "README.md",         # Fallback — many skills use README as primary doc
    "skill.md",          # Case variant
    "agent.md",          # Case variant
]


def find_instruction_file(skill_dir):
    """Find the primary instruction markdown file for any agent's skill."""
    for name in INSTRUCTION_FILES:
        p = skill_dir / name
        if p.exists():
            return p
    # Fallback: any .md file at root level
    for p in sorted(skill_dir.glob("*.md")):
        return p
    return None


def scan_skill(skill_dir):
    """Scan a single skill directory. Returns list of dependency dicts."""
    skill_dir = Path(skill_dir)
    if not skill_dir.is_dir():
        return {"error": f"Not a directory: {skill_dir}"}

    deps = {}  # name → {type, source, ...}

    def add_dep(name, dtype, source, required_version=None):
        if name not in deps:
            deps[name] = {
                "name": name,
                "type": dtype,
                "sources": [],
                "required_version": required_version,
            }
        deps[name]["sources"].append(source)

    # ── 1. Scan instruction file (SKILL.md / AGENT.md / etc.) ────────
    skill_md = find_instruction_file(skill_dir)
    if skill_md is not None:
        try:
            text = skill_md.read_text(encoding="utf-8")
        except OSError:
            text = ""
        fm = parse_frontmatter(text)

        # Check compatibility field
        if "compatibility" in fm:
            add_dep("compatibility-declaration", "info", f"frontmatter: compatibility = {fm['compatibility']}")

        # Check dependencies field
        if "dependencies" in fm:
            for dep in fm["dependencies"].split(","):
                dep = dep.strip()
                if dep:
                    add_dep(dep, "declared", "frontmatter: dependencies")

        # Scan bash code blocks
        for block in extract_bash_blocks(text):
            for tool in extract_commands_from_bash(block):
                if tool.startswith("npm:"):
                    add_dep(tool[4:], "npm-package", "bash block in SKILL.md")
                else:
                    add_dep(tool, "cli", "bash block in SKILL.md")

    # ── 2. Scan scripts/ directory ────────────────────────────────────
    scripts_dir = skill_dir / "scripts"
    if scripts_dir.is_dir():
        for f in scripts_dir.rglob("*"):
            if not f.is_file():
                continue
            suffix = f.suffix.lower()

            # Check shebangs
            try:
                first_line = f.read_text(encoding="utf-8", errors="replace").split("\n")[0]
            except OSError:
                first_line = ""
            if first_line.startswith("#!"):
                if "node" in first_line:
                    add_dep("node", "cli", f"shebang in {f.name}")
                elif "python" in first_line:
                    add_dep("python3", "cli", f"shebang in {f.name}")

            # JS/TS files
            if suffix in (".js", ".ts", ".mjs", ".cjs", ".mts", ".cts"):
                for dep in scan_js_imports(f):
                    if dep.startswith("npm:"):
                        add_dep(dep[4:], "npm-package", f"import in {f.name}")
                    else:
                        add_dep(dep, "cli", f"import in {f.name}")

            # Python files
            elif suffix == ".py":
                for dep in scan_python_imports(f):
                    if dep.startswith("pip:"):
                        add_dep(dep[4:], "pip-package", f"import in {f.name}")
                    else:
                        add_dep(dep, "cli", f"import in {f.name}")

    # ── 3. Scan package.json / requirements.txt ───────────────────────
    for dep in scan_package_json(skill_dir):
        if dep.startswith("npm:"):
            add_dep(dep[4:], "npm-package", "package.json")

    for dep in scan_requirements_txt(skill_dir):
        if dep.startswith("pip:"):
            add_dep(dep[4:], "pip-package", "requirements.txt")

    # ── 4. Check MCP server references ────────────────────────────────
    if skill_md is not None and skill_md.exists():
        try:
            text = skill_md.read_text(encoding="utf-8")
        except OSError:
            text = ""
        for m in re.finditer(r"mcp__([\w-]+)__", text):
            add_dep(f"mcp:{m.group(1)}", "mcp-server", f"{skill_md.name} reference")

    # ── 5. Check implicit runtime needs ───────────────────────────────
    all_files = list(skill_dir.rglob("*"))
    file_exts = {f.suffix.lower() for f in all_files if f.is_file()}
    if file_exts & {".js", ".ts", ".mjs", ".cjs", ".mts", ".cts"}:
        add_dep("node", "cli", "JS/TS files present")
    if file_exts & {".py"}:
        add_dep("python3", "cli", "Python files present")
    if file_exts & {".go"}:
        add_dep("go", "cli", "Go files present")
    if file_exts & {".rs"}:
        add_dep("cargo", "cli", "Rust files present")

    # ── 6. Check local availability ───────────────────────────────────
    results = []
    for name, info in sorted(deps.items()):
        dtype = info["type"]
        entry = {
            "name": name,
            "type": dtype,
            "sources": info["sources"],
            "required_version": info.get("required_version"),
            "installed": False,
            "installed_version": None,
            "install_hint": None,
        }

        if dtype == "cli":
            ver = check_tool_installed(name)
            entry["installed"] = ver is not None
            entry["installed_version"] = ver
            entry["install_hint"] = get_install_hint(name)
        elif dtype == "npm-package":
            # Check global npm
            try:
                r = subprocess.run(
                    ["npm", "list", "-g", "--depth=0", name],
                    capture_output=True, text=True, timeout=10,
                    shell=(sys.platform == "win32"),
                )
                entry["installed"] = name in r.stdout
                if entry["installed"]:
                    m = re.search(r"@\S+", r.stdout.split(name)[1][:30])
                    if m:
                        entry["installed_version"] = m.group(0)
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                pass
            entry["install_hint"] = f"npm install -g {name}"
        elif dtype == "pip-package":
            try:
                r = subprocess.run(
                    [sys.executable, "-m", "pip", "show", name],
                    capture_output=True, text=True, timeout=10,
                )
                if r.returncode == 0:
                    entry["installed"] = True
                    for line in r.stdout.split("\n"):
                        if line.startswith("Version:"):
                            entry["installed_version"] = line.split(":", 1)[1].strip()
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                pass
            entry["install_hint"] = f"pip install {name}"
        elif dtype == "mcp-server":
            entry["installed"] = None  # Can't easily check
            entry["install_hint"] = f"Configure MCP server '{name}' in your agent's settings"
        elif dtype == "declared":
            entry["installed"] = None
            entry["install_hint"] = f"Check skill docs for: {name}"
        elif dtype == "info":
            continue  # Skip info entries

        results.append(entry)

    return results


def detect_skill_dirs():
    """Auto-detect skill directories for known agent platforms."""
    home = Path.home()
    candidates = [
        ("claude-code", home / ".claude" / "skills"),
        ("claude-code-project", Path.cwd() / ".claude" / "skills"),
        ("openclaw", home / ".openclaw" / "skills"),
        ("codex", home / ".codex" / "agents"),
        ("opencode", home / ".opencode" / "skills"),
        ("opencode-plugins", home / ".config" / "opencode" / "plugins"),
    ]
    found = []
    for name, path in candidates:
        if path.is_dir():
            found.append((name, path))
    return found


def scan_skills_dir(skills_base):
    """Scan all skills in a directory. Returns dict of skill_name → deps."""
    output = {}
    for d in sorted(skills_base.iterdir()):
        if not d.is_dir():
            continue
        # Accept any directory that has at least one instruction file or scripts/
        has_instructions = find_instruction_file(d) is not None
        has_scripts = (d / "scripts").is_dir()
        if has_instructions or has_scripts:
            output[d.name] = scan_skill(d)
    return output


def main():
    parser = argparse.ArgumentParser(
        description="Scan AI agent skills for dependencies (Claude Code, Codex, OpenCode, OpenClaw)"
    )
    parser.add_argument("skill_dir", nargs="?", help="Path to a single skill directory to scan")
    parser.add_argument("--all", action="store_true", help="Scan all skills in detected or specified dirs")
    parser.add_argument("--skills-dir", help="Custom skills directory to scan (use with --all)")
    parser.add_argument("--detect", action="store_true", help="Detect agent skill directories on this machine")
    args = parser.parse_args()

    if args.detect:
        found = detect_skill_dirs()
        if not found:
            print(json.dumps({"detected": [], "message": "No agent skill directories found"}))
        else:
            print(json.dumps({
                "detected": [{"agent": name, "path": str(p), "skill_count": len(list(p.iterdir()))}
                             for name, p in found]
            }, indent=2))
        return

    if args.skills_dir:
        skills_base = Path(args.skills_dir)
        if not skills_base.is_dir():
            print(json.dumps({"error": f"Not a directory: {skills_base}"}))
            return
        output = scan_skills_dir(skills_base)
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return

    if args.all:
        # Scan all detected agent skill dirs
        found = detect_skill_dirs()
        if not found:
            print(json.dumps({"error": "No agent skill directories found. Use --skills-dir to specify one."}))
            return
        all_output = {}
        for agent_name, skills_base in found:
            agent_output = scan_skills_dir(skills_base)
            if agent_output:
                all_output[agent_name] = agent_output
        print(json.dumps(all_output, indent=2, ensure_ascii=False))
        return

    if args.skill_dir:
        result = scan_skill(args.skill_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    # No args: scan all detected
    found = detect_skill_dirs()
    if not found:
        print(json.dumps({"error": "No skill directory specified and no agent skills dirs found.\n"
                           "Usage: scan_deps.py <dir> | --all | --detect"}))
        return
    all_output = {}
    for agent_name, skills_base in found:
        agent_output = scan_skills_dir(skills_base)
        if agent_output:
            all_output[agent_name] = agent_output
    print(json.dumps(all_output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
