import fnmatch
import json
import ntpath
import os
import re
import shutil
import subprocess

from core import projects
from manager import ENGINE_DIR

SKILL_NAME = "grep"
SKILL_DESCRIPTION = "Search text in files inside the linked project using a regular expression."
SKILL_READ_ONLY = True
SKILL_REQUIRES_PROJECT = True
SKILL_PARAMETERS = {
    "pattern": {"type": "string", "description": "Regular expression to search for"},
    "path": {"type": "string", "description": "Relative path inside the project (optional)"},
    "glob": {"type": "string", "description": "Optional file glob, such as *.py"},
    "case_insensitive": {"type": "boolean", "description": "Ignore letter case"},
    "output_mode": {"type": "string", "description": "Output mode: content, files, or count"},
    "context_lines": {"type": "integer", "description": "Number of surrounding lines for content mode"},
    "max_results": {"type": "integer", "description": "Maximum results to return (default 100)"},
}
SKILL_REQUIRED_PARAMS = ["pattern"]

_MAX_OUTPUT_CHARS = 8000
_MAX_FALLBACK_FILE_SIZE = 2 * 1024 * 1024
_SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def _find_rg():
    executable = shutil.which("rg")
    if executable:
        return executable
    for name in ("rg.exe", "rg"):
        candidate = os.path.join(ENGINE_DIR, name)
        if os.path.isfile(candidate):
            return candidate
    return None


def _project_path(path):
    if not isinstance(path, str) or os.path.isabs(path) or ntpath.splitdrive(path)[0]:
        return None, None
    root = projects.resolve("")
    resolved = projects.resolve(path)
    if not root or not resolved:
        return None, None
    return root, resolved


def _display_path(path):
    path = path.replace("\\", "/")
    return path[2:] if path.startswith("./") else path


def _format_output(mode, matches, contexts, max_results, context_lines):
    if mode == "files":
        paths = []
        seen = set()
        for path, _line_number, _text in matches:
            if path not in seen:
                paths.append(path)
                seen.add(path)
        limited = len(paths) > max_results
        output = "\n".join(paths[:max_results])
    elif mode == "count":
        counts = {}
        for path, _line_number, _text in matches:
            counts[path] = counts.get(path, 0) + 1
        paths = list(counts)
        limited = len(paths) > max_results
        output = "\n".join(f"{path}:{counts[path]}" for path in paths[:max_results])
    else:
        selected = matches[:max_results]
        limited = len(matches) > max_results
        selected_keys = {(path, line_number) for path, line_number, _text in selected}
        rows = {}
        for path, line_number, text in selected:
            rows[(path, line_number)] = (True, text)
        if context_lines:
            for path, line_number, text in contexts:
                if (path, line_number) in rows:
                    continue
                if any(
                    match_path == path and abs(match_line - line_number) <= context_lines
                    for match_path, match_line in selected_keys
                ):
                    rows[(path, line_number)] = (False, text)
        output = "\n".join(
            f"{path}:{line_number}:{text}" if is_match
            else f"{path}-{line_number}-{text}"
            for (path, line_number), (is_match, text) in sorted(rows.items())
        )

    if not output:
        output = "No matches found."
    if limited:
        output += f"\nResults limited to {max_results}."
    if len(output) > _MAX_OUTPUT_CHARS:
        output = output[:_MAX_OUTPUT_CHARS - 24] + "\n... output truncated."
    return output


def _search_rg(executable, root, target, pattern, glob, case_insensitive,
               mode, context_lines, max_results):
    relative_target = os.path.relpath(target, root)
    search_path = "." if relative_target == "." else relative_target
    command = [
        executable, "--json", "--color", "never",
        "--glob", "!**/.git/**",
        "--glob", "!**/node_modules/**",
        "--glob", "!**/__pycache__/**",
    ]
    if glob:
        command.extend(["--glob", glob])
    if case_insensitive:
        command.append("--ignore-case")
    if mode == "content":
        command.extend(["--max-count", str(max_results)])
        if context_lines:
            command.extend(["--context", str(context_lines)])
    command.extend(["--", pattern, search_path])

    try:
        result = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return {"success": False, "message": "Search timed out."}
    except OSError as exc:
        return {"success": False, "message": f"Could not run rg: {exc}"}

    if result.returncode not in (0, 1):
        detail = result.stderr.strip()
        if "regex" in detail.lower() and ("parse" in detail.lower() or "invalid" in detail.lower()):
            return {"success": False, "message": f"Invalid regex: {detail}"}
        return {"success": False, "message": f"rg search failed: {detail or result.returncode}"}

    matches = []
    contexts = []
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return {"success": False, "message": "Could not read rg search results."}
        if event.get("type") not in ("match", "context"):
            continue
        data = event.get("data", {})
        path_data = data.get("path", {}).get("text")
        line_data = data.get("lines", {}).get("text")
        if path_data is None or line_data is None:
            continue
        record = (_display_path(path_data), data.get("line_number", 0), line_data.rstrip("\r\n"))
        if event["type"] == "match":
            matches.append(record)
        else:
            contexts.append(record)
    return {
        "success": True,
        "message": _format_output(mode, matches, contexts, max_results, context_lines),
    }


def _python_walk(root, target, glob, compiled, mode, max_results, context_lines):
    matches = []
    contexts = []
    relative_target = os.path.relpath(target, root)
    if any(part in _SKIP_DIRS for part in relative_target.split(os.sep)):
        return {
            "success": True,
            "message": "No matches found.",
        }
    if os.path.isfile(target):
        candidates = [target]
    else:
        candidates = []
        for current, dirs, filenames in os.walk(target):
            dirs[:] = [name for name in dirs if name not in _SKIP_DIRS]
            for filename in filenames:
                candidates.append(os.path.join(current, filename))

    for candidate in candidates:
        relative = os.path.relpath(candidate, root)
        resolved = projects.resolve(relative)
        if not resolved or not os.path.isfile(resolved):
            continue
        relative_display = _display_path(relative)
        if glob and not fnmatch.fnmatchcase(relative_display, glob):
            continue
        if os.path.getsize(resolved) > _MAX_FALLBACK_FILE_SIZE:
            continue
        with open(resolved, "rb") as source:
            contents = source.read(_MAX_FALLBACK_FILE_SIZE + 1)
        if len(contents) > _MAX_FALLBACK_FILE_SIZE:
            continue
        if b"\0" in contents:
            continue
        lines = contents.decode("utf-8", errors="replace").splitlines()
        file_matches = [
            (relative_display, line_number, text)
            for line_number, text in enumerate(lines, 1)
            if compiled.search(text)
        ]
        matches.extend(file_matches)
        if mode == "content" and context_lines and file_matches:
            selected = file_matches[:max_results]
            needed = set()
            for _path, line_number, _text in selected:
                needed.update(range(max(1, line_number - context_lines),
                                    min(len(lines), line_number + context_lines) + 1))
            matching_lines = {line_number for _path, line_number, _text in file_matches}
            contexts.extend(
                (relative_display, line_number, lines[line_number - 1])
                for line_number in needed
                if line_number not in matching_lines
            )
    return {
        "success": True,
        "message": _format_output(mode, matches, contexts, max_results, context_lines),
    }


def execute(args, approval_callback=None, minimize_callback=None) -> dict:
    args = args or {}
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return {"success": False, "message": "Pattern must be a non-empty string."}

    relative_path = args.get("path", "")
    if (
        not isinstance(relative_path, str)
        or os.path.isabs(relative_path)
        or ntpath.splitdrive(relative_path)[0]
    ):
        return {"success": False, "message": "Path must be relative to the project."}
    root, target = _project_path(relative_path)
    if not target:
        return {"success": False, "message": "Path is outside the project or does not resolve."}
    if not os.path.exists(target):
        return {"success": False, "message": "Search path does not exist."}
    if not (os.path.isfile(target) or os.path.isdir(target)):
        return {"success": False, "message": "Search path is not a file or directory."}

    glob = args.get("glob", "")
    if not isinstance(glob, str):
        return {"success": False, "message": "Glob must be a string."}
    mode = args.get("output_mode", "content")
    if mode not in ("content", "files", "count"):
        return {"success": False, "message": "Output mode must be content, files, or count."}
    case_insensitive = args.get("case_insensitive", False)
    if not isinstance(case_insensitive, bool):
        return {"success": False, "message": "Case insensitive must be a boolean."}
    context_lines = args.get("context_lines", 0)
    if isinstance(context_lines, bool) or not isinstance(context_lines, int) or context_lines < 0:
        return {"success": False, "message": "Context lines must be a non-negative integer."}
    max_results = args.get("max_results", 100)
    if isinstance(max_results, bool) or not isinstance(max_results, int) or max_results < 1:
        return {"success": False, "message": "Max results must be a positive integer."}

    flags = re.IGNORECASE if case_insensitive else 0
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        return {"success": False, "message": f"Invalid regex: {exc}"}

    executable = _find_rg()
    if executable:
        result = _search_rg(
            executable, root, target, pattern, glob, case_insensitive, mode, context_lines,
            max_results,
        )
    else:
        try:
            result = _python_walk(
                root, target, glob, compiled, mode, max_results, context_lines,
            )
        except OSError as exc:
            return {"success": False, "message": f"Could not search project files: {exc}"}

    if result.get("success") and len(result["message"]) > _MAX_OUTPUT_CHARS:
        result["message"] = result["message"][:_MAX_OUTPUT_CHARS - 24] + "\n... output truncated."
    return result
