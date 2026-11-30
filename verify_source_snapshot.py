"""Compare the copied application's Git index to its source snapshot (read-only)."""
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = json.loads((root / 'SOURCE_SNAPSHOT.json').read_text(encoding='utf-8'))
prefix = manifest['destination'] + '/'
records = subprocess.check_output(['git', 'ls-files', '--stage', '-z', '--', manifest['destination']], cwd=root)
actual = {}
for record in records.split(b'\0'):
    if not record:
        continue
    metadata, path = record.split(b'\t', 1)
    mode, blob, stage = metadata.decode().split()
    if stage != '0':
        raise SystemExit('Resolve Git conflicts before checking the snapshot.')
    actual[path.decode('utf-8').removeprefix(prefix)] = (mode, blob)
expected = {item['path']: (item['mode'], item['git_blob_sha']) for item in manifest['files']}
changed = sorted(path for path in expected.keys() | actual.keys() if actual.get(path) != expected.get(path))
if changed:
    print(json.dumps({'matches': False, 'changed_paths': changed}, ensure_ascii=True))
    raise SystemExit(1)
print(json.dumps({'matches': True, 'files': len(expected), 'source_commit': manifest['source_commit']}))
