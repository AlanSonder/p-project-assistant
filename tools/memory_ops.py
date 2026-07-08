"""记忆操作工具集：暴露给 Agent 的记忆系统接口。

每个工具继承 BaseTool,通过 @tool 装饰器自动注册到全局 registry。
"""
from tools.base import BaseTool, ToolResult, tool
from memory import manager
from memory.manager import VALID_CATEGORIES, VALID_IMPORTANCE


@tool
class SaveMemoryTool(BaseTool):
    """保存关键信息到记忆库。"""

    name = "save_memory"
    description = (
        "保存关键信息到记忆库。触发场景：用户表达了偏好或习惯、透露了个人信息、"
        "提到了项目背景、纠正了你的行为、或做出了关键决策。不要保存一次性操作请求或临时信息。"
        "类别：user_profile(用户画像/偏好)/habits(用户习惯)/facts(重要事实)/projects(项目相关)。"
        "重要性：用户明确表达的偏好或纠正用high，有价值但非关键用medium。"
    )
    category = "memory"
    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "记忆标题（简短概括）"},
            "content": {"type": "string", "description": "记忆内容（详细描述）"},
            "category": {
                "type": "string",
                "description": "类别",
                "enum": ["user_profile", "habits", "facts", "projects"],
                "default": "facts",
            },
            "importance": {
                "type": "string",
                "description": "重要性",
                "enum": ["high", "medium", "low"],
                "default": "medium",
            },
        },
        "required": ["title", "content"],
    }

    def execute(self, title: str, content: str, category: str = "facts",
                importance: str = "medium") -> ToolResult:
        result = manager.save_memory(title, content, category, importance)
        status = result.get("status", "unknown")
        msg = f"记忆已{'更新' if status == 'updated' else '保存'}: [{result.get('category')}] {result.get('title')} (id={result.get('id')})"
        return ToolResult.ok(msg)


@tool
class SearchMemoryTool(BaseTool):
    """从记忆库检索相关信息。"""

    name = "search_memory"
    description = "从记忆库检索相关信息。需要回忆用户偏好、历史事实或项目上下文时调用。"
    category = "memory"
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "检索关键词"},
        },
        "required": ["query"],
    }

    def execute(self, query: str) -> ToolResult:
        results = manager.search_memory(query)
        if not results:
            return ToolResult.ok(f"未找到与 \"{query}\" 相关的记忆")
        lines = [f"找到 {len(results)} 条相关记忆："]
        for m in results:
            lines.append(
                f"- [{m.get('category')}] {m.get('title')} (id={m.get('id')}, {m.get('importance')}): {m.get('content')}"
            )
        return ToolResult.ok("\n".join(lines))


@tool
class ListMemoryTool(BaseTool):
    """列出记忆库中所有记忆概览。"""

    name = "list_memory"
    description = "列出记忆库中所有记忆概览。"
    category = "memory"
    parameters = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "description": "可选类别筛选", "default": ""},
        },
    }

    def execute(self, category: str = "") -> ToolResult:
        cat = category if category in VALID_CATEGORIES else None
        items = manager.list_memory(cat)
        if not items:
            return ToolResult.ok("记忆库为空")
        lines = [f"记忆库共 {len(items)} 条："]
        for m in items:
            lines.append(
                f"- [{m.get('category')}] {m.get('title')} (id={m.get('id')}, {m.get('importance')}): {m.get('content')}"
            )
        return ToolResult.ok("\n".join(lines))


@tool
class DeleteMemoryTool(BaseTool):
    """删除指定的记忆条目。"""

    name = "delete_memory"
    description = "删除指定的记忆条目。"
    category = "memory"
    parameters = {
        "type": "object",
        "properties": {
            "mem_id": {"type": "string", "description": "记忆 ID，如 mem_001"},
        },
        "required": ["mem_id"],
    }

    def execute(self, mem_id: str) -> ToolResult:
        result = manager.delete_memory(mem_id)
        status = result.get("status")
        if status == "deleted":
            return ToolResult.ok(f"已删除记忆: {result.get('title')} ({mem_id})")
        elif status == "not_found":
            return ToolResult.ok(f"未找到记忆: {mem_id}")
        return ToolResult.ok(f"删除结果: {status}")
