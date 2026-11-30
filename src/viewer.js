import * as THREE from 'three';
import {localizeStructure} from './locale.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { cycleState, channelWeights, mitralInspectionPhases } from './cycle.js';
import flowDomains from './flow-domains.json' with {type:'json'};
import {visibleCoverage,markerCoverageScale,applyLineCoverage} from './flow-visibility.js';
import { FlowRoute, flowKinematics, arrowFraction, flowSegments } from './flow.js';
import { configureTissueMaterial } from './tissue-material.js';

export class HeartViewer {
  constructor(container, callbacks={}) {
    this.container=container; this.callbacks=callbacks; this.structures=new Map(); this.meshes=[]; this.flowPaths=[];
    this.state={phase:.65,playing:false,bpm:72,speed:.6,mode:'surface',cut:.52,explode:0,labels:false,flow:false,colorMode:'tissue',highlight:true};
    this.scene=new THREE.Scene(); this.scene.background=new THREE.Color('#e9eef0');
    this.camera=new THREE.PerspectiveCamera(34,1,.001,100);
    this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,stencil:true,powerPreference:'high-performance',preserveDrawingBuffer:true});
    this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.7));this.renderer.setClearColor('#e9eef0');
    this.renderer.outputColorSpace=THREE.SRGBColorSpace;this.renderer.toneMapping=THREE.ACESFilmicToneMapping;this.renderer.toneMappingExposure=.95;
    this.renderer.shadowMap.enabled=true;this.renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled=true;container.append(this.renderer.domElement);
    this.renderer.domElement.setAttribute('aria-label','交互式心脏解剖模型。拖动旋转，滚动缩放，点击结构查看详情。');
    this.renderer.domElement.setAttribute('tabindex','0');
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.enableDamping=true;this.controls.dampingFactor=.075;this.controls.minDistance=.4;this.controls.maxDistance=14;this.controls.enablePan=true;this.controls.addEventListener('start',()=>{this.cameraTransition=null;this.callbacks.view?.('free')});
    this.scene.add(new THREE.HemisphereLight('#f7ece4','#68717a',.40));
    const key=new THREE.DirectionalLight('#fff1e5',2.0);key.position.set(-3,5,6);key.castShadow=true;key.shadow.mapSize.set(2048,2048);Object.assign(key.shadow.camera,{left:-3.2,right:3.2,top:3.2,bottom:-3.2,near:.1,far:16});key.shadow.bias=-.00008;key.shadow.normalBias=.009;key.shadow.radius=2;this.scene.add(key);
    const fill=new THREE.DirectionalLight('#d0e5ed',.35);fill.position.set(4,1,-3);this.scene.add(fill);
    const pmrem=new THREE.PMREMGenerator(this.renderer);const room=new RoomEnvironment();const env=pmrem.fromScene(room,.04);this.scene.environment=env.texture;pmrem.dispose();room.dispose();
    this.root=new THREE.Group();this.scene.add(this.root);
    this.clipPlane=new THREE.Plane(new THREE.Vector3(0,0,-1),0);
    this.raycaster=new THREE.Raycaster();this.pointer=new THREE.Vector2();
    this.renderer.domElement.addEventListener('pointerdown',e=>{this.down=[e.clientX,e.clientY]});
    this.renderer.domElement.addEventListener('pointerup',e=>{if(!this.down||Math.hypot(e.clientX-this.down[0],e.clientY-this.down[1])>5)return;this.pick(e)});
    this.renderer.domElement.addEventListener('keydown',e=>{if(e.key==='ArrowLeft')this.orbit(-.12);if(e.key==='ArrowRight')this.orbit(.12);if(e.key==='+'||e.key==='=')this.zoom(.9);if(e.key==='-')this.zoom(1.1);});
    this.renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();callbacks.error?.('三维图形上下文已丢失，请重新载入以恢复标本。');});
    this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(container);this.resize();this.setView('anterior',false);
    this.clock=new THREE.Clock();this.frames=[];this.frameCount=0;this.disposed=false;this.animate=this.animate.bind(this);requestAnimationFrame(this.animate);
  }
  async load(url='/assets/heart.asset.json') {
    const embedded=document.getElementById('medical-asset-manifest');
    if(embedded)this.manifest=JSON.parse(embedded.textContent);
    else {const response=await fetch(url);if(!response.ok || !response.headers.get('content-type')?.includes('json'))throw Error('解剖资源不可用，请生成模型资源后重新载入。');this.manifest=await response.json();}
    if(this.manifest.contractVersion!=='1.0')throw Error('不支持此解剖资源协议版本。');
    const assetUrl=embedded?'data:model/gltf-binary;base64,'+document.getElementById('medical-asset-glb').textContent.trim():new URL(this.manifest.asset,new URL(url,location.href)).href;
    const model=await new GLTFLoader().loadAsync(assetUrl);
    this.model=model.scene;this.root.add(this.model);
    for(const data of this.manifest.structures)this.structures.set(data.id,{...localizeStructure(data),meshes:[],hidden:!!data.defaultHidden,opacity:1,offset:new THREE.Vector3(),anchor:new THREE.Vector3(...data.anchor)});
    this.model.traverse(node=>{
      if(!node.isMesh)return;
      const id=node.userData.structureId;const s=this.structures.get(id);if(!s)throw Error(`未登记的网格：${node.name}`);
      // GLTFLoader sanitizes dots from node.name for animation bindings. Use the
      // original glTF identity for anatomical part controls and audit records.
      const association=model.parser.associations.get(node);
      const originalName=model.parser.json.nodes[association?.nodes]?.name;
      if(originalName)node.name=originalName;
      if(!s.nodes.includes(node.name))throw Error(`未登记的解剖节点：${node.name}`);
      node.material=node.material.clone();node.material.side=THREE.DoubleSide;node.material.roughness=s.materialProfile?.roughness??.48;node.material.metalness=0;
      node.castShadow=!['surface_region','anatomical_landmark'].includes(s.geometryRole);node.receiveShadow=true;
      node.material.envMapIntensity=.24;
      if(s.geometryRole==='surface_region'){node.material.polygonOffset=true;node.material.polygonOffsetFactor=-2;node.material.polygonOffsetUnits=-2;}
      configureTissueMaterial(node.material,s);
      node.material.clippingPlanes=[];
      node.userData.baseColor=node.material.color.clone();node.userData.basePosition=node.position.clone();
      node.frustumCulled=false;this.meshes.push(node);s.meshes.push(node);
    });
    for(const s of this.structures.values())if(!s.meshes.length)throw Error(`缺少解剖结构：${s.id}`);
    this.root.scale.setScalar(this.manifest.displayScale||20);
    this.bounds=new THREE.Box3().setFromObject(this.root);const size=this.bounds.getSize(new THREE.Vector3());this.heartSize=size;
    this.baseCenter=this.bounds.getCenter(new THREE.Vector3());this.controls.target.copy(this.baseCenter);
    this.buildSectionCaps();this.buildFlows();this.buildLabels();this.applyAppearance();this.setView('anterior',false);this.loaded=true;this.callbacks.loaded?.(this.manifest);
  }
  buildSectionCaps(){
    this.sectionCaps=[];
    let order=2;
    for(const m of this.meshes){
      const s=this.structures.get(m.userData.structureId);if(s.category!=='Chambers')continue;
      const base={depthWrite:false,depthTest:false,colorWrite:false,stencilWrite:true,stencilFunc:THREE.AlwaysStencilFunc,clippingPlanes:[this.clipPlane]};
      const back=new THREE.MeshBasicMaterial({...base,side:THREE.BackSide,stencilFail:THREE.IncrementWrapStencilOp,stencilZFail:THREE.IncrementWrapStencilOp,stencilZPass:THREE.IncrementWrapStencilOp});
      const front=new THREE.MeshBasicMaterial({...base,side:THREE.FrontSide,stencilFail:THREE.DecrementWrapStencilOp,stencilZFail:THREE.DecrementWrapStencilOp,stencilZPass:THREE.DecrementWrapStencilOp});
      const copies=[back,front].map(mat=>{const mesh=new THREE.Mesh(m.geometry,mat);mesh.morphTargetInfluences=m.morphTargetInfluences;mesh.renderOrder=order;mesh.frustumCulled=false;this.root.add(mesh);return mesh;});
      const cap=new THREE.Mesh(new THREE.PlaneGeometry(7,7),new THREE.MeshStandardMaterial({color:s.color,roughness:.85,side:THREE.DoubleSide,stencilWrite:true,stencilRef:0,stencilFunc:THREE.NotEqualStencilFunc,stencilFail:THREE.ReplaceStencilOp,stencilZFail:THREE.ReplaceStencilOp,stencilZPass:THREE.ReplaceStencilOp}));
      cap.renderOrder=order+1;cap.onAfterRender=renderer=>renderer.clearStencil();this.scene.add(cap);this.sectionCaps.push({source:m,copies,cap});order+=2;
    }
  }
  buildFlows(){
    this.flowMeshIndex=new Map(this.meshes?.map(m=>[m.name,m])||[]);
    const coneGeo=new THREE.ConeGeometry(.00055,.0018,8);coneGeo.rotateX(Math.PI/2);
    this.flowDummy=new THREE.Object3D();this.up=new THREE.Vector3(0,0,1);
    this.flowPoint=new THREE.Vector3();this.flowTangent=new THREE.Vector3();this.flowNormal=new THREE.Vector3();this.flowBinormal=new THREE.Vector3();
    for(const source of this.manifest.flowPaths)for(const segment of flowSegments(source)){
      const {fromIndex:a,toIndex:b,profile}=segment;
      const route=new FlowRoute(source.points.slice(a,b+1),Object.fromEntries(Object.entries(source.motionChannels||{}).map(([name,d])=>[name,d.slice(a,b+1)])));
      const color=source.oxygenation==='oxygenated'?'#d6492e':'#176fa8';
      const positions=new Float32Array(route.points.length*6*3),indices=[];
      for(let i=0;i<route.points.length-1;i++)for(let j=0;j<5;j++){const k=i*6+j;indices.push(k,k+6,k+1,k+1,k+6,k+7)}
      const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(positions,3).setUsage(THREE.DynamicDrawUsage));geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(indices),1).setUsage(THREE.DynamicDrawUsage));
      const line=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color,transparent:true,opacity:.2,depthWrite:false}));line.frustumCulled=false;line.renderOrder=80;
      const count=Math.max(2,Math.min(18,Math.round(route.length/.012)));
      const arrows=new THREE.InstancedMesh(coneGeo,new THREE.MeshBasicMaterial({color,transparent:true,opacity:.95,depthWrite:false}),count);
      arrows.instanceMatrix.setUsage(THREE.DynamicDrawUsage);arrows.frustumCulled=false;arrows.renderOrder=81;
      this.root.add(line,arrows);this.flowPaths.push({...source,profile,route,line,arrows,count,sourceStartIndex:a,domain:flowDomains.paths[source.id],fullIndices:new Uint32Array(indices)});
    }
  }
  buildLabels(){
    this.labelLayer=document.createElement('div');this.labelLayer.className='anatomy-labels';this.container.append(this.labelLayer);
    for(const s of this.structures.values()){
      const el=document.createElement('button');el.className='anatomy-label';el.hidden=true;el.textContent=s.shortName||s.name;el.addEventListener('click',()=>this.select(s.id));this.labelLayer.append(el);s.label=el;
    }
    this.labelMetricsDirty=true;
    document.fonts?.ready.then(()=>{if(!this.disposed)this.labelMetricsDirty=true;});
  }
  measureLabels(){
    const entries=[...this.structures.values()].map(s=>({s,hidden:s.label.hidden,visibility:s.label.style.visibility}));
    // Batch the writes, then the reads: measure the actual CJK text, padding and
    // marker once per layout/font change, rather than forcing layout per frame.
    for(const {s} of entries){s.label.hidden=false;s.label.style.visibility='hidden';}
    const sizes=entries.map(({s})=>s.label.getBoundingClientRect());
    entries.forEach(({s,hidden,visibility},i)=>{s.labelSize={width:sizes[i].width,height:sizes[i].height};s.label.hidden=hidden;s.label.style.visibility=visibility;});
    this.labelMetricsDirty=false;
  }
  updateFlow(f,c){
    f.route.update(channelWeights(c));
    const points=f.route.points,position=f.line.geometry.attributes.position;
    const normal=this.flowNormal,binormal=this.flowBinormal,tangent=this.flowTangent;
    for(let i=0;i<points.length;i++){
      tangent.subVectors(points[Math.min(i+1,points.length-1)],points[Math.max(0,i-1)]).normalize();
      normal.set(Math.abs(tangent.z)<.9?0:1,0,Math.abs(tangent.z)<.9?1:0).cross(tangent).normalize();binormal.crossVectors(tangent,normal);
      for(let j=0;j<=5;j++){const angle=j/5*Math.PI*2;this.flowPoint.copy(points[i]).addScaledVector(normal,Math.cos(angle)*.00018).addScaledVector(binormal,Math.sin(angle)*.00018);position.setXYZ(i*6+j,this.flowPoint.x,this.flowPoint.y,this.flowPoint.z)}
    }
    position.needsUpdate=true;
    const k=flowKinematics(f.profile,c.phase);f.line.material.opacity=k.strength>.01?.22:.055;
    f.arrows.visible=k.strength>.001;f.arrows.material.opacity=.5+.45*k.strength;
    const local=f.coverage?.localSpan;
    const start=local?f.route.lengths[local[0]]:0,length=local?f.route.lengths[local[1]]-start:0;
    for(let i=0;i<f.count;i++){
      const u=(k.progress+i*.5)%1;
      const t=local?(start+u*length)/f.route.length:arrowFraction(k.progress,i,f.count);f.route.sample(t,this.flowPoint,tangent);
      // Taper at the two ends so a cyclic direction marker never jumps into view.
      // Two short-span cues alternate; at least one lies in the central half.
      // Scale to the local length without exceeding the audited cone envelope.
      const edge=local?(i<2?Math.min(1,u*4,(1-u)*4)*Math.min(1,length/.005):0):markerCoverageScale(f.route,f.coverage?.ranges||[[0,f.route.points.length-1]],t);
      this.flowDummy.position.copy(this.flowPoint);this.flowDummy.scale.setScalar(Math.max(0,edge)*Math.min(1,k.strength*8));this.flowDummy.quaternion.setFromUnitVectors(this.up,tangent);this.flowDummy.updateMatrix();f.arrows.setMatrixAt(i,this.flowDummy.matrix);
    }
    f.arrows.instanceMatrix.needsUpdate=true;
  }
  resize(){const {width,height}=this.container.getBoundingClientRect();if(!width||!height)return;this.camera.aspect=width/height;this.camera.updateProjectionMatrix();this.renderer.setSize(width,height);this.labelMetricsDirty=true;}
  setView(view,animate=true){
    let center=this.baseCenter||new THREE.Vector3(0,0,0);let viewSize=this.heartSize;if(this.loaded){const visibleBox=new THREE.Box3();for(const m of this.meshes)if(m.visible)visibleBox.expandByObject(m);if(!visibleBox.isEmpty()){center=visibleBox.getCenter(new THREE.Vector3());viewSize=visibleBox.getSize(new THREE.Vector3());}}let dir={anterior:[0,.14,1],posterior:[0,.12,-1],left:[1,.12,0],right:[-1,.12,0],superior:[0,1,.02]}[view]||[0,.14,1];
    const d=viewSize?Math.max(viewSize.y,viewSize.z,viewSize.x/this.camera.aspect)*1.85:7;
    const target=new THREE.Vector3(...dir).normalize().multiplyScalar(d).add(center);
    if(animate)this.cameraTransition={from:this.camera.position.clone(),to:target,center:center.clone(),t:0};else this.camera.position.copy(target);
    this.controls.target.copy(center);this.controls.update();this.callbacks.view?.(view);
  }
  orbit(angle){const v=this.camera.position.clone().sub(this.controls.target);v.applyAxisAngle(new THREE.Vector3(0,1,0),angle);this.camera.position.copy(v.add(this.controls.target));this.cameraTransition=null;this.callbacks.view?.('free');}
  zoom(factor){this.camera.position.sub(this.controls.target).multiplyScalar(factor).add(this.controls.target);}
  pick(e){
    const rect=this.renderer.domElement.getBoundingClientRect();this.pointer.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);this.raycaster.setFromCamera(this.pointer,this.camera);
    const hits=this.raycaster.intersectObjects(this.meshes.filter(m=>m.visible),false);
    const hit=hits.find(h=>!h.object.material.clippingPlanes.length||this.clipPlane.distanceToPoint(h.point)>=0);
    if(hit){const s=this.structures.get(hit.object.userData.structureId);this.select(s.id,s.parts?.some(p=>p.node===hit.object.name)?hit.object.name:null);}
  }
  select(id,part=null){if(!this.structures.has(id))return;const refocus=this.isolatedPart&&id===this.selected&&part!==this.selectedPart;this.selected=id;this.selectedPart=part;if(this.isolatedPart)this.isolatedPart=part;this.applyAppearance();if(refocus)this.focusStructure(id);this.callbacks.select?.(this.structures.get(id));}
  hide(id,whole=false){const s=this.structures.get(id);if(!s)return;if(!whole&&id===this.selected&&this.selectedPart){s.hiddenParts??=new Set();s.hiddenParts.has(this.selectedPart)?s.hiddenParts.delete(this.selectedPart):s.hiddenParts.add(this.selectedPart);}else s.hidden=!s.hidden;this.applyAppearance();this.callbacks.visibility?.();}
  isolate(id){for(const s of this.structures.values())s.hidden=s.id!==id;this.isolatedPart=this.selectedPart||null;this.applyAppearance();this.focusStructure(id);this.callbacks.visibility?.();}
  setMitralSide(side){
    const valve=this.structures.get('heart.mitral');
    const assembly=valve.assemblyMembers.flatMap(id=>this.structures.get(id).meshes);
    const box=new THREE.Box3();
    this.root.updateMatrixWorld(true);
    for(const mesh of assembly)box.expandByObject(mesh);

    const center=box.getCenter(new THREE.Vector3());
    const axis=new THREE.Vector3(...valve.inspectionAxis).normalize();
    const worldUp=new THREE.Vector3(0,1,0);
    if(side==='ventricular'){
      // The direct underside view hides both leaflets behind the papillary heads.
      const lateral=worldUp.clone().cross(axis).normalize();
      const tilt=axis.clone().cross(lateral);
      axis.negate().addScaledVector(tilt,.9).normalize();
    }
    const right=worldUp.cross(axis).normalize();
    const up=axis.clone().cross(right).normalize();
    const tanY=Math.tan(THREE.MathUtils.degToRad(this.camera.fov/2));
    const tanX=tanY*this.camera.aspect;
    const point=new THREE.Vector3();
    let distance=this.controls.minDistance;

    // Fit both poses before moving the camera, so each side has a fixed comparison frame.
    const poses=Object.values(mitralInspectionPhases).map(cycleState);
    for(const mesh of assembly){
      const structure=this.structures.get(mesh.userData.structureId);
      const influences=mesh.morphTargetInfluences;
      const original=influences.slice();
      for(const pose of poses){
        const weights=channelWeights(pose,structure.valveType);
        for(const [name,index] of Object.entries(mesh.morphTargetDictionary))influences[index]=weights[name]??0;
        for(let i=0;i<mesh.geometry.attributes.position.count;i++){
          mesh.getVertexPosition(i,point).applyMatrix4(mesh.matrixWorld).sub(center);
          const extent=Math.max(Math.abs(point.dot(right))/tanX,Math.abs(point.dot(up))/tanY);
          distance=Math.max(distance,point.dot(axis)+1.24*extent);
        }
      }
      for(let i=0;i<original.length;i++)influences[i]=original[i];
    }

    this.mitralSide=side;
    this.controls.target.copy(center);
    this.cameraTransition={from:this.camera.position.clone(),to:center.clone().addScaledVector(axis,distance),center,t:0};
    this.callbacks.view?.(`mitral-${side}`);
  }
  studyView(kind){
    this.state.ostialStudy=kind==='coronary-atrial';
    this.state.playing=false;this.state.phase=.78;this.state.mode='surface';this.state.explode=0;this.state.flow=false;this.isolatedPart=null;this.selectedPart=null;
    if(kind==='whole'){
      // Reset exploded positions before measuring the whole-heart camera fit.
      for(const s of this.structures.values()){s.offset.set(0,0,0);for(const m of s.meshes)m.position.copy(m.userData.basePosition);}
      this.root.updateMatrixWorld(true);this.showAll();this.setView('anterior');return;
    }
    let ids,axis=new THREE.Vector3(0,1,.15);
    const posteriorRootIndex={'posterior-mcv':0,'posterior-lv-1':1,'posterior-lv-2':2}[kind];
    const posteriorRoot=posteriorRootIndex===undefined?null:this.manifest.posteriorVenousReview.roots[posteriorRootIndex];
    if(kind==='mitral'||kind==='tricuspid'){
      const s=this.structures.get('heart.'+kind);ids=s.assemblyMembers||[s.id];axis.set(...(s.inspectionAxis||[0,1,0]));this.select(s.id);
    } else if(kind==='valves')ids=[...this.structures.values()].filter(s=>s.category==='Valves'||s.id.includes('annulus_')||s.id.includes('curtain')).map(s=>s.id);
    else if(kind==='right-atrium'){
      ids=['heart.ra','heart.svc','heart.ivc','heart.coronary_sinus','heart.tricuspid','heart.eustachian_valve','heart.thebesian_valve',...this.manifest.structures.filter(s=>s.sourceStructure==='heart.ra').map(s=>s.id)];
      axis.set(-1,.08,.12);this.select('heart.fossa_ovalis');
    }
    else if(kind==='coronary-sinus'||kind==='coronary-atrial'){
      ids=['heart.ra','heart.ivc','heart.coronary_sinus','heart.thebesian_valve','heart.tricuspid','heart.koch_triangle','heart.tendon_todaro'];
      axis.set(-.2964,.7800,.5511);this.select('heart.coronary_sinus');
      if(kind==='coronary-atrial'){
        const [x,y,z]=this.manifest.coronaryAtrialReview.sectionNormalBlender;
        axis.set(x,z,-y);this.state.highlight=false;this.state.cut=.5;
      }
    }
    else if(kind==='coronary-venous-junction'){
      ids=['heart.coronary_sinus','heart.great_cardiac_vein'];
      this.state.highlight=false;axis.set(0,.20,-1);this.select('heart.great_cardiac_vein');
    }
    else if(kind==='posterior-lv-detached'){
      ids=['heart.inferior_lv_veins'];this.state.highlight=false;axis.set(0,-.3,-1);
      this.select('heart.inferior_lv_veins','heart.inferior_lv_veins__2');this.isolatedPart='heart.inferior_lv_veins__2';
    }
    else if(kind==='posterior-veins'||posteriorRoot){
      ids=posteriorRoot?['heart.coronary_sinus',posteriorRootIndex===0?'heart.middle_cardiac_vein':'heart.inferior_lv_veins']:['heart.coronary_sinus','heart.great_cardiac_vein','heart.middle_cardiac_vein','heart.inferior_lv_veins'];
      this.state.highlight=false;axis.set(0,-.3,-1);
      this.select(posteriorRootIndex>0?'heart.inferior_lv_veins':'heart.middle_cardiac_vein',posteriorRootIndex>0?posteriorRoot.node:null);
    }
    else if(kind==='aortic-root'){
      ids=['heart.aorta','heart.aortic_valve','heart.coronary_l','heart.coronary_r','heart.coronary_ostium_left','heart.coronary_ostium_right'];
      axis.set(.2,1,.15);this.select('heart.aortic_valve');
    }
    else if(kind==='aortomitral'){
      ids=['heart.lv','heart.aorta','heart.aortic_valve','heart.mitral','heart.annulus_lv','heart.aortomitral_surface'];
      axis.set(.5,-.75,.35);this.select('heart.aortomitral_surface');
    }
    else if(kind==='coronary')ids=[...this.structures.values()].filter(s=>s.category==='Coronary vessels'||['heart.lv','heart.rv','heart.ra','heart.la'].includes(s.id)).map(s=>s.id);
    else ids=[...this.structures.values()].filter(s=>s.category==='Internal anatomy'||s.category==='Valves').map(s=>s.id);
    for(const s of this.structures.values()){s.hidden=!ids.includes(s.id);s.hiddenParts?.clear();s.opacity=(kind==='coronary'&&s.category==='Chambers')||(['right-atrium','coronary-sinus'].includes(kind)&&['heart.ra','heart.svc','heart.ivc'].includes(s.id))||(kind==='aortic-root'&&s.id==='heart.aorta')?.12:1;s.offset.set(0,0,0);for(const m of s.meshes)m.position.copy(m.userData.basePosition);}
    this.applyAppearance();this.root.updateMatrixWorld(true);
    if(kind==='aortomitral'){this.structures.get('heart.lv').opacity=.1;this.structures.get('heart.aorta').opacity=.1;this.applyAppearance();}
    if(kind==='coronary-atrial'){
      this.structures.get('heart.ra').opacity=.24;this.structures.get('heart.ivc').opacity=.12;
      this.structures.get('heart.tricuspid').opacity=.08;this.applyAppearance();
    }
    if(kind==='mitral'){
      this.setMitralSide('atrial');
      this.callbacks.visibility?.();
      return;
    }
    const fitMesh=m=>m.visible&&(kind!=='coronary-sinus'||['heart.coronary_sinus','heart.thebesian_valve'].includes(m.userData.structureId))&&(kind!=='aortic-root'||['heart.aortic_valve','heart.coronary_ostium_left','heart.coronary_ostium_right'].includes(m.userData.structureId))&&(kind!=='aortomitral'||['heart.aortic_valve','heart.mitral','heart.aortomitral_surface'].includes(m.userData.structureId));
    const box=new THREE.Box3();for(const m of this.meshes)if(fitMesh(m))box.expandByObject(m);
    if(kind==='coronary-venous-junction'||posteriorRoot||kind==='coronary-atrial'){
      const [x,y,z]=kind==='coronary-atrial'?this.manifest.coronaryAtrialReview.centerBlender:posteriorRoot?posteriorRoot.centerBlender:this.manifest.coronaryVenousContinuity.sourceRootCenter;
      const target=new THREE.Vector3(x,z,-y).multiplyScalar(this.manifest.displayScale);
      box.setFromCenterAndSize(target,new THREE.Vector3(.036,.036,.036).multiplyScalar(this.manifest.displayScale));
    }
    const center=box.getCenter(new THREE.Vector3());
    axis.normalize();const right=new THREE.Vector3(0,1,0).cross(axis);if(right.lengthSq()<.001)right.set(1,0,0);right.normalize();const up=axis.clone().cross(right).normalize();
    // Fit the actual projected anatomy. A rotated world bounding box greatly
    // overestimates the silhouette of an oblique valve and leaves it tiny.
    const tanY=Math.tan(THREE.MathUtils.degToRad(this.camera.fov/2)),tanX=tanY*this.camera.aspect;
    const p=new THREE.Vector3();let distance=this.controls.minDistance;
    for(const m of this.meshes)if(fitMesh(m)){
      // A root close-up must retain the cusps when the timeline opens them.
      // Fit both endpoints; interpolation remains inside their projected bounds.
      const opening=['aortic-root','aortomitral'].includes(kind)?m.morphTargetDictionary?.valve_open:undefined;
      const saved=opening===undefined?null:m.morphTargetInfluences[opening];
      for(const weight of opening===undefined?[null]:[0,1]){
        if(opening!==undefined)m.morphTargetInfluences[opening]=weight;
        for(let i=0;i<m.geometry.attributes.position.count;i++){
          m.getVertexPosition(i,p);p.applyMatrix4(m.matrixWorld).sub(center);
          if(kind==='coronary-atrial'&&p.length()>.013*this.manifest.displayScale)continue;
          if((kind==='coronary-venous-junction'||posteriorRoot)&&p.length()>.018*this.manifest.displayScale)continue;
          distance=Math.max(distance,p.dot(axis)+1.2*Math.max(Math.abs(p.dot(right))/tanX,Math.abs(p.dot(up))/tanY));
        }
      }
      if(opening!==undefined)m.morphTargetInfluences[opening]=saved;
    }
    this.controls.target.copy(center);this.cameraTransition={from:this.camera.position.clone(),to:center.clone().add(axis.normalize().multiplyScalar(distance)),t:0};this.callbacks.visibility?.();this.callbacks.view?.('free');
  }
  focusStructure(id){
    const s=this.structures.get(id);if(!s)return;
    const box=new THREE.Box3();for(const m of s.meshes)if(m.visible)box.expandByObject(m);if(box.isEmpty())return;
    const center=box.getCenter(new THREE.Vector3());const size=box.getSize(new THREE.Vector3());
    const direction=this.camera.position.clone().sub(this.controls.target).normalize();
    const distance=Math.max(size.length()*.95,Math.max(size.y,size.x/this.camera.aspect)*1.9,.6);
    this.controls.target.copy(center);this.cameraTransition={from:this.camera.position.clone(),to:center.clone().add(direction.multiplyScalar(distance)),t:0};
  }
  showAll(){this.state.ostialStudy=false;this.isolatedPart=null;for(const s of this.structures.values()){s.hidden=!!s.defaultHidden;s.hiddenParts?.clear();s.opacity=1}this.applyAppearance();this.callbacks.visibility?.();}
  setOpacity(id,opacity){const s=this.structures.get(id);if(s){s.opacity=opacity;this.applyAppearance();}}
  frameAnatomy(){
    const box=new THREE.Box3();this.root.updateMatrixWorld(true);
    for(const s of this.structures.values())if(!s.hidden)for(const m of s.meshes){
      if(!m.geometry.boundingBox)m.geometry.computeBoundingBox();
      const b=m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);
      b.translate(new THREE.Vector3(...s.explode).multiplyScalar(this.state.explode).sub(s.offset).multiplyScalar(this.root.scale.x));box.union(b);
    }
    if(box.isEmpty())return;
    const center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());
    const direction=this.camera.position.clone().sub(this.controls.target).normalize();
    const distance=Math.max(size.y,size.z,size.x/this.camera.aspect)*1.95;
    this.controls.target.copy(center);this.cameraTransition={from:this.camera.position.clone(),to:center.clone().add(direction.multiplyScalar(distance)),t:0};
  }
  setMode(mode){const wasExploded=this.state.mode==='exploded';this.state.mode=mode;this.state.explode=mode==='exploded'?.8:0;this.applyAppearance();if(this.loaded&&(mode==='exploded'||wasExploded))this.frameAnatomy();}
  applyAppearance(){
    const {mode,colorMode,highlight}=this.state;
    for(const s of this.structures.values())for(const m of s.meshes){
      const mat=m.material;let opacity=s.opacity;
      if(mode==='transparent' && s.category!=='Valves')opacity*=s.category==='Chambers'?.16:.3;
      if(mode==='flow' && s.category!=='Valves')opacity*=s.category==='Chambers'?.07:(['Great vessels','Coronary vessels'].includes(s.category))?.3:.06;
      const source=s.geometryRole==='surface_region'?this.structures.get(s.sourceStructure):null;
      const surfaceParent=['surface_region','surface_feature','anatomical_landmark'].includes(s.geometryRole)?this.structures.get(s.sourceStructure):null;
      // A selectable surface region is part of its chamber, not an extra wall.
      // Draw its overlay only when inspecting the region or hiding the source.
      const sourceShown=source&&!source.hidden&&!this.isolatedPart;
      m.visible=!s.hidden&&!s.hiddenParts?.has(m.name)&&(!this.isolatedPart||m.name===this.isolatedPart)&&(!sourceShown||s.id===this.selected);
      mat.color.copy(m.userData.baseColor);
      if(colorMode==='circulation'&&s.oxygenation)mat.color.set(s.oxygenation==='oxygenated'?'#b9493e':'#487eaa');
      const selected=s.id===this.selected&&highlight&&(!this.selectedPart||this.selectedPart===m.name);
      mat.emissive.set(selected?'#a86727':'#000000');mat.emissiveIntensity=selected?.24:0;
      mat.opacity=opacity;mat.transparent=opacity<.999;mat.depthWrite=opacity>.95;
      m.castShadow=opacity>.95&&!['surface_region','anatomical_landmark'].includes(s.geometryRole);mat.clipShadows=true;
      mat.clippingPlanes=mode==='cutaway'&&(this.state.ostialStudy||s.sectionable!==false||(surfaceParent&&!surfaceParent.hidden))?[this.clipPlane]:[];
      mat.needsUpdate=true;
    }
  }
  updateLabels(){
    if(!this.labelLayer)return;const rect=this.container.getBoundingClientRect();const scale=this.root.scale.x;const visible=[];
    if(!this.state.labels||!rect.width||!rect.height){for(const s of this.structures.values())s.label.hidden=true;return;}
    if(this.labelMetricsDirty)this.measureLabels();
    for(const s of [...this.structures.values()].sort((a,b)=>Number(b.id===this.selected)-Number(a.id===this.selected))){
      let show=s.meshes.some(m=>m.visible)&&(s.labelPriority||s.id===this.selected||this.state.mode==='exploded');
      const p=s.anchor.clone(),weights=channelWeights(this.cycle||cycleState(this.state.phase));
      for(const [name,delta] of Object.entries(s.anchorMotionChannels||{}))p.addScaledVector(new THREE.Vector3(...delta),weights[name]??0);
      p.add(s.offset).multiplyScalar(scale);const projected=p.clone().project(this.camera);
      if(Math.abs(projected.x)>.94||Math.abs(projected.y)>.9||projected.z>1)show=false;
      if(show){
        const {width,height}=s.labelSize;const margin=6,gap=4;
        if(width>rect.width-margin*2||height>rect.height-margin*2)show=false;
        else{
          const x=THREE.MathUtils.clamp((projected.x*.5+.5)*rect.width,width/2+margin,rect.width-width/2-margin);
          const anchorY=(-projected.y*.5+.5)*rect.height;
          const y=THREE.MathUtils.clamp(anchorY,height/2+margin,rect.height-height/2-margin);
          const neighbours=visible.filter(v=>Math.abs(v.x-x)<(v.width+width)/2+gap);
          const candidates=[y,...neighbours.flatMap(v=>[v.y-(v.height+height)/2-gap,v.y+(v.height+height)/2+gap])].sort((a,b)=>Math.abs(a-y)-Math.abs(b-y));
          // A nearby row can separate labels without moving their anatomy or
          // sending a name far from its anchor. Keep the selected label first.
          const placed=candidates.find(c=>Math.abs(c-y)<=Math.max(36,height*2)&&c-height/2>=margin&&c+height/2<=rect.height-margin&&!neighbours.some(v=>Math.abs(v.y-c)<(v.height+height)/2+gap));
          if(placed===undefined)show=false;
          else{visible.push({x,y:placed,width,height});s.label.style.left=`${x}px`;s.label.style.top=`${placed}px`;}
        }
      }
      s.label.hidden=!show;s.label.classList.toggle('selected',s.id===this.selected);
    }
  }
  animate(){
    if(this.disposed)return;requestAnimationFrame(this.animate);const rawDt=this.clock.getDelta();const dt=Math.min(rawDt,.06);
    if(document.hidden||this.suspended)return;
    if(this.state.playing)this.state.phase=(this.state.phase+dt*this.state.bpm/60*this.state.speed)%1;
    const c=cycleState(this.state.phase);this.cycle=c;
    if(this.cameraTransition){const t=this.cameraTransition;t.t=Math.min(t.t+dt*2.2,1);const s=t.t*t.t*(3-2*t.t);if(t.center){const a=t.from.clone().sub(t.center),b=t.to.clone().sub(t.center);const rotation=new THREE.Quaternion().setFromUnitVectors(a.clone().normalize(),b.clone().normalize());const step=new THREE.Quaternion().slerp(rotation,s);this.camera.position.copy(a.normalize().applyQuaternion(step).multiplyScalar(THREE.MathUtils.lerp(t.from.distanceTo(t.center),b.length(),s)).add(t.center));}else this.camera.position.lerpVectors(t.from,t.to,s);if(t.t===1)this.cameraTransition=null;}
    this.controls.update();
    if(this.frameCount%4===0){const inv=this.camera.quaternion.clone().invert();const axes={};for(const [name,xyz] of Object.entries({R:[-1,0,0],L:[1,0,0],S:[0,1,0],I:[0,-1,0],A:[0,0,1],P:[0,0,-1]})){const p=new THREE.Vector3(...xyz).applyQuaternion(inv);axes[name]={x:40+p.x*28,y:40-p.y*28,front:p.z>=0};}this.callbacks.orientation?.(axes);}
    if(this.loaded){
      if(this.state.ostialStudy){
        // Transport the diagnostic plane with the same four body fields as
        // the atlas. This clips only the display, never the stored geometry.
        const frame=this.manifest.coronaryAtrialReview.inspectionFrame,weights=channelWeights(c);
        const points=frame.points.map((xyz,i)=>{const p=new THREE.Vector3(...xyz);for(const [name,delta] of Object.entries(frame.motionChannels))p.addScaledVector(new THREE.Vector3(...delta[i]),weights[name]??0);return p.multiplyScalar(this.root.scale.x)});
        const normal=points[2].clone().sub(points[0]).normalize().negate();
        const origin=points[0].clone().addScaledVector(normal,(this.state.cut-.5)*.016*this.root.scale.x);
        this.clipPlane.setFromNormalAndCoplanarPoint(normal,origin);
      }else{
        this.clipPlane.normal.set(0,0,-1);
        this.clipPlane.constant=this.bounds.min.z+(this.bounds.max.z-this.bounds.min.z)*this.state.cut;
      }
      for(const s of this.structures.values()){
        const source=s.sourceStructure?this.structures.get(s.sourceStructure):null;
        const explode=source&&!source.hidden?source.explode:s.explode;
        s.offset.lerp(new THREE.Vector3(...explode).multiplyScalar(this.state.explode),Math.min(dt*9,1));
        const weights=channelWeights(c,s.valveType);
        for(const m of s.meshes){m.position.copy(m.userData.basePosition).add(s.offset);
          if(m.morphTargetDictionary)for(const [name,index] of Object.entries(m.morphTargetDictionary)){
            m.morphTargetInfluences[index]=weights[name]??0;
          }
        }
      }
      for(const entry of this.sectionCaps){
        // Open source AV boundaries do not define a sealed tissue volume.
        // Do not stencil a fictitious solid cap onto the ostial study.
        const show=this.state.mode==='cutaway'&&!this.state.ostialStudy&&entry.source.visible;
        for(const copy of entry.copies){copy.visible=show;copy.position.copy(entry.source.position);}
        entry.cap.visible=show;entry.cap.position.z=this.clipPlane.constant;
        entry.cap.material.opacity=entry.source.material.opacity;entry.cap.material.transparent=entry.source.material.transparent;
        entry.cap.material.emissive.copy(entry.source.material.emissive);entry.cap.material.emissiveIntensity=entry.source.material.emissiveIntensity;
      }
      const displayFlow=(this.state.flow||this.state.mode==='flow')&&this.state.mode!=='exploded';
      const visiblePaths=new Set();let complete=true;
      for(const f of this.flowPaths){
        const coverage=visibleCoverage(f,f.domain,this.structures,this.flowMeshIndex,f.coverage);
        const changed=coverage!==f.coverage;
        if(changed){f.coverage=coverage;applyLineCoverage(f)}
        const show=displayFlow&&coverage.ranges.length>0;
        f.line.visible=show;complete&&=coverage.complete;
        if(!show){f.arrows.visible=false;f.lastPhase=null;continue}
        visiblePaths.add(f.id);
        const clipped=this.state.mode==='cutaway';
        if(f.clipped!==clipped){for(const mat of [f.line.material,f.arrows.material]){mat.clippingPlanes=clipped?[this.clipPlane]:[];mat.needsUpdate=true}f.clipped=clipped}
        if(f.lastPhase!==c.phase||changed){this.updateFlow(f,c);f.lastPhase=c.phase}
      }
      const flowStatus=this.state.mode==='exploded'?'exploded':!visiblePaths.size?'empty':complete?'complete':'partial';
      if(this.lastFlowStatus!==flowStatus){this.lastFlowStatus=flowStatus;this.callbacks.flowStatus?.(flowStatus)}
      if(this.frameCount%3===0)this.updateLabels();
    }
    this.renderer.render(this.scene,this.camera);this.frameCount++;
    if(dt>0){this.frames.push(rawDt);if(this.frames.length>120)this.frames.shift();}
    if(this.frameCount%4===0)this.callbacks.frame?.(c,this.state);
  }
  diagnostics(){return{assetVersion:this.manifest?.assetVersion,motionModel:this.manifest?.animation?.coupledMotion?'shared_spatial_field':'legacy',shadows:this.renderer.shadowMap.enabled,loaded:!!this.loaded,meshCount:this.meshes.length,visibleNodes:this.meshes.filter(m=>m.visible).map(m=>m.name),selectedPart:this.selectedPart||null,structureCount:this.structures.size,triangles:this.renderer.info.render.triangles,drawCalls:this.renderer.info.render.calls,fps:Math.round(1/(this.frames.reduce((a,b)=>a+b,0)/this.frames.length)),phase:this.state.phase,cycle:this.cycle,mode:this.state.mode,hidden:[...this.structures.values()].filter(s=>s.hidden).map(s=>s.id),morphs:this.meshes.filter(m=>m.morphTargetInfluences).map(m=>({name:m.name,weights:m.morphTargetInfluences})),camera:this.camera.position.toArray()};}
  dispose(){this.disposed=true;this.observer.disconnect();this.controls.dispose();this.renderer.dispose();}
}
