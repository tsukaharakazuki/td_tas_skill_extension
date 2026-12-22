"""Create a small customer-specific skill, approve its exact contents, and package it.
All operations are local. Approval records a human decision; it does not replace one.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_utils import check_tree, fingerprint, load_json, package, write_json
from slide_engine import Deck, preview_specs, validate_brand
from PIL import Image
from qa import check

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = ['slide_engine.py', 'package_utils.py', 'qa.py']


def create(profile_path, output):
    profile_path, output = Path(profile_path).resolve(), Path(output).resolve()
    if output.exists(): raise FileExistsError(output)
    raw = load_json(profile_path); b = validate_brand(raw)
    # Exact allowlist: no source URLs, uploads, contract terms or arbitrary profile keys leak into the skill.
    b = {k: b[k] for k in ['slug', 'company', 'colors', 'fonts']}
    for k in ['aspect_ratio', 'layout', 'footer', 'closing_title']:
        if k in raw: b[k] = raw[k]
    if 'usage' in raw:
        b['usage'] = {k: raw['usage'][k] for k in ['purpose', 'audience', 'language', 'tone', 'default_slide_count', 'required_sections', 'writing_rules'] if k in raw['usage']}
    if output.name != b['slug'] + '-slides': raise ValueError('Output directory must be <slug>-slides')
    if raw.get('logo_file') and raw.get('logo_reuse_approved') is not True:
        raise ValueError('Confirm permission to reuse the logo before importing it')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='brand-skill-draft-', dir=output.parent) as temp:
        stage = Path(temp) / output.name
        (stage / 'assets').mkdir(parents=True); (stage / 'scripts').mkdir(); (stage / 'references').mkdir()
        if raw.get('logo_file'):
            logo = Path(raw['logo_file'])
            if not logo.is_absolute(): logo = profile_path.parent / logo
            if logo.is_symlink() or logo.suffix.lower() not in ['.png', '.jpg', '.jpeg']:
                raise ValueError('Use a reviewed PNG/JPEG, not a symlink, SVG, PDF or executable')
            if logo.stat().st_size >= 10_000_000: raise ValueError('Supply a logo smaller than 10 MB')
            # Re-encode to remove EXIF, comments, original filenames and other image metadata.
            with Image.open(logo) as img:
                if img.width * img.height > 30_000_000: raise ValueError('Logo pixel limit exceeded')
                img = img.convert('RGBA'); img.thumbnail((2000, 2000))
                clean = Image.new('RGBA', img.size); clean.paste(img); clean.save(stage / 'assets/logo.png')
            b['logo'] = 'assets/logo.png'
        else: b['logo'] = None
        write_json(stage / 'brand.json', b)
        for f in RUNTIME_FILES: shutil.copyfile(ROOT / 'scripts' / f, stage / 'scripts' / f)
        for f in ['requirements.txt', 'NOTICE.md']: shutil.copyfile(ROOT / f, stage / f)
        shutil.copyfile(ROOT / 'references/extension-rules.md', stage / 'references/extension-rules.md')
        shutil.copyfile(ROOT / 'references/quality-rules.md', stage / 'references/quality-rules.md')
        skill = (ROOT / 'templates/customer-SKILL.md').read_text(encoding='utf-8')
        # JSON strings are valid YAML strings, including punctuation and unusual company names.
        desc = 'Use when the user requests editable PowerPoint slides in the approved ' + b['company'] + ' brand. Trigger on /' + output.name + ' and 同社ブランドのスライド作成・提案資料・資料修正. Apply the bundled template, brand profile, extension rules and QA. Do not use for other companies.'
        skill = skill.replace('@@NAME@@', output.name).replace('@@DESCRIPTION@@', json.dumps(desc, ensure_ascii=False)).replace('@@COMPANY_JSON@@', json.dumps(b['company'], ensure_ascii=False))
        (stage / 'SKILL.md').write_text(skill, encoding='utf-8')
        deck = Deck(b, stage)
        for spec in preview_specs(b): deck.add(spec)
        deck.save(stage / 'assets/template.pptx')
        report = check_tree(stage)
        if report['findings']: raise ValueError(json.dumps(report, ensure_ascii=False))
        shutil.move(str(stage), str(output))
    return {'draft': str(output), 'base_slides': 5, 'approval': 'pending-human-visual-review', **report}


def approve(root, review_path):
    root = Path(root).resolve()
    if (root / 'approval.json').exists(): raise FileExistsError(root / 'approval.json')
    review = load_json(review_path)
    # A review report lives outside the deployable skill; never package reviewers or raw reports.
    current = fingerprint(root)
    if review.get('reviewed_bundle_sha256') != current:
        raise ValueError('Review digest does not match this bundle')
    for k in ['human_design_approved', 'all_slides_visually_reviewed', 'asset_reuse_approved', 'confidentiality_reviewed', 'font_fallback_accepted']:
        if review.get(k) is not True: raise ValueError(f'Human review incomplete: {k}')
    b = load_json(root / 'brand.json'); result = check(root / 'assets/template.pptx', b)
    if result['errors']: raise ValueError(json.dumps(result, ensure_ascii=False))
    audit = check_tree(root)
    if audit['findings']: raise ValueError(json.dumps(audit, ensure_ascii=False))
    record = {'status': 'human-approved', 'bundle_sha256': current,
              'approved_at_utc': datetime.now(timezone.utc).isoformat(),
              'base_slides': result['slides'], 'render_review': 'human-confirmed',
              'notice': 'Records approval; does not technically verify the person or visual review.'}
    write_json(root / 'approval.json', record)
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('create'); c.add_argument('--profile', type=Path, required=True); c.add_argument('--output', type=Path, required=True)
    c = sub.add_parser('fingerprint'); c.add_argument('--skill', type=Path, required=True)
    c = sub.add_parser('approve'); c.add_argument('--skill', type=Path, required=True); c.add_argument('--review', type=Path, required=True)
    c = sub.add_parser('package'); c.add_argument('--skill', type=Path, required=True); c.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.cmd == 'create': result = create(a.profile, a.output)
    elif a.cmd == 'fingerprint': result = {'reviewed_bundle_sha256': fingerprint(a.skill)}
    elif a.cmd == 'approve': result = approve(a.skill, a.review)
    else: result = package(a.skill, a.out)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
