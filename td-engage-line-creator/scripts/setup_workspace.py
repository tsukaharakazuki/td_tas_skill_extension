#!/usr/bin/env python3
"""Verify the folder-local Skill; update only its managed CLAUDE block when --apply is approved."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re


def setup(workspace, skill_dir, apply=False):
    root = Path(workspace).resolve(strict=True)
    skill = Path(skill_dir).resolve(strict=True)
    if skill != root / ".claude" / "skills" / "td-engage-line-creator":
        raise ValueError("この作業フォルダ内の .claude/skills/td-engage-line-creator を指定してください")
    manifest = skill / "setup" / "manifest.txt"
    missing = []
    for raw in manifest.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        rel = Path(raw)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("manifestに不正なパスがあります")
        target = skill / rel
        if target.is_symlink() or not target.is_file() or not target.resolve().is_relative_to(skill):
            missing.append(raw)
    if missing:
        return {"ok": False, "missing": missing}
    block = (skill / "setup" / "CLAUDE.block.md").read_text(encoding="utf-8").rstrip() + "\n"
    target = root / "CLAUDE.md"
    if target.is_symlink():
        raise ValueError("CLAUDE.mdがシンボリックリンクです")
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    start = "<!-- td-engage-line-creator:start -->"
    end = "<!-- td-engage-line-creator:end -->"
    if old.count(start) != old.count(end) or old.count(start) > 1:
        raise ValueError("管理ブロックが重複または不完全です。内容を確認してから修正してください")
    if start in old:
        if old.index(end) < old.index(start):
            raise ValueError("管理ブロックの順序が不正です")
        new = re.sub(re.escape(start) + r".*?" + re.escape(end) + r"\n?", lambda _: block, old, flags=re.S)
    else:
        new = old + ("\n\n" if old else "") + block
    result = {"ok": True, "changed": new != old, "applied": False, "claude_path": str(target), "missing": []}
    if apply and new != old:
        if target.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = root / ("CLAUDE.md.line-backup-" + stamp)
            with backup.open("x", encoding="utf-8") as f:
                f.write(old)
            result["backup"] = str(backup)
        target.write_text(new, encoding="utf-8")
        result["applied"] = True
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", required=True)
    p.add_argument("--skill-dir", required=True)
    p.add_argument("--apply", action="store_true", help="承認後のみ管理ブロックを書き込む")
    a = p.parse_args()
    try:
        r = setup(a.workspace, a.skill_dir, a.apply)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 2
    except (ValueError, OSError) as exc:
        p.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
