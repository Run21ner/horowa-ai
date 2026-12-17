import errno
import json
import os
import re
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import local

from manager import DATA_DIR

TASKS_DIR = os.path.join(DATA_DIR, "tasks")
_chat_context = local()
_locks_guard = threading.Lock()
_chat_locks = {}
_CHAT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_STATUSES = {"pending", "in_progress", "completed", "deleted"}


def set_chat_id(chat_id):
    _chat_context.chat_id = chat_id


def get_chat_id():
    return getattr(_chat_context, "chat_id", None)


def _validate_chat_id(chat_id):
    if not isinstance(chat_id, str) or not _CHAT_ID_RE.fullmatch(chat_id):
        raise ValueError("A valid chat_id is required for task storage.")
    return chat_id


def _chat_lock(chat_id):
    with _locks_guard:
        return _chat_locks.setdefault(chat_id, threading.RLock())


def _storage_path(chat_id):
    chat_id = _validate_chat_id(chat_id)
    os.makedirs(TASKS_DIR, exist_ok=True)
    return os.path.join(TASKS_DIR, f"{chat_id}.json")


@contextmanager
def _file_lock(path):
    lock_path = path + ".lock"
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            while True:
                try:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    time.sleep(0.05)
            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load(path):
    try:
        with open(path, encoding="utf-8") as source:
            tasks = json.load(source)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as exc:
        raise ValueError(f"Task storage is invalid: {exc}") from exc
    if not isinstance(tasks, list) or any(not isinstance(task, dict) for task in tasks):
        raise ValueError("Task storage must contain a list of task records.")
    required = {
        "id", "subject", "description", "status", "blocked_by",
        "owner", "created", "updated",
    }
    for task in tasks:
        if (
            not required.issubset(task)
            or not isinstance(task["id"], str)
            or not isinstance(task["subject"], str)
            or not isinstance(task["description"], str)
            or not isinstance(task["status"], str)
            or task["status"] not in _STATUSES
            or not isinstance(task["blocked_by"], list)
            or any(not isinstance(item, str) for item in task["blocked_by"])
            or not isinstance(task["owner"], str)
            or not isinstance(task["created"], str)
            or not isinstance(task["updated"], str)
        ):
            raise ValueError("Task storage contains an invalid task record.")
    return tasks


def _save(path, tasks):
    directory = os.path.dirname(path)
    fd, temporary_path = tempfile.mkstemp(prefix=".tasks-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump(tasks, target, ensure_ascii=False, indent=2)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary_path, path)
    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


@contextmanager
def _locked_tasks(chat_id):
    path = _storage_path(chat_id)
    with _chat_lock(chat_id):
        with _file_lock(path):
            yield path, _load(path)


def _task_index(tasks):
    return {task["id"]: task for task in tasks}


def _normalize_dependencies(dependencies, task_id, tasks):
    if not isinstance(dependencies, list) or any(
        not isinstance(dependency, str) or not dependency for dependency in dependencies
    ):
        raise ValueError("Dependencies must be a list of task IDs.")
    if len(set(dependencies)) != len(dependencies):
        raise ValueError("Dependencies cannot contain duplicates.")

    task_by_id = _task_index(tasks)
    for dependency in dependencies:
        if dependency == task_id:
            raise ValueError("A task cannot depend on itself.")
        if dependency not in task_by_id or task_by_id[dependency]["status"] == "deleted":
            raise ValueError(f"Dependency task not found: {dependency}")

        pending = [dependency]
        seen = set()
        while pending:
            current = pending.pop()
            if current == task_id:
                raise ValueError("Task dependencies cannot contain a cycle.")
            if current in seen:
                continue
            seen.add(current)
            pending.extend(task_by_id.get(current, {}).get("blocked_by", []))
    return list(dependencies)


def create_task(chat_id, subject, description="", owner="assistant"):
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Task subject must be a non-empty string.")
    if not isinstance(description, str):
        raise ValueError("Task description must be a string.")
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("Task owner must be a non-empty string.")

    now = _timestamp()
    task = {
        "id": uuid.uuid4().hex,
        "subject": subject.strip(),
        "description": description,
        "status": "pending",
        "blocked_by": [],
        "owner": owner.strip(),
        "created": now,
        "updated": now,
    }
    with _locked_tasks(chat_id) as (path, tasks):
        tasks.append(task)
        _save(path, tasks)
    return task


def update_task(chat_id, task_id, status=None, subject=None, dependencies=None):
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Task ID must be a non-empty string.")
    if status is not None and (
        not isinstance(status, str) or status not in _STATUSES
    ):
        raise ValueError(f"Invalid task status: {status}")
    if subject is not None and (not isinstance(subject, str) or not subject.strip()):
        raise ValueError("Task subject must be a non-empty string.")

    with _locked_tasks(chat_id) as (path, tasks):
        task = next((item for item in tasks if item.get("id") == task_id), None)
        if task is None:
            raise ValueError(f"Task not found: {task_id}")

        if dependencies is not None:
            task["blocked_by"] = _normalize_dependencies(dependencies, task_id, tasks)

        next_status = status if status is not None else task["status"]
        if next_status == "in_progress":
            another_active = any(
                item["id"] != task_id
                and item["status"] == "in_progress"
                and item["owner"].casefold() == task["owner"].casefold()
                for item in tasks
            )
            if another_active:
                raise ValueError(f"Owner '{task['owner']}' already has an in-progress task.")
        if next_status == "completed":
            task_by_id = _task_index(tasks)
            open_blockers = [
                dependency for dependency in task["blocked_by"]
                if dependency in task_by_id
                and task_by_id[dependency]["status"] not in ("completed", "deleted")
            ]
            if open_blockers:
                raise ValueError(
                    "Cannot complete task while blockers are open: "
                    + ", ".join(open_blockers)
                )

        if subject is not None:
            task["subject"] = subject.strip()
        task["status"] = next_status
        task["updated"] = _timestamp()
        _save(path, tasks)
        return task


def list_tasks(chat_id, status=None, owner=None, include_deleted=False):
    if status is not None and (
        not isinstance(status, str) or status not in _STATUSES
    ):
        raise ValueError(f"Invalid task status: {status}")
    if owner is not None and not isinstance(owner, str):
        raise ValueError("Task owner filter must be a string.")
    if not isinstance(include_deleted, bool):
        raise ValueError("Include deleted must be a boolean.")
    with _locked_tasks(chat_id) as (_path, tasks):
        return [
            task for task in tasks
            if (include_deleted or task["status"] != "deleted")
            and (status is None or task["status"] == status)
            and (owner is None or task["owner"].casefold() == owner.casefold())
        ]


def get_task(chat_id, task_id):
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Task ID must be a non-empty string.")
    with _locked_tasks(chat_id) as (_path, tasks):
        return next((task for task in tasks if task.get("id") == task_id), None)
