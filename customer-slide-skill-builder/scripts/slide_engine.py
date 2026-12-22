"""Brand-neutral, editable PPTX renderer derived in part from yy-pptx-slides-13.
See ../NOTICE.md. Does not load an uploaded PPTX or make network requests.
"""
from pathlib import Path
import argparse
import json
import math
import re
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_utils import load_json, require_approval
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from lxml import etree
from PIL import Image

BASE_TYPES = ['cover', 'content', 'two_column', 'diagram', 'closing']
COLOR_KEYS = ['primary', 'accent', 'background', 'surface', 'text', 'muted']


def validate_brand(b):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', b.get('slug', '')) or len(b['slug']) > 50:
        raise ValueError('slug must be lowercase ASCII kebab-case, max 50 characters')
    if not isinstance(b.get('company'), str) or not b['company'].strip() or '\n' in b['company']:
        raise ValueError('company must be one non-empty line')
    for key in COLOR_KEYS:
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', b.get('colors', {}).get(key, '')):
            raise ValueError(f'Invalid RGB hex color: {key}')
    if b.get('aspect_ratio', '16:9') not in ['16:9', '4:3']:
        raise ValueError('Supported ratios: 16:9, 4:3')
    for key in ['title', 'body']:
        if not isinstance(b.get('fonts', {}).get(key), str) or not b['fonts'][key].strip():
            raise ValueError(f'font name required: {key}')
    layout = b.get('layout', {})
    for key, default, lo, hi in [('margin', .6, .35, 1), ('title_pt', 30, 24, 44),
                                  ('body_pt', 18, 16, 24), ('logo_width', 1.35, .4, 2)]:
        v = layout.get(key, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f'Out-of-range layout parameter: {key}')
    usage = b.get('usage', {})
    if not isinstance(usage, dict): raise ValueError('usage must be an object')
    for key in ['purpose', 'audience', 'language', 'tone']:
        if key in usage and (not isinstance(usage[key], str) or len(usage[key]) > 500):
            raise ValueError(f'usage.{key} must be a short string')
    for key in ['required_sections', 'writing_rules']:
        if key in usage and (not isinstance(usage[key], list) or len(usage[key]) > 20 or not all(isinstance(x, str) and len(x) <= 300 for x in usage[key])):
            raise ValueError(f'usage.{key} must be a short string list')
    if 'default_slide_count' in usage and (type(usage['default_slide_count']) is not int or not 1 <= usage['default_slide_count'] <= 50):
        raise ValueError('usage.default_slide_count must be 1–50')
    allowed = b.get('base_layouts', BASE_TYPES)
    if allowed != BASE_TYPES:
        raise ValueError('Keep the five standard base layouts; add variants as recipes, not sample slides')
    return b


def color(value): return RGBColor.from_string(value.lstrip('#'))


def no_shadow(shape):
    """Adapted from the upstream no_shadow helper: suppress inherited effects."""
    el = shape._element
    st = el.find(qn('p:style'))
    ref = st.find(qn('a:effectRef')) if st is not None else None
    if ref is not None: ref.set('idx', '0')
    sppr = el.find(qn('p:spPr'))
    if sppr is not None:
        for tag in ['a:effectLst', 'a:effectDag']:
            for effect in list(sppr.findall(qn(tag))): sppr.remove(effect)
        eff = etree.Element(qn('a:effectLst'))
        after = next((x for x in sppr if x.tag in [qn('a:scene3d'), qn('a:sp3d'), qn('a:extLst')]), None)
        if after is None: sppr.append(eff)
        else: after.addprevious(eff)
    return shape


class Deck:
    def __init__(self, brand, asset_root):
        self.brand = validate_brand(brand); self.asset_root = Path(asset_root).resolve()
        self.prs = Presentation()
        self.w, self.h = (13.333333, 7.5) if brand.get('aspect_ratio', '16:9') == '16:9' else (10, 7.5)
        self.prs.slide_width = Inches(self.w); self.prs.slide_height = Inches(self.h)
        self.margin = brand.get('layout', {}).get('margin', .6)
        self.cw = self.w - self.margin * 2
        self.title_pt = brand.get('layout', {}).get('title_pt', 30)
        self.body_pt = brand.get('layout', {}).get('body_pt', 18)
        self.colors = brand['colors']; self.fonts = brand['fonts']
        props = self.prs.core_properties
        for k in ['author', 'last_modified_by']: setattr(props, k, 'Treasure Work')
        for k in ['title', 'subject', 'keywords', 'comments', 'category', 'content_status', 'identifier', 'language', 'version']:
            setattr(props, k, '')
        props.title = brand['company'] + ' presentation'
        self.patch_theme()

    def patch_theme(self):
        """Do not leave the library's default Office palette as the brand theme."""
        for part in self.prs.part.package.iter_parts():
            if '/theme/' not in str(part.partname): continue
            node = etree.fromstring(part.blob)
            for kind in ['majorFont', 'minorFont']:
                for fs in node.iter(qn('a:' + kind)):
                    for tag in ['latin', 'ea', 'cs']:
                        el = fs.find(qn('a:' + tag))
                        if el is not None: el.set('typeface', self.fonts['title' if kind == 'majorFont' else 'body'])
                    for el in fs.findall(qn('a:font')):
                        if el.get('script') in ['Jpan', 'Hans', 'Hant', 'Hang']: el.set('typeface', self.fonts['body'])
            slots = {'dk1': 'text', 'lt1': 'background', 'dk2': 'muted', 'lt2': 'surface',
                     'accent1': 'primary', 'accent2': 'accent', 'accent3': 'muted',
                     'accent4': 'primary', 'accent5': 'accent', 'accent6': 'muted'}
            for scheme in node.iter(qn('a:clrScheme')):
                scheme.set('name', 'Customer brand')
                for slot, key in slots.items():
                    el = scheme.find(qn('a:' + slot))
                    if el is not None:
                        for c in list(el): el.remove(c)
                        etree.SubElement(el, qn('a:srgbClr')).set('val', self.colors[key][1:])
            part._blob = etree.tostring(node, xml_declaration=True, encoding='UTF-8', standalone=True)

    def text(self, slide, x, y, w, h, text, size=None, key='text', bold=False, title=False, shape=None, bullets=False):
        """Adapt upstream no-autofit/EA-font conventions; never shrink text to fit."""
        box = shape if shape is not None else slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame; tf.clear(); tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(.06)
        tf.margin_top = tf.margin_bottom = Inches(.04)
        bp = tf._txBody.find(qn('a:bodyPr'))
        for tag in ['normAutofit', 'spAutoFit', 'noAutofit']:
            for el in list(bp.findall(qn('a:' + tag))): bp.remove(el)
        etree.SubElement(bp, qn('a:noAutofit'))
        entries = text if isinstance(text, list) else str(text).split('\n')
        for i, entry in enumerate(entries):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT; p.space_after = Pt(9); p.line_spacing = 1.15
            if bullets:
                pp = p._p.get_or_add_pPr(); pp.set('marL', str(Inches(.22))); pp.set('indent', str(-Inches(.17)))
                etree.SubElement(pp, qn('a:buChar')).set('char', '•')
            r = p.add_run(); r.text = str(entry)
            r.font.size = Pt(size or self.body_pt); r.font.bold = bold
            r.font.name = self.fonts['title' if title else 'body']; r.font.color.rgb = color(self.colors[key])
            rp = r._r.get_or_add_rPr(); rp.set('lang', 'ja-JP')
            for script in ['ea', 'cs']:
                el = etree.SubElement(rp, qn('a:' + script)); el.set('typeface', r.font.name)
        return box

    def rule(self, slide, x1, y1, x2, y2, key='muted', arrow=False, elbow=False):
        s = slide.shapes.add_connector(MSO_CONNECTOR.ELBOW if elbow else MSO_CONNECTOR.STRAIGHT,
                                     Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        s.line.color.rgb = color(self.colors[key]); s.line.width = Pt(1.1)
        if arrow:
            etree.SubElement(s._element.find(qn('p:spPr')).find(qn('a:ln')), qn('a:tailEnd')).set('type', 'triangle')
        return no_shadow(s)

    def box(self, slide, x, y, w, h, text, key='primary'):
        s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        s.fill.solid(); s.fill.fore_color.rgb = color(self.colors['surface'])
        s.line.color.rgb = color(self.colors[key]); s.line.width = Pt(1)
        no_shadow(s)
        return self.text(slide, x, y, w, h, text, shape=s)

    def logo(self, slide):
        rel = self.brand.get('logo')
        if not rel: return
        p = (self.asset_root / rel).resolve()
        if self.asset_root not in p.parents or p.suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
            raise ValueError('Logo must be a local PNG/JPEG inside the skill')
        with Image.open(p) as img:
            if img.width * img.height > 30_000_000: raise ValueError('Logo pixel limit exceeded')
            ratio = img.width / img.height
        w = min(self.brand.get('layout', {}).get('logo_width', 1.35), .42 * ratio)
        slide.shapes.add_picture(str(p), Inches(self.w - self.margin - w), Inches(.23), width=Inches(w))

    def new_slide(self, title, message='', source=''):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        s.background.fill.solid(); s.background.fill.fore_color.rgb = color(self.colors['background'])
        self.logo(s)
        self.text(s, self.margin, .78, self.cw, .7, title, size=self.title_pt, bold=True, title=True)
        if message: self.text(s, self.margin, 1.6, self.cw, .75, message, size=21, key='primary', bold=True)
        footer = source or self.brand.get('footer', '')
        if footer: self.text(s, self.margin, 7.02, self.cw - .65, .28, footer, size=10, key='muted')
        self.text(s, self.w - self.margin - .5, 7.02, .5, .28, str(len(self.prs.slides)), size=10, key='muted')
        return s

    def add(self, spec):
        kind = spec['type']
        if kind not in BASE_TYPES + ['table', 'bar_chart']:
            raise ValueError(f'Unknown type {kind}; use extension recipes or reviewed Python shapes')
        s = self.new_slide(spec.get('title', ''), spec.get('message', ''), spec.get('source', ''))
        m, w = self.margin, self.cw
        if kind in ['cover', 'closing']:
            # Cover/closing share a restrained, editable identity; never reproduce a proprietary master.
            for shape in list(s.shapes):
                if shape.has_text_frame and shape.top == Inches(.78):
                    s.shapes._spTree.remove(shape._element)
            self.text(s, m, 2.45, w, 1.7, spec.get('title', self.brand['company']), size=38, bold=True, title=True, key='primary')
            self.text(s, m, 4.5, w, 1.25, spec.get('subtitle', self.brand['company']), size=20, key='muted')
        elif kind == 'content':
            self.text(s, m, 2.65, w, 3.95, spec.get('bullets', []), bullets=True)
        elif kind == 'two_column':
            columns = spec.get('columns', [])
            if len(columns) != 2: raise ValueError('two_column requires exactly two columns')
            cw = (w - .45) / 2
            for i, col in enumerate(columns):
                x = m + i * (cw + .45)
                self.text(s, x, 2.55, cw, .6, col['heading'], size=22, key='primary', bold=True)
                self.rule(s, x, 3.2, x + cw, 3.2)
                self.text(s, x, 3.45, cw, 3.15, col.get('bullets', []), bullets=True)
        elif kind == 'diagram':
            nodes = spec.get('nodes', [])
            if not 2 <= len(nodes) <= 4: raise ValueError('diagram needs 2–4 nodes; split larger flows')
            gap = .4; cw = (w - gap * (len(nodes) - 1)) / len(nodes); shapes = []
            for i, node in enumerate(nodes):
                x = m + i * (cw + gap)
                shapes.append(self.box(s, x, 3.05, cw, 1.95, node))
                if i:
                    conn = self.rule(s, x - gap, 4.025, x, 4.025, key='primary', arrow=True)
                    conn.begin_connect(shapes[-2], 3); conn.end_connect(shapes[-1], 1)
            if spec.get('detail'): self.text(s, m, 5.45, w, 1, spec['detail'])
        elif kind == 'table':
            heads = spec.get('headers', []); rows = spec.get('rows', [])
            if not 1 <= len(heads) <= 5 or not 1 <= len(rows) <= 6 or any(len(r) != len(heads) for r in rows):
                raise ValueError('table requires 1–5 columns, 1–6 rows, uniform row widths')
            table = s.shapes.add_table(len(rows) + 1, len(heads), Inches(m), Inches(2.6), Inches(w), Inches(3.9)).table
            for i, row in enumerate([heads] + rows):
                for j, val in enumerate(row):
                    cell = table.cell(i, j); cell.text = str(val)
                    cell.fill.solid(); cell.fill.fore_color.rgb = color(self.colors['surface' if i == 0 else 'background'])
                    for p in cell.text_frame.paragraphs:
                        for r in p.runs:
                            r.font.size = Pt(16); r.font.name = self.fonts['body']; r.font.bold = i == 0
                            r.font.color.rgb = color(self.colors['primary' if i == 0 else 'text'])
                            etree.SubElement(r._r.get_or_add_rPr(), qn('a:ea')).set('typeface', self.fonts['body'])
        elif kind == 'bar_chart':
            from pptx.chart.data import CategoryChartData
            from pptx.enum.chart import XL_CHART_TYPE
            categories, values = spec.get('categories', []), spec.get('values', [])
            if not categories or len(categories) != len(values) or len(values) > 8 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
                raise ValueError('bar_chart requires 1–8 finite numeric values and matching categories')
            if not spec.get('source') or not spec.get('unit'): raise ValueError('chart needs source and unit')
            data = CategoryChartData(); data.categories = categories; data.add_series(spec['unit'], values)
            chart = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(m), Inches(2.6), Inches(w), Inches(3.95), data).chart
            series = chart.series[0]; series.format.fill.solid(); series.format.fill.fore_color.rgb = color(self.colors['primary'])
            chart.has_legend = False
            for axis in [chart.category_axis, chart.value_axis]:
                axis.tick_labels.font.name = self.fonts['body']; axis.tick_labels.font.size = Pt(14)
        return s

    def save(self, path):
        p = Path(path)
        if p.exists(): raise FileExistsError(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(p))


def preview_specs(b):
    return [
        {'type': 'cover', 'title': b['company'] + ' スライドテンプレート', 'subtitle': 'ブランド・レイアウト確認用 / サンプル文言'},
        {'type': 'content', 'title': '本文レイアウト', 'message': '一枚につき一つのメッセージを伝える',
         'bullets': ['見出し・本文・注記に明確な強弱を付けます', '根拠は出所とともに示し、数値を推測しません', '情報を詰め込まず、必要な図と余白を確保します']},
        {'type': 'two_column', 'title': '比較・論点の整理', 'message': '共通の比較軸で違いを明確にする',
         'columns': [{'heading': '現状', 'bullets': ['情報が複数の場所に分かれている', '確認に手間がかかる']},
                     {'heading': '目指す姿', 'bullets': ['必要な情報を一覧で確認する', '次の判断につながる状態に整える']}]},
        {'type': 'diagram', 'title': '構成・業務フロー', 'message': '入力から成果までの関係を見せる',
         'nodes': ['情報の収集', '整理・分析', '判断・実行'], 'detail': '図形と接続線はPowerPointで編集できます。実際の業務に合わせて変更します。'},
        {'type': 'closing', 'title': b.get('closing_title', 'ありがとうございました'), 'subtitle': b['company']},
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--skill', type=Path, required=True); p.add_argument('--spec', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(); require_approval(a.skill)
    b = load_json(a.skill / 'brand.json'); spec = load_json(a.spec)
    if not isinstance(spec, list) or not spec: raise ValueError('spec must be a nonempty array')
    deck = Deck(b, a.skill)
    for s in spec: deck.add(s)
    deck.save(a.out)
    print(json.dumps({'pptx': str(a.out), 'slides': len(spec), 'qa': 'not-yet-run'}, ensure_ascii=False))


if __name__ == '__main__': main()
