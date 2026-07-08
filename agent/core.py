"""Agent 核心循环：ReAct 模式（推理-行动-观察）。

处理流程：
1. 将对话历史发送给 DeepSeek（含工具定义），流式输出回复
2. 若模型请求工具调用 -> 执行工具 -> 将结果回传 -> 继续循环
3. 若模型输出最终回复 -> 结束本轮
"""
import json

from rich.console import Console
from rich.panel import Panel
from rich.live import Live
from rich.text import Text

from deepseek_client import DeepSeekClient
from agent.conversation import ConversationManager, build_system_prompt
from tools.registry import TOOL_SCHEMAS, execute_tool
from memory.manager import get_high_importance_summary

console = Console()

# 单轮对话内最大工具调用迭代次数，防止死循环
MAX_TOOL_ITERATIONS = 12


class Agent:
    """智能助手 Agent 核心。"""

    def __init__(self, client: DeepSeekClient = None, thinking_enabled: bool = False):
        self.client = client or DeepSeekClient()
        self.thinking_enabled = thinking_enabled
        self.reasoning_effort = "medium"

        # 注入高重要性记忆，构建系统提示
        memory_summary = get_high_importance_summary()
        system_prompt = build_system_prompt(memory_summary)
        self.conversation = ConversationManager()
        self.conversation.init_with_system(system_prompt)

    def reload_memory(self):
        """重新加载记忆并更新系统提示（用于记忆更新后）。"""
        memory_summary = get_high_importance_summary()
        system_prompt = build_system_prompt(memory_summary)
        # 更新系统提示（保持历史对话）
        if self.conversation.messages and self.conversation.messages[0]["role"] == "system":
            self.conversation.messages[0]["content"] = system_prompt
        else:
            self.conversation.messages.insert(0, {"role": "system", "content": system_prompt})

    def set_model(self, model: str):
        """切换模型。"""
        self.client.set_model(model)

    def get_model(self) -> str:
        return self.client.get_model()

    def set_thinking(self, enabled: bool):
        """开关思考模式。"""
        self.thinking_enabled = enabled

    def chat(self, user_input: str) -> str:
        """处理用户输入，返回最终回复文本。

        内部循环处理工具调用，流式输出文本到终端。
        """
        self.conversation.add_user_message(user_input)

        final_content = ""
        for iteration in range(MAX_TOOL_ITERATIONS):
            messages = self.conversation.get_messages()

            try:
                stream = self.client.create_stream(
                    messages=messages,
                    tools=TOOL_SCHEMAS,
                    thinking_enabled=self.thinking_enabled,
                    reasoning_effort=self.reasoning_effort,
                )
            except Exception as e:
                console.print(f"[bold red]调用 API 失败:[/] {e}")
                return f"API 调用失败: {e}"

            # 流式处理：累积内容与工具调用
            content_acc, tool_calls = self._process_stream(stream)

            if content_acc:
                final_content = content_acc

            # 记录助手消息（含工具调用）
            self.conversation.add_assistant_message(
                content=content_acc if content_acc else None,
                tool_calls=tool_calls if tool_calls else None,
            )

            # 无工具调用 -> 本轮结束
            if not tool_calls:
                break

            # 有工具调用 -> 执行并回传结果
            for tc in tool_calls:
                tool_name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"]) if tc["function"]["arguments"] else {}
                except json.JSONDecodeError:
                    args = {}

                # 展示工具调用
                args_str = json.dumps(args, ensure_ascii=False)
                if len(args_str) > 120:
                    args_str = args_str[:117] + "..."
                console.print(Panel(
                    f"[cyan]{tool_name}[/]({args_str})",
                    title="[dim]工具调用[/]",
                    border_style="blue",
                    expand=False,
                ))

                # 执行工具
                result = execute_tool(tool_name, args)

                # 展示结果摘要
                result_preview = result if len(result) < 300 else result[:297] + "..."
                console.print(Panel(
                    Text(result_preview, style="dim"),
                    title=f"[dim]结果: {tool_name}[/]",
                    border_style="dim",
                    expand=False,
                ))

                # 回传工具结果
                self.conversation.add_tool_result(tc["id"], result)
        else:
            # 达到最大迭代次数
            console.print("[yellow]⚠ 已达到最大工具调用次数，停止本轮处理。[/]")

        # 对话结束后自动提取记忆（使用 flash 模型，低成本兜底）
        if final_content:
            self._extract_memory(user_input, final_content)

        return final_content

    def _process_stream(self, stream) -> tuple:
        """处理流式响应，实时输出内容，累积工具调用。

        Returns:
            (content_str, tool_calls_list)
        """
        content_acc = ""
        # 用 dict 按索引累积工具调用
        tool_calls_acc = {}

        # 用于流式打印思考内容
        in_thinking = False

        try:
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta

                # 处理思考内容（reasoning_content）
                reasoning = getattr(delta, "reasoning_content", None)
                if reasoning:
                    if not in_thinking:
                        console.print("[dim]思考中...[/]", end="")
                        in_thinking = True
                    console.print(rule=False, end="")  # 占位
                    continue

                if in_thinking:
                    console.print()  # 换行结束思考提示
                    in_thinking = False

                # 处理正文内容
                if delta.content:
                    content_acc += delta.content
                    console.print(delta.content, end="")

                # 处理工具调用
                if delta.tool_calls:
                    for tc_delta in delta.tool_calls:
                        idx = tc_delta.index
                        if idx not in tool_calls_acc:
                            tool_calls_acc[idx] = {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                        if tc_delta.id:
                            tool_calls_acc[idx]["id"] = tc_delta.id
                        if tc_delta.function:
                            if tc_delta.function.name:
                                tool_calls_acc[idx]["function"]["name"] += tc_delta.function.name
                            if tc_delta.function.arguments:
                                tool_calls_acc[idx]["function"]["arguments"] += tc_delta.function.arguments
        except Exception as e:
            console.print(f"\n[red]流式响应中断: {e}[/]")

        # 内容输出后换行
        if content_acc:
            console.print()

        # 按索引排序转为列表
        tool_calls = [tool_calls_acc[i] for i in sorted(tool_calls_acc.keys())]
        return content_acc, tool_calls

    def _extract_memory(self, user_input: str, assistant_reply: str):
        """对话结束后自动提取并保存记忆。

        使用 flash 模型分析本轮对话，判断是否有值得长期保存的信息，
        有则自动调用 save_memory 保存。失败不影响主对话。
        """
        extraction_prompt = (
            "你是一个记忆提取助手。分析以下用户与助手的对话，提取值得长期保存的记忆。\n\n"
            "值得保存的信息：\n"
            "1. 用户偏好（喜欢/不喜欢某种方式）\n"
            "2. 用户习惯（工作流程、工具偏好）\n"
            "3. 用户画像（职业、技能、操作系统）\n"
            "4. 项目背景（项目名称、技术栈、目标）\n"
            "5. 行为纠正（用户纠正了助手的行为）\n"
            "6. 关键决策\n\n"
            "不值得保存：\n"
            "- 一次性操作请求\n"
            "- 临时性信息（文件内容、进程列表等）\n"
            "- 寒暄闲聊\n\n"
            "请返回JSON，格式如下。如果没有任何值得保存的信息，memories数组为空。\n"
            '{"memories": [{"title": "简短标题", "content": "详细内容", '
            '"category": "user_profile|habits|facts|projects", '
            '"importance": "high|medium|low"}]}\n\n'
            "只返回JSON，不要其他文字。"
        )

        messages = [
            {"role": "system", "content": extraction_prompt},
            {"role": "user", "content": f"用户: {user_input}\n助手: {assistant_reply}"},
        ]

        try:
            response = self.client.create(
                messages=messages,
                model="deepseek-v4-flash",
                thinking_enabled=False,
                temperature=0.1,
            )
            raw = response.choices[0].message.content.strip()

            # 处理可能被 ```json 包裹的情况
            if raw.startswith("```"):
                lines = raw.split("\n", 1)
                raw = lines[1] if len(lines) > 1 else raw[3:]
                if raw.endswith("```"):
                    raw = raw[:-3]
                raw = raw.strip()

            data = json.loads(raw)
            memories = data.get("memories", [])

            if not memories:
                return

            from memory import manager as memory_manager
            saved = 0
            for mem in memories:
                title = mem.get("title", "").strip()
                content = mem.get("content", "").strip()
                if not title or not content:
                    continue
                result = memory_manager.save_memory(
                    title=title,
                    content=content,
                    category=mem.get("category", "facts"),
                    importance=mem.get("importance", "medium"),
                )
                if result.get("status") == "created":
                    saved += 1
                    console.print(f"  [dim]✓ [{mem.get('category', 'facts')}] {title}[/]")

            if saved > 0:
                console.print(f"[green]✓ 自动提取并保存了 {saved} 条记忆[/]")
        except Exception:
            # 记忆提取失败不影响主对话
            pass

    def clear_conversation(self):
        """清空对话历史并重新加载记忆。"""
        memory_summary = get_high_importance_summary()
        system_prompt = build_system_prompt(memory_summary)
        self.conversation.clear(system_prompt)
