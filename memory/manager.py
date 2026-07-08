"""记忆系统管理模块。

维护一个结构化的记忆文档库：
- index.json: 所有记忆条目的元数据索引
- docs/*.md: 按类别组织的人类可读文档

支持保存、检索（关键词匹配）、列表、删除操作。
"""
import json
import datetime
from pathlib import Path
from typing import Optional

from config import MEMORY_DIR, MEMORY_DOCS_DIR, MEMORY_INDEX_FILE

# 记忆类别 -> 对应文档文件名
CATEGORY_FILES = {
    "user_profile": "user_profile.md",
    "habits": "habits.md",
    "facts": "facts.md",
    "projects": "projects.md",
}

VALID_CATEGORIES = list(CATEGORY_FILES.keys())
VALID_IMPORTANCE = ["low", "medium", "high"]


def _load_index() -> dict:
    """加载记忆索引，不存在则返回空字典。"""
    if MEMORY_INDEX_FILE.exists():
        try:
            with open(MEMORY_INDEX_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_index(index: dict):
    """保存记忆索引。"""
    MEMORY_DIR.mkdir(exist_ok=True, parents=True)
    with open(MEMORY_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def _next_id(index: dict) -> str:
    """生成下一个记忆 ID。"""
    nums = [int(k.split("_")[1]) for k in index.keys() if k.startswith("mem_")]
    next_num = max(nums) + 1 if nums else 1
    return f"mem_{next_num:03d}"


def _append_to_doc(category: str, entry: dict):
    """将记忆条目追加到对应类别的 markdown 文档。"""
    filename = CATEGORY_FILES.get(category, "facts.md")
    MEMORY_DOCS_DIR.mkdir(exist_ok=True, parents=True)
    doc_path = MEMORY_DOCS_DIR / filename
    block = (
        f"\n## {entry['title']}  ({entry['id']})\n"
        f"- **类别**: {category}\n"
        f"- **重要性**: {entry['importance']}\n"
        f"- **创建时间**: {entry['created_at']}\n"
        f"- **内容**: {entry['content']}\n"
    )
    with open(doc_path, "a", encoding="utf-8") as f:
        f.write(block)


def _remove_from_doc(category: str, entry: dict):
    """从 markdown 文档中移除指定条目块。"""
    filename = CATEGORY_FILES.get(category, "facts.md")
    doc_path = MEMORY_DOCS_DIR / filename
    if not doc_path.exists():
        return
    lines = doc_path.read_text(encoding="utf-8").splitlines(keepends=True)
    new_lines = []
    skip = False
    for line in lines:
        if line.startswith(f"## {entry['title']}  ({entry['id']})"):
            skip = True
            continue
        if skip:
            # 条目块以空行分隔，遇到下一个 ## 标题或非条目内容则停止跳过
            if line.startswith("## ") or (line.strip() == "" and new_lines and not new_lines[-1].strip() == ""):
                skip = False
                if line.startswith("## "):
                    new_lines.append(line)
                continue
            continue
        new_lines.append(line)
    doc_path.write_text("".join(new_lines), encoding="utf-8")


def save_memory(title: str, content: str, category: str = "facts",
                importance: str = "medium") -> dict:
    """保存一条新记忆。

    保存前会检索同类记忆，避免重复。
    Returns:
        包含记忆信息和是否去重的字典
    """
    category = category if category in VALID_CATEGORIES else "facts"
    importance = importance if importance in VALID_IMPORTANCE else "medium"

    index = _load_index()

    # 去重：检查是否已存在相同标题的记忆
    for mem_id, mem in index.items():
        if mem.get("title") == title and mem.get("category") == category:
            # 已存在，更新内容
            mem["content"] = content
            mem["importance"] = importance
            mem["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _save_index(index)
            return {"id": mem_id, "status": "updated", "title": title, "category": category}

    # 新建记忆
    mem_id = _next_id(index)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = {
        "id": mem_id,
        "category": category,
        "title": title,
        "content": content,
        "importance": importance,
        "created_at": now,
    }
    index[mem_id] = entry
    _save_index(index)
    _append_to_doc(category, entry)
    return {"id": mem_id, "status": "created", "title": title, "category": category}


def search_memory(query: str, limit: int = 10) -> list:
    """关键词检索记忆（标题+内容匹配）。"""
    index = _load_index()
    query_lower = query.lower()
    results = []
    for mem_id, mem in index.items():
        searchable = (mem.get("title", "") + " " + mem.get("content", "")).lower()
        if query_lower in searchable:
            results.append(mem)
    # 按重要性排序
    order = {"high": 0, "medium": 1, "low": 2}
    results.sort(key=lambda m: order.get(m.get("importance", "medium"), 1))
    return results[:limit]


def list_memory(category: Optional[str] = None) -> list:
    """列出所有记忆概览，可按类别筛选。"""
    index = _load_index()
    items = list(index.values())
    if category:
        items = [m for m in items if m.get("category") == category]
    order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda m: order.get(m.get("importance", "medium"), 1))
    return items


def delete_memory(mem_id: str) -> dict:
    """删除指定记忆。"""
    index = _load_index()
    if mem_id not in index:
        return {"status": "not_found", "id": mem_id}
    entry = index.pop(mem_id)
    _save_index(index)
    _remove_from_doc(entry.get("category", "facts"), entry)
    return {"status": "deleted", "id": mem_id, "title": entry.get("title", "")}


def get_high_importance_summary(max_items: int = 8) -> str:
    """获取高重要性记忆摘要，用于注入系统提示词。"""
    index = _load_index()
    items = [m for m in index.values() if m.get("importance") == "high"]
    if not items:
        # 若无 high，取最近 medium
        items = [m for m in index.values() if m.get("importance") == "medium"]
    items.sort(key=lambda m: m.get("created_at", ""), reverse=True)
    items = items[:max_items]
    if not items:
        return ""
    lines = ["以下是关于用户的已知重要记忆，请在回复时参考："]
    for m in items:
        lines.append(f"- [{m.get('category')}] {m.get('title')}: {m.get('content')}")
    return "\n".join(lines)
