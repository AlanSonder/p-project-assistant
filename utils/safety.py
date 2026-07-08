"""安全工具模块：危险命令分级检测、路径访问控制、命令审计日志、回收站机制。

核心功能:
    - check_command_danger(): 分层检测命令危险等级(high/medium/safe)
    - validate_path(): 路径校验 + 受保护路径拦截
    - safe_delete(): 回收站删除(可恢复)
    - restore_from_trash(): 从回收站恢复
    - log_command(): 命令审计日志
    - truncate_output(): 输出截断
"""
import os
import re
import json
import shutil
import datetime
import uuid
from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm

from config import COMMAND_LOG_FILE, LOGS_DIR

console = Console()

# ===== 危险命令分级检测 =====

# 高危:不可恢复的系统级操作
HIGH_DANGER_PATTERNS = [
    r"\bformat\b",
    r"\bmkfs\b",
    r"\bdd\b\s+if=",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bdiskpart\b",
    r"\b>\s*/dev/sd",
    r"\breg\s+delete\b",
    r"\brm\s+-rf\b",
    r"\bdel\s+/s\b",
    r"\bdel\s+/f\s+/s\b",
    r"\bRemove-Item\b.*-Recurse.*-Force",
]

# 中危:可能造成数据损失
MEDIUM_DANGER_PATTERNS = [
    r"\brm\b",
    r"\bdel\b",
    r"\brmdir\b",
    r"\brd\b",
    r"\btaskkill\b",
    r"\bkill\b",
    r"\bkillall\b",
    r"\bremove-item\b",
    r"\bclear-content\b",
    r"\bdel\s+/f\b",
    r"\breg\s+add\b",
    r"\bnet\s+stop\b",
    r"\bsc\s+stop\b",
    r"\bsc\s+delete\b",
]

_HIGH_DANGER_RE = [re.compile(p, re.IGNORECASE) for p in HIGH_DANGER_PATTERNS]
_MEDIUM_DANGER_RE = [re.compile(p, re.IGNORECASE) for p in MEDIUM_DANGER_PATTERNS]


def check_command_danger(command: str) -> str:
    """检测命令危险等级。

    Returns:
        "high" / "medium" / "safe"
    """
    for pattern in _HIGH_DANGER_RE:
        if pattern.search(command):
            return "high"
    for pattern in _MEDIUM_DANGER_RE:
        if pattern.search(command):
            return "medium"
    return "safe"


def is_dangerous_command(command: str) -> bool:
    """判断命令是否包含危险操作(向后兼容)。

    等级为 medium 或 high 时返回 True。
    """
    return check_command_danger(command) != "safe"


# ===== 路径访问控制 =====

# 受保护的系统路径(禁止写入/删除)
PROTECTED_PATHS = [
    r"C:\Windows",
    r"C:\Program Files",
    r"C:\Program Files (x86)",
    r"C:\System Volume Information",
    r"C:\$Recycle.Bin",
    r"C:\Recovery",
    r"C:\boot",
    r"C:\PerfLogs",
    # Linux/macOS
    r"/etc",
    r"/boot",
    r"/sys",
    r"/proc",
    r"/dev",
]

_PROTECTED_PATHS_LOWER = [p.lower() for p in PROTECTED_PATHS]


def is_protected_path(path: str) -> bool:
    """检查路径是否在受保护的系统目录中。"""
    path_lower = path.lower().rstrip("\\/")
    for protected in _PROTECTED_PATHS_LOWER:
        protected = protected.rstrip("\\/")
        if path_lower == protected:
            return True
        if path_lower.startswith(protected + "\\") or path_lower.startswith(protected + "/"):
            return True
    return False


# ===== 用户确认 =====

def confirm_action(message: str) -> bool:
    """向用户请求危险操作确认。返回 True 表示用户同意。"""
    return Confirm.ask(f"[bold yellow]⚠ {message}[/]", default=False, console=console)


# ===== 路径校验 =====

def normalize_path(path_str: str) -> str:
    """规范化路径，展开 ~ 并转为绝对路径。"""
    path = Path(path_str).expanduser()
    return str(path.resolve())


def validate_path(path_str: str, must_exist: bool = False, expect_dir: bool = False) -> str:
    """校验并返回规范化的绝对路径。

    自动拒绝访问受保护的系统路径(如 C:\\Windows)。

    Args:
        path_str: 输入路径
        must_exist: 是否要求路径必须已存在
        expect_dir: 是否期望是目录
    Returns:
        规范化的绝对路径字符串
    Raises:
        FileNotFoundError: 路径不存在
        ValueError: 路径不是目录
        PermissionError: 路径受保护
    """
    path = Path(path_str).expanduser().resolve()
    abs_path = str(path)

    # 路径访问控制
    if is_protected_path(abs_path):
        raise PermissionError(f"拒绝访问受保护路径: {abs_path}")

    if must_exist and not path.exists():
        raise FileNotFoundError(f"路径不存在: {abs_path}")
    if expect_dir and path.exists() and not path.is_dir():
        raise ValueError(f"路径不是目录: {abs_path}")
    return abs_path


# ===== 审计日志 =====

def log_command(command: str, result_summary: str = "", success: bool = True):
    """将执行的命令记录到审计日志。"""
    LOGS_DIR.mkdir(exist_ok=True, parents=True)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status = "OK" if success else "FAIL"
    with open(COMMAND_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] [{status}] {command}")
        if result_summary:
            f.write(f" | {result_summary}")
        f.write("\n")


# ===== 输出截断 =====

def truncate_output(text: str, max_chars: int = 4000) -> str:
    """截断过长输出，保留头部和尾部。"""
    if len(text) <= max_chars:
        return text
    keep = max_chars // 2
    return (
        text[:keep]
        + f"\n\n... [输出已截断，共 {len(text)} 字符] ...\n\n"
        + text[-keep:]
    )


# ===== 回收站机制 =====

TRASH_DIR = LOGS_DIR / "trash"
TRASH_INDEX_FILE = TRASH_DIR / "trash_index.json"


def _load_trash_index() -> dict:
    """加载回收站索引。"""
    if TRASH_INDEX_FILE.exists():
        try:
            with open(TRASH_INDEX_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_trash_index(index: dict):
    """保存回收站索引。"""
    TRASH_DIR.mkdir(exist_ok=True, parents=True)
    with open(TRASH_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def safe_delete(path: str) -> str:
    """安全删除:将文件/目录移动到回收站而非直接删除。

    可通过 restore_from_trash(trash_id) 恢复。

    Returns:
        操作结果信息(含回收站ID)
    """
    abs_path = validate_path(path, must_exist=True)

    TRASH_DIR.mkdir(exist_ok=True, parents=True)
    trash_id = f"trash_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    trash_path = TRASH_DIR / trash_id

    # 移动到回收站
    shutil.move(abs_path, str(trash_path))

    # 记录索引
    index = _load_trash_index()
    index[trash_id] = {
        "original_path": abs_path,
        "trash_path": str(trash_path),
        "deleted_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "is_dir": trash_path.is_dir(),
    }
    _save_trash_index(index)

    return f"已安全删除: {abs_path}（回收站ID: {trash_id}，可用此ID恢复）"


def restore_from_trash(trash_id: str) -> str:
    """从回收站恢复文件/目录到原路径。

    Args:
        trash_id: 回收站ID
    Returns:
        操作结果信息
    """
    index = _load_trash_index()
    if trash_id not in index:
        return f"回收站中未找到ID: {trash_id}"

    entry = index[trash_id]
    trash_path = Path(entry["trash_path"])
    original_path = entry["original_path"]

    if not trash_path.exists():
        return f"回收站文件不存在: {trash_path}"

    # 如果原路径已被占用,不覆盖
    if Path(original_path).exists():
        return f"原路径已被占用: {original_path}，请手动处理回收站文件: {trash_path}"

    # 确保父目录存在
    Path(original_path).parent.mkdir(parents=True, exist_ok=True)

    # 恢复
    shutil.move(str(trash_path), original_path)

    # 从索引中删除
    del index[trash_id]
    _save_trash_index(index)

    return f"已恢复: {trash_id} -> {original_path}"


def list_trash() -> str:
    """列出回收站内容。"""
    index = _load_trash_index()
    if not index:
        return "回收站为空"
    lines = [f"回收站共 {len(index)} 项:"]
    for trash_id, entry in index.items():
        type_tag = "目录" if entry.get("is_dir") else "文件"
        lines.append(f"  [{type_tag}] {trash_id}")
        lines.append(f"    原路径: {entry['original_path']}")
        lines.append(f"    删除时间: {entry['deleted_at']}")
    return "\n".join(lines)


def purge_trash(trash_id: str = "") -> str:
    """永久删除回收站中的文件。

    Args:
        trash_id: 指定ID则只删除该项,为空则清空整个回收站
    Returns:
        操作结果
    """
    index = _load_trash_index()

    if trash_id:
        if trash_id not in index:
            return f"回收站中未找到ID: {trash_id}"
        entry = index[trash_id]
        trash_path = Path(entry["trash_path"])
        if trash_path.exists():
            if trash_path.is_dir():
                shutil.rmtree(trash_path)
            else:
                trash_path.unlink()
        del index[trash_id]
        _save_trash_index(index)
        return f"已永久删除: {trash_id}（原路径: {entry['original_path']}）"
    else:
        # 清空回收站
        count = len(index)
        for tid, entry in index.items():
            trash_path = Path(entry["trash_path"])
            if trash_path.exists():
                if trash_path.is_dir():
                    shutil.rmtree(trash_path)
                else:
                    trash_path.unlink()
        _save_trash_index({})
        return f"已清空回收站（{count} 项）"

