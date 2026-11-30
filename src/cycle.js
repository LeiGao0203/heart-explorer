import chordRootProfile from "../addon/medical_asset_builder/chord_root_profile.json" with { type: "json" };

const chordRootCenters = Object.entries(chordRootProfile.centers);
// One normalized cycle begins with atrial systole. Educational timing at rest.
export const phases = [
  {id:'atrial', name:'心房收缩', from:0, to:0.13, short:'心房收缩', note:'心房收缩，完成心室充盈。'},
  {id:'contraction', name:'等容收缩', from:0.13, to:0.20, short:'压力上升', note:'心室开始产生压力，心室没有血液流入或流出。'},
  {id:'ejection', name:'心室射血', from:0.20, to:0.47, short:'血液射出', note:'心室缩短并扭转。'},
  {id:'relaxation', name:'等容舒张', from:0.47, to:0.55, short:'压力下降', note:'心室压力下降。'},
  {id:'filling', name:'心室充盈', from:0.55, to:1, short:'被动充盈', note:'心室舒张并充盈。'}
];
// Two fixed points on the existing teaching cycle for same-view comparisons.
export const mitralInspectionPhases = Object.freeze({ open: .78, closed: .335 });

function valveState(opening, closing) {
  if (opening <= 1e-12) return '关闭';
  if (opening >= 1 - 1e-12) return '开放';
  return closing ? '正在关闭' : '正在开放';
}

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
  const avState = valveState(av, p < .13);
  const semilunarState = valveState(semilunar, p >= .445);
  const note = stage.note + `二尖瓣和三尖瓣${avState}，主动脉瓣和肺动脉瓣${semilunarState}。`;
  return {phase:p, stage, note, avState, semilunarState, ventricular, atrial, ivc, untwist, av, semilunar, inflow:av>.03, outflow:semilunar>.03};
}
export function channelWeights(c,valveType){
  const opening=valveType==='av'?c.av:c.semilunar;
  const weights = {ventricular_systole:c.ventricular,atrial_systole:c.atrial,isovolumic_contraction:c.ivc,isovolumic_untwist:c.untwist,valve_open:opening,ventricular_valve_coupling:c.ventricular*opening,atrial_valve_coupling:c.atrial*opening,ivc_valve_coupling:c.ivc*opening,untwist_valve_coupling:c.untwist*opening};
  if (valveType === 'semilunar') weights.aortic_coaptation = 1 - smooth(0, .01, opening);
  if (valveType === 'av') {
    weights.chord_fan_open = smooth(.65,.85,opening);
    for (const [name, center] of chordRootCenters) {
      const distance = Math.abs(opening - center) / chordRootProfile.width;
      weights[name] = distance < 1 ? (1 - distance) ** 3 * (1 + 3 * distance) / chordRootProfile.morphScale : 0;
    }
  }
  return weights;
}
