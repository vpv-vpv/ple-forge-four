"""Generate a self-contained IFC research prototype. Inferred property schema, not a construction document."""
import sys,os,math,json,uuid
import ifcopenshell as ifc

def write(data,dest):
    m=ifc.file(schema='IFC4');E=m.create_entity;items=[];counter=0
    def gid():
        nonlocal counter
        counter+=1;return ifc.guid.compress(uuid.uuid5(uuid.NAMESPACE_DNS,'engineering.sketch.'+str(counter)).hex)
    def pt(*q):return E('IfcCartesianPoint',tuple(float(u) for u in q))
    def vec(*q):return E('IfcDirection',tuple(float(u) for u in q))
    def plane(x=0,y=0,z=0,angle=0):return E('IfcAxis2Placement3D',pt(x,y,z),vec(0,0,1),vec(round(math.cos(angle),9),round(math.sin(angle),9),0))
    def place(p=None,x=0,y=0,z=0,angle=0):return E('IfcLocalPlacement',p,plane(x,y,z,angle))
    def agg(obj,kids):E('IfcRelAggregates',GlobalId=gid(),RelatingObject=obj,RelatedObjects=kids)
    def props(obj,name,d):
        fields=[]
        for k,v in d.items():
            if type(v) not in [str,int,float]:raise ValueError('bad attribute')
            value=E({str:'IfcLabel',int:'IfcInteger',float:'IfcReal'}[type(v)],v)
            fields.append(E('IfcPropertySingleValue',Name=k,NominalValue=value))
        ps=E('IfcPropertySet',GlobalId=gid(),Name='Pset_DCM_'+name,HasProperties=fields);E('IfcRelDefinesByProperties',GlobalId=gid(),RelatedObjects=[obj],RelatingPropertyDefinition=ps)
    context=E('IfcGeometricRepresentationContext',ContextType='Model',CoordinateSpaceDimension=3,Precision=1e-5,WorldCoordinateSystem=plane())
    units=E('IfcUnitAssignment',Units=[E('IfcSIUnit',UnitType='LENGTHUNIT',Prefix='MILLI',Name='METRE'),E('IfcSIUnit',UnitType='AREAUNIT',Name='SQUARE_METRE'),E('IfcSIUnit',UnitType='VOLUMEUNIT',Name='CUBIC_METRE')]);proj=E('IfcProject',GlobalId=gid(),Name='Coordination study',RepresentationContexts=[context],UnitsInContext=units)
    parent=proj;location=None
    for kind,label in [('IfcSite','Site'),('IfcBuilding','Building'),('IfcBuildingStorey','Data Hall')]:
        location=place(location);q=E(kind,GlobalId=gid(),Name=label,ObjectPlacement=location,CompositionType='ELEMENT');agg(parent,[q]);parent=q
    parent.Elevation=0.
    def product(tag,cl,pre,kind,x,y,z,w,d,h,attrs=None,north=False,poly=None,cylinder=None):
        angle=math.pi if north else 0;placement=place(location,x,y,z,angle)
        if cylinder:
            radius,axis=cylinder;profile=E('IfcCircleProfileDef',ProfileType='AREA',Radius=float(radius));ax=(1,0,0) if axis==0 else (0,1,0);position=E('IfcAxis2Placement3D',pt(-w/2 if axis==0 else 0,-d/2 if axis==1 else 0,h/2),vec(*ax),vec(0,0,1));depth=w if axis==0 else d
        else:
            points=poly or [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)];pts=[pt(*p) for p in points];profile=E('IfcArbitraryClosedProfileDef',ProfileType='AREA',OuterCurve=E('IfcPolyline',pts+pts[:1]));position=plane();depth=h
        extrusion=E('IfcExtrudedAreaSolid',profile,position,vec(0,0,1),float(depth));body=E('IfcShapeRepresentation',context,'Body','SweptSolid',[extrusion]);rep=E('IfcProductDefinitionShape',Representations=[body]);obj=E(cl,GlobalId=gid(),Name=tag,ObjectType=kind,ObjectPlacement=placement,Representation=rep,Tag=tag,PredefinedType=pre);items.append(obj)
        if attrs:props(obj,kind,attrs)
    plan=data['summary'];mat=plan['material'];W,D=plan['room_mm'];slab=-mat['slab'];ceil=mat['ceiling'];poly=[(0,0),(W,0),(W,D),(0,D)]
    if data['notch']:
        x,y=data['notch'];poly=[(0,0),(W,0),(W,y),(x,y),(x,D),(0,D)]
    product('Access floor','IfcSlab','FLOOR','AccessFloor',0,0,-mat['deck'],W,D,mat['deck'],{'TileSize':mat['tile']},poly=poly)
    product('Structural slab','IfcSlab','BASESLAB','StructuralSlab',0,0,slab-150,W,D,150,poly=poly)
    product('Soffit','IfcSlab','ROOF','CeilingSlab',0,0,ceil,W,D,150,poly=poly)
    for i,(x,y) in enumerate(plan['columns_mm'],1):product(f'COL-{i:02d}','IfcColumn','COLUMN','Column',x,y,0,600,600,ceil)
    counts={}
    for box in data['layout']:
        k=box['kind'];row=box['row'];x,y,u,v=box['bounds'];front=box['facing'];cat='CRAH' if k=='CU' else 'RACK';counts[row,cat]=counts.get((row,cat),0)+1;index=counts[row,cat];name=f'{cat}-{row}{index:02d}'
        attrs={'Row':row,'RowId':row,'Front':front,'Facing':front,'Width_mm':u-x,'Depth_mm':v-y,'Height_mm':box['height']}
        if cat=='RACK':attrs.update({'RU':int(mat['ru']),'Power_kW':mat['kw'],'Weight_kg':mat['load'],'RackType':k})
        else:attrs.update({'Capacity_kW':mat['cap'][1][0],'Airflow_m3h':mat['air'][1][0],'Placement':'InRow'})
        product(name,'IfcFurniture' if cat=='RACK' else 'IfcUnitaryEquipment','USERDEFINED','Rack' if cat=='RACK' else 'CRAH',(x+u)/2,(y+v)/2,0,u-x,v-y,box['height'],attrs,front=='NORTH')
    for i,(x,y) in enumerate(data['perimeter'],1):product(f'CRAH-{i:02d}','IfcUnitaryEquipment','USERDEFINED','CRAH',x,y,0,*mat['wall'],mat['underside'],{'Capacity_kW':mat['cap'][0][0],'Airflow_m3h':mat['air'][0][0],'Placement':'Perimeter','Front':'NORTH'},True)
    for i,(x,y) in enumerate(data['pdus'],1):product(f'PDU-{i:02d}','IfcElectricDistributionBoard','USERDEFINED','PDU',x,y,0,*mat['pdu'][:3],{'Rating_kVA':mat['pdu'][3],'Row':plan['rows'][i-1]['row']},i%2==0)
    for i,(x,y,layer) in enumerate(data['heads'],1):
        z=ceil-mat['standoff'] if layer=='ceiling' else mat['aisle_z']
        product(f'SP-{i:03d}','IfcFireSuppressionTerminal','SPRINKLER','Sprinkler',x,y,z,40,40,25,{'DeflectorZ_mm':z,'Location':layer})
    for j,(l,r,y,span) in enumerate(data['roofs'],1):
        # Split panels at the first support and form penetrations for other columns.
        cuts=sorted((xx,yy) for xx,yy in plan['columns_mm'] if l<xx<r and abs(yy-y)<span/2)
        panels=[(l,r)] if not cuts else [(l,cuts[0][0]-325),(cuts[0][0]+325,r)]
        for part,(a,b) in enumerate(panels,1):
            if b-a<=0:continue
            product(f'CAC-{j}-R{part}','IfcBuildingElementProxy','USERDEFINED','ContainmentRoof',(a+b)/2,y,mat['underside'],b-a,span,mat['cover'])
            profile=items[-1].Representation.Representations[0].Items[0]
            holes=[]
            for cx,cy in cuts[1:]:
                if not a<cx<b:continue
                dx=cx-(a+b)/2;dy=cy-y
                vertices=[pt(dx+i*325,dy+k*325) for i,k in [(-1,-1),(-1,1),(1,1),(1,-1)]];holes.append(E('IfcPolyline',vertices+vertices[:1]))
            if holes:
                old=profile.SweptArea;profile.SweptArea=E('IfcArbitraryProfileDefWithVoids',ProfileType='AREA',OuterCurve=old.OuterCurve,InnerCurves=holes);m.remove(old)
        for i,x in enumerate((l-mat['door'][0]/2,r+mat['door'][0]/2)):product(f'CAC-{j}-D{i+1}','IfcDoor','DOOR','ContainmentDoor',x,y,0,mat['door'][0],span-200,mat['door'][1])
    for idx,seg in enumerate(data['runs'],1):
        x,y,z,u,v,t=seg['box'];key=seg['service'];cl,pre,kind={'power':('IfcCableCarrierSegment','USERDEFINED','Busway'),'tray':('IfcCableCarrierSegment','CABLETRAYSEGMENT','CableTray'),'water':('IfcPipeSegment','RIGIDSEGMENT','ChilledWater')}[key]
        attrs={'Service':{'water':'CHW','power':'Power','tray':'Telecom'}[key],'Width_mm':seg['size'][0],'Height_mm':seg['size'][1],'Tier':'Underfloor' if z<0 else 'Overhead'}
        if key=='water':attrs.update({'OuterDiameter_mm':mat['pipe'],'Insulation_mm':mat['insulation']})
        product(f'{kind}-{idx:03d}',cl,pre,kind,(x+u)/2,(y+v)/2,z,u-x,v-y,t-z,attrs,cylinder=(mat['pipe']/2+mat['insulation'],int(seg['a'][0]==seg['b'][0])) if key=='water' else None)
    E('IfcRelContainedInSpatialStructure',GlobalId=gid(),RelatedElements=items,RelatingStructure=parent);m.write(str(dest))