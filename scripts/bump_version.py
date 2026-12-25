#!/usr/bin/env python3
"""语义化版本号递增（bump version）。

判定规则（取上一个 tag 到 HEAD 的提交，优先级 Major > Minor > Patch）：
  breaking -> major : X.Y.Z -> (X+1).0.0   （`type!:` / footer `BREAKING CHANGE:`）
  feat     -> minor : X.Y.Z -> X.(Y+1).0
  fix      -> patch : X.Y.Z -> X.Y.(Z+1)
  其余提交 -> 不递增（可用 --type 手动指定）

默认只预演打印；加 --apply 才写入版本文件，可配 --commit / --tag。脚本不执行 git push。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
BREAKING_SIGIL_RE = re.compile(r"^[A-Za-z]+(\([^)]*\))?!:\s*\S")
BREAKING_FOOTER_RE = re.compile(r"(?m)^BREAKING[ -]CHANGE:\s*\S")
FEAT_RE = re.compile(r"^feat(\([^)]*\))?!?:")
FIX_RE = re.compile(r"^fix(\([^)]*\))?!?:")

AUTO_FILES = ("package.json", "pyproject.toml", "VERSION", "version.txt")


def die(msg: str) -> None:
    sys.stderr.write(f"错误: {msg}\n")
    sys.exit(1)


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True)
    except FileNotFoundError:
        die(f"未找到命令: {cmd[0]}")
    if check and p.returncode != 0:
        die(f"命令失败: {' '.join(cmd)}\n{(p.stderr or p.stdout).strip()}")
    return p


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run(["git", *args], repo, check=check)


def parse_version(text: str) -> tuple[int, int, int]:
    v = text.strip().lstrip("vV")
    if not SEMVER_RE.match(v):
        die(f"无法解析版本号: {text!r}（需要 X.Y.Z）")
    x, y, z = (int(n) for n in v.split("."))
    return x, y, z


def bump(version: str, kind: str) -> str:
    x, y, z = parse_version(version)
    if kind == "major":
        return f"{x + 1}.0.0"
    if kind == "minor":
        return f"{x}.{y + 1}.0"
    if kind == "patch":
        return f"{x}.{y}.{z + 1}"
    return f"{x}.{y}.{z}"


def latest_tag(repo: Path) -> str | None:
    p = git(repo, "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", check=False)
    tag = p.stdout.strip() if p.returncode == 0 else ""
    return tag or None


def commit_messages(repo: Path, since_tag: str | None) -> list[str]:
    rev_range = f"{since_tag}..HEAD" if since_tag else "HEAD"
    p = git(repo, "log", rev_range, "--format=%B%x1e", check=False)
    if p.returncode != 0:
        return []
    return [m.strip("\n") for m in p.stdout.split("\x1e") if m.strip()]


def detect_bump(messages: list[str]) -> tuple[str, str]:
    for msg in messages:
        lines = msg.splitlines()
        if BREAKING_FOOTER_RE.search(msg) or any(BREAKING_SIGIL_RE.match(line) for line in lines):
            return "major", "存在破坏性变更标记（!: 或 BREAKING CHANGE）"
    feats = sum(1 for m in messages if FEAT_RE.match(m.splitlines()[0] if m.splitlines() else ""))
    fixes = sum(1 for m in messages if FIX_RE.match(m.splitlines()[0] if m.splitlines() else ""))
    if feats:
        return "minor", f"{feats} 个 feat 提交"
    if fixes:
        return "patch", f"{fixes} 个 fix 提交"
    return "none", "未发现 feat / fix / 破坏性变更提交"


def detect_version_files(repo: Path) -> list[Path]:
    return [repo / name for name in AUTO_FILES if (repo / name).is_file()]


def read_version(path: Path) -> str | None:
    text = path.read_text(encoding="utf-8")
    if path.name == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None
        v = data.get("version")
        return v if isinstance(v, str) else None
    if path.suffix == ".toml":
        m = re.search(r'(?m)^version\s*=\s*["\']([^"\']+)["\']', text)
        return m.group(1) if m else None
    m = re.search(r"\d+\.\d+\.\d+", text)
    return m.group(0) if m else None


def write_version(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if path.name == "package.json":
        pattern = re.compile(r'("version"\s*:\s*")' + re.escape(old) + r'(")')
        new_text, n = pattern.subn(lambda m: m.group(1) + new + m.group(2), text, count=1)
    elif path.suffix == ".toml":
        pattern = re.compile(r'(?m)^(version\s*=\s*["\'])' + re.escape(old) + r'(["\'])')
        new_text, n = pattern.subn(lambda m: m.group(1) + new + m.group(2), text, count=1)
    else:
        new_text, n = re.subn(re.escape(old), new, text, count=1)
    if n != 1:
        die(f"{path}: 未找到旧版本号 {old}，未做任何修改")
    path.write_text(new_text, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="语义化版本号递增：breaking→major，feat→minor，fix→patch，默认预演。",
    )
    ap.add_argument("--repo", default=".", help="仓库路径（默认当前目录）")
    ap.add_argument("--current", help="显式指定当前版本 X.Y.Z（默认取版本文件 → 最新 v* tag）")
    ap.add_argument(
        "--type",
        choices=["auto", "major", "minor", "patch", "none"],
        default="auto",
        help="版本递增类型（默认 auto：按提交判定）",
    )
    ap.add_argument("--file", action="append", dest="files", default=[], help="要更新的版本文件，可重复")
    ap.add_argument("--apply", action="store_true", help="写入版本文件（默认只预演）")
    ap.add_argument("--commit", action="store_true", help="配合 --apply：提交 chore(release): vX.Y.Z")
    ap.add_argument("--tag", action="store_true", help="配合 --apply：创建附注标签 vX.Y.Z")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        die(f"仓库目录不存在: {repo}")
    if (args.commit or args.tag) and not args.apply:
        die("--commit / --tag 需要同时加 --apply")

    files = [Path(f) if Path(f).is_absolute() else repo / f for f in args.files] or detect_version_files(repo)
    if args.apply and not files:
        die("未找到可更新的版本文件，请用 --file 指定（如 package.json / pyproject.toml / VERSION）")
    for f in files:
        if not f.is_file():
            die(f"版本文件不存在: {f}")

    tag = latest_tag(repo)
    if args.current:
        current, source = args.current.strip().lstrip("vV"), "--current"
    else:
        current, source = None, None
        for f in files:
            v = read_version(f)
            if v:
                current, source = v, str(f.relative_to(repo)) if f.is_relative_to(repo) else str(f)
                break
        if current is None and tag:
            current, source = tag.lstrip("vV"), f"git tag {tag}"
        if current is None:
            die("无法确定当前版本：请用 --current X.Y.Z 指定，或在仓库根放版本文件 / 打 v* 标签")
    parse_version(current)

    if args.type == "auto":
        kind, basis = detect_bump(commit_messages(repo, tag))
    else:
        kind, basis = args.type, "命令行 --type 指定"

    new_version = bump(current, kind)
    changed = kind != "none"

    applied = committed = tagged = False
    if args.apply and changed:
        for f in files:
            write_version(f, current, new_version)
        applied = True
        rel_files = [str(f.relative_to(repo)) if f.is_relative_to(repo) else str(f) for f in files]
        if args.commit:
            git(repo, "add", "--", *rel_files)
            git(repo, "commit", "-m", f"chore(release): v{new_version}")
            committed = True
        if args.tag:
            git(repo, "tag", "-a", f"v{new_version}", "-m", f"release v{new_version}")
            tagged = True

    rel_files = [str(f.relative_to(repo)) if f.is_relative_to(repo) else str(f) for f in files]

    if args.json:
        print(
            json.dumps(
                {
                    "current": current,
                    "source": source,
                    "type": kind,
                    "basis": basis,
                    "from_tag": tag,
                    "new_version": new_version,
                    "changed": changed,
                    "files": rel_files,
                    "applied": applied,
                    "committed": committed,
                    "tagged": tagged,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    print(f"当前版本: {current}（来源: {source}）")
    print(f"判定类型: {kind}（依据: {basis}）")
    print(f"新版本:   {new_version}")
    if rel_files:
        print(f"版本文件: {', '.join(rel_files)}")
    if not changed:
        print("不需要递增版本号（如需强制，用 --type patch/minor/major）")
        return
    if not args.apply:
        print("未修改任何文件（预演）；加 --apply 执行写入")
        return
    print("已写入版本文件")
    if committed:
        print(f"已提交: chore(release): v{new_version}")
    if tagged:
        print(f"已打标签: v{new_version}")
    print("下一步: git push origin <branch> --follow-tags（脚本不会自动 push）")


if __name__ == "__main__":
    main()
