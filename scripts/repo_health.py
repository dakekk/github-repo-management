#!/usr/bin/env python3
"""仓库健康指标采集（只读，依赖已登录的 gh CLI）。

输出 Markdown 指标表（可直接贴进月报）或 --json 供自动化使用。
拿不到的指标标 n/a 并说明原因，不猜数字。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stale_branches import GhError, collect_stale  # noqa: E402

BJ = ZoneInfo("Asia/Shanghai")
SLA_DAYS = {"critical": 7, "high": 14, "medium": 30, "moderate": 30}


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


def parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def business_hours(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None or end <= start:
        return None
    start, end = start.astimezone(BJ), end.astimezone(BJ)
    total = 0.0
    day = start.date()
    while day <= end.date():
        if day.weekday() < 5:
            ws = datetime(day.year, day.month, day.day, 9, 0, tzinfo=BJ)
            we = datetime(day.year, day.month, day.day, 18, 0, tzinfo=BJ)
            s, e = max(start, ws), min(end, we)
            if e > s:
                total += (e - s).total_seconds() / 3600
        day += timedelta(days=1)
    return total


def first_review_at(pr: dict) -> datetime | None:
    times = []
    for r in pr.get("reviews") or []:
        t = parse_iso(r.get("submittedAt") or r.get("createdAt") or r.get("updatedAt"))
        if t:
            times.append(t)
    return min(times) if times else None


def collect(repo: str, days: int, team_size: int) -> dict:
    now = datetime.now(timezone.utc)
    notes: list[str] = []

    def safe(fn, label):
        try:
            return fn()
        except GhError as e:
            notes.append(f"{label}: n/a（{e}）")
            return None

    open_prs = safe(
        lambda: gh_json(["pr", "list", "--repo", repo, "--state", "open", "--limit", "200", "--json", "number,isDraft,createdAt,updatedAt,reviews"]),
        "open PR",
    )
    merged = safe(
        lambda: gh_json(["pr", "list", "--repo", repo, "--state", "merged", "--limit", "200", "--json", "number,createdAt,mergedAt,reviews"]),
        "merged PR",
    )
    runs = safe(
        lambda: gh_json(["run", "list", "--repo", repo, "--workflow", "ci.yml", "--limit", "50", "--json", "conclusion,status"]),
        "CI runs",
    )
    alerts = safe(
        lambda: gh_json(["api", f"repos/{repo}/dependabot/alerts?state=open&per_page=100"]),
        "Dependabot alerts",
    )
    stale = safe(lambda: collect_stale(repo, 90, now), "stale branches")

    cutoff = now - timedelta(days=days)
    merged_win = [p for p in (merged or []) if (parse_iso(p.get("mergedAt")) or now) >= cutoff]

    open_nondraft = [p for p in (open_prs or []) if not p.get("isDraft")]
    stale_prs = [p for p in open_nondraft if (now - (parse_iso(p.get("updatedAt")) or now)).total_seconds() > 7 * 86400]
    stale_ratio = len(stale_prs) / len(open_nondraft) * 100 if open_nondraft else 0.0

    responses = []
    for pr in [*open_nondraft, *merged_win]:
        first = first_review_at(pr)
        created = parse_iso(pr.get("createdAt"))
        h = business_hours(created, first)
        if h is not None:
            responses.append(h)
    first_response_median = median(responses) if responses else None

    cycles = []
    for pr in merged_win:
        h = business_hours(parse_iso(pr.get("createdAt")), parse_iso(pr.get("mergedAt")))
        if h is not None:
            cycles.append(h / 9.0)
    merge_cycle_median = median(cycles) if cycles else None

    completed = [r for r in (runs or []) if r.get("status") == "completed" and r.get("conclusion")]
    ok = [r for r in completed if r.get("conclusion") == "success"]
    ci_pass_rate = len(ok) / len(completed) * 100 if completed else None

    sev_counts: dict[str, int] = {}
    overdue = None
    if alerts is not None:
        overdue = 0
        for a in alerts:
            sev = (
                (a.get("security_vulnerability") or {}).get("severity")
                or (a.get("security_advisory") or {}).get("severity")
                or "unknown"
            ).lower()
            sev_counts[sev] = sev_counts.get(sev, 0) + 1
            created = parse_iso(a.get("created_at"))
            if created and sev in SLA_DAYS and (now - created).days > SLA_DAYS[sev]:
                overdue += 1

    return {
        "generated_at": now.astimezone(BJ).isoformat(timespec="seconds"),
        "window_days": days,
        "team_size": team_size,
        "open_prs": len(open_nondraft) if open_prs is not None else None,
        "stale_prs": len(stale_prs) if open_prs is not None else None,
        "stale_pr_ratio_pct": round(stale_ratio, 1) if open_prs is not None else None,
        "first_review_response_business_hours_median": round(first_response_median, 2) if first_response_median is not None else None,
        "merge_cycle_business_days_median": round(merge_cycle_median, 2) if merge_cycle_median is not None else None,
        "ci_pass_rate_pct": round(ci_pass_rate, 1) if ci_pass_rate is not None else None,
        "ci_runs_completed": len(completed) if runs is not None else None,
        "dependabot_open_by_severity": sev_counts if alerts is not None else None,
        "dependabot_overdue": overdue,
        "stale_branches": len(stale) if stale is not None else None,
        "rules_bypasses": None,
        "notes": notes + ["规则绕过次数: n/a（需人工核对 Settings → Audit log）"],
    }


def fmt(v, suffix="") -> str:
    return "n/a" if v is None else f"{v}{suffix}"


def mark(v, ok_when) -> str:
    if v is None:
        return "n/a"
    return "✅" if ok_when(v) else "⚠️"


def print_markdown(m: dict) -> None:
    limit_pr = m["team_size"] * 1.5
    rows = [
        ("未合并 PR 数", fmt(m["open_prs"]), f"≤ {limit_pr:g}", mark(m["open_prs"], lambda v: v <= limit_pr)),
        ("陈旧 PR 比例", fmt(m["stale_pr_ratio_pct"], "%") + (f"（{m['stale_prs']} 个）" if m["stale_prs"] is not None else ""), "≤ 10%", mark(m["stale_pr_ratio_pct"], lambda v: v <= 10)),
        ("首次评审响应（中位）", fmt(m["first_review_response_business_hours_median"], " 工作小时"), "≤ 4 工作小时", mark(m["first_review_response_business_hours_median"], lambda v: v <= 4)),
        ("PR 合并周期（中位）", fmt(m["merge_cycle_business_days_median"], " 工作日"), "≤ 2 工作日", mark(m["merge_cycle_business_days_median"], lambda v: v <= 2)),
        ("CI 通过率", fmt(m["ci_pass_rate_pct"], "%") + (f"（{m['ci_runs_completed']} 次）" if m["ci_runs_completed"] is not None else ""), "≥ 90%", mark(m["ci_pass_rate_pct"], lambda v: v >= 90)),
        ("超 SLA 安全告警", fmt(m["dependabot_overdue"]), "0", mark(m["dependabot_overdue"], lambda v: v == 0)),
        ("陈旧分支数", fmt(m["stale_branches"]), "0", mark(m["stale_branches"], lambda v: v == 0)),
        ("规则绕过次数", "n/a（人工核对 Audit log）", "0", "n/a"),
    ]
    print("| 指标 | 值 | 目标 | 状态 |")
    print("| --- | --- | --- | --- |")
    for name, value, target, status in rows:
        print(f"| {name} | {value} | {target} | {status} |")
    print(f"\n统计窗口：近 {m['window_days']} 天合并的 PR、近 50 次 CI 运行；团队人数 {m['team_size']}；生成时间 {m['generated_at']}")
    if m["notes"]:
        print("\n备注：")
        for n in m["notes"]:
            print(f"- {n}")


def main() -> None:
    ap = argparse.ArgumentParser(description="采集 GitHub 仓库健康指标（只读）并输出 Markdown 表或 JSON。")
    ap.add_argument("repo", help="<owner>/<repo>")
    ap.add_argument("--days", type=int, default=30, help="合并 PR 统计窗口（天，默认 30）")
    ap.add_argument("--team-size", type=int, default=5, help="团队人数（未合并 PR 目标 = 人数 × 1.5）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    m = collect(args.repo, args.days, args.team_size)
    if args.json:
        print(json.dumps(m, ensure_ascii=False, indent=2))
    else:
        print_markdown(m)


if __name__ == "__main__":
    main()
