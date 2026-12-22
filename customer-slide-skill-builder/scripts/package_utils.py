"""Local-only packaging, review fingerprints and OOXML inventory. No network calls."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re
import stat
import zipfile
from xml.etree import ElementTree as ET

HARD_LIMIT = 150_000_000  # decimal MB; reject equality too
WARN_LIMIT = 100_000_000
TARGET = 20_000_000
FILE_LIMIT = 50_000_000  # keep below Work sync's per-file ceiling
ALLOWED = {'.md', '.py', '.json', '.txt', '.png', '.jpg', '.jpeg', '.pptx'}
BLOCKED_NAMES = {'.env', '.git', '.DS_Store', '__pycache__', 'node_modules'}
SENSITIVE = [
    ('local-home', re.compile(r'/Users/[^/\s]+|/home/[^/\s]+|[A-Z]:\\Users\\')),
    ('private-service', re.compile(r'https?://[^\s<>"\x27]*(?:slack\.com/archives|atlassian\.net|looker\.com|drive\.google\.com|docs\.google\.com)', re.I)),
    ('credential-label', re.compile(r'(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*["\x27]?[A-Za-z0-9_\-/+=]{12,}', re.I)),
    ('private-key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')),
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def files(root):
    root = Path(root)
    for p in sorted(root.rglob('*')):
        if p.is_symlink():
            raise ValueError(f'Symlink is not allowed: {p.relative_to(root)}')
        if p.is_file():
            yield p


def fingerprint(root):
    """Bind approval to the complete bundle, not just the visible slide text."""
    h = hashlib.sha256()
    root = Path(root)
    for p in files(root):
        rel = p.relative_to(root).as_posix()
        if rel == 'approval.json':
            continue
        h.update(rel.encode()); h.update(b'\0'); h.update(p.read_bytes()); h.update(b'\0')
    return h.hexdigest()


def require_approval(root):
    approval = load_json(Path(root) / 'approval.json')
    if approval.get('status') != 'human-approved' or approval.get('bundle_sha256') != fingerprint(root):
        raise ValueError('Approval missing or bundle changed. Re-render, review and approve the new version.')


def archive_inventory(path):
    """Read zip metadata without extracting or executing uploaded code."""
    with zipfile.ZipFile(path) as z:
        seen = set(); size = 0
        for info in z.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename or info.filename in seen:
                raise ValueError('Unsafe or duplicate archive path')
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError('Archive symlinks are not supported')
            seen.add(info.filename); size += info.file_size
            if size >= HARD_LIMIT or info.file_size >= FILE_LIMIT:
                raise ValueError('Archive expanded-size policy exceeded')
        return z.infolist()


def inspect_pptx(path):
    infos = archive_inventory(path)
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in infos]
        prohibited = [n for n in names if any(x in n.lower() for x in ('vbaproject', 'embeddings/', 'activex/', 'customxml/', 'comments/'))]
        external = []; texts = []; metadata = {}
        for name in names:
            if not (name.endswith('.xml') or name.endswith('.rels')):
                continue
            data = z.read(name)
            if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
                raise ValueError('DTD/entities are not accepted')
            node = ET.fromstring(data)
            if name.endswith('.rels'):
                external.extend({'part': name, 'target': x.get('Target')} for x in node if x.get('TargetMode') == 'External')
            if name.startswith(('ppt/slides/', 'ppt/notesSlides/')):
                texts.extend(x.text or '' for x in node.iter() if x.tag.endswith('}t'))
            if name.startswith('docProps/'):
                metadata[name] = {x.tag.split('}')[-1]: x.text for x in node}
        return {'slides': sum(bool(re.fullmatch(r'ppt/slides/slide\d+\.xml', n)) for n in names),
                'expanded_bytes': sum(i.file_size for i in infos), 'prohibited_parts': prohibited,
                'external_relationships': external, 'metadata': metadata, 'texts': texts}


def check_tree(root):
    """Heuristic audit is only a gate; it never certifies absence of confidential data."""
    root = Path(root); total = 0; findings = []; count = 0
    for p in files(root):
        rel = p.relative_to(root); count += 1; size = p.stat().st_size; total += size
        if any(x in BLOCKED_NAMES or x.startswith('.env') for x in rel.parts) or p.suffix.lower() not in ALLOWED:
            findings.append(f'disallowed file: {rel}')
        if size >= FILE_LIMIT:
            findings.append(f'file >= 50 MB: {rel}')
        if p.suffix.lower() in {'.md', '.json', '.txt'}:
            text = p.read_text(encoding='utf-8')
            for label, pattern in SENSITIVE:
                if pattern.search(text): findings.append(f'{label}: {rel}')
        if p.suffix.lower() == '.pptx':
            info = inspect_pptx(p)
            if info['external_relationships'] or info['prohibited_parts']:
                findings.append(f'external/embedded/active parts: {rel}')
            # Scan all XML, including masters, notes, properties and hidden slides.
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.endswith(('.xml', '.rels')):
                        t = z.read(n).decode('utf-8')
                        for label, pattern in SENSITIVE:
                            if pattern.search(t): findings.append(f'{label}: {rel}!{n}')
    if total >= HARD_LIMIT: findings.append('expanded skill directory >= 150 MB')
    return {'files': count, 'directory_bytes': total, 'target_bytes': TARGET,
            'warning': total >= WARN_LIMIT, 'findings': findings}


def package(root, destination, approved=True):
    root = Path(root).resolve(); destination = Path(destination).resolve()
    if destination == root or root in destination.parents:
        raise ValueError('ZIP destination must be outside the skill')
    if destination.exists(): raise FileExistsError(destination)
    if approved: require_approval(root)
    report = check_tree(root)
    if report['findings']: raise ValueError(json.dumps(report, ensure_ascii=False))
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            for p in files(root): z.write(p, f'{root.name}/{p.relative_to(root).as_posix()}')
        if destination.stat().st_size >= HARD_LIMIT:
            raise ValueError('ZIP >= 150 MB')
    except Exception:
        if destination.exists(): destination.unlink()
        raise
    report['zip_bytes'] = destination.stat().st_size
    return report
