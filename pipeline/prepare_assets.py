"""Restore the curated atlas and its matching flow table; never rerun old solvers."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'assets/atlas'
sys.path.insert(0, str(ROOT / 'addon/medical_asset_builder'))
from asset_validation import validate

record = json.loads((SOURCE / 'integrity.json').read_text())
for name, target in [('heart.glb', 'public/assets/heart.glb'),
                     ('heart.asset.json', 'public/assets/heart.asset.json'),
                     ('flow-domains.json', 'src/flow-domains.json')]:
    source = SOURCE / name
    if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256'][name]:
        raise ValueError('Curated source identity mismatch: ' + name)
    shutil.copy2(source, ROOT / target)
report = validate(ROOT / 'public/assets/heart.asset.json')
(ROOT / 'public/assets/heart.validation.json').write_text(json.dumps(report, indent=2) + '\n')
print('Restored and validated curated atlas:', report['structures'], 'structures;', report['bytes'], 'bytes')
