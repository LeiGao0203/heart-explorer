# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={'name':'Medical Asset Builder','author':'Medical 3D Content Pipeline contributors','version':(1,3,3),'blender':(4,4,0),'location':'3D View > Sidebar > Medical 3D','description':'Organize, validate and export Web-ready anatomical assets. Heart is the first reference profile.','category':'Import-Export'}
import bpy,json,uuid
from pathlib import Path
from bpy.props import StringProperty,EnumProperty,FloatVectorProperty,FloatProperty,PointerProperty
from bpy.types import Operator,Panel,PropertyGroup
from mathutils import Matrix
from . import core

class MABProperties(PropertyGroup):
 structure_id:StringProperty(name='Stable anatomical ID',description='Stable identity shared by meshes of the same anatomical structure')
 label:StringProperty(name='Display name')
 category:EnumProperty(name='Category',items=[(x,x,'') for x in ['Chambers','Valves','Great vessels','Internal anatomy','Coronary vessels','Other anatomy']])
 source:StringProperty(name='Source object / citation')
 license:StringProperty(name='Source license',default='CC-BY-SA-4.0')
 description:StringProperty(name='Description')
 limit:StringProperty(name='Known limitations')
 motion:EnumProperty(name='Contraction role',items=[('none','None',''),('atrial','Atrial','Heart profile'),('ventricular','Ventricular','Heart profile')])
 valve:EnumProperty(name='Valve role',items=[('none','None',''),('av','Atrioventricular',''),('semilunar','Semilunar','')])
 explode:FloatVectorProperty(name='Explode vector (glTF metres)',size=3,default=(0,0,0))
 color:FloatVectorProperty(name='Tissue colour',subtype='COLOR',size=3,min=0,max=1,default=(.65,.35,.32))
 channel:EnumProperty(name='Morph channel',items=[(x,x,'') for x in sorted(core.CHANNELS)])
 from_id:StringProperty(name='Flow from ID')
 via_ids:StringProperty(name='Via IDs',description='Comma-separated stable IDs, e.g. heart.aortic_valve')
 to_id:StringProperty(name='Flow to ID')
 gate:EnumProperty(name='Flow gate',items=[(x,x,'') for x in ['venous','av','semilunar']])
 oxygenation:EnumProperty(name='Oxygenation',items=[(x,x,'') for x in ['oxygenated','deoxygenated']])
 ratio:FloatProperty(name='Reduction ratio',default=.7,min=.1,max=1)
 output:StringProperty(name='GLB output',subtype='FILE_PATH',default='//heart.glb')
 status:StringProperty(name='Status',default='Open the prepared heart.blend, or register your own anatomy.')

class MAB_OT_load(Operator):
 bl_idname='mab.load_metadata';bl_label='Read selected structure'
 def execute(self,context):
  o=context.active_object
  if not o or not o.get('anatomy'):self.report({'ERROR'},'Select a registered anatomical mesh');return {'CANCELLED'}
  d=json.loads(o['anatomy']);p=context.scene.mab
  p.structure_id=o['structureId'];p.label=d['name'];p.category=d.get('category','Internal anatomy');p.source=o.get('sourceName','');p.license=o.get('sourceLicense','');p.description=d.get('description','');p.limit=d.get('limit','');p.motion=d.get('motion','none');p.valve=d.get('valveType','none');p.explode=d.get('explode',[0,0,0]);p.color=tuple(int(d.get('color','#a75952')[i:i+2],16)/255 for i in (1,3,5));return {'FINISHED'}

class MAB_OT_tag(Operator):
 bl_idname='mab.tag_structure';bl_label='Save structure metadata';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  p=context.scene.mab;objects=[o for o in context.selected_objects if o.type=='MESH']
  if not objects or not p.label or not p.source or not p.license:self.report({'ERROR'},'Select meshes and provide a name, source and license');return {'CANCELLED'}
  sid=p.structure_id.strip() or 'anatomy.'+uuid.uuid4().hex[:16];p.structure_id=sid
  for o in objects:
   existing=json.loads(o.get('anatomy','{}'));existing.update(id=sid,name=p.label,category=p.category,description=p.description,limit=p.limit,color='#'+''.join(f'{round(c*255):02x}' for c in p.color),explode=list(p.explode))
   if p.motion!='none':existing['motion']=p.motion
   else:existing.pop('motion',None)
   if p.valve!='none':existing['valveType']=p.valve
   else:existing.pop('valveType',None)
   existing.setdefault('connection','');existing.setdefault('latin','');existing.setdefault('sectionable',True)
   o['structureId']=sid;o['sourceName']=p.source;o['sourceLicense']=p.license;o['anatomy']=json.dumps(existing)
  if not context.scene.get('medicalAsset'):
   context.scene['medicalAsset']=json.dumps(dict(contractVersion='1.0',id='new-anatomical-asset',profile='generic',units='metres',coordinateSystem='right-handed; +X patient left, +Y superior, +Z anterior',provenance={'attribution':p.source,'license':p.license,'changes':'Prepared in Medical Asset Builder; creator must verify source terms and anatomy.'},structures=[],limitations=['This new organ profile has not been anatomically validated.']))
  p.status=f'Registered {len(objects)} meshes as {sid}';return {'FINISHED'}

class MAB_OT_organize(Operator):
 bl_idname='mab.organize';bl_label='Organize anatomical structures';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  root=bpy.data.collections.get('Medical Structures') or bpy.data.collections.new('Medical Structures')
  if root.name not in context.scene.collection.children:context.scene.collection.children.link(root)
  for o in core.mesh_objects(context.scene):
   c=bpy.data.collections.get(o['structureId']) or bpy.data.collections.new(o['structureId'])
   if c.name not in root.children:root.children.link(c)
   if o.name not in c.objects:c.objects.link(o)
   for old in list(o.users_collection):
    if old!=c:old.objects.unlink(o)
  context.scene.mab.status='Organized registered meshes without changing their transforms';return {'FINISHED'}

class MAB_OT_validate(Operator):
 bl_idname='mab.validate';bl_label='Validate Web compatibility'
 def execute(self,context):
  r=core.validate_scene(context.scene);t=bpy.data.texts.get('Medical Asset Validation') or bpy.data.texts.new('Medical Asset Validation');t.clear();t.write(json.dumps(r,indent=2));context.scene.mab.status=f'{r["structures"]} structures · {r["triangles"]:,} triangles · {len(r["errors"])} errors'
  self.report({'INFO'} if r['passed'] else {'ERROR'},'Validation passed' if r['passed'] else r['errors'][0]);return {'FINISHED'} if r['passed'] else {'CANCELLED'}

class MAB_OT_channel(Operator):
 bl_idname='mab.add_channel';bl_label='Add editable morph target';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  count=0
  for o in context.selected_objects:
   if o.type!='MESH' or not o.get('structureId'):continue
   if not o.data.shape_keys:o.shape_key_add(name='Basis')
   if context.scene.mab.channel not in o.data.shape_keys.key_blocks:o.shape_key_add(name=context.scene.mab.channel);count+=1
  context.scene.mab.status=f'Added {count} targets. Sculpt/edit the target; zero-displacement targets fail package validation.';return {'FINISHED'}

class MAB_OT_preview(Operator):
 bl_idname='mab.configure_heart_preview';bl_label='Configure heart cycle preview';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  n=core.configure_preview(core.mesh_objects(context.scene));s=context.scene;s.frame_start=1;s.frame_end=101;s.render.fps=100;s.frame_set(1);s.mab.status=f'Configured {n} named channels on frames 1–101';return {'FINISHED'}

class MAB_OT_flow(Operator):
 bl_idname='mab.register_flow';bl_label='Register selected flow curve';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  o=context.active_object;p=context.scene.mab
  if not o or o.type!='CURVE' or len(o.data.splines)!=1 or o.data.splines[0].type!='POLY':self.report({'ERROR'},'Select a Curve with exactly one POLY spline; edit its points in anatomical coordinates');return {'CANCELLED'}
  if len(o.data.splines[0].points)<2 or not p.from_id or not p.to_id:self.report({'ERROR'},'Provide at least two points and source/destination IDs');return {'CANCELLED'}
  old=json.loads(o.get('flowPath','{}'));f=dict(id=old.get('id','flow.'+uuid.uuid4().hex[:12]),fromStructure=p.from_id,toStructure=p.to_id,viaStructures=[x.strip() for x in p.via_ids.split(',') if x.strip()],gate=p.gate,oxygenation=p.oxygenation)
  o['flowPath']=json.dumps(f);o.hide_render=True;p.status='Flow registered; validate direction, valve passage and spatial placement';return {'FINISHED'}

class MAB_OT_optimize(Operator):
 bl_idname='mab.optimize';bl_label='Reduce selected static meshes';bl_options={'REGISTER','UNDO'}
 def execute(self,context):
  active=context.view_layer.objects.active;count=0;skipped=0
  for o in context.selected_objects:
   if o.type!='MESH':continue
   if o.data.shape_keys:skipped+=1;continue
   context.view_layer.objects.active=o;m=o.modifiers.new('Medical Web reduction','DECIMATE');m.ratio=context.scene.mab.ratio;bpy.ops.object.modifier_apply(modifier=m.name);count+=1
  context.view_layer.objects.active=active;context.scene.mab.status=f'Reduced {count} static meshes; preserved {skipped} morph meshes. Inspect the result before export.';return {'FINISHED'}

class MAB_OT_export(Operator):
 bl_idname='mab.export_package';bl_label='Export validated Web package'
 def execute(self,context):
  try:
   path=bpy.path.abspath(context.scene.mab.output);r=core.export_package(context,path);context.scene.mab.status=f'Exported {r["meshes"]} meshes, {r["bytes"]/1e6:.2f} MB; package validation passed';self.report({'INFO'},context.scene.mab.status);return {'FINISHED'}
  except Exception as e:self.report({'ERROR'},str(e));context.scene.mab.status=str(e);return {'CANCELLED'}

class MAB_PT_panel(Panel):
 bl_label='Medical Asset Builder';bl_idname='MAB_PT_panel';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Medical 3D'
 def draw(self,context):
  l=self.layout;p=context.scene.mab
  l.label(text='Heart / Medical Asset Contract 1.0',icon='HEART')
  l.operator('mab.load_metadata');box=l.box();box.label(text='Anatomical identity')
  for k in ['structure_id','label','category','source','license','description','limit','color','explode']:box.prop(p,k)
  box.operator('mab.tag_structure');l.operator('mab.organize')
  box=l.box();box.label(text='Motion authoring')
  for k in ['motion','valve','channel']:box.prop(p,k)
  box.operator('mab.add_channel');box.operator('mab.configure_heart_preview')
  box=l.box();box.label(text='Directed flow curve')
  for k in ['from_id','via_ids','to_id','gate','oxygenation']:box.prop(p,k)
  box.operator('mab.register_flow')
  box=l.box();box.label(text='Optimization and export');box.prop(p,'ratio');box.operator('mab.optimize');box.operator('mab.validate');box.prop(p,'output');box.operator('mab.export_package',icon='EXPORT')
  l.label(text=p.status[:70],icon='INFO');l.label(text='Full validation: Text Editor > Medical Asset Validation')

classes=[MABProperties,MAB_OT_load,MAB_OT_tag,MAB_OT_organize,MAB_OT_validate,MAB_OT_channel,MAB_OT_preview,MAB_OT_flow,MAB_OT_optimize,MAB_OT_export,MAB_PT_panel]
def register():
 for cls in classes:bpy.utils.register_class(cls)
 bpy.types.Scene.mab=PointerProperty(type=MABProperties)
def unregister():
 del bpy.types.Scene.mab
 for cls in reversed(classes):bpy.utils.unregister_class(cls)
