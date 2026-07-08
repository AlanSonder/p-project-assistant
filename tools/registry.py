"""工具注册表：自动收集所有 BaseTool 子类并生成 function calling schema。

导入工具模块时,@tool 装饰器会自动将工具注册到全局 registry。
新增工具只需在对应模块中定义类并加 @tool 装饰器,无需修改本文件。

对外导出:
    - TOOL_SCHEMAS: 所有工具的 function calling schema 列表
    - execute_tool(name, arguments): 执行指定工具并返回结果字符串
    - registry: 全局 ToolRegistry 实例(可用于查询工具列表等)
"""
# 导入工具模块,触发 @tool 装饰器自动注册
from tools import file_ops, system_ops, command_exec, memory_ops, search_ops  # noqa: F401
from tools.base import registry

# 生成 function calling schema 列表(供 agent 使用)
TOOL_SCHEMAS = registry.get_schemas()


def execute_tool(name: str, arguments: dict) -> str:
    """执行指定工具并返回结果字符串。

    Args:
        name: 工具名称
        arguments: 参数字典
    Returns:
        工具执行结果(字符串)
    """
    return registry.execute(name, arguments)
