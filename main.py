"""个人 PC 智能助手 - CLI 入口。

提供交互式命令行界面，支持自然语言对话与斜杠命令。
"""
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.markdown import Markdown
from rich.prompt import Prompt

from config import API_KEY, BASE_URL, AVAILABLE_MODELS
from deepseek_client import DeepSeekClient
from agent.core import Agent
from memory import manager as memory_manager
from balance import BalanceManager

console = Console()


def print_banner(agent: Agent):
    """打印启动横幅，显示当前模型与思考模式状态。"""
    thinking_state = "[green]开启[/]" if agent.thinking_enabled else "[dim]关闭[/]"
    banner = Panel(
        "[bold cyan]个人 PC 智能助手[/]\n"
        f"模型: [green]{agent.get_model()}[/]  |  思考模式: {thinking_state}  |  输入 [yellow]/help[/] 查看命令  |  [yellow]/exit[/] 退出",
        border_style="cyan",
        expand=False,
    )
    console.print(banner)


def print_status(agent: Agent, balance_mgr: BalanceManager):
    """在每次输入前打印一行紧凑的状态提示（左侧模型+思考模式，右侧余额）。"""
    thinking_tag = "[yellow]思考:ON[/]" if agent.thinking_enabled else "[dim]思考:OFF[/]"
    left = f"[{agent.get_model()}] {thinking_tag}"
    # 余额：缓存未过期直接用，过期才发请求刷新
    balance_mgr.get_balance()
    right = balance_mgr.format_short()
    table = Table(box=None, expand=True, show_header=False, padding=(0, 0))
    table.add_column(justify="left", no_wrap=True)
    table.add_column(justify="right", no_wrap=True)
    table.add_row(f"[dim]{left}[/]", f"[dim]{right}[/]")
    console.print(table, highlight=False)


def print_help():
    """打印帮助信息。"""
    table = Table(title="可用命令", border_style="dim", expand=False)
    table.add_column("命令", style="cyan", no_wrap=True)
    table.add_column("说明", style="white")
    table.add_row("/model [flash|pro]", "切换模型（deepseek-v4-flash / deepseek-v4-pro）")
    table.add_row("/thinking [on|off]", "开关思考模式")
    table.add_row("/clear", "清空对话历史")
    table.add_row("/memory", "查看所有记忆")
    table.add_row("/memory search <关键词>", "搜索记忆")
    table.add_row("/balance", "刷新并查看账户余额")
    table.add_row("/info", "查看当前会话信息")
    table.add_row("/help", "显示此帮助")
    table.add_row("/exit", "退出助手")
    console.print(table)


def handle_slash_command(cmd_line: str, agent: Agent, balance_mgr: BalanceManager) -> bool:
    """处理斜杠命令。返回 True 表示已处理（不需发送给 AI）。"""
    parts = cmd_line.strip().split(maxsplit=2)
    cmd = parts[0].lower()

    if cmd in ("/exit", "/quit"):
        console.print("[dim]再见！[/]")
        sys.exit(0)

    elif cmd == "/help":
        print_help()

    elif cmd == "/model":
        if len(parts) < 2:
            console.print(f"当前模型: [green]{agent.get_model()}[/]")
            console.print(f"可用模型: {', '.join(AVAILABLE_MODELS)}")
            return True
        target = parts[1].lower()
        # 支持简写
        model_map = {
            "flash": "deepseek-v4-flash",
            "pro": "deepseek-v4-pro",
            "deepseek-v4-flash": "deepseek-v4-flash",
            "deepseek-v4-pro": "deepseek-v4-pro",
        }
        model = model_map.get(target)
        if model:
            agent.set_model(model)
            console.print(f"[green]已切换模型: {model}[/]")
        else:
            console.print(f"[red]未知模型: {target}[/]，可用: {', '.join(AVAILABLE_MODELS)}")

    elif cmd == "/thinking":
        if len(parts) < 2:
            state = "开启" if agent.thinking_enabled else "关闭"
            console.print(f"思考模式: [green]{state}[/]")
            return True
        arg = parts[1].lower()
        if arg in ("on", "true", "1", "开"):
            agent.set_thinking(True)
            console.print("[green]思考模式已开启[/]")
        elif arg in ("off", "false", "0", "关"):
            agent.set_thinking(False)
            console.print("[green]思考模式已关闭[/]")
        else:
            console.print("[red]用法: /thinking [on|off][/]")

    elif cmd == "/clear":
        agent.clear_conversation()
        console.print("[green]对话历史已清空，记忆已重新加载。[/]")

    elif cmd == "/memory":
        if len(parts) >= 2 and parts[1] == "search" and len(parts) >= 3:
            query = parts[2]
            results = memory_manager.search_memory(query)
            if not results:
                console.print(f"[yellow]未找到与 \"{query}\" 相关的记忆[/]")
            else:
                _print_memories(results, f"搜索结果: \"{query}\"")
        else:
            items = memory_manager.list_memory()
            if not items:
                console.print("[yellow]记忆库为空[/]")
            else:
                _print_memories(items, "记忆库")

    elif cmd == "/info":
        table = Table(title="会话信息", border_style="dim", expand=False)
        table.add_column("项目", style="cyan")
        table.add_column("值", style="white")
        table.add_row("当前模型", agent.get_model())
        table.add_row("思考模式", "开启" if agent.thinking_enabled else "关闭")
        table.add_row("消息数量", str(agent.conversation.get_history_count()))
        mem_count = len(memory_manager.list_memory())
        table.add_row("记忆条数", str(mem_count))
        table.add_row("账户余额", balance_mgr.format_short())
        console.print(table)

    elif cmd == "/balance":
        console.print("[dim]正在刷新余额...[/]")
        balance_mgr.get_balance(force_refresh=True)
        console.print(Panel(
            balance_mgr.format_detail(),
            title="[cyan]账户余额[/]",
            border_style="cyan",
            expand=False,
        ))

    else:
        console.print(f"[red]未知命令: {cmd}[/]，输入 /help 查看可用命令")

    return True


def _print_memories(items: list, title: str):
    """以表格形式打印记忆列表。"""
    table = Table(title=title, border_style="cyan", expand=False)
    table.add_column("ID", style="dim", no_wrap=True)
    table.add_column("类别", style="magenta", no_wrap=True)
    table.add_column("重要性", style="yellow", no_wrap=True)
    table.add_column("标题", style="cyan")
    table.add_column("内容", style="white")
    for m in items:
        table.add_row(
            m.get("id", ""),
            m.get("category", ""),
            m.get("importance", ""),
            m.get("title", ""),
            m.get("content", ""),
        )
    console.print(table)


def main():
    """主入口。"""
    # 检查 API key
    if not API_KEY:
        console.print("[bold red]错误：未配置 DEEPSEEK_API_KEY[/]")
        console.print("请在项目根目录创建 .env 文件并设置 DEEPSEEK_API_KEY=你的密钥")
        console.print("参考 .env.example")
        sys.exit(1)

    # 初始化客户端与 Agent
    try:
        client = DeepSeekClient()
        agent = Agent(client=client)
    except Exception as e:
        console.print(f"[bold red]初始化失败: {e}[/]")
        sys.exit(1)

    # 初始化余额管理，启动时查询一次
    balance_mgr = BalanceManager()
    console.print("[dim]正在查询账户余额...[/]", end="")
    balance_mgr.get_balance()
    console.print(f" [green]{balance_mgr.format_short()}[/]")

    print_banner(agent)
    console.print("[dim]助手已就绪，开始对话吧。[/]\n")

    # 交互循环
    while True:
        try:
            print_status(agent, balance_mgr)
            user_input = Prompt.ask("[bold green] [/]", console=console)
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]再见！[/]")
            break

        if not user_input.strip():
            continue

        # 斜杠命令
        if user_input.strip().startswith("/"):
            handle_slash_command(user_input, agent, balance_mgr)
            console.print()
            continue

        # 自然语言对话
        console.print()
        console.print("[bold blue]助手[/]", style="blue")
        try:
            agent.chat(user_input)
            # 记忆可能在对话中被更新，重新加载
            agent.reload_memory()
        except KeyboardInterrupt:
            console.print("\n[yellow]已中断当前回复。[/]")
        except Exception as e:
            console.print(f"\n[bold red]发生错误: {e}[/]")
        console.print()


if __name__ == "__main__":
    main()
