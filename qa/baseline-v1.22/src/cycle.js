// One normalized cycle begins with atrial systole. Educational timing at rest.
export const phases = [
  {id:'atrial', name:'Atrial systole', from:0, to:0.13, short:'Atrial contraction', note:'Atria contract to complete ventricular filling. Mitral and tricuspid valves are open.'},
  {id:'contraction', name:'Isovolumetric contraction', from:0.13, to:0.20, short:'Pressure rises', note:'Ventricles begin generating pressure. All four valves are closed; no ventricular inflow or outflow.'},
  {id:'ejection', name:'Ventricular ejection', from:0.20, to:0.47, short:'Blood is ejected', note:'Ventricles shorten and twist. Aortic and pulmonary valves open; atrioventricular valves stay closed.'},
  {id:'relaxation', name:'Isovolumetric relaxation', from:0.47, to:0.55, short:'Pressure falls', note:'The outflow valves close. All four valves are closed while ventricular pressure falls.'},
  {id:'filling', name:'Ventricular filling', from:0.55, to:1, short:'Passive filling', note:'Ventricles relax and fill. Mitral and tricuspid valves open; aortic and pulmonary valves remain closed.'}
];
const smooth = (a,b,x) => {const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t)};
export function cycleState(phase) {
  const p=((phase%1)+1)%1;
  const stage=phases.find(s=>p>=s.from && p<s.to) || phases[0];
  // Ejection/expansion is distinct from the volume-neutral rotation poses.
  const ventricular = p < 0.20 ? 0 : p < 0.47 ? smooth(0.20,0.47,p) : p < 0.55 ? 1 : 1-smooth(0.55,0.91,p);
  // Booster contraction -> reservoir expansion -> passive conduit emptying.
  const atrial = p<.13 ? .35+.65*smooth(0,.13,p) : p<.20 ? 1 : p<.47 ? 1-smooth(.20,.47,p) : p<.55 ? 0 : .35*smooth(.55,.91,p);
  const ivc = p<.13 ? 0 : p<.20 ? smooth(.13,.20,p) : p<.32 ? 1-smooth(.20,.32,p) : 0;
  // Release part of torsion while valves remain closed; finish untwisting
  // earlier than chamber expansion. This is an authored resting-heart profile.
  const untwist = p<.47 ? 0 : p<.55 ? .4*smooth(.47,.55,p) : ventricular*(.4+.6*smooth(.55,.68,p));
  const av = p<0.115 ? 1 : p<0.13 ? 1-smooth(.115,.13,p) : p<.55 ? 0 : smooth(.55,.575,p);
  const semilunar = p<.20 ? 0 : p<.225 ? smooth(.20,.225,p) : p<.445 ? 1 : p<.47 ? 1-smooth(.445,.47,p) : 0;
  return {phase:p, stage, ventricular, atrial, ivc, untwist, av, semilunar, inflow:av>.03, outflow:semilunar>.03};
}
export function channelWeights(c,valveType){
  const opening=valveType==='av'?c.av:c.semilunar;
  return {ventricular_systole:c.ventricular,atrial_systole:c.atrial,isovolumic_contraction:c.ivc,isovolumic_untwist:c.untwist,valve_open:opening,ventricular_valve_coupling:c.ventricular*opening,atrial_valve_coupling:c.atrial*opening,ivc_valve_coupling:c.ivc*opening,untwist_valve_coupling:c.untwist*opening};
}
