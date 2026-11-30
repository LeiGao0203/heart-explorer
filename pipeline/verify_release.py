"""Verify release copies; this does not replace real-browser acceptance."""
import base64, hashlib, json, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
html=(ROOT/'releases/Heart-Explorer.html').read_text()
def embedded(id):
    m=re.search(r'<script[^>]*\bid="'+re.escape(id)+r'"[^>]*>(.*?)</script>',html,re.S)
    if not m:raise ValueError('Missing embedded '+id)
    return m.group(1)
manifest=(ROOT/'public/assets/heart.asset.json').read_bytes();glb=(ROOT/'public/assets/heart.glb').read_bytes()
checks=dict(embeddedManifestIdentical=json.loads(embedded('medical-asset-manifest'))==json.loads(manifest),embeddedGLBIdentical=base64.b64decode(embedded('medical-asset-glb'))==glb,productionGLBIdentical=(ROOT/'dist/assets/heart.glb').read_bytes()==glb,productionManifestIdentical=(ROOT/'dist/assets/heart.asset.json').read_bytes()==manifest,noExternalScriptTags=not re.search(r'<script\b[^>]*\bsrc\s*=',html,re.I))
artifacts={}
for file in ['public/assets/heart.glb','public/assets/heart.asset.json','releases/Heart-Explorer.html','releases/medical_asset_builder-1.3.3.zip']:
    data=(ROOT/file).read_bytes();artifacts[file]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
report=dict(passed=all(checks.values()),checks=checks,scope='Static package identity only. No file URL browser acceptance.',artifacts=artifacts)
(ROOT/'qa/release-identity.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if not report['passed']:raise RuntimeError('Release copies differ')
