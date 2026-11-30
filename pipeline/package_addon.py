"""Deterministic installable Blender add-on archive."""
from pathlib import Path
import zipfile,hashlib,json
r=Path(__file__).resolve().parents[1];target=r/'releases/medical_asset_builder-1.3.3.zip';target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in sorted((r/'addon/medical_asset_builder').rglob('*')):
  if not p.is_file() or '__pycache__' in p.parts:continue
  info=zipfile.ZipInfo(str(p.relative_to(r/'addon')),date_time=(2026,9,9,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16;z.writestr(info,p.read_bytes())
print(json.dumps({'file':str(target),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()},indent=2))
