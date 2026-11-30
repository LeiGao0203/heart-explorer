"""CLI for the canonical, engine-independent asset validator shipped in the add-on."""
from pathlib import Path
import sys,json,importlib.util
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('asset_validation',root/'addon/medical_asset_builder/asset_validation.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
validate=module.validate
if __name__=='__main__':
 path=Path(sys.argv[1]) if len(sys.argv)>1 else root/'public/assets/heart.asset.json'
 report=validate(path);(root/'public/assets/heart.validation.json').write_text(json.dumps(report,indent=2));(root/'qa/asset-validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
