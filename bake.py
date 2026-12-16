"""Serialize the research model from evidence, with deterministic IFC GlobalIds."""
import json,sys,hashlib,subprocess
from pathlib import Path


def generate(dest):
    read=lambda k:json.loads((dest/(k+'.json')).read_text());s=read('summary');r=read('readings');rt=read('routing');p=r['plans']['cooling'];mat=s['material'];tile=mat['tile'];W,H=s['room_mm'];l,t,x,b=p['border'];cut=p['notch_px'];notch=[round((cut[0]-l)*W/(x-l)/600)*600,round((b-cut[1])*H/(b-t)/600)*600] if cut else []
    heads=[[a['mm'][0],a['mm'][1],a['symbol']] for a in r['plans']['fire']['symbols'] if a['symbol'] in ['in_aisle','ceiling']]
    units=sorted([a['mm'] for a in r['plans']['power']['symbols'] if a['symbol']=='power_unit'],key=lambda z:z[1]);pdus=[];roofs=[]
    for i,(q,row,point) in enumerate(zip(s['rows'],r['schedule']['rows'],units,strict=True)):
        y=q['center_mm']+(1 if row['faces']=='NORTH' else -1)*(row['depth_mm']-mat['pdu'][1])/2;assert abs(y-point[1])<100 # approximate raster box includes border of working clearance
        pdus.append([round((point[0]-mat['pdu'][0]/2)/200)*200+mat['pdu'][0]/2,y])
        if i and row['faces']=='SOUTH' and r['schedule']['rows'][i-1]['faces']=='NORTH':
            prev=s['rows'][i-1];bottom=prev['center_mm']+r['schedule']['rows'][i-1]['depth_mm']/2;top=q['center_mm']-row['depth_mm']/2
            for left,right in zip(q['spans'],prev['spans']):roofs.append([max(left[0],right[0]),min(left[1],right[1]),(bottom+top)/2,top-bottom+200])
    perimeter=sorted([[round(o['mm'][0]/tile)*tile,mat['wall'][1]/2] for o in p['symbols'] if o['symbol']=='perimeter_cooling'])
    payload=dict(summary=s,layout=read('layout'),notch=notch,heads=heads,pdus=pdus,roofs=roofs,perimeter=perimeter,runs=rt['runs'])
    script=Path(__file__).with_name('emit.py').read_text()+'\nDATA='+repr(payload)+'''\nif __name__=='__main__':
    path=sys.argv[1] if len(sys.argv)>1 else 'output/model.ifc'
    os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
    write(DATA,path)
'''
    compile(script,'solution.py','exec')
    return script

