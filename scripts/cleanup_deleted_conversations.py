#!/usr/bin/env python3
"""
批量清理已删除 Antigravity 对话对应的工作区子目录。

工作机制：
1. 扫描工作区根目录下的所有一级子目录，查找包含 `.conversation-id` 的目录。
2. 调用本地 Antigravity ConversationService/GetConversation 接口校验该对话是否仍存在。
3. 仅当接口明确返回 HTTP 404 且 code == "not_found" 时，才判定对话已删除。
4. 默认仅预览（--dry-run）；传入 --apply 时将对应目录移入 ~/.Trash（加 --permanent 则彻底删除）。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
MARKER_FILE = ".conversation-id"


def check_conversation_exists(
    ls_address: str, csrf_token: str, conversation_id: str
) -> str:
    """
    返回值:
      - "exists": 对话存在（含已归档）
      - "deleted": 接口明确返回 404 not_found
      - "error:<msg>": 网络或服务异常，绝不执行删除
    """
    url = f"http://{ls_address}/product.v1.ConversationService/GetConversation"
    payload = json.dumps({"conversationId": conversation_id}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf_token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 200:
                return "exists"
            return f"error:unexpected status {resp.status}"
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 404:
            try:
                data = json.loads(body)
                if data.get("code") == "not_found":
                    return "deleted"
            except json.JSONDecodeError:
                pass
        return f"error:HTTP {exc.code}: {body[:200]}"
    except Exception as exc:
        return f"error:{exc}"


def move_to_trash(target: Path) -> Path:
    trash_dir = Path.home() / ".Trash"
    trash_dir.mkdir(parents=True, exist_ok=True)
    dest = trash_dir / target.name
    if dest.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = trash_dir / f"{target.name}_{ts}"
    shutil.move(str(target), str(dest))
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="批量清理已删除 Antigravity 对话对应的工作区目录"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际执行清理（默认仅预览，不删除任何文件）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅预览待清理目录（默认行为）",
    )
    parser.add_argument(
        "--permanent",
        action="store_true",
        help="配合 --apply 使用：彻底删除目录而不是移入废纸篓",
    )
    args = parser.parse_args()

    do_apply = args.apply and not args.dry_run

    ls_address = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf_token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not ls_address or not csrf_token:
        print(
            "错误：未检测到 ANTIGRAVITY_LS_ADDRESS / ANTIGRAVITY_CSRF_TOKEN 环境变量。\n"
            "请在 Antigravity 对话中让我执行此脚本（如说「清理已删除对话的目录」）。",
            file=sys.stderr,
        )
        return 1

    bound_dirs: list[tuple[Path, str]] = []
    for entry in sorted(WORKSPACE_ROOT.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        marker = entry / MARKER_FILE
        if marker.is_file():
            conv_id = marker.read_text(encoding="utf-8").strip().splitlines()[0].strip()
            if conv_id:
                bound_dirs.append((entry, conv_id))

    if not bound_dirs:
        print("未找到任何绑定了 .conversation-id 的对话目录，无需清理。")
        return 0

    active_list: list[tuple[Path, str]] = []
    deleted_list: list[tuple[Path, str]] = []
    error_list: list[tuple[Path, str, str]] = []

    for directory, conv_id in bound_dirs:
        status = check_conversation_exists(ls_address, csrf_token, conv_id)
        if status == "exists":
            active_list.append((directory, conv_id))
        elif status == "deleted":
            deleted_list.append((directory, conv_id))
        else:
            error_list.append((directory, conv_id, status))

    print(f"共扫描 {len(bound_dirs)} 个绑定目录：")
    print(f"  - 对话仍存在：{len(active_list)} 个")
    print(f"  - 对话已删除：{len(deleted_list)} 个")
    if error_list:
        print(f"  - 检查异常（已跳过）：{len(error_list)} 个")
        for d, cid, err in error_list:
            print(f"      [跳过] {d.name} ({cid}) -> {err}")

    if not deleted_list:
        print("\n没有需要清理的目录。")
        return 0

    print("\n已删除对话对应的目录：")
    for d, cid in deleted_list:
        print(f"  - {d.name}/  (conversationId: {cid})")

    if not do_apply:
        print("\n当前为预览模式（--dry-run），未做任何修改。")
        print("确认清理请运行：python3 scripts/cleanup_deleted_conversations.py --apply")
        return 0

    print("\n开始清理：")
    for d, _ in deleted_list:
        if args.permanent:
            shutil.rmtree(d)
            print(f"  [已永久删除] {d.name}/")
        else:
            dest = move_to_trash(d)
            print(f"  [已移入废纸篓] {d.name}/ -> {dest}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
