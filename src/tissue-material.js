import * as THREE from 'three';

// Display finishes only. Colours and geometry remain those of the source atlas;
// these small variations do not encode tissue measurements or pathology.
const finishes = {
  myocardium: {roughness:.06, coat:.75, coatRoughness:.42, environment:.26, tone:.075, grain:.035, bump:.50},
  vessel: {roughness:.04, coat:.75, coatRoughness:.38, environment:.26, tone:.050, grain:.025, bump:.30},
  leaflet: {roughness:.07, coat:.70, coatRoughness:.45, environment:.29, tone:.025, grain:.018, bump:.08},
  chordae: {roughness:-.01, coat:1, coatRoughness:.36, environment:.30, tone:.012, grain:.012, bump:.02}
};

export function configureTissueMaterial(material, structure) {
  if (structure.geometryRole === 'anatomical_landmark') return;
  const collagen = structure.materialProfile?.type === 'collagen';
  const atrialWall = ['right_atrium_and_caval_veins', 'left_atrium_and_pulmonary_veins']
    .includes(structure.materialProfile?.continuousTissueGroup);
  const role = collagen ? (structure.id.startsWith('heart.chordae_') ? 'chordae' : 'leaflet')
    : structure.materialProfile?.type === 'vessel' && !atrialWall ? 'vessel' : 'myocardium';
  const finish = finishes[role];
  material.roughness = THREE.MathUtils.clamp(material.roughness + finish.roughness, .28, .78);
  material.envMapIntensity = finish.environment;
  material.dithering = true;
  if ('clearcoat' in material) {
    material.clearcoat *= finish.coat;
    material.clearcoatRoughness = finish.coatRoughness;
  }
  material.customProgramCacheKey = () => 'soft-tissue-finish-v2';
  material.onBeforeCompile = shader => {
    shader.uniforms.tissueFinish = {value:new THREE.Vector3(finish.tone, finish.grain, finish.bump)};
    shader.vertexShader = 'varying vec3 vTissue;\n' + shader.vertexShader;
    // Rest coordinates keep the surface finish attached while morph targets and
    // their authored normals continue through Three's ordinary animation path.
    shader.vertexShader = shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\n vTissue=position;');
    shader.fragmentShader = `
      varying vec3 vTissue;
      uniform vec3 tissueFinish;
      float tissueHash(vec3 p){p=fract(p*.3183099+vec3(.1,.2,.3));p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
      float tissueNoise(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(tissueHash(i),tissueHash(i+vec3(1,0,0)),f.x),mix(tissueHash(i+vec3(0,1,0)),tissueHash(i+vec3(1,1,0)),f.x),f.y),mix(mix(tissueHash(i+vec3(0,0,1)),tissueHash(i+vec3(1,0,1)),f.x),mix(tissueHash(i+vec3(0,1,1)),tissueHash(i+vec3(1,1,1)),f.x),f.y),f.z);}
    ` + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader.replace('#include <color_fragment>', `
      #include <color_fragment>
      diffuseColor.rgb *= 1.0 + tissueFinish.x * (tissueNoise(vTissue*125.0)-.5);
    `);
    shader.fragmentShader = shader.fragmentShader.replace('#include <roughnessmap_fragment>', `
      #include <roughnessmap_fragment>
      float tissueMeso = tissueNoise(vTissue*620.0);
      roughnessFactor = clamp(roughnessFactor+tissueFinish.y*(tissueMeso-.5),.28,.78);
    `);
    shader.fragmentShader = shader.fragmentShader.replace('#include <normal_fragment_begin>', `
      #include <normal_fragment_begin>
      // Fade unresolved fine grain instead of letting it sparkle on thin cords.
      float tissueDetail = 1.0-smoothstep(.5,1.5,length(fwidth(vTissue))*1600.0);
      float tissueHeight = tissueFinish.z * (.00065*(tissueNoise(vTissue*1600.0)-.5)*tissueDetail+.0004*(tissueMeso-.5));
      vec3 tx=dFdx(-vViewPosition),ty=dFdy(-vViewPosition);
      vec3 rx=cross(ty,normal),ry=cross(normal,tx);
      float det=dot(tx,rx);
      if(abs(det)>1e-14)normal=normalize(abs(det)*normal-sign(det)*(dFdx(tissueHeight)*rx+dFdy(tissueHeight)*ry));
    `);
  };
}
