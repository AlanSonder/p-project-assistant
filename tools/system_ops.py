"""系统操作工具集：应用程序开关、进程管理、系统信息。

每个工具继承 BaseTool,通过 @tool 装饰器自动注册到全局 registry。
"""
import platform
import subprocess
from datetime import datetime

import psutil

from tools.base import BaseTool, ToolResult, tool
from utils.safety import confirm_action


@tool
class OpenApplicationTool(BaseTool):
    """打开应用程序。"""

    name = "open_application"
    description = "打开应用程序。Windows 上如 notepad、calc、explorer 等。"
    category = "system"
    parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "应用名称或可执行文件路径"},
        },
        "required": ["name"],
    }

    def execute(self, name: str) -> ToolResult:
        system = platform.system()
        try:
            if system == "Windows":
                subprocess.Popen(
                    ["cmd", "/c", "start", "", name],
                    shell=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif system == "Darwin":
                subprocess.Popen(["open", "-a", name])
            else:
                subprocess.Popen([name])
            return ToolResult.ok(f"已尝试打开应用: {name}")
        except Exception as e:
            return ToolResult.error(f"打开应用失败: {name}，错误: {e}")


@tool
class CloseApplicationTool(BaseTool):
    """关闭应用程序（按进程名匹配，需用户确认）。"""

    name = "close_application"
    description = "关闭应用程序（按进程名匹配，需用户确认）。"
    category = "system"
    danger_level = "medium"
    parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "进程名或应用名，如 notepad.exe、chrome"},
            "force": {"type": "boolean", "description": "是否强制结束进程", "default": False},
        },
        "required": ["name"],
    }

    def execute(self, name: str, force: bool = False) -> ToolResult:
        if not confirm_action(f"即将关闭与 \"{name}\" 匹配的进程，确认？"):
            return ToolResult.ok("操作已取消。")

        name_lower = name.lower()
        killed = []
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                pname = (proc.info["name"] or "").lower()
                if name_lower in pname:
                    if force:
                        proc.kill()
                    else:
                        proc.terminate()
                    killed.append(f"{proc.info['name']}(pid={proc.info['pid']})")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if killed:
            return ToolResult.ok(f"已关闭进程: {', '.join(killed)}")
        return ToolResult.ok(f"未找到匹配 \"{name}\" 的进程")


@tool
class ListProcessesTool(BaseTool):
    """列出正在运行的进程，可按名称筛选。"""

    name = "list_processes"
    description = "列出正在运行的进程，可按名称筛选。"
    category = "system"
    parameters = {
        "type": "object",
        "properties": {
            "name_filter": {"type": "string", "description": "进程名筛选关键词，为空则列出内存占用最多的进程", "default": ""},
        },
    }

    def execute(self, name_filter: str = "") -> ToolResult:
        procs = []
        for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
            try:
                info = proc.info
                pname = info["name"] or ""
                if name_filter and name_filter.lower() not in pname.lower():
                    continue
                mem = info["memory_info"].rss if info["memory_info"] else 0
                procs.append((pname, info["pid"], mem))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if not procs:
            return ToolResult.ok(f"未找到匹配 \"{name_filter}\" 的进程")

        # 按内存排序，取前 40
        procs.sort(key=lambda x: x[2], reverse=True)
        procs = procs[:40]
        lines = [f"{'进程名':<35} {'PID':>8} {'内存(MB)':>10}"]
        lines.append("-" * 56)
        for pname, pid, mem in procs:
            lines.append(f"{pname:<35} {pid:>8} {mem / 1024 / 1024:>10.1f}")
        return ToolResult.ok("\n".join(lines))


@tool
class GetSystemInfoTool(BaseTool):
    """获取系统基本信息（CPU、内存、磁盘、操作系统等）。"""

    name = "get_system_info"
    description = "获取系统基本信息（CPU、内存、磁盘、操作系统等）。"
    category = "system"
    parameters = {"type": "object", "properties": {}}

    def execute(self) -> ToolResult:
        vm = psutil.virtual_memory()
        sm = psutil.swap_memory()
        cpu_count = psutil.cpu_count(logical=True)
        cpu_percent = psutil.cpu_percent(interval=0.5)
        boot_time = datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M:%S")

        info = {
            "操作系统": f"{platform.system()} {platform.release()}",
            "主机名": platform.node(),
            "处理器": platform.processor() or "未知",
            "CPU 核心数": str(cpu_count),
            "CPU 使用率": f"{cpu_percent}%",
            "总内存": f"{vm.total / 1024 / 1024 / 1024:.1f} GB",
            "已用内存": f"{vm.used / 1024 / 1024 / 1024:.1f} GB ({vm.percent}%)",
            "可用内存": f"{vm.available / 1024 / 1024 / 1024:.1f} GB",
            "交换空间": f"{sm.used / 1024 / 1024 / 1024:.1f}/{sm.total / 1024 / 1024 / 1024:.1f} GB",
            "开机时间": boot_time,
        }
        result = "\n".join(f"{k}: {v}" for k, v in info.items())

        # 磁盘分区
        disk_lines = []
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disk_lines.append(
                    f"  {part.device} ({part.mountpoint}): "
                    f"{usage.used / 1024 / 1024 / 1024:.1f}/{usage.total / 1024 / 1024 / 1024:.1f} GB "
                    f"({usage.percent}%)"
                )
            except (PermissionError, OSError):
                continue
        if disk_lines:
            result += "\n磁盘使用:\n" + "\n".join(disk_lines)
        return ToolResult.ok(result)
