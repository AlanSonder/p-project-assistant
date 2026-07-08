"""DeepSeek 余额查询与缓存模块。

请求方式：GET https://api.deepseek.com/user/balance（Bearer 认证）
频率策略：启动时查询一次，之后缓存 BALANCE_REFRESH_INTERVAL 秒，过期才刷新。
"""
import time
import httpx

from config import API_KEY, BASE_URL

# 余额刷新间隔（秒）：5 分钟
BALANCE_REFRESH_INTERVAL = 300


class BalanceManager:
    """余额查询与缓存管理。"""

    def __init__(self):
        self._balance = None  # 缓存的余额数据
        self._last_update = 0.0
        self._error = None

    def get_balance(self, force_refresh: bool = False) -> dict:
        """获取余额。缓存未过期时直接返回，否则发起请求刷新。

        Args:
            force_refresh: 强制刷新（忽略缓存）
        Returns:
            余额字典，包含 total/currency/is_available/granted/topped_up
        """
        now = time.time()
        need_refresh = (
            force_refresh
            or self._balance is None
            or (now - self._last_update) > BALANCE_REFRESH_INTERVAL
        )
        if need_refresh:
            self._refresh()
        return self._balance

    def _refresh(self):
        """发起 HTTP 请求查询余额。"""
        try:
            resp = httpx.get(
                f"{BASE_URL}/user/balance",
                headers={"Authorization": f"Bearer {API_KEY}"},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            infos = data.get("balance_infos", [])
            info = infos[0] if infos else {}
            self._balance = {
                "total": info.get("total_balance", "?"),
                "currency": info.get("currency", ""),
                "is_available": data.get("is_available", False),
                "granted": info.get("granted_balance", "?"),
                "topped_up": info.get("topped_up_balance", "?"),
            }
            self._error = None
        except Exception as e:
            self._error = str(e)
            # 保留旧余额（若有），避免网络抖动导致显示丢失
        finally:
            self._last_update = time.time()

    def format_short(self) -> str:
        """返回简短的余额显示文本，用于状态行右侧。"""
        if self._balance is None:
            return "余额:查询中..." if not self._error else "余额:查询失败"
        total = self._balance.get("total", "?")
        currency = self._balance.get("currency", "")
        return f"余额:{total}{currency}"

    def format_detail(self) -> str:
        """返回详细的余额信息，用于 /info 命令。"""
        if self._balance is None:
            return f"查询失败: {self._error}" if self._error else "暂无数据"
        b = self._balance
        lines = [
            f"账户可用: {'是' if b.get('is_available') else '否'}",
            f"总余额: {b.get('total')} {b.get('currency')}",
            f"赠送余额: {b.get('granted')} {b.get('currency')}",
            f"充值余额: {b.get('topped_up')} {b.get('currency')}",
        ]
        if self._error:
            lines.append(f"(上次刷新出错: {self._error})")
        return "\n".join(lines)

    def is_stale(self) -> bool:
        """缓存是否已过期。"""
        return (time.time() - self._last_update) > BALANCE_REFRESH_INTERVAL
