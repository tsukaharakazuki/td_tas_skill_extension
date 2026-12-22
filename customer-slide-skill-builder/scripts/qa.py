"""PPTX structural checks and optional isolated LibreOffice rendering; visual QA is separate."""
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_utils import inspect_pptx, load_json, write_json
from pptx import Presentation
from pptx.oxml.ns import qn


def ems(text):
    return sum(1 if unicodedata.east_asian_width(c) in 'WF' else .55 for c in text)


def check(path, brand=None):
    info = inspect_pptx(path); prs = Presentation(str(path)); errors = []; warnings = []
    if info['external_relationships']: errors.append('External relationships exist; inspect before distributing')
    if info['prohibited_parts']: warnings.append('Embedded/active parts exist; chart workbooks require a separate data review')
    for i, slide in enumerate(prs.slides, 1):
        text_boxes = []
        for shape in slide.shapes:
            if min(shape.left, shape.top) < 0 or shape.left + shape.width > prs.slide_width + 1000 or shape.top + shape.height > prs.slide_height + 1000:
                errors.append(f'slide {i}: out of bounds: {shape.name}')
            if shape.shape_type == 6: warnings.append(f'slide {i}: grouped shapes require recursive visual inspection')
            if shape.has_text_frame:
                text_boxes.append(shape)
                for p in shape.text_frame.paragraphs:
                    sizes = [r.font.size.pt for r in p.runs if r.font.size]
                    size = max(sizes or [18]); width_pt = max(1, (shape.width - shape.text_frame.margin_left - shape.text_frame.margin_right) / 12700)
                    lines = max(1, sum(max(1, __import__('math').ceil(ems(t) * size / width_pt)) for t in p.text.split('\n')))
                    if len(shape.text_frame.paragraphs) == 1 and lines * size * 1.15 > shape.height / 12700 - 4:
                        warnings.append(f'slide {i}: possible text overflow: {shape.name}')
                    for r in p.runs:
                        if r.text.strip() and r.font.size and r.font.size.pt < 14 and shape.top < 6.9 * 914400:
                            warnings.append(f'slide {i}: text below 14 pt: {shape.name}')
                        if r.text.strip() and r._r.find('.//' + qn('a:ea')) is None:
                            errors.append(f'slide {i}: missing East Asian font: {shape.name}')
                # Whole-box conservative check including all paragraphs and spacing.
                needed = 0
                for p in shape.text_frame.paragraphs:
                    size = max([r.font.size.pt for r in p.runs if r.font.size] or [18])
                    available = max(1, (shape.width - shape.text_frame.margin_left - shape.text_frame.margin_right) / 12700)
                    lines = sum(max(1, __import__('math').ceil(ems(t) * size / available)) for t in p.text.split('\n'))
                    needed += lines * size * 1.15 + (p.space_after.pt if p.space_after else 0)
                if needed - 9 > (shape.height - shape.text_frame.margin_top - shape.text_frame.margin_bottom) / 12700:
                    warnings.append(f'slide {i}: total text may overflow: {shape.name}')
            if shape._element.tag == qn('p:cxnSp'):
                ref = shape._element.find('.//' + qn('a:effectRef'))
                if ref is not None and ref.get('idx') != '0': errors.append(f'slide {i}: inherited connector shadow')
        for j, a in enumerate(text_boxes):
            for b in text_boxes[j + 1:]:
                overlap_x = min(a.left + a.width, b.left + b.width) - max(a.left, b.left)
                overlap_y = min(a.top + a.height, b.top + b.height) - max(a.top, b.top)
                if overlap_x > 30000 and overlap_y > 30000:
                    warnings.append(f'slide {i}: text box overlap: {a.name} / {b.name}')
    fonts = sorted(set(r.font.name for s in prs.slides for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs if r.font.name))
    font_status = []
    for font in sorted(set(brand['fonts'].values()) if brand else fonts):
        if shutil.which('fc-match'):
            resolved = subprocess.run(['fc-match', '-f', '%{family}', font], capture_output=True, text=True, timeout=20, check=True).stdout
            ok = font.casefold() in [x.strip().casefold() for x in resolved.split(',')]
            font_status.append({'requested': font, 'resolved': resolved, 'exact_match': ok})
            if not ok: warnings.append('Font substitution: ' + font + ' -> ' + resolved)
        else:
            font_status.append({'requested': font, 'exact_match': None})
            warnings.append('Font availability unverified: ' + font)
    return {'slides': len(prs.slides), 'errors': sorted(set(errors)), 'warnings': sorted(set(warnings)),
            'font_status': font_status, 'visual_review': 'not-performed', 'render': 'not-requested'}


def render(path, out):
    office, ppm = shutil.which('soffice') or shutil.which('libreoffice'), shutil.which('pdftoppm')
    if not office or not ppm: raise RuntimeError('LibreOffice and pdftoppm are required; render not performed')
    out = Path(out).resolve()
    if out.exists(): raise FileExistsError(out)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix='slide-render-profile-') as profile:
        cmd = [office, '-env:UserInstallation=' + Path(profile).as_uri(), '--headless', '--convert-to', 'pdf', '--outdir', str(out), str(Path(path).resolve())]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        pdf = out / (Path(path).stem + '.pdf')
        if run.returncode or not pdf.exists(): raise RuntimeError('Render failed: ' + run.stderr[:500])
        subprocess.run([ppm, '-r', '100', '-png', str(pdf), str(out / 'slide')], capture_output=True, check=True, timeout=240)
    return {'pdf': str(pdf), 'images': [str(x) for x in sorted(out.glob('slide-*.png'))]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pptx', type=Path); p.add_argument('--brand', type=Path)
    p.add_argument('--report', type=Path, required=True); p.add_argument('--render-dir', type=Path)
    a = p.parse_args()
    if a.report.exists(): raise FileExistsError(a.report)
    result = check(a.pptx, load_json(a.brand) if a.brand else None)
    if a.render_dir:
        try: result['render'] = render(a.pptx, a.render_dir)
        except (RuntimeError, subprocess.SubprocessError) as e:
            result['render'] = 'failed'; result['errors'].append(str(e))
    a.report.parent.mkdir(parents=True, exist_ok=True); write_json(a.report, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['errors'] else 0


if __name__ == '__main__': sys.exit(main())
