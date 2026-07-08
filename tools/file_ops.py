"""文件操作工具集：读取、写入、浏览、移动、复制、删除文件与目录。

每个工具继承 BaseTool,通过 @tool 装饰器自动注册到全局 registry。
"""
import os
import shutil
import datetime
from pathlib import Path

from tools.base import BaseTool, ToolResult, tool
from utils.safety import (
    validate_path, confirm_action, truncate_output,
    safe_delete, restore_from_trash, list_trash, purge_trash,
)


@tool
class ReadFileTool(BaseTool):
    """读取本地文件内容。"""

    name = "read_file"
    description = "读取本地文件内容。支持绝对路径、相对路径和 ~ 主目录。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "encoding": {"type": "string", "description": "文件编码，默认 utf-8", "default": "utf-8"},
        },
        "required": ["path"],
    }

    def execute(self, path: str, encoding: str = "utf-8") -> ToolResult:
        abs_path = validate_path(path, must_exist=True)
        size = os.path.getsize(abs_path)
        if size > 200_000:
            with open(abs_path, "r", encoding=encoding, errors="replace") as f:
                content = f.read(200_000)
            return ToolResult.ok(
                truncate_output(content) + f"\n[文件较大，共 {size} 字节，仅读取前 200000 字节]"
            )
        with open(abs_path, "r", encoding=encoding, errors="replace") as f:
            content = f.read()
        return ToolResult.ok(truncate_output(content))


@tool
class WriteFileTool(BaseTool):
    """写入/创建文件。若父目录不存在会自动创建。"""

    name = "write_file"
    description = "写入或创建文件。父目录不存在时自动创建。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "content": {"type": "string", "description": "写入的内容"},
        },
        "required": ["path", "content"],
    }

    def execute(self, path: str, content: str) -> ToolResult:
        abs_path = validate_path(path)
        p = Path(abs_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        return ToolResult.ok(f"文件已写入: {abs_path}（{len(content)} 字符）")


@tool
class ListDirectoryTool(BaseTool):
    """浏览目录内容，列出文件和子目录。"""

    name = "list_directory"
    description = "浏览目录内容，列出文件和子目录。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "目录路径，默认当前目录", "default": "."},
            "detail": {"type": "boolean", "description": "是否显示详细信息（大小、修改时间）", "default": False},
        },
    }

    def execute(self, path: str = ".", detail: bool = False) -> ToolResult:
        abs_path = validate_path(path, must_exist=True, expect_dir=True)
        entries = sorted(os.listdir(abs_path))
        if not entries:
            return ToolResult.ok(f"目录为空: {abs_path}")
        lines = [f"目录: {abs_path}（共 {len(entries)} 项）"]
        for name in entries:
            full = os.path.join(abs_path, name)
            if os.path.isdir(full):
                lines.append(f"  [目录] {name}/")
            else:
                if detail:
                    size = os.path.getsize(full)
                    mtime = os.path.getmtime(full)
                    t = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
                    lines.append(f"  [文件] {name}  ({size} B, {t})")
                else:
                    lines.append(f"  [文件] {name}")
        return ToolResult.ok("\n".join(lines))


@tool
class CreateDirectoryTool(BaseTool):
    """创建目录（含父目录）。"""

    name = "create_directory"
    description = "创建目录（含父目录）。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "目录路径"},
        },
        "required": ["path"],
    }

    def execute(self, path: str) -> ToolResult:
        abs_path = validate_path(path)
        os.makedirs(abs_path, exist_ok=True)
        return ToolResult.ok(f"目录已创建: {abs_path}")


@tool
class MoveFileTool(BaseTool):
    """移动或重命名文件/目录。"""

    name = "move_file"
    description = "移动或重命名文件/目录。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "src": {"type": "string", "description": "源路径"},
            "dst": {"type": "string", "description": "目标路径"},
        },
        "required": ["src", "dst"],
    }

    def execute(self, src: str, dst: str) -> ToolResult:
        src_abs = validate_path(src, must_exist=True)
        dst_abs = validate_path(dst)
        shutil.move(src_abs, dst_abs)
        return ToolResult.ok(f"已移动: {src_abs} -> {dst_abs}")


@tool
class CopyFileTool(BaseTool):
    """复制文件或目录。"""

    name = "copy_file"
    description = "复制文件或目录。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "src": {"type": "string", "description": "源路径"},
            "dst": {"type": "string", "description": "目标路径"},
        },
        "required": ["src", "dst"],
    }

    def execute(self, src: str, dst: str) -> ToolResult:
        src_abs = validate_path(src, must_exist=True)
        dst_abs = validate_path(dst)
        if os.path.isdir(src_abs):
            shutil.copytree(src_abs, dst_abs, dirs_exist_ok=True)
        else:
            shutil.copy2(src_abs, dst_abs)
        return ToolResult.ok(f"已复制: {src_abs} -> {dst_abs}")


@tool
class DeleteFileTool(BaseTool):
    """删除文件或目录（含安全确认）。"""

    name = "delete_file"
    description = "删除文件或目录（含安全确认，危险操作会要求用户确认）。"
    category = "file"
    require_confirm = False  # 在 execute 内部做更具体的确认
    danger_level = "high"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "要删除的路径"},
        },
        "required": ["path"],
    }

    def execute(self, path: str) -> ToolResult:
        abs_path = validate_path(path, must_exist=True)
        if not confirm_action(f"即将删除: {abs_path}\n（将移至回收站，可恢复）确认删除？"):
            return ToolResult.ok("操作已取消。")
        return ToolResult.ok(safe_delete(abs_path))


@tool
class FileInfoTool(BaseTool):
    """获取文件或目录的详细信息（大小、时间、权限等）。"""

    name = "file_info"
    description = "获取文件或目录的详细信息（大小、时间、权限等）。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件/目录路径"},
        },
        "required": ["path"],
    }

    def execute(self, path: str) -> ToolResult:
        abs_path = validate_path(path, must_exist=True)
        st = os.stat(abs_path)
        info = {
            "路径": abs_path,
            "类型": "目录" if os.path.isdir(abs_path) else "文件",
            "大小": f"{st.st_size} 字节",
            "创建时间": datetime.datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
            "修改时间": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "权限": oct(st.st_mode)[-3:],
        }
        return ToolResult.ok("\n".join(f"{k}: {v}" for k, v in info.items()))


@tool
class EditFileTool(BaseTool):
    """精确编辑文件：支持追加、插入、替换指定行，避免重写整个文件。"""

    name = "edit_file"
    description = (
        "精确编辑文件内容。支持三种模式：append(追加到末尾) / "
        "insert(在第line行前插入) / replace(替换第start_line到end_line)。"
        "避免重写整个文件，适合局部修改。"
    )
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "mode": {
                "type": "string",
                "description": "编辑模式：append(追加到末尾) / insert(在第line行前插入) / replace(替换第start_line到end_line行)",
                "enum": ["append", "insert", "replace"],
            },
            "content": {"type": "string", "description": "要写入的内容（可多行）"},
            "line": {"type": "integer", "description": "insert 模式：插入位置行号（从1开始）", "default": 0},
            "start_line": {"type": "integer", "description": "replace 模式：起始行号（从1开始）", "default": 0},
            "end_line": {"type": "integer", "description": "replace 模式：结束行号（从1开始）", "default": 0},
        },
        "required": ["path", "mode", "content"],
    }

    def execute(self, path: str, mode: str, content: str,
                line: int = 0, start_line: int = 0, end_line: int = 0) -> ToolResult:
        abs_path = validate_path(path, must_exist=True)

        with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        # 将 content 分割为行列表，确保最后一行有换行符
        new_lines = content.splitlines(keepends=True)
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] += "\n"
        if not new_lines:
            new_lines = [content + "\n"] if content else []

        if mode == "append":
            lines.extend(new_lines)
            action = f"追加 {len(new_lines)} 行到末尾"
        elif mode == "insert":
            if line < 1 or line > len(lines) + 1:
                return ToolResult.error(f"行号 {line} 超出范围（文件共 {len(lines)} 行）")
            lines[line - 1:line - 1] = new_lines
            action = f"在第 {line} 行前插入 {len(new_lines)} 行"
        elif mode == "replace":
            if start_line < 1 or end_line < start_line or end_line > len(lines):
                return ToolResult.error(f"行号范围 {start_line}-{end_line} 无效（文件共 {len(lines)} 行）")
            replaced_count = end_line - start_line + 1
            lines[start_line - 1:end_line] = new_lines
            action = f"替换第 {start_line}-{end_line} 行（{replaced_count} 行 → {len(new_lines)} 行）"
        else:
            return ToolResult.error(f"未知编辑模式: {mode}，支持 append / insert / replace")

        with open(abs_path, "w", encoding="utf-8") as f:
            f.writelines(lines)

        return ToolResult.ok(f"文件已编辑: {abs_path}（{action}，当前共 {len(lines)} 行）")


@tool
class ReadFileLinesTool(BaseTool):
    """按行范围读取文件内容（大文件友好）。"""

    name = "read_file_lines"
    description = "按行范围读取文件内容（大文件友好）。返回指定行范围的内容及行号，避免一次读取整个大文件。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "start_line": {"type": "integer", "description": "起始行号（从1开始），默认1", "default": 1},
            "end_line": {"type": "integer", "description": "结束行号（从1开始），默认0表示读到末尾", "default": 0},
        },
        "required": ["path"],
    }

    def execute(self, path: str, start_line: int = 1, end_line: int = 0) -> ToolResult:
        abs_path = validate_path(path, must_exist=True)

        with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()

        total = len(all_lines)
        if total == 0:
            return ToolResult.ok("文件为空")

        if start_line < 1:
            start_line = 1
        if end_line <= 0 or end_line > total:
            end_line = total

        if start_line > total:
            return ToolResult.error(f"起始行 {start_line} 超出文件范围（共 {total} 行）")

        selected = all_lines[start_line - 1:end_line]
        lines = [f"文件: {abs_path}（共 {total} 行，显示第 {start_line}-{end_line} 行）"]
        for i, line_text in enumerate(selected, start_line):
            lines.append(f"{i:>6} | {line_text.rstrip()}")

        return ToolResult.ok(truncate_output("\n".join(lines)))


@tool
class RestoreTrashTool(BaseTool):
    """从回收站恢复已删除的文件/目录到原路径。"""

    name = "restore_trash"
    description = "从回收站恢复已删除的文件或目录到原路径。需要提供删除时返回的回收站ID。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "trash_id": {"type": "string", "description": "回收站ID（删除时返回，如 trash_20260622_120000_a1b2c3d4）"},
        },
        "required": ["trash_id"],
    }

    def execute(self, trash_id: str) -> ToolResult:
        return ToolResult.ok(restore_from_trash(trash_id))


@tool
class ListTrashTool(BaseTool):
    """列出回收站中的所有已删除项。"""

    name = "list_trash"
    description = "列出回收站中的所有已删除项，包括原路径和删除时间。"
    category = "file"
    parameters = {"type": "object", "properties": {}}

    def execute(self) -> ToolResult:
        return ToolResult.ok(list_trash())


@tool
class PurgeTrashTool(BaseTool):
    """永久删除回收站中的文件（不可恢复）。"""

    name = "purge_trash"
    description = "永久删除回收站中的文件。指定trash_id则只删除该项，不指定则清空整个回收站。此操作不可恢复。"
    category = "file"
    danger_level = "high"
    parameters = {
        "type": "object",
        "properties": {
            "trash_id": {"type": "string", "description": "指定ID则只永久删除该项，为空则清空整个回收站", "default": ""},
        },
    }

    def execute(self, trash_id: str = "") -> ToolResult:
        if trash_id:
            if not confirm_action(f"即将永久删除回收站项: {trash_id}\n此操作不可恢复，确认？"):
                return ToolResult.ok("操作已取消。")
        else:
            if not confirm_action("即将清空整个回收站！\n此操作不可恢复，确认？"):
                return ToolResult.ok("操作已取消。")
        return ToolResult.ok(purge_trash(trash_id))

