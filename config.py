"""全局配置模块：从 .env 加载 API 密钥、base_url、默认模型等。"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent

# 加载 .env
load_dotenv(BASE_DIR / ".env")

# DeepSeek API 配置
API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "deepseek-v4-flash")

# 可选模型
AVAILABLE_MODELS = ["deepseek-v4-flash", "deepseek-v4-pro"]

# 运行时数据目录
MEMORY_DIR = BASE_DIR / "memory"
MEMORY_DOCS_DIR = MEMORY_DIR / "docs"
MEMORY_INDEX_FILE = MEMORY_DIR / "index.json"
LOGS_DIR = BASE_DIR / "logs"
COMMAND_LOG_FILE = LOGS_DIR / "commands.log"

# 命令执行默认超时（秒）
COMMAND_TIMEOUT = 60

# 确保目录存在
MEMORY_DIR.mkdir(exist_ok=True)
MEMORY_DOCS_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)


def ensure_dirs():
    """确保所有运行时目录存在。"""
    MEMORY_DIR.mkdir(exist_ok=True)
    MEMORY_DOCS_DIR.mkdir(exist_ok=True)
    LOGS_DIR.mkdir(exist_ok=True)
