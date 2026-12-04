from pathlib import Path
import json, sys, hashlib
base = Path('/opt/oracle')
p = json.loads((base / 'plan.original.json').read_text())
variant = sys.argv[1]
assert variant in ('start', 'golden')
root = Path('/workspace')
def val(r, key, default=None):
    return r.get(variant + '_' + key, r.get(key, default))
def destination(name):
    path = root / name
    assert not Path(name).is_absolute() and '..' not in Path(name).parts
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
def payload(r):
    content = val(r, 'content')
    if content is not None:
        return content.encode()
    name = val(r, 'source')
    assert name and not Path(name).is_absolute() and '..' not in Path(name).parts
    data = (base / 'archive' / name).read_bytes()
    expected = val(r, 'source_sha256')
    if expected:
        assert hashlib.sha256(data).hexdigest() == expected, name
    return data
for r in p.get('environment_file_replacements', []):
    destination(r['path']).write_bytes(payload(r))
for r in p.get('session_files', []):
    destination(r['path']).write_bytes(payload(r))
for key in ('environment_replacements', 'test_compatibility_replacements'):
    for r in p.get(key, []):
        old, new = val(r, 'old'), val(r, 'new')
        if old is None or new is None or old == new:
            continue
        path = destination(r['path'])
        text = path.read_text()
        if old not in text:
            if new in text:
                continue
            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])
        count = r.get('count', -1)
        if count != -1 and text.count(old) < count:
            raise RuntimeError('Original replacement count did not match: ' + r['path'])
        path.write_text(text.replace(old, new, count))
