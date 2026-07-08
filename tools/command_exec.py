"""命令执行工具：执行任意命令行命令，含安全确认与审计日志。

每个工具继承 BaseTool,通过 @tool 装饰器自动注册到全局 registry。
"""
import subprocess
import platform

from tools.base import BaseTool, ToolResult, tool
from config import COMMAND_TIMEOUT
from utils.safety import check_command_danger, confirm_action, log_command, truncate_output


@tool
class ExecuteCommandTool(BaseTool):
    """执行任意系统命令行命令。危险命令会要求用户确认，所有命令记录到审计日志。"""

    name = "execute_command"
    description = "执行任意系统命令行命令。危险命令会要求用户确认，所有命令记录到审计日志。"
    category = "command"
    danger_level = "medium"
    parameters = {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的命令字符串"},
            "timeout": {"type": "integer", "description": "超时时间（秒），0 表示使用默认值", "default": 0},
        },
        "required": ["command"],
    }

    def execute(self, command: str, timeout: int = 0) -> ToolResult:
        if not command or not command.strip():
            return ToolResult.error("错误：命令为空")

        timeout = timeout if timeout > 0 else COMMAND_TIMEOUT

        # 危险命令分级确认
        danger_level = check_command_danger(command)
        if danger_level == "high":
            if not confirm_action(f"高危命令（不可恢复）!\n  {command}\n确认执行？"):
                log_command(command, "用户取消(高危)", success=False)
                return ToolResult.ok("操作已取消。")
        elif danger_level == "medium":
            if not confirm_action(f"即将执行可能危险的命令:\n  {command}\n确认执行？"):
                log_command(command, "用户取消(中危)", success=False)
                return ToolResult.ok("操作已取消。")

        system = platform.system()
        try:
            if system == "Windows":
                proc = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    encoding="utf-8",
                    errors="replace",
                )
            else:
                proc = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )

            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            output_parts = []
            if stdout.strip():
                output_parts.append(stdout.strip())
            if stderr.strip():
                output_parts.append(f"[stderr]\n{stderr.strip()}")
            output = "\n".join(output_parts) if output_parts else f"命令执行完成（退出码 {proc.returncode}，无输出）"

            if proc.returncode != 0:
                output = f"{output}\n[退出码: {proc.returncode}]"

            result = truncate_output(output)
            log_command(command, f"退出码 {proc.returncode}", success=(proc.returncode == 0))
            return ToolResult.ok(result)

        except subprocess.TimeoutExpired:
            log_command(command, f"超时({timeout}s)", success=False)
            return ToolResult.error(f"命令执行超时（{timeout} 秒）：{command}")
        except Exception as e:
            log_command(command, f"异常: {e}", success=False)
            return ToolResult.error(f"命令执行失败: {e}")
