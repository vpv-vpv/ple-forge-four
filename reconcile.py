"""Reconcile a ruled schedule against independently detected plan symbols, with provenance. Millimetres."""
from vision import *
import statistics as st

def majority(xs):
    votes=Counter(xs);value,count=votes.most_common(1)[0]
    if count*2<=len(xs):raise ValueError('ambiguous readings: '+repr(votes))
    return value

def table_values(im,block,col):
    xs,ys=block;out=[]
    for a,b in zip(ys[1:],ys[2:]):
        box=(xs[col]+2,a+2,xs[col+1]-1,b-1);crop=im.crop(box)
        readings=[re.findall(r'\d+(?:\.\d+)?',ocr(crop,s,7)) for s in [3,4,5]]
        out.append(list(map(float,majority([tuple(v) for v in readings]))))
    return out

def symbols(plans,key):return [o['mm'] for p in plans.values() for o in p['symbols'] if o['symbol']==key]

def parse(folder,dest,insulation):
    results=json.loads((dest/'readings.json').read_text());plans=results['plans'];schedule=results['schedule'];rows=schedule['rows']
    dims=majority([tuple(v['size_mm']) for v in plans.values()]);assert all(tuple(p['size_mm'])==dims for p in plans.values())
    im=Image.open(folder/'construction.png').convert('L');blocks=parts(im);cont=table_values(im,blocks[0],3);services=table_values(im,blocks[1],3);limits=table_values(im,blocks[2],1)
    assert len(limits)==6
    _,slab,deck,ceiling,headroom,stand=[r[0] for r in limits];tray,bus,pipe=services;pipe_od=pipe[0]+2*insulation
    mat=dict(tile=results['tile'],aisle_z=results['head'],standoff=results['stand'],ceiling=ceiling,slab=slab,deck=deck,insulation=insulation,pipe=pipe[0],door=table_values(im,blocks[0],7)[0],cover=table_values(im,blocks[0],4)[0][0],underside=table_values(im,blocks[0],5)[0][0])
    zones={'underfloor':[-slab,-deck-20],'overhead':[headroom,ceiling-results['stand']-stand]}
    section={'tray':tray,'power':bus,'water':[pipe_od,pipe_od]};entries={}
    for sheet in ['cooling','power']:
        im=Image.open(folder/(sheet+'.png'));l,t,r,b=plans[sheet]['border'];proj=im.convert('L').crop((l-52,t,l-21,b)).rotate(270,expand=True);values=[ocr(proj,n,11,'0123456789').split() for n in [3,4,5]]
        yy=majority([int(word[0]) for word in values if word]);R,G,B=np.array(im.convert('RGB'),int).transpose(2,0,1);marks=[(x+a/2,y+c/2) for x,y,a,c,n in components((R>230)&(G>205)&(B<205)&(R-G<33)) if abs(x-l)<20 and n>100];assert len(marks)==1
        assert abs((b-marks[0][1])*dims[1]/(b-t)-yy)<90;entries[sheet]=[0,yy]
    im=Image.open(folder/'racks.png').convert('L');sch,cw,elect=parts(im)[:3];cq=[int(majority(q)) for q in columns(im,*cw,2,'0123456789')];per=symbols(plans,'perimeter_cooling');cool=symbols(plans,'row_cooling');pdus=symbols(plans,'power_unit');assert cq[0]==len(per) and sum(cq[1:])==len(cool) and len(pdus)==len(rows)
    assert schedule['quantity']==schedule['sequence_verified'] and schedule['tags_consistent']==len(rows)
    # Architectural dimensions: tile, regular/distributor widths, opening pitches and first centreline.
    narrow,wide=sorted(set(v[0] for v in table_values(im,elect,11)));tile=results['tile'];depths=table_values(im,cw,4)
    mat.update(ru=table_values(im,sch,7)[0][0],load=table_values(im,sch,11)[0][0],kw=table_values(im,sch,10)[0][0],pdu=table_values(im,elect,3)[0]+table_values(im,elect,4)[0]+table_values(im,elect,5)[0],wall=depths[0],cap=table_values(im,cw,6),air=table_values(im,cw,7))
    widths={'C1':narrow,'C2':narrow,'N1':wide,'N2':wide,'CU':depths[1][0],'SP':tile,'VOID':tile};y=round(min(yp for x,yp in cool)/tile)*tile;groups=[];east_values=[];left_values=[]
    for i,row in enumerate(rows):
        if i:y+=(row['depth_mm']+rows[i-1]['depth_mm'])/2+(cont[(i//2)-1][0]-200 if row['faces']=='SOUTH' else results['hot'])
        symbols_in_row=sorted(x for x,yp in cool if abs(yp-y)<100);assert symbols_in_row
        bays=row['bays'];cut=bays.index('CA');left,right=bays[:cut],bays[cut+1:];heads=[]
        for half in [left,right]:
            xx=0;cols=[]
            for c in half:
                if c=='CU':cols.append(xx+widths[c]/2)
                xx+=widths[c]
            heads.append(cols)
        assert sum(map(len,heads))==len(symbols_in_row)
        left_values.extend(x-a for x,a in zip(symbols_in_row,heads[0]));east_values.extend(x-a for x,a in zip(symbols_in_row[len(heads[0]):],heads[1]));groups.append((left,right,y,symbols_in_row))
    start=tile*round(st.median(left_values)/tile);east=tile*round(st.median(east_values)/tile);assert max(abs(x-east) for x in east_values)<80 and max(abs(x-start) for x in left_values)<80
    colgroups=[]
    for sheet,p in plans.items():colgroups.append(sorted([o['mm'] for o in p['symbols'] if o['symbol']=='column'],key=lambda pt:(round(pt[1]/300),pt[0])))
    assert len(set(map(len,colgroups)))==1
    columns_mm=[]
    for peers in zip(*colgroups):
        point=[round(st.median(v)/150)*150 for v in zip(*peers)];assert max(math.dist(point,p) for p in peers)<95
        columns_mm.append(point)
    layout=[];row_bounds=[];issues=[]
    for i,(row,(left,right,y,sym)) in enumerate(zip(rows,groups)):
        box_count=0;cu=[];span=[]
        for origin,chunk in [(start,left),(east,right)]:
            x=origin
            for kind in chunk:
                w=widths[kind]
                if kind not in ('VOID','SP'):
                    dep=row['depth_mm'];xy=[x,y-dep/2,x+w,y+dep/2]
                    if kind=='CU':cu.append(x+w/2)
                    else:box_count+=1
                    for cx,cy in columns_mm:
                        if min(x+w,cx+300)-max(x,cx-300)>2 and min(xy[3],cy+300)-max(xy[1],cy-300)>2:issues.append(f'{row["row"]} at {x} vs column {cx}/{cy}')
                    layout.append(dict(kind=kind,row=row['row'],bounds=xy,facing=row['faces'],height=row['height_mm']))
                x+=w
            span.append([origin,x])
        assert row['qty']==box_count;row_bounds.append(dict(row=row['row'],center_mm=y,spans=span,quantity=box_count,cooling_x=cu,max_discrepancy_mm=max(abs(a-b) for a,b in zip(cu,sym))))
    summary=dict(material=mat,room_mm=dims,columns_mm=columns_mm,entry_mm=entries,cabinet_count=schedule['quantity'],row_coolers=len(cool),wall_coolers=len(per),power_units=len(pdus),ceiling_heads=len(symbols(plans,'ceiling')),aisle_heads=len(symbols(plans,'in_aisle')),column_overlap_flags=issues,vertical_bands_mm=zones,sections_mm=section,cross_aisle_east_mm=east,rows=row_bounds,containment_widths_mm=cont)
    (dest/'layout.json').write_text(json.dumps(layout,indent=2));(dest/'summary.json').write_text(json.dumps(summary,indent=2))
