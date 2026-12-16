import glob
import os
import re

from manager import DATA_DIR

UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
TEXT_EXT = {
    ".txt", ".md", ".py", ".js", ".json", ".csv", ".html", ".css", ".log",
    ".yaml", ".yml", ".xml", ".ini", ".toml", ".java", ".c", ".cpp", ".ts",
}
MAX_CHARS = 20000


def _attachments(ids):
    parts = []
    for file_id in ids or []:
        if not re.fullmatch(r"[0-9a-f]{10}", str(file_id)):
            continue
        for path in glob.glob(os.path.join(UPLOAD_DIR, f"{file_id}_*")):
            name = os.path.basename(path)[11:]
            if os.path.splitext(name)[1].lower() in TEXT_EXT:
                try:
                    with open(path, encoding="utf-8", errors="replace") as file:
                        parts.append(f"[Attached file: {name}]\n{file.read(MAX_CHARS)}")
                except OSError:
                    pass
            else:
                parts.append(
                    f"[Attached file: {name}, saved at {path}. "
                    "Binary/image: contents not readable directly.]"
                )
    return parts


def _project(path):
    if not isinstance(path, str) or not path or not os.path.isdir(path):
        return []
    try:
        entries = sorted(os.listdir(path))[:50]
    except OSError:
        return []
    return [f"[Linked project folder: {path}]\nTop-level entries: {', '.join(entries)}"]


def build_context(options):
    options = options or {}
    parts = _attachments(options.get("attachments")) + _project(options.get("project"))
    return "\n\n".join(parts)