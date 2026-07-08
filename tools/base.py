"""工具基类与注册器：统一工具接口、自动注册、统一错误处理。

核心组件:
    - ToolResult: 统一返回格式(success/content/data)
    - BaseTool: 工具抽象基类,所有工具继承此类
    - ToolRegistry: 工具注册器,管理注册、查询、执行
    - @tool: 装饰器,自动注册工具类到全局 registry
"""
import logging
from abc import ABC, abstractmethod
from typing import Optional

logger = logging.getLogger(__name__)


class ToolResult:
    """工具执行的统一返回格式。

    Attributes:
        success: 是否成功
        content: 给 LLM 看的文本结果
        data: 结构化数据(可选,用于程序化处理)
    """

    def __init__(self, success: bool, content: str, data: Optional[dict] = None):
        self.success = success
        self.content = content
        self.data = data or {}

    def __str__(self) -> str:
        return self.content

    @classmethod
    def ok(cls, content: str, data: Optional[dict] = None) -> "ToolResult":
        """创建成功结果。"""
        return cls(success=True, content=content, data=data)

    @classmethod
    def error(cls, content: str, data: Optional[dict] = None) -> "ToolResult":
        """创建失败结果。"""
        return cls(success=False, content=content, data=data)


class BaseTool(ABC):
    """工具基类,所有工具继承此类。

    子类需设置以下类属性:
        name: 工具名称(唯一标识,如 "read_file")
        description: 工具描述(给 LLM 看)
        category: 工具类别(file/system/command/memory)
        parameters: JSON Schema 格式的参数定义
        require_confirm: 是否需要用户确认(危险操作)
        danger_level: 危险等级(safe/medium/high)

    子类需实现:
        execute(): 执行工具逻辑,返回 ToolResult
    """

    name: str = ""
    description: str = ""
    category: str = ""
    parameters: dict = {}
    require_confirm: bool = False
    danger_level: str = "safe"  # safe / medium / high

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """执行工具,返回 ToolResult。"""
        ...

    def to_schema(self) -> dict:
        """生成 function calling schema(OpenAI 格式)。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """工具注册器,管理所有工具的注册、查询和执行。"""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool):
        """注册一个工具实例。"""
        if not tool.name:
            raise ValueError(f"工具 {tool.__class__.__name__} 未设置 name")
        if tool.name in self._tools:
            raise ValueError(f"工具名 '{tool.name}' 已被注册")
        self._tools[tool.name] = tool

    def get_schemas(self) -> list[dict]:
        """获取所有工具的 function calling schema。"""
        return [tool.to_schema() for tool in self._tools.values()]

    def execute(self, name: str, arguments: dict) -> str:
        """执行指定工具,返回结果字符串。

        统一处理错误捕获和日志记录,调用方只需处理返回字符串。
        """
        tool = self._tools.get(name)
        if tool is None:
            return f"错误：未知工具 '{name}'"

        try:
            result = tool.execute(**arguments)
            if not result.success:
                logger.warning(f"工具 {name} 执行失败: {result.content}")
            return result.content
        except TypeError as e:
            return f"参数错误：{e}"
        except FileNotFoundError as e:
            return f"文件未找到：{e}"
        except PermissionError as e:
            return f"权限不足：{e}"
        except Exception as e:
            logger.error(f"工具 {name} 执行异常: {e}", exc_info=True)
            return f"工具执行出错 [{name}]: {type(e).__name__}: {e}"

    def get_by_category(self, category: str) -> list[BaseTool]:
        """按类别筛选工具。"""
        return [t for t in self._tools.values() if t.category == category]

    def list_tools(self) -> list[str]:
        """列出所有工具名称。"""
        return list(self._tools.keys())

    def count(self) -> int:
        """返回已注册工具数量。"""
        return len(self._tools)


# 全局注册器实例
registry = ToolRegistry()


def tool(cls):
    """装饰器:自动注册工具类到全局 registry。

    用法:
        @tool
        class ReadFileTool(BaseTool):
            name = "read_file"
            ...
    """
    instance = cls()
    registry.register(instance)
    return cls
