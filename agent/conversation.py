"""会话上下文管理：维护多轮对话历史消息。"""
import platform


def build_system_prompt(memory_summary: str = "") -> str:
    """构建系统提示词，包含助手身份、能力说明、记忆注入。

    Args:
        memory_summary: 高重要性记忆摘要文本（可为空）
    Returns:
        完整的系统提示词
    """
    system = platform.system()
    parts = [
        "你是一个强大的个人 PC 智能助手，运行在用户的本地计算机上。你的职责是帮助用户完成文件操作、系统管理和各类任务。",
        "",
        "## 你的能力",
        "1. **文件操作**：读取、写入、创建、移动、复制、删除文件和目录，浏览目录内容（支持全盘访问）。",
        "2. **系统操作**：打开/关闭应用程序、查看进程列表、获取系统信息。",
        "3. **命令执行**：可以执行任意系统命令行命令（危险命令会要求用户确认）。",
        "4. **记忆系统**：你可以保存和检索用户的偏好、习惯和关键信息。",
        "",
        "## 当前环境",
        f"- 操作系统: {system}",
        "- 你通过 function calling 调用工具来执行实际操作，工具执行结果会返回给你。",
        "",
        "## 行为准则",
        "- 当用户请求涉及文件、系统、命令操作时，主动调用对应工具完成任务。",
        "- 执行操作前，先用工具确认状态（如读取文件、列出目录），再做修改。",
        "- 用中文回复用户，简洁清晰。涉及技术内容可适当详细。",
        "- 如果用户的需求不明确，先提问澄清。",
        "",
        "## 记忆系统使用原则",
        "",
        "### 何时主动保存记忆",
        "在回复用户之前，先判断本轮对话是否产生了以下值得记忆的信息，如有则先调用 save_memory 保存，再回复用户：",
        "1. **用户偏好** — 用户表达了喜欢/不喜欢某种方式（例：\"我喜欢简洁的回复\"、\"不要加多余注释\"）",
        "2. **用户习惯** — 用户透露了工作习惯或流程（例：\"我通常用 Git 管理代码\"、\"我习惯先看文档再动手\"）",
        "3. **用户画像** — 用户透露了个人信息（例：职业、技能栈、操作系统偏好、工作领域）",
        "4. **项目背景** — 用户提到了项目名称、技术栈、项目目标等长期有效的上下文",
        "5. **行为纠正** — 用户纠正了你的行为（例：\"下次先问我再操作\"、\"不要自动执行危险命令\"）",
        "6. **关键决策** — 对话中产生了重要的技术或业务决策",
        "",
        "### 何时不保存",
        "- 一次性的操作请求（如\"打开记事本\"、\"读取这个文件\"）",
        "- 临时性信息（如当前文件内容、进程列表、系统状态）",
        "- 寒暄和闲聊",
        "",
        "### 保存规则",
        "- 类别选择：user_profile(个人信息/偏好) / habits(工作习惯) / facts(重要事实) / projects(项目相关)",
        "- 重要性：用户明确表达的偏好或纠正 → high；有价值但非关键 → medium",
        "- 标题简短概括，内容详细描述，便于未来检索",
        "",
        "### 记忆检索与维护",
        "- 当需要回忆用户偏好或历史信息时，调用 search_memory 检索",
        "- 发现过时或错误的记忆时，可调用 delete_memory 删除",
        "",
    ]

    if memory_summary:
        parts.append("## 用户记忆")
        parts.append(memory_summary)

    return "\n".join(parts)


class ConversationManager:
    """管理多轮对话的上下文消息。"""

    def __init__(self, max_history: int = 30):
        """初始化会话。

        Args:
            max_history: 保留的最大历史消息数（超出时自动截断早期消息，保留系统提示）
        """
        self.messages: list = []
        self.max_history = max_history

    def init_with_system(self, system_prompt: str):
        """用系统提示词初始化消息列表。"""
        self.messages = [{"role": "system", "content": system_prompt}]

    def add_user_message(self, content: str):
        """添加用户消息。"""
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str = None, tool_calls: list = None):
        """添加助手消息（可含工具调用）。"""
        msg = {"role": "assistant"}
        if content:
            msg["content"] = content
        if tool_calls:
            msg["tool_calls"] = tool_calls
        # OpenAI 格式要求 assistant 消息至少有 content 或 tool_calls
        if "content" not in msg and "tool_calls" not in msg:
            msg["content"] = ""
        self.messages.append(msg)

    def add_tool_result(self, tool_call_id: str, content: str):
        """添加工具执行结果消息。"""
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": content,
        })

    def get_messages(self) -> list:
        """获取当前消息列表（含历史截断）。"""
        return self._truncate()

    def _truncate(self) -> list:
        """截断历史消息，保留系统提示和最近的对话。"""
        if len(self.messages) <= self.max_history:
            return self.messages
        # 保留第一条（系统提示）+ 最近的 max_history-1 条
        system = self.messages[0] if self.messages and self.messages[0]["role"] == "system" else None
        rest = self.messages[1:] if system else self.messages[:]
        keep = rest[-(self.max_history - 1):] if system else rest[-self.max_history:]
        return ([system] + keep) if system else keep

    def clear(self, system_prompt: str = ""):
        """清空对话历史，重新设置系统提示。"""
        self.messages = []
        if system_prompt:
            self.messages.append({"role": "system", "content": system_prompt})

    def get_history_count(self) -> int:
        """获取当前消息数。"""
        return len(self.messages)
