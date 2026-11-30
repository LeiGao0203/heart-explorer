"""Reject meaningful corruptions of a real exported package."""
import unittest,json,sys,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'addon/medical_asset_builder'))
from asset_validation import validate,AssetValidationError
class ContractTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  shutil.copy(ROOT/'public/assets/heart.glb',self.root/'heart.glb')
  self.manifest=json.loads((ROOT/'public/assets/heart.asset.json').read_text())
 def check_invalid(self):
  p=self.root/'heart.asset.json';p.write_text(json.dumps(self.manifest))
  with self.assertRaises(AssetValidationError):validate(p)
 def test_reject_broken_node(self):
  self.manifest['structures'][0]['nodes'][0]='nonexistent';self.check_invalid()
 def test_reject_duplicate_identity(self):
  self.manifest['structures'][1]['id']=self.manifest['structures'][0]['id'];self.check_invalid()
 def test_reject_reversed_circulation(self):
  f=next(f for f in self.manifest['flowPaths'] if f['id']=='svc_ra');f['fromStructure'],f['toStructure']=f['toStructure'],f['fromStructure'];self.check_invalid()
 def test_reject_unknown_flow_structure(self):
  self.manifest['flowPaths'][0]['toStructure']='heart.missing';self.check_invalid()
 def test_reject_duplicate_flow(self):
  self.manifest['flowPaths'].append(self.manifest['flowPaths'][0]);self.check_invalid()
 def test_reject_misaligned_flow_motion(self):
  f=self.manifest['flowPaths'][0];f['motionChannels']['isovolumic_contraction'].pop();self.check_invalid()
 def test_reject_nonfinite_label_motion(self):
  self.manifest['structures'][0]['anchorMotionChannels']['isovolumic_untwist'][0]=float('nan');self.check_invalid()
 def test_reject_truncated_binary(self):
  p=self.root/'heart.glb';p.write_bytes(p.read_bytes()[:-30]);self.check_invalid()
 def test_reject_missing_stationary_channel_declarations(self):
  for structure in self.manifest['structures']:structure.pop('stationaryChannelsByNode',None)
  self.check_invalid()
 def test_reject_stationary_declaration_for_moving_channel(self):
  structure=next(s for s in self.manifest['structures'] if s['id']=='heart.lv')
  structure['stationaryChannelsByNode'][structure['nodes'][0]]=['ventricular_systole']
  self.check_invalid()
 def test_reject_path_escape(self):
  self.manifest['asset']='../heart.glb';self.check_invalid()
if __name__=='__main__':unittest.main(verbosity=2)
