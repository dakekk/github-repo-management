#!/usr/bin/env python3
"""陈旧分支巡检（默认只读，依赖已登录的 gh CLI）。

陈旧定义：非默认分支、没有关联的 open PR、最后提交距今超过 --days 天（默认 90）。
默认只输出清单；确认后 --mode archive --yes（先建 archive/<name> 再删原分支，可恢复）
或 --mode delete --yes（直接删除远端分支）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

TZ = timezone(timedelta(hours=8))


class GhError(RuntimeError):
    pass


def gh(args: list[str]) -> str:
    try:
        p = subprocess.run(["gh", *args], text=True, capture_output=True)
    except FileNotFoundError:
        raise GhError("未找到 gh CLI，请先安装并执行 gh auth login")
    if p.returncode != 0:
        msg = (p.stderr or p.stdout).strip()
        raise GhError(msg.splitlines()[0] if msg else f"gh 命令失败（退出码 {p.returncode}）")
    return p.stdout


def gh_json(args: list[str]):
    out = gh(args).strip()
    return json.loads(out) if out else None


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def collect_stale(repo: str, days: int = 90, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    info = gh_json(["api", f"repos/{repo}"])
    default_branch = info.get("default_branch") or "main"

    pages = gh_json(["api", "--paginate", "--slurp", f"repos/{repo}/branches?per_page=100"])
    branches = [b for page in (pages or []) for b in page]

    open_prs = gh_json(["pr", "list", "--repo", repo, "--state", "open", "--limit", "200", "--json", "headRefName"])
    open_heads = {pr.get("headRefName") for pr in (open_prs or [])}

    stale: list[dict] = []
    for b in branches:
        name = b.get("name", "")
        if not name or name == default_branch or name.startswith("archive/") or name in open_heads:
            continue
        sha = (b.get("commit") or {}).get("sha", "")
        commit = gh_json(["api", f"repos/{repo}/commits/{sha}"])
        raw_date = ((commit or {}).get("commit") or {}).get("committer", {}).get("date")
        if not raw_date:
            continue
        last = parse_iso(raw_date)
        age_days = (now - last).days
        if age_days > days:
            stale.append(
                {
                    "name": name,
                    "sha": sha,
                    "date": raw_date,
                    "age_days": age_days,
                }
            )
    stale.sort(key=lambda x: -x["age_days"])
    return stale


def create_ref(repo: str, ref: str, sha: str) -> None:
    gh(["api", "-X", "POST", f"repos/{repo}/git/refs", "-f", f"ref={ref}", "-f", f"sha={sha}"])


def delete_ref(repo: str, ref: str) -> None:
    gh(["api", "-X", "DELETE", f"repos/{repo}/git/refs/{quote(ref, safe='/')}"])


def main() -> None:
    ap = argparse.ArgumentParser(description="陈旧分支巡检：只读清单，确认后再 archive/delete。")
    ap.add_argument("repo", help="<owner>/<repo>")
    ap.add_argument("--days", type=int, default=90, help="最后提交超过多少天视为陈旧（默认 90）")
    ap.add_argument("--mode", choices=["list", "archive", "delete"], default="list")
    ap.add_argument("--yes", action="store_true", help="确认执行远端写操作（archive/delete 必需）")
    args = ap.parse_args()

    try:
        stale = collect_stale(args.repo, args.days)
    except GhError as e:
        print(f"错误: {e}")
        sys.exit(1)

    print(f"# 陈旧分支巡检：{args.repo}（阈值 {args.days} 天，无关联 open PR，非默认分支）")
    if not stale:
        print("\n未发现陈旧分支。")
        return
    print("\n| 分支 | 最后提交 | 距今(天) | SHA |")
    print("| --- | --- | --- | --- |")
    for s in stale:
        print(f"| `{s['name']}` | {s['date'][:10]} | {s['age_days']} | {s['sha'][:10]} |")
    print(f"\n共 {len(stale)} 个陈旧分支。")

    if args.mode == "list":
        print("默认只读，未做任何改动。确认清单后可执行：")
        print(f"  python scripts/stale_branches.py {args.repo} --days {args.days} --mode archive --yes   # 推荐，可恢复")
        print(f"  python scripts/stale_branches.py {args.repo} --days {args.days} --mode delete  --yes   # 不可恢复")
        return

    if not args.yes:
        print(f"将执行 --mode {args.mode}，涉及以上 {len(stale)} 个分支；需要加 --yes 确认，未做任何改动。")
        sys.exit(2)

    done = 0
    for s in stale:
        name = s["name"]
        try:
            if args.mode == "archive":
                archive_ref = f"refs/heads/archive/{name}"
                create_ref(args.repo, archive_ref, s["sha"])
            delete_ref(args.repo, f"heads/{name}")
            done += 1
            print(f"已处理: {name}")
        except GhError as e:
            print(f"失败: {name}（{e}）")
    print(f"\n完成 {done}/{len(stale)} 个分支（模式: {args.mode}）。" + ("归档分支位于 archive/<name>，保留一周恢复窗口。" if args.mode == "archive" else ""))


if __name__ == "__main__":
    main()
