"""Read Git-tracked files only and check an isolated archive with deliberate, reversible damage."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

work = Path(__file__).resolve().parent
repo = work/'contract-manager'
logs = work/'money-notation-1126'
sys.path.insert(0,str(repo))
from evaluation.verify_handoff import TEXT_SUFFIXES, verify

git = lambda *args: subprocess.check_output(['git',*args],cwd=repo)
checkpoint = git('rev-parse','d3aef48').decode().strip()
root = work/'integrity-source-d3aef48'
archive = work/'integrity-source-d3aef48.zip'
output = logs/'handoff-integrity-checkpoint.json'
if root.exists() or archive.exists() or output.exists():
    raise RuntimeError('Preserve previous archive and results')
names = git('ls-tree','-r','--name-only',checkpoint).decode('utf-8').splitlines()
entries = {}
for name in names:
    data = git('show',checkpoint+':'+name)
    text = Path(name).suffix.casefold() in TEXT_SUFFIXES or Path(name).name in ('.gitignore','.gitattributes')
    entries[name] = {'normalization':'lf' if text else 'raw',
                     'sha256':hashlib.sha256(data.replace(b'\r\n',b'\n') if text else data).hexdigest()}
assets = json.loads((logs/'runtime-assets.json').read_text(encoding='utf-8'))['local_assets']
models = {f'{folder}/{name}':{'normalization':'raw','sha256':details['sha256']}
          for folder,files in assets.items() for name,details in files.items()}
manifest = {'schema':'contract-manager-handoff-v1','app_commit':assets and 'd0defb742ca510c283c980250b69a44e5fcaabdd',
            'checkpoint_commit':checkpoint,'files':entries,'local_models':models,
            'meaning':'Git tree contents; text normalized LF, binary exact. Not an installation or accuracy result.'}
manifestpath = logs/'handoff-d3aef48.json'
with manifestpath.open('x',encoding='utf-8') as stream:
    json.dump(manifest,stream,ensure_ascii=False,indent=2)
assert verify(repo,entries) == []
assert verify(repo,models) == []
git('archive','--format=zip','--output='+str(archive),checkpoint)
with zipfile.ZipFile(archive) as bundle:
    for name in bundle.namelist():
        target = (root/name).resolve()
        if not target.is_relative_to(root.resolve()):
            raise RuntimeError('Archive entry outside test root')
    bundle.extractall(root)
assert verify(root,entries) == []
for name,entry in entries.items():
    if entry['normalization'] == 'lf':
        path = root/name
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))
assert verify(root,entries) == []
path = root/'evidence.py'
original = path.read_bytes()
try:
    path.write_bytes(original+b'\r\n# deliberate synthetic integrity mismatch\r\n')
    failures = verify(root,entries)
    assert failures == [{'file':'evidence.py','reason':'content_mismatch'}],failures
finally:
    path.write_bytes(original)
assert verify(root,entries) == []
report = {'synthetic':True,'same_physical_pc':True,'checkpoint_commit':checkpoint,
          'app_commit':manifest['app_commit'],'source_files':len(entries),'local_model_files':len(models),
          'current_source_passed':True,'current_models_passed':True,'fresh_archive_passed':True,
          'windows_crlf_variant_passed':True,'deliberate_damage_detected':True,'restored_copy_passed':True,
          'model_installation_performed':False,'accuracy_evaluation_performed':False,
          'manifest_sha256':hashlib.sha256(manifestpath.read_bytes()).hexdigest(),
          'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
          'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'passed':True}
with output.open('x',encoding='utf-8') as stream:
    json.dump(report,stream,ensure_ascii=False,indent=2)
print(json.dumps(report))
