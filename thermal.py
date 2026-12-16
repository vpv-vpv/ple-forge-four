"""Unit-explicit model-independent loss and pump calculations. Not a complete cooling-tower simulation."""
import math

def capacity_water(heat,flow):
    if min(heat,flow)<=0:raise ValueError('Expected positive heat and flow')
    # 1 US gpm = 3.785411784 L/min. Approximate water: 1 kg/L and 4186 J/(kg K).
    return {'rise':heat/(flow*3.785411784/60*4186)}

def variable_head(flow,reference,static,friction):
    if reference<=0 or min(static,friction,flow)<0:raise ValueError('invalid hydraulic parameters')
    return {'head':static+friction*(flow/reference)**2}

def makeup(evap,drift,cycles):
    if cycles<=1 or min(evap,drift)<0:raise ValueError('invalid evaporation or concentration ratio')
    blow=max(evap/(cycles-1)-drift,0)
    return {'blowdown':blow,'makeup':evap+drift+blow}

def coincident(data):
    bins=data['bins'];expected=float(data['hours']);checks=[]
    if not 0<len(bins)<=50000 or not math.isfinite(expected) or not expected>0:raise ValueError('invalid bin set')
    for b in bins:
        duration=float(b['hours']);powers=b['kw'];vals=[float(x) for x in powers.values()]
        if not vals or not math.isfinite(duration) or duration<=0 or not all(math.isfinite(v) and v>=0 for v in vals):raise ValueError('invalid duration or power')
        if powers.keys()!=bins[0]['kw'].keys():raise ValueError('inconsistent component names')
        checks.append((duration,sum(vals)))
    if not math.isclose(sum(t for t,p in checks),expected,abs_tol=1e-5):raise ValueError('incomplete hours')
    kwh=sum(t*p for t,p in checks);peak=max(p for t,p in checks)
    components={k:sum(float(b['hours'])*float(b['kw'][k]) for b in bins) for k in bins[0]['kw']}
    if not math.isclose(sum(components.values()),kwh,rel_tol=1e-8):raise ValueError('component imbalance')
    return {'kwh':kwh,'peak_kw':peak,'components_kwh':components,'hours':expected}
