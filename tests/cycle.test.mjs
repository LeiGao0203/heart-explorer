import test from 'node:test';
import assert from 'node:assert/strict';
import {cycleState,phases,channelWeights,mitralInspectionPhases} from '../src/cycle.js';
import {execFileSync} from 'node:child_process';
test('phases cover a complete normalized cycle without gaps',()=>{assert.equal(phases[0].from,0);assert.equal(phases.at(-1).to,1);for(let i=1;i<phases.length;i++)assert.equal(phases[i].from,phases[i-1].to)});
test('no phase permits simultaneous AV and semilunar opening',()=>{for(let i=0;i<10000;i++){const c=cycleState(i/10000);assert.ok(!(c.av>0&&c.semilunar>0),`Overlap at ${i}`)}});
test('isovolumetric phases close all valves while rotation and untwisting progress',()=>{
 for(const [a,b,mode] of [[.13,.20,'ivc'],[.47,.55,'untwist']]){
  let previous=-1;
  for(let p=a+.0001;p<b;p+=.001){const c=cycleState(p);assert.equal(c.av,0);assert.equal(c.semilunar,0);assert.ok(c[mode]>previous);previous=c[mode]}
 }
});
test('early relaxation releases torsion before chamber expansion finishes',()=>{
 assert.equal(cycleState(.51).ventricular,1);assert.ok(cycleState(.51).untwist>0);
 const earlyFilling=cycleState(.68);assert.ok(earlyFilling.ventricular>.5);assert.ok(Math.abs(earlyFilling.untwist-earlyFilling.ventricular)<1e-12);
 assert.equal(cycleState(.95).ventricular,0);assert.equal(cycleState(.95).untwist,0);
});
test('atrial booster, reservoir and conduit phases are continuous across the loop',()=>{
 assert.ok(cycleState(.12).atrial>cycleState(.02).atrial);
 assert.ok(cycleState(.43).atrial<cycleState(.23).atrial);
 assert.ok(cycleState(.85).atrial>cycleState(.58).atrial);
 assert.equal(cycleState(.95).atrial,cycleState(0).atrial);
});
test('valves gate the correct directed circulation stage',()=>{assert.ok(cycleState(.65).inflow);assert.ok(!cycleState(.65).outflow);assert.ok(!cycleState(.32).inflow);assert.ok(cycleState(.32).outflow)});
test('mitral comparison selects a fully open filling pose and a closed ejection pose',()=>{
  const open=cycleState(mitralInspectionPhases.open);
  const closed=cycleState(mitralInspectionPhases.closed);
  assert.equal(open.stage.id,'filling');
  assert.equal(channelWeights(open,'av').valve_open,1);
  assert.equal(closed.stage.id,'ejection');
  assert.equal(channelWeights(closed,'av').valve_open,0);
});
test('all channels are bounded and continuous at every phase and transition',()=>{
 assert.equal(cycleState(1.25).phase,.25);assert.equal(cycleState(-.25).phase,.75);
 const keys=['av','semilunar','atrial','ventricular','ivc','untwist'];
 for(let i=0;i<1000;i++){const c=cycleState(i/1000);for(const k of keys)assert.ok(c[k]>=0&&c[k]<=1)}
 for(const p of [0,.115,.13,.20,.225,.32,.445,.47,.55,.575,.68,.91,1])for(const k of keys)assert.ok(Math.abs(cycleState(p-1e-7)[k]-cycleState(p+1e-7)[k])<1e-4,`${k} jumps at ${p}`);
});
test('Blender preview and Web runtime agree for the complete cycle and valve couplings',()=>{
 const script="import importlib.util,json; s=importlib.util.spec_from_file_location('cycle','addon/medical_asset_builder/cardiac_cycle.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print(json.dumps([[m.channel_weights(i/1000,k) for k in ['av','semilunar']] for i in range(1001)]))";
 const expected=JSON.parse(execFileSync('python3',['-c',script],{encoding:'utf8',maxBuffer:2e6}));
 expected.forEach((pair,i)=>pair.forEach((row,j)=>{const actual=channelWeights(cycleState(i/1000),j===0?'av':'semilunar');assert.deepEqual(Object.keys(actual).sort(),Object.keys(row).sort());for(const k of Object.keys(row))assert.ok(Math.abs(row[k]-actual[k])<1e-10,`Mismatch ${i}: ${k}`)}));
});
test('transition notes and badges use the same instantaneous valve state', () => {
  for (const [phase, av, semilunar] of [
    [0, '开放', '关闭'], [.12, '正在关闭', '关闭'], [.13, '关闭', '关闭'],
    [.20, '关闭', '关闭'], [.202, '关闭', '正在开放'], [.225, '关闭', '开放'],
    [.445, '关闭', '开放'], [.468, '关闭', '正在关闭'], [.47, '关闭', '关闭'],
    [.55, '关闭', '关闭'], [.552, '正在开放', '关闭'], [.575, '开放', '关闭'], [1, '开放', '关闭']
  ]) {
    const state = cycleState(phase);
    assert.equal(state.avState, av);
    assert.equal(state.semilunarState, semilunar);
    assert.ok(state.note.includes(`二尖瓣和三尖瓣${av}，主动脉瓣和肺动脉瓣${semilunar}。`));
  }
});
test('late AV chord routing is continuous and keeps both closed and fully open poses', () => {
  const weight = p => channelWeights(cycleState(p), 'av').chord_fan_open;
  assert.equal(weight(.335), 0);
  assert.equal(weight(.78), 1);
  for (const [start,end,sign] of [[.115,.13,-1],[.55,.575,1]]) {
    let last = weight(start);
    let transition = false;
    for (let i=1;i<=500;i++) {
      const next = weight(start+(end-start)*i/500);
      assert.ok(sign*(next-last)>=-1e-12);
      assert.ok(Math.abs(next-last)<.06);
      if (next>0 && next<1) transition=true;
      last=next;
    }
    assert.ok(transition);
  }
});

test('RV root bends act only during intermediate AV opening', () => {
  const names = Object.keys(channelWeights(cycleState(.119), 'av')).filter(name => name.startsWith('chord_root_bend_'));
  assert.ok(names.length > 0);
  for (const name of names) {
    assert.equal(channelWeights(cycleState(.335), 'av')[name], 0);
    assert.equal(channelWeights(cycleState(.78), 'av')[name], 0);
    assert.equal(channelWeights(cycleState(.119), 'semilunar')[name], undefined);
    const samples = Array.from({length:1001}, (_, i) => channelWeights({ ...cycleState(0), av:i/1000 }, 'av')[name]);
    assert.ok(Math.max(...samples) > 0);
    assert.ok(samples.every(weight => weight >= 0 && weight <= 1));
  }
});

test('aortic coaptation is confined to the last one percent of opening', () => {
  const weight = semilunar => channelWeights({...cycleState(.47), semilunar}, 'semilunar').aortic_coaptation;
  assert.equal(weight(0), 1);
  assert.equal(weight(.005), .5);
  for (const opening of [.01, .05, .2, .5, 1]) assert.equal(weight(opening), 0);
});
