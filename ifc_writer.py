"""Standalone IFC4 prismatic massing writer, stdlib only. Never reads a grader.
python ifc_writer.py input.json out.ifc. Input: {site:{name,psets}, buildings:[{name,polygon:[[x,y],...],base:0,top:10,levels:[0,4],psets:{Group:{Key:value}}}]}. SI metres, horizontal footprint. Complex property values become compact JSON IfcText. Geometry, identifiers, constraints and property semantics are the designer's responsibility.
"""
import json, math, sys, uuid
from pathlib import Path


def guid():
    n=uuid.uuid4().int
    chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$'
    return "'"+''.join(chars[(n>>(6*i))&63] for i in range(21,-1,-1))+"'"


def text(s):
    s=str(s).replace('\\','\\\\').replace("'","''")
    return "'"+''.join(c if 32<=ord(c)<127 else '\\X2\\'+c.encode('utf-16-be').hex().upper()+'\\X0\\' for c in s)+"'"


def num(x):
    x=float(x)
    if not math.isfinite(x):raise ValueError('nonfinite coordinate')
    return ('%.9f'%x).rstrip('0')


def val(x):
    if isinstance(x,bool):return 'IFCBOOLEAN('+('.T.' if x else '.F.')+')'
    if isinstance(x,int):return f'IFCINTEGER({x})'
    if isinstance(x,float):return f'IFCREAL({num(x)})'
    if not isinstance(x,str):x=json.dumps(x,separators=(',',':'),ensure_ascii=True,allow_nan=False)
    return 'IFCTEXT('+text(x)+')'


def build(spec):
    lines=["ISO-10303-21;","HEADER;","FILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');","FILE_NAME('model.ifc','2026-01-01T00:00:00',('Designer'),('Project'),'IFC writer','IFC writer','');","FILE_SCHEMA(('IFC4'));","ENDSEC;","DATA;"]
    def put(kind,args):
        ref='#'+str(len(lines)-6);lines.append(ref+'=IFC'+kind+'('+args+');');return ref
    def p3(z):return put('CARTESIANPOINT','(0.,0.,'+num(z)+')')
    def plane(z):return put('AXIS2PLACEMENT3D',p3(z)+',$,$')
    def place(parent='$',z=0):return put('LOCALPLACEMENT',parent+','+plane(z))
    def agg(parent,kids):
        if kids:put('RELAGGREGATES',f'{guid()},$,$,$,{parent},('+','.join(kids)+')')
    def props(entity,groups):
        for name,fields in groups.items():
            refs=[put('PROPERTYSINGLEVALUE',f'{text(k)},$,{val(v)},$') for k,v in fields.items()]
            if not refs:continue
            pset=put('PROPERTYSET',f'{guid()},$,{text(name)},$,('+','.join(refs)+')')
            put('RELDEFINESBYPROPERTIES',f'{guid()},$,$,$,({entity}),{pset}')
    up=put('DIRECTION','(0.,0.,1.)');ctx=put('GEOMETRICREPRESENTATIONCONTEXT',"$,'Model',3,1.E-6,"+plane(0)+',$')
    metre=put('SIUNIT','*,.LENGTHUNIT.,$,.METRE.');unit=put('UNITASSIGNMENT',f'({metre})')
    project=put('PROJECT',f"{guid()},$,'Project',$,$,$,$,({ctx}),{unit}")
    site=spec.get('site',{});origin=place();root=put('SITE',f"{guid()},$,{text(site.get('name','Site'))},$,$,{origin},$,$,.ELEMENT.,$,$,$,$,$")
    agg(project,[root]);props(root,site.get('psets',{}));names=set();children=[]
    for b in spec['buildings']:
        name=b['name'];points=[tuple(map(float,xy)) for xy in b['polygon']]
        if points and points[0]==points[-1]:points.pop()
        low=float(b.get('base',0));high=float(b['top']);levels=sorted(map(float,b.get('levels',[])))
        if not name or name in names or len(set(points))<3 or low>=high:raise ValueError('Invalid building '+str(name))
        if len(set(levels))!=len(levels) or any(not low<=z<=high for z in levels):raise ValueError('Invalid levels '+str(name))
        names.add(name);seq=[put('CARTESIANPOINT',f'({num(x)},{num(y)})') for x,y in points]
        path=put('POLYLINE','('+','.join(seq+seq[:1])+')');profile=put('ARBITRARYCLOSEDPROFILEDEF',f'.AREA.,$,{path}')
        solid=put('EXTRUDEDAREASOLID',f'{profile},{plane(low)},{up},{num(high-low)}')
        rep=put('SHAPEREPRESENTATION',f"{ctx},'Body','SweptSolid',({solid})");shape=put('PRODUCTDEFINITIONSHAPE',f'$,$,({rep})')
        pos=place(origin);ref=put('BUILDING',f'{guid()},$,{text(name)},$,$,{pos},{shape},$,.ELEMENT.,$,$,$')
        children.append(ref);props(ref,b.get('psets',{}));levels_out=[]
        for i,z in enumerate(levels):levels_out.append(put('BUILDINGSTOREY',f"{guid()},$,'Level {i+1}',$,$,{place(pos,z)},$,$,.ELEMENT.,{num(z)}"))
        agg(ref,levels_out)
    if not children:raise ValueError('Empty project')
    agg(root,children);return '\n'.join(lines+['ENDSEC;','END-ISO-10303-21;',''])

if __name__=='__main__':Path(sys.argv[2]).write_text(build(json.loads(Path(sys.argv[1]).read_text())),encoding='ascii')
