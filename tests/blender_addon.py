"""Install the release ZIP into an isolated Blender user directory and exercise it.
Run with BLENDER_USER_SCRIPTS pointing to qa/blender-user/scripts.
"""
import bpy, json, sys, hashlib, traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'qa/addon-export';OUT.mkdir(parents=True,exist_ok=True)
checks=[]
def check(name,condition,detail=None):
 checks.append(dict(name=name,passed=bool(condition),detail=detail))
 if not condition:raise AssertionError(name+': '+str(detail))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
 result=bpy.ops.preferences.addon_install(filepath=str(ROOT/'releases/medical_asset_builder-1.3.3.zip'),overwrite=True)
 check('Install actual release ZIP',result=={'FINISHED'},str(result))
 bpy.ops.preferences.addon_enable(module='medical_asset_builder')
 import medical_asset_builder as addon
 from medical_asset_builder import core
 check('Enable and register sidebar/operators',hasattr(bpy.types.Scene,'mab') and hasattr(bpy.types,'MAB_PT_panel'))
 # Validate icon names as well as operator registration (draw errors are otherwise GUI-only).
 icons=bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items.keys()
 check('Sidebar icon is supported','HEART' in icons)
 bpy.ops.wm.open_mainfile(filepath=str(ROOT/'assets/heart.blend'),load_ui=False,use_scripts=False)
 s=bpy.context.scene;objs=core.mesh_objects(s)
 check('Clean authoring file has no embedded source script',len(bpy.data.texts)==0)
 check('Prepared heart passes scene validation',core.validate_scene(s)['passed'],core.validate_scene(s))
 check('All 45 structures / 67 meshes present',len({o['structureId'] for o in objs})==45 and len(objs)==67)
 check('Organize operator',bpy.ops.mab.organize()=={'FINISHED'})
 check('One semantic collection per structure',all(len(o.users_collection)==1 and o.users_collection[0].name==o['structureId'] for o in objs))
 check('Configure cardiac preview',bpy.ops.mab.configure_heart_preview()=={'FINISHED'})
 for frame in [7,22,34,46,51,57,65,101]:
  s.frame_set(frame)
  for o in objs:
   keys=o.data.shape_keys.key_blocks
   if 'ventricular_valve_coupling' not in keys:continue
   for parent,coupled in [('ventricular_systole','ventricular_valve_coupling'),('atrial_systole','atrial_valve_coupling'),('isovolumic_contraction','ivc_valve_coupling'),('isovolumic_untwist','untwist_valve_coupling')]:
    if abs(keys[coupled].value-keys[parent].value*keys['valve_open'].value)>1e-6:raise AssertionError('Preview coupling mismatch: '+o.name)
 check('Preview preserves all four leaflet/body product weights at 8 cycle frames',True)

 check('Validate operator',bpy.ops.mab.validate()=={'FINISHED'})
 bpy.context.view_layer.objects.active=objs[0];objs[0].select_set(True)
 check('Load selected metadata',bpy.ops.mab.load_metadata()=={'FINISHED'} and s.mab.structure_id==objs[0]['structureId'])
 # Preserve the creator's nonzero pose and visibility while exporting neutral morphs.
 s.frame_set(38);objs[0].hide_set(True)
 before=[(o.name,o.hide_get(),[k.value for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else None) for o in objs]
 s.mab.output=str(OUT/'heart.glb')
 check('Export through installed UI operator',bpy.ops.mab.export_package()=={'FINISHED'})
 after=[(o.name,o.hide_get(),[k.value for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else None) for o in objs]
 check('Export restores pose and hidden state',before==after)
 first={p.name:digest(p) for p in OUT.glob('heart.*')}
 check('Repeat export through installed UI operator',bpy.ops.mab.export_package()=={'FINISHED'})
 second={p.name:digest(p) for p in OUT.glob('heart.*')}
 check('Repeated exports are byte-identical',first==second,second)
 # Bad references must be rejected before replacing a good package.
 original=objs[0]['structureId'];objs[0]['structureId']='bad id'
 r=core.validate_scene(s);check('Reject malformed identity',not r['passed'])
 try:core.export_package(bpy.context,OUT/'heart.glb');rejected=False
 except ValueError:rejected=True
 check('Invalid scene cannot overwrite good output',rejected and digest(OUT/'heart.glb')==first['heart.glb'])
 objs[0]['structureId']=original
 flow=next(o for o in s.objects if o.get('flowPath'));raw=flow['flowPath'];f=json.loads(raw);f['toStructure']='missing.organ';flow['flowPath']=json.dumps(f)
 check('Reject broken flow reference',not core.validate_scene(s)['passed']);flow['flowPath']=raw
 # Prove a new generic asset can use the same core, without heart IDs or a heart graph.
 s=bpy.data.scenes.new('Generic test asset');bpy.context.window.scene=s
 bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.025)
 o=bpy.context.active_object;p=s.mab;p.structure_id='example.tissue';p.label='Synthetic test tissue';p.category='Other anatomy';p.source='Authored test geometry; not anatomical evidence';p.license='CC0-1.0'
 check('Register generic anatomical identity',bpy.ops.mab.tag_structure()=={'FINISHED'})
 count=len(o.data.polygons);p.ratio=.7
 check('Optimize static generic mesh',bpy.ops.mab.optimize()=={'FINISHED'} and len(o.data.polygons)<count)
 p.output=str(OUT/'generic.glb')
 check('Export non-heart profile',bpy.ops.mab.export_package()=={'FINISHED'})
 check('Generic metadata preserved',json.loads((OUT/'generic.asset.json').read_text())['structures'][0]['id']=='example.tissue')
 # A placeholder animation target is not a completed animation.
 p.channel='atrial_systole';bpy.ops.mab.add_channel()
 try:core.export_package(bpy.context,OUT/'zero.glb');rejected=False
 except ValueError:rejected=True
 check('Reject un-authored zero-displacement target',rejected and not (OUT/'zero.glb').exists())
 bpy.ops.preferences.addon_disable(module='medical_asset_builder')
 check('Disable cleanly',not hasattr(bpy.types.Scene,'mab'))
 report=dict(passed=True,blender=bpy.app.version_string,checks=checks)
except Exception:
 report=dict(passed=False,blender=bpy.app.version_string,checks=checks,error=traceback.format_exc())
finally:
 (ROOT/'qa/addon-integration.json').write_text(json.dumps(report,indent=2));print('ADDON_INTEGRATION',json.dumps(report,indent=2),flush=True)
 if not report['passed']:sys.exit(1)
