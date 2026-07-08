"""搜索工具集：文件名搜索(glob)与文件内容搜索(grep)。

每个工具继承 BaseTool,通过 @tool 装饰器自动注册到全局 registry。
"""
import os
from pathlib import Path

from tools.base import BaseTool, ToolResult, tool
from utils.safety import validate_path, truncate_output

# 单次搜索最大返回结果数
MAX_RESULTS = 200


@tool
class SearchFilesTool(BaseTool):
    """按文件名模式搜索文件。"""

    name = "search_files"
    description = "按文件名模式搜索文件。支持 glob 通配符，如 **/*.py 搜索所有 Python 文件。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "glob 匹配模式，如 **/*.py、*.txt、src/**/*.json"},
            "path": {"type": "string", "description": "搜索起始目录，默认当前目录", "default": "."},
        },
        "required": ["pattern"],
    }

    def execute(self, pattern: str, path: str = ".") -> ToolResult:
        abs_path = validate_path(path, must_exist=True, expect_dir=True)
        base = Path(abs_path)
        matches = sorted(base.glob(pattern), key=lambda p: str(p).lower())
        if not matches:
            return ToolResult.ok(f"未找到匹配 '{pattern}' 的文件")

        total = len(matches)
        shown = matches[:MAX_RESULTS]
        lines = [f"找到 {total} 个匹配（目录: {abs_path}，模式: {pattern}）："]
        for m in shown:
            rel = m.relative_to(base)
            type_tag = "[目录]" if m.is_dir() else "[文件]"
            size_str = ""
            if m.is_file():
                try:
                    size_str = f"  ({m.stat().st_size} B)"
                except OSError:
                    pass
            lines.append(f"  {type_tag} {rel}{size_str}")
        if total > MAX_RESULTS:
            lines.append(f"  ... 共 {total} 个，仅显示前 {MAX_RESULTS} 个")
        return ToolResult.ok("\n".join(lines))


@tool
class SearchContentTool(BaseTool):
    """在文件中搜索文本内容（类似 grep）。"""

    name = "search_content"
    description = "在文件中搜索文本内容（类似 grep）。支持在单个文件或目录中搜索，返回匹配行及行号。"
    category = "file"
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "搜索的文本内容（不区分大小写）"},
            "path": {"type": "string", "description": "搜索目标：文件路径或目录路径"},
            "pattern": {"type": "string", "description": "文件名过滤模式（仅搜索目录时有效），如 *.py", "default": "*"},
        },
        "required": ["query", "path"],
    }

    def execute(self, query: str, path: str, pattern: str = "*") -> ToolResult:
        abs_path = validate_path(path, must_exist=True)
        query_lower = query.lower()
        results = []

        if os.path.isfile(abs_path):
            results = self._search_in_file(abs_path, query_lower)
            file_label = abs_path
        else:
            base = Path(abs_path)
            file_count = 0
            for f in base.rglob(pattern):
                if not f.is_file():
                    continue
                file_count += 1
                hits = self._search_in_file(str(f), query_lower)
                results.extend(hits)
                if len(results) >= MAX_RESULTS:
                    break
            file_label = f"{abs_path}（扫描 {file_count} 个文件）"

        if not results:
            return ToolResult.ok(f"未找到包含 '{query}' 的内容（搜索范围: {file_label}）")

        total = len(results)
        lines = [f"找到 {total} 处匹配（搜索范围: {file_label}）："]
        for file_path, line_num, line_text in results[:MAX_RESULTS]:
            # 相对路径显示（如果可能）
            try:
                rel = str(Path(file_path).relative_to(abs_path)) if os.path.isdir(abs_path) else os.path.basename(file_path)
            except ValueError:
                rel = file_path
            lines.append(f"  {rel}:{line_num}: {line_text.strip()}")
        if total > MAX_RESULTS:
            lines.append(f"  ... 共 {total} 处匹配，仅显示前 {MAX_RESULTS} 处")
        return ToolResult.ok(truncate_output("\n".join(lines)))

    @staticmethod
    def _search_in_file(file_path: str, query_lower: str) -> list:
        """在单个文件中搜索,返回 (file_path, line_num, line_text) 列表。"""
        results = []
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    if query_lower in line.lower():
                        results.append((file_path, i, line))
        except (PermissionError, OSError):
            pass
        return results
