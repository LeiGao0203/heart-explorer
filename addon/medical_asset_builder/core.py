"""Reusable authoring/export core extracted from the validated heart workflow."""
import bpy,json,math,re,copy,hashlib,tempfile,os,struct
from pathlib import Path
from mathutils import Vector
from .asset_validation import validate as validate_package, read_glb
from .cardiac_cycle import channel_weights, chord_fan_weight, ROOT_CENTERS, ROOT_WIDTH, ROOT_MORPH_SCALE
from .seam_normals import harmonize

CHANNELS=set(channel_weights(0)) | set(channel_weights(0,'av')) | set(channel_weights(0,'semilunar'))

def to_web(v):return [round(v.x,7),round(v.z,7),round(-v.y,7)]
def mesh_objects(scene):return [o for o in scene.objects if o.type=='MESH' and o.get('structureId')]
def source_manifest(scene):
 try:return json.loads(scene.get('medicalAsset','{}'))
 except (ValueError,TypeError):raise ValueError('Scene medicalAsset metadata is not valid JSON')

def validate_scene(scene):
 errors=[];warnings=[];objs=mesh_objects(scene);groups={};triangles=0
 if not objs:errors.append('No anatomical meshes are registered')
 for o in objs:
  sid=o['structureId']
  if not re.fullmatch(r'[a-z][a-z0-9_.-]{2,95}',sid):errors.append(f'{o.name}: use a stable lower-case anatomical ID')
  try:data=json.loads(o.get('anatomy','{}'))
  except ValueError:errors.append(f'{o.name}: invalid anatomical metadata');continue
  if data.get('id')!=sid:errors.append(f'{o.name}: metadata ID differs from structureId')
  for key in ['name','category','color']:
   if not data.get(key):errors.append(f'{o.name}: missing {key}')
  if not o.get('sourceName') or not o.get('sourceLicense'):errors.append(f'{o.name}: source attribution and license are required')
  signature=json.dumps({k:v for k,v in data.items() if k not in ['anchor','bounds','nodes','sources']},sort_keys=True)
  if sid in groups and groups[sid]!=signature:errors.append(f'{sid}: inconsistent metadata among its meshes')
  groups[sid]=signature
  if any(abs(o.matrix_world[i][j]-(1 if i==j else 0))>1e-5 for i in range(4) for j in range(4)):errors.append(f'{o.name}: apply world transforms before export (common anatomical coordinates required)')
  if not o.data.polygons:errors.append(f'{o.name}: empty surface')
  if any(not all(math.isfinite(v) for v in vertex.co) for vertex in o.data.vertices):errors.append(f'{o.name}: non-finite coordinates')
  triangles+=sum(len(p.vertices)-2 for p in o.data.polygons)
  if any(m.show_viewport for m in o.modifiers):errors.append(f'{o.name}: bake topology modifiers before export; preserve morph correspondence')
  if o.data.shape_keys:
   for key in list(o.data.shape_keys.key_blocks)[1:]:
    if key.name not in CHANNELS:warnings.append(f'{o.name}: channel {key.name} needs a runtime profile implementation')
    if len(key.data)!=len(o.data.vertices):errors.append(f'{o.name}: morph topology differs from Basis')
    if key.relative_key!=o.data.shape_keys.key_blocks[0]:errors.append(f'{o.name}: morph must be relative to Basis')
 if triangles>350000:warnings.append(f'{triangles:,} triangles: inspect real-time performance and optimize non-deforming meshes')
 manifest=source_manifest(scene)
 if not manifest.get('provenance'):errors.append('Set scene provenance before exporting')
 for o in scene.objects:
  if not o.get('flowPath'):continue
  try:f=json.loads(o['flowPath'])
  except ValueError:errors.append(f'{o.name}: invalid flow metadata');continue
  if o.type!='CURVE' or len(o.data.splines)!=1 or o.data.splines[0].type!='POLY':errors.append(f'{o.name}: flow paths require one editable POLY spline')
  route=[f.get('fromStructure')]+f.get('viaStructures',[])+[f.get('toStructure')]
  if any(s not in groups for s in route):errors.append(f'{o.name}: flow refers to an unregistered structure')
 return dict(passed=not errors,errors=errors,warnings=warnings,structures=len(groups),meshes=len(objs),triangles=triangles)

def build_manifest(scene,filename):
 m=copy.deepcopy(source_manifest(scene));m.update(contractVersion='1.0',asset=filename,units='metres')
 records={}
 for o in sorted(mesh_objects(scene),key=lambda x:x.name):
  sid=o['structureId'];data=json.loads(o['anatomy'])
  if sid not in records:records[sid]={**data,'sources':[],'nodes':[],'_vertices':[]}
  r=records[sid];r['sources'].append(o['sourceName']);r['nodes'].append(o.name);r['_vertices'] += [o.matrix_world@v.co for v in o.data.vertices]
 # Keep curated profile order rather than unstable Blender datablock order.
 order={s['id']:i for i,s in enumerate(m.get('structures',[]))}
 for r in records.values():
  vv=r.pop('_vertices');lo=Vector([min(v[i] for v in vv) for i in range(3)]);hi=Vector([max(v[i] for v in vv) for i in range(3)])
  r['anchor']=to_web((lo+hi)/2);r['bounds']=[to_web(Vector((lo.x,hi.y,lo.z))),to_web(Vector((hi.x,lo.y,hi.z)))];r.setdefault('explode',[0,0,0]);r['sources']=list(dict.fromkeys(r['sources']))
 m['structures']=sorted(records.values(),key=lambda r:order.get(r['id'],len(order)))
 paths=[]
 for o in scene.objects:
  if not o.get('flowPath'):continue
  f=json.loads(o['flowPath']);f['points']=[to_web(o.matrix_world@Vector(p.co[:3])) for p in o.data.splines[0].points];paths.append(f)
 m['flowPaths']=sorted(paths,key=lambda f:f['id'])
 return m

def export_package(context,output_path):
 report=validate_scene(context.scene)
 if not report['passed']:raise ValueError('\n'.join(report['errors']))
 out=Path(output_path).expanduser().resolve();out.parent.mkdir(parents=True,exist_ok=True)
 if out.suffix.lower()!='.glb':out=out.with_suffix('.glb')
 manifest_path=out.with_suffix('.asset.json')
 selected=list(context.selected_objects);active=context.view_layer.objects.active
 objects=mesh_objects(context.scene);snapshots=[]
 try:
  bpy.ops.object.select_all(action='DESELECT')
  for o in objects:
   snapshots.append((o,o.hide_get(),o.hide_viewport))
   o.hide_viewport=False;o.hide_set(False);o.select_set(True)
  context.view_layer.objects.active=objects[0]
  keys=[]
  drivers=[]
  for o in objects:
   if o.data.shape_keys:
    sk=o.data.shape_keys;action=sk.animation_data.action if sk.animation_data else None
    keys.append((sk,action,[k.value for k in sk.key_blocks]))
    if sk.animation_data:
     for curve in sk.animation_data.drivers:
      drivers.append((curve,curve.mute))
      curve.mute=True
     sk.animation_data.action=None
    for key in list(sk.key_blocks)[1:]:key.value=0
  with tempfile.TemporaryDirectory(prefix='medical-export-',dir=out.parent) as temp:
   temp=Path(temp);glb=temp/out.name
   bpy.ops.export_scene.gltf(filepath=str(glb),export_format='GLB',use_selection=True,use_active_scene=True,export_extras=True,export_animations=False,export_morph=True,export_morph_normal=True,export_yup=True,export_apply=False)
   # Blender exports scene PropertyGroups as extras, including UI status and local
   # output paths. Keep only the documented node identity; metadata lives beside GLB.
   document,binary,_=read_glb(glb)
   binary,normal_report=harmonize(document,binary,{o.name:o['vascularNormalGroup'] for o in objects if o.get('vascularNormalGroup')})
   for scene in document.get('scenes',[]):scene.pop('extras',None)
   for node in document.get('nodes',[]):
    if 'extras' in node:node['extras']={k:v for k,v in node['extras'].items() if k in ['structureId','sourceName','sourceLicense','medicalAssetVersion']}
   payload=json.dumps(document,separators=(',',':'),sort_keys=True,ensure_ascii=False).encode('utf-8')
   payload+=b' '*((-len(payload))%4);binary+=b'\0'*((-len(binary))%4)
   glb.write_bytes(struct.pack('<III',0x46546c67,2,28+len(payload)+len(binary))+struct.pack('<II',len(payload),0x4e4f534a)+payload+struct.pack('<II',len(binary),0x004e4942)+binary)
   manifest=build_manifest(context.scene,out.name)
   mp=temp/manifest_path.name;mp.write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
   package_report=validate_package(mp)
   # Validate before publishing either file. Never leave a partial GLB at the destination.
   os.replace(glb,out);os.replace(mp,manifest_path)
   rp=out.with_suffix('.validation.json');rp.write_text(json.dumps(package_report,indent=2))
   out.with_suffix('.normals.json').write_text(json.dumps(normal_report,indent=2))
  return package_report
 finally:
  for sk,action,values in locals().get('keys',[]):
   if action:sk.animation_data_create();sk.animation_data.action=action
   for key,value in zip(sk.key_blocks,values):key.value=value
  for curve,muted in locals().get('drivers',[]):curve.mute=muted
  bpy.ops.object.select_all(action='DESELECT')
  for o,hidden,viewport in snapshots:o.hide_viewport=viewport;o.hide_set(hidden)
  for o in selected:
   if o.name in context.scene.objects:o.select_set(True)
  context.view_layer.objects.active=active

def configure_chord_fan_preview(obj):
 # Follow the existing linear preview opening curve even between integer frames.
 keys = obj.data.shape_keys
 bend = keys.key_blocks.get('chord_fan_open')
 if bend is None:
  return
 action = keys.animation_data.action
 opening = action.fcurves.find(keys.key_blocks['valve_open'].path_from_id('value'))
 if opening is None:
  raise ValueError('Chord routing needs the AV opening preview')
 path = bend.path_from_id('value')
 existing = action.fcurves.find(path)
 if existing is not None:
  action.fcurves.remove(existing)
 frames = set(range(1, 102))
 for frame in range(1, 101):
  if opening.evaluate(frame) != opening.evaluate(frame + 1):
   frames.update(frame + k / 64 for k in range(1, 64))
 curve = action.fcurves.new(path)
 points = curve.keyframe_points
 points.add(len(frames))
 coordinates = [(frame, chord_fan_weight(opening.evaluate(frame))) for frame in sorted(frames)]
 points.foreach_set('co', [value for point in coordinates for value in point])
 for point in points:
  point.interpolation = 'LINEAR'
 curve.update()


def root_bend_expression(center):
 distance = f'(abs(opening-{center!r})/{ROOT_WIDTH!r})'
 return f'pow(max(0,1-{distance}),3)*(1+3*{distance})/{ROOT_MORPH_SCALE}'


def opening_driver(keys, key, expression):
 path = key.path_from_id('value')
 action = keys.animation_data.action
 previous = action.fcurves.find(path) if action else None
 if previous is not None:
  action.fcurves.remove(previous)
 key.driver_remove('value')
 driver = key.driver_add('value').driver
 variable = driver.variables.new()
 variable.name = 'opening'
 variable.type = 'SINGLE_PROP'
 target = variable.targets[0]
 target.id_type = 'KEY'
 target.id = keys
 target.data_path = keys.key_blocks['valve_open'].path_from_id('value')
 driver.expression = expression
 if not driver.is_simple_expression:
  raise ValueError('The opening-dependent preview must support disabled scripts')


def configure_aortic_preview(obj):
 keys = obj.data.shape_keys
 key = keys.key_blocks.get('aortic_coaptation')
 if key is None:
  return 0
 opening_driver(keys, key, 'pow(max(0,1-opening/0.01),2)*(1+2*min(1,opening/0.01))')
 return 1


def configure_root_bend_preview(obj):
 # Native simple-expression drivers read the existing AV opening at any subframe.
 keys = obj.data.shape_keys
 count = 0
 for name, center in ROOT_CENTERS.items():
  key = keys.key_blocks.get(name)
  if key is None:
   continue
  opening_driver(keys, key, root_bend_expression(center))
  count += 1
 return count


def configure_preview(objects):
 count=0
 for o in objects:
  if o.type!='MESH' or not o.data.shape_keys:continue
  anatomy=json.loads(o.get('anatomy','{}'))
  for key in list(o.data.shape_keys.key_blocks)[1:]:
   if key.name in ('chord_fan_open','aortic_coaptation') or key.name in ROOT_CENTERS:continue
   def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)));return t*t*(3-2*t)
   data=[]
   if key.name in CHANNELS:
    for frame in range(1,102):
     p=((frame-1)/100)%1
     value=channel_weights(p,anatomy.get('valveType'))[key.name]
     data.append((frame,value))
   if not data:continue
   for frame,value in data:key.value=value;key.keyframe_insert(data_path='value',frame=frame)
   count+=1
  if o.data.shape_keys.animation_data and o.data.shape_keys.animation_data.action:
   for fc in o.data.shape_keys.animation_data.action.fcurves:
    for key in fc.keyframe_points:key.interpolation='LINEAR'
  if o.data.shape_keys.key_blocks.get('chord_fan_open') is not None:
   configure_chord_fan_preview(o)
   count+=1
  count+=configure_aortic_preview(o)
  count+=configure_root_bend_preview(o)
 return count
