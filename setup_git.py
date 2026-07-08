"""初始化 git 并推送代码到 GitHub。"""
import subprocess
import os

os.chdir(r"c:\development\code\p-project\assistant")

# token 从命令行参数获取
import sys
token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("GH_TOKEN", "")
if not token:
    print("用法: python setup_git.py <token>")
    exit(1)

remote_url = f"https://AlanSonder:{token}@github.com/AlanSonder/p-project-assistant.git"

subprocess.run(["git", "init"], check=True)
subprocess.run(["git", "config", "user.name", "AlanSonder"], check=True)
subprocess.run(["git", "config", "user.email", "AlanSonder@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", "--all"], check=True)
subprocess.run(["git", "commit", "-m", "初始提交：PC智能助手项目"], check=True)
subprocess.run(["git", "remote", "add", "origin", remote_url], check=True)

r = subprocess.run(
    ["git", "push", "--force", "-u", "origin", "main"],
    capture_output=True, text=True, timeout=120, encoding="utf-8",
)
print(r.stdout)
if r.returncode != 0:
    print(r.stderr)
else:
    print("\n推送成功!")
    print("仓库: https://github.com/AlanSonder/p-project-assistant")
