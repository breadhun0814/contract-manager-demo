"""Verify an explicit file manifest without scanning other files or running source instructions."""
import argparse
import hashlib
import json
from pathlib import Path


TEXT_SUFFIXES = frozenset(('.py','.md','.json','.jsonl','.log','.txt','.toml','.ini','.cfg','.yaml','.yml',
                           '.ps1','.js','.mjs','.cjs','.ts','.tsx','.css','.html','.csv','.lock','.in','.example'))


def file_digest(path, *, text):
    if not text:
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    data = path.read_bytes().replace(b'\r\n', b'\n')
    return hashlib.sha256(data).hexdigest()


def inside(root, relative):
    target = (root / relative).resolve()
    if Path(relative).is_absolute() or not target.is_relative_to(root.resolve()):
        raise ValueError('Manifest path must stay inside its source root')
    return target


def verify(root, entries):
    failures = []
    for relative, expected in entries.items():
        try:
            target = inside(root, relative)
            if not target.is_file():
                failures.append({'file':relative, 'reason':'missing'})
            elif file_digest(target, text=expected['normalization']=='lf') != expected['sha256']:
                failures.append({'file':relative, 'reason':'content_mismatch'})
        except (OSError, ValueError):
            failures.append({'file':relative, 'reason':'unreadable_or_outside_root'})
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--check-models',action='store_true',help='Also hash the explicit local model files listed by the manifest.')
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error('기존 결과를 보존하도록 새 출력 경로를 지정하세요.')
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    if manifest.get('schema') != 'contract-manager-handoff-v1':
        parser.error('지원하는 인수인계 목록이 아닙니다.')
    entries = dict(manifest['files'])
    if args.check_models:
        # Tracked adapter JSON already has a source receipt with LF handling.
        # An optional model receipt must not replace that with a raw byte check.
        for relative, expected in manifest.get('local_models', {}).items():
            entries.setdefault(relative, expected)
    failures = verify(args.root.resolve(), entries)
    report = {'schema':manifest['schema'], 'app_commit':manifest['app_commit'], 'checked_files':len(entries),
              'models_checked':args.check_models, 'passed':not failures, 'failures':failures,
              'meaning':'File consistency only; does not run installation, models, OCR or accuracy evaluation'}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x',encoding='utf-8') as stream:
            json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps(report,ensure_ascii=False))
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
