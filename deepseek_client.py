"""DeepSeek API 客户端封装。

使用 OpenAI SDK 兼容方式调用 DeepSeek API，支持：
- 流式输出（streaming）
- Function Calling（工具调用）
- 运行时模型切换（deepseek-v4-flash / deepseek-v4-pro）
- DeepSeek 特有参数（thinking、reasoning_effort）通过 extra_body 传递
"""
from typing import Optional

from openai import OpenAI

from config import API_KEY, BASE_URL, DEFAULT_MODEL


class DeepSeekClient:
    """DeepSeek API 客户端，基于 OpenAI SDK。"""

    def __init__(self, api_key: str = None, base_url: str = None, model: str = None):
        if not (api_key or API_KEY):
            raise ValueError("未配置 DEEPSEEK_API_KEY，请在 .env 文件中设置。")
        self.api_key = api_key or API_KEY
        self.base_url = base_url or BASE_URL
        self.model = model or DEFAULT_MODEL
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def set_model(self, model: str):
        """切换当前使用的模型。"""
        self.model = model

    def get_model(self) -> str:
        """获取当前模型。"""
        return self.model

    def create_stream(
        self,
        messages: list,
        tools: Optional[list] = None,
        model: Optional[str] = None,
        thinking_enabled: bool = False,
        reasoning_effort: str = "medium",
        temperature: float = 0.7,
    ):
        """创建流式聊天补全请求，返回可迭代的流式响应。

        Args:
            messages: 消息列表（含系统提示、历史对话）
            tools: 可用工具 schema 列表
            model: 模型名，为空则使用当前模型
            thinking_enabled: 是否启用思考模式
            reasoning_effort: 推理强度 low/medium/high
            temperature: 采样温度
        Returns:
            OpenAI 流式响应迭代器
        """
        use_model = model or self.model
        kwargs = {
            "model": use_model,
            "messages": messages,
            "stream": True,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        # DeepSeek 特有参数通过 extra_body 传递
        extra_body = {}
        if thinking_enabled:
            extra_body["thinking"] = {"type": "enabled"}
            extra_body["reasoning_effort"] = reasoning_effort
        else:
            extra_body["thinking"] = {"type": "disabled"}
        if extra_body:
            kwargs["extra_body"] = extra_body

        return self.client.chat.completions.create(**kwargs)

    def create(
        self,
        messages: list,
        tools: Optional[list] = None,
        model: Optional[str] = None,
        thinking_enabled: bool = False,
        reasoning_effort: str = "medium",
        temperature: float = 0.7,
    ):
        """创建非流式聊天补全请求，返回完整响应。"""
        use_model = model or self.model
        kwargs = {
            "model": use_model,
            "messages": messages,
            "stream": False,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        extra_body = {}
        if thinking_enabled:
            extra_body["thinking"] = {"type": "enabled"}
            extra_body["reasoning_effort"] = reasoning_effort
        else:
            extra_body["thinking"] = {"type": "disabled"}
        if extra_body:
            kwargs["extra_body"] = extra_body

        return self.client.chat.completions.create(**kwargs)
