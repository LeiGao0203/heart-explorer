"""Heart preview timing; kept in parity with the Web heart profile.

Weights parameterize authored, literature-constrained motion poses, not pressure.
Isovolumetric rotation is distinct from the ejecting/expanding wall mode.
"""
import json
from pathlib import Path

_ROOT_PROFILE = json.loads(Path(__file__).with_name('chord_root_profile.json').read_text())
ROOT_CENTERS = _ROOT_PROFILE['centers']
ROOT_WIDTH = _ROOT_PROFILE['width']
ROOT_MORPH_SCALE = _ROOT_PROFILE['morphScale']


def root_bend(opening, center):
    distance = abs(opening - center) / ROOT_WIDTH
    return (1 - distance)**3 * (1 + 3*distance) / ROOT_MORPH_SCALE if distance < 1 else 0.


def smooth(a,b,x):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)

def cycle_state(phase):
    p=phase%1
    v=0 if p<.20 else smooth(.20,.47,p) if p<.47 else 1 if p<.55 else 1-smooth(.55,.91,p)
    a=.35+.65*smooth(0,.13,p) if p<.13 else 1 if p<.20 else 1-smooth(.20,.47,p) if p<.47 else 0 if p<.55 else .35*smooth(.55,.91,p)
    ivc=0 if p<.13 else smooth(.13,.20,p) if p<.20 else 1-smooth(.20,.32,p) if p<.32 else 0
    untwist=0 if p<.47 else .4*smooth(.47,.55,p) if p<.55 else v*(.4+.6*smooth(.55,.68,p))
    av=1 if p<.115 else 1-smooth(.115,.13,p) if p<.13 else 0 if p<.55 else smooth(.55,.575,p)
    sl=0 if p<.20 else smooth(.20,.225,p) if p<.225 else 1 if p<.445 else 1-smooth(.445,.47,p) if p<.47 else 0
    return dict(ventricular=v,atrial=a,ivc=ivc,untwist=untwist,av=av,semilunar=sl)

def chord_fan_weight(opening):
    return smooth(.65,.85,opening)


def channel_weights(phase,valve_type=None):
    c=cycle_state(phase);opening=c['av'] if valve_type=='av' else c['semilunar']
    weights={name:c[key] for name,key in [('ventricular_systole','ventricular'),('atrial_systole','atrial'),('isovolumic_contraction','ivc'),('isovolumic_untwist','untwist')]}
    weights['valve_open']=opening
    for name,key in [('ventricular_valve_coupling','ventricular'),('atrial_valve_coupling','atrial'),('ivc_valve_coupling','ivc'),('untwist_valve_coupling','untwist')]:
        weights[name]=c[key]*opening
    if valve_type=='semilunar':
        weights['aortic_coaptation'] = 1-smooth(0, .01, opening)
    if valve_type=='av':
        weights['chord_fan_open']=chord_fan_weight(opening)
        weights.update((name, root_bend(opening, center)) for name,center in ROOT_CENTERS.items())
    return weights
