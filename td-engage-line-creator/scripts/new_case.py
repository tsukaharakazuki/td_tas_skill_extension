#!/usr/bin/env python3
"""Create operator/project case folders without overwriting existing files (offline)."""
import argparse
import json
from pathlib import Path
import re
import unicodedata


def name(value):
    value = re.sub(r"\s+", "_", unicodedata.normalize("NFKC", value.strip()))
    if (not value or len(value) > 40 or value.startswith(".") or value.lower() == "my"
            or re.search(r"[/\\\x00-\x1f\x7f]", value)):
        raise ValueError("担当者名・案件名は40字以内で、パス区切り・制御文字・先頭のドット・myを使わないでください")
    return value


def create(workspace, operator, project):
    root = Path(workspace).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("作業フォルダがありません")
    operator, project = name(operator), name(project)
    case = root / operator / project
    targets = [root / operator, case] + [case / x for x in ("source", "assets", "verification", "line-edit")]
    # Inspect all targets before mutating anything, including review.md.
    for target in targets + [case / "review.md"]:
        if target.is_symlink():
            raise ValueError("シンボリックリンクへの書き込みはできません")
        target.resolve().relative_to(root)
    for target in targets:
        target.mkdir(exist_ok=True)
    review = case / "review.md"
    if not review.exists():
        with review.open("x", encoding="utf-8") as f:
            f.write(f"# {project}\n\n担当者: {operator}\n\n## 要件\n\n- 用途: LINEメッセージ / リッチメニュー\n- Engage workspace / LINE公式アカウント:\n- 目的・読者・CTA:\n- 画像と利用権・DAM配置先:\n- 差し込みとNULL時の既定値:\n\n## 変更と検証\n\n- [ ] ローカルQA\n- [ ] プレビュー（近似）\n- [ ] 最新の反映計画と警告の確認\n- [ ] LINE / Engage検証（別工程）\n\n## 承認\n\n- 発言（原文）:\n- 対象・計画ID・日時:\n\n## 引き渡し\n\n- JSON出力先:\n- リッチメニューID / alias照合:\n- 未確認事項:\n\n配信・本番紐付けは行っていません。\n")
    return {"operator": operator, "project": project, "case_dir": str(case), "existing_kept": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", required=True)
    p.add_argument("--operator", required=True)
    p.add_argument("--project", required=True)
    a = p.parse_args()
    try:
        print(json.dumps(create(a.workspace, a.operator, a.project), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        p.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
