"""Inspect a user-supplied PPTX without executing code or copying its masters.
Keep this report private. It can contain hidden slide/notes content and identifiers.
"""
from pathlib import Path
import argparse
import json
import re
import sys
import zipfile
from collections import Counter
from xml.etree import ElementTree as ET
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_utils import inspect_pptx, write_json


def inspect(path, include_text=False):
    result = inspect_pptx(path)
    if not include_text:
        result['text_characters'] = sum(len(t) for t in result.pop('texts'))
        # Values can identify the original author; show property keys unless explicitly requested.
        result['metadata'] = {k: list(v) for k, v in result['metadata'].items()}
        result['external_relationships'] = [{'part': x['part'], 'target': '[omitted]'} for x in result['external_relationships']]
    colors = Counter(); fonts = Counter(); hidden = []; media = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.startswith('ppt/media/'):
                media.append({'part': name, 'bytes': z.getinfo(name).file_size})
            if not name.endswith('.xml'): continue
            node = ET.fromstring(z.read(name))
            if re.fullmatch(r'ppt/slides/slide\d+\.xml', name) and node.get('show') == '0': hidden.append(name)
            for el in node.iter():
                if el.tag.endswith('}srgbClr'): colors[el.get('val', '')] += 1
                if el.tag.endswith(('}latin', '}ea')) and el.get('typeface'): fonts[el.get('typeface')] += 1
    result.update({'colors': colors.most_common(16), 'fonts': fonts.most_common(12), 'hidden_slides': hidden,
                   'media': media, 'warning': 'Inspect rendered pages, notes, all media and metadata separately. Counts do not prove brand identity or absence of secrets.'})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pptx', type=Path); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--include-text', action='store_true'); a = p.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    write_json(a.out, inspect(a.pptx, a.include_text)); print('Private inventory saved. No source assets copied.')


if __name__ == '__main__': main()
