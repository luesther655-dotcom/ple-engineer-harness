"""Coordinate parallel equipment rows from a cabinet schedule and dimension chains."""
import json
import math
import re
from itertools import accumulate, product

import bimkit


SCHEDULE="""Transcribe the equipment schedule as one JSON object in mm. No prose or calculations.
{"widths":{"TYPE":width,...},"rows":[["row label",rack count,"first tile",depth,height,"North or South","bay sequence","PDU tile"],...],
"perimeter":["tile address",...],"cooler":[width,depth,height],"inline_width":number,"pdu":[width,depth,height]}
Use the full west-to-east bay sequence verbatim including every omitted bay, every leading count,
every in-row cooler, spare, cross aisle and distributor cabinet. Separate terms with spaces.
Use CU for one cooling unit, CA for a cross aisle, SP for one spare and e.g. 2-600 for two empty
600 mm bays. Do not include row numbers or rack tags in the sequence. Preserve type codes and
the leading counts e.g. 2N3 means two N3 units. Perimeter is the list of perimeter CRAH tiles.
The cooler size is for a perimeter unit. Rows ordered from south to north. No ellipses."""

LAYOUT="""Transcribe the dimensioned architectural plan, schedule and section. Give only JSON, all mm.
{"room":[overall east-west,overall north-south],"cutout":[width of missing NE corner,height of missing NE corner],
"tile":tile pitch,"row_chain":[south wall to first row centre,first to second centre,second to third,...],
"row_length":longest row overall length including gaps,
"grid_x":[west wall to first structural column,spacing to next,spacing to next,...],
"grid_y":[south wall to first structural column,spacing to next,...],"column":column width,
"soffit":ceiling height,"void":positive distance down to top of structural slab,"panel":floor thickness,
"clear":headroom,"standoff":sprinkler clearance,"drop":ceiling to deflector,"low_head":in-aisle head elevation,
"roofs":[["lower row label","upper row label",roof width,thickness,underside elevation,door thickness],...]}
Give incremental chain dimensions for centres, not absolute coordinates. Do not include the
last distance to the far wall. Include all axes even in a partial bay. Use [0,0] for no cutout.
Read dimension strings, not estimates. Rows ordered south to north. Use plain numbers."""

NETWORK="""Read the services drawings. Transcribe ONLY a JSON object. Dimensions in mm.
{"tray":[outside width,height],"bus":[width,height],"pipe":insulated outside diameter over jacket,
"water_entry":dimension of water entry north of SW corner on west wall,
"power_entry":dimension of shared electrical and telecom entry north of SW corner on west wall,
"spacing":required tray to busway separation,
"heads":[first x,first y,x pitch,y pitch],"ceiling_count":count,"aisle_count":count,
"reach":max cross-row service distance,"coverage":required fraction of row length served (0 to 1)}
Read head pitch from dimension chains, counts from notes. Use finished jacket diameter, not DN.
Do not output formulas, lists of individual coordinates, units, or commentary."""


def tile_x(address, pitch):
    n=0
    for c in re.match('[A-Z]+',address.upper()).group():
        n=26*n+ord(c)-64
    return (n-1)*pitch


def bays(sequence,widths,inline):
    out=[]
    for word in re.split(r'[\s,·;•]+',sequence.strip().upper()):
        if not word:continue
        m=re.fullmatch(r'(\d*)([A-Z]+\d*|[-–—−]\d+)',word)
        if not m:raise ValueError('Invalid schedule term '+word)
        count,code=m.groups()
        n=int(count or 1)
        if n>120:raise ValueError('Invalid count '+word)
        if code in widths:w=widths[code]
        elif code=='CA':w=0
        elif code in ('CU','SP'):w=inline
        else:w=int(code[1:])
        out.extend([(code,w)]*n)
    return out


def parse(s):
    if not 1<=len(s['rows'])<=60:raise ValueError('Unsupported row count')
    rows=[]
    for tag,count,first,d,h,facing,seq,pdu in s['rows']:
        line=bays(seq,s['widths'],s['inline_width'])
        actual=sum(c in s['widths'] for c,w in line)
        if count!=actual:raise ValueError(f'{tag}: {actual} racks from sequence, expected {count}')
        if len(line)>300:raise ValueError('Row too long')
        rows.append((tag,tile_x(first,s['tile']),d,h,facing,line,tile_x(pdu,s['tile'])))
    return rows


def corridors(rows,obstacles,width,reach):
    """Interval covering on a transverse axis with column exclusion zones."""
    pending=sorted(rows)
    while pending:
        lo,hi=pending[0][0]-reach,pending[0][0]+reach
        def options(start,end):
            intervals=[(start,end)]
            for y,r in obstacles:
                d=r+width/2+20
                intervals=[(l,h) for a,b in intervals for l,h in
                           [(a,min(b,y-d)),(max(a,y+d),b)] if l<=h]
            return intervals
        chosen=None
        for i,(y,_) in enumerate(pending):
            lo=max(lo,y-reach,width/2+10)
            if lo>hi:break
            free=options(lo,hi)
            if not free:break
            mid=(pending[0][0]+y)/2
            center=min((max(a,min(b,mid)) for a,b in free),key=lambda z:abs(mid-z))
            chosen=(i+1,center)
        if not chosen:raise ValueError('No clear longitudinal corridor')
        count,center=chosen
        yield center,max(end for _,end in pending[:count])
        pending=pending[count:]


def notch(rect,openings):
    """Return disjoint rectangular pieces around vertical penetrations."""
    pieces=[rect]
    for l,b,r,t in openings:
        updated=[]
        for x,y,u,v in pieces:
            if r<=x or t<=y or l>=u or b>=v:
                updated.append((x,y,u,v))
                continue
            if x<l:updated.append((x,y,l,v))
            if r<u:updated.append((r,y,u,v))
            if y<b:updated.append((max(x,l),y,min(u,r),b))
            if t<v:updated.append((max(x,l),t,min(u,r),v))
        pieces=updated
    return pieces


def assemble(s):
    rows=parse(s)
    W,H=s['room']
    cx,cy=s['cutout']
    pitch=s['tile']
    col=s['column']
    Z=s['soffit']
    X=list(accumulate(s['grid_x']))
    Y=list(accumulate(s['grid_y']))
    centers=list(accumulate(s['row_chain']))
    if len(centers)<len(rows):raise ValueError('Missing south-to-north pitch dimensions')
    spec={'parts':[]}
    def solid(kind,pre,obj,name,x,y,z,w,d,h,angle=0,**props):
        if min(w,d,h)<=0:raise ValueError('Nonpositive dimension '+name)
        spec['parts'].append(dict(kind='Ifc'+kind,pre=pre,obj=obj,name=name,center=[x,y,z+h/2],
            angle=angle,size=[w,d,h],psets={'Pset_DCM_'+obj:props} if props else {}))
    def inside(x,y):
        return 0<x<W and 0<y<H and (x<W-cx or y<H-cy)
    columns=[(x,y) for x,y in product(X,Y) if inside(x,y)]
    for i,(x,y) in enumerate(columns):
        solid('Column','COLUMN','Column',f'Column-{i+1}',x,y,0,col,col,Z)
    panel=s['panel']
    def floor(y,w,d):
        solid('Covering','FLOORING','AccessFloor','AccessFloor-'+str(y),w/2,y+d/2,-panel,w,d,panel)
    floor(0,W,H-cy)
    if cy:floor(H-cy,W-cx,cy)
    def suffix(line):
        return sum(w for c,w in line[line.index(('CA',0))+1:]) if ('CA',0) in line else 0
    east=max(r[1] for r in rows)+s['row_length']-max(suffix(r[5]) for r in rows)
    rack_rows={}
    goals=[]
    water=[]
    for i,(tag,x,d,h,face,line,pdu) in enumerate(rows):
        y=centers[i]
        north=face.upper().startswith('N')
        angle=180 if north else 0
        start=x
        r=c=0
        spans=[]
        a=x
        for code,w in line:
            if code=='CA':
                spans.append((a,x))
                if east<=x:raise ValueError('Cross aisle width inconsistent with row length')
                a=x=east
                continue
            if code in s['widths']:
                r+=1
                solid('Furniture','USERDEFINED','Rack',f'RACK-{tag}{r:02}',x+w/2,y,0,w,d,h,angle,
                      Row=tag,Facing=face,CabinetType=code)
            elif code=='CU':
                c+=1
                solid('UnitaryEquipment','AIRHANDLER','CRAH',f'CRAH-{tag}{c:02}',x+w/2,y,0,w,d,h,angle,
                      Row=tag,Facing=face,Placement='InRow')
                water.append((y,x+w/2))
            x+=w
        spans.append((a,x))
        rack_rows[tag]=(y,d,spans)
        goals.append((y,start+(x-start)*min(1,s['coverage']+.10)))
        pw,pd,ph=s['pdu']
        solid('ElectricDistributionBoard','DISTRIBUTIONBOARD','PDU',f'PDU-{i+1:02}',pdu+pw/2,
              y+(1 if north else -1)*(d-pd)/2,0,pw,pd,ph,angle,Row=tag,Facing=face)
    w,d,h=s['cooler']
    for i,t in enumerate(s['perimeter']):
        x=tile_x(t,pitch)+w/2
        y=(int(re.search(r'\d+',t).group())-1)*pitch+d/2
        water.append((y,x))
        solid('UnitaryEquipment','AIRHANDLER','CRAH',f'CRAH-{i+1:02}',x,y,0,w,d,h,180,
              Placement='Perimeter',Facing='North')
    def head(x,y,z,location):
        solid('FireSuppressionTerminal','SPRINKLER','Sprinkler',f'Head-{len(spec["parts"])}',
              x,y,z,30,30,min(20,s['drop']),Location=location,DeflectorHeight=float(z))
    fx,fy,dx,dy=s['heads']
    if min(dx,dy)<=0 or W*H/(dx*dy)>1200:raise ValueError('Check grid pitch')
    for i,j in product(range(math.ceil(W/dx)),range(math.ceil(H/dy))):
        x,y=fx+i*dx,fy+j*dy
        if not inside(x,y):continue
        for u,v in columns:
            if max(abs(x-u),abs(y-v))<col/2+40:
                x=u+math.copysign(col/2+60,x-u)
        head(x,y,Z-s['drop'],'Ceiling')
    panels=[]
    radius=col/2+5
    openings=[(x-radius,y-radius,x+radius,y+radius) for x,y in columns]
    for low,high,w,t,z,thick in s['roofs']:
        south,sd,left=rack_rows[low]
        north,nd,right=rack_rows[high]
        aisle=north-nd/2-south-sd/2
        y=south+sd/2+aisle/2
        for (a,b),(l,r) in zip(left,right):
            a,b=max(a,l),min(b,r)
            label=f'{low}{high}-{a}'
            for j,(x1,y1,x2,y2) in enumerate(notch((a,y-w/2,b,y+w/2),openings)):
                solid('Covering','CEILING','ContainmentRoof',f'Roof-{label}-{j}',
                      (x1+x2)/2,(y1+y2)/2,z,x2-x1,y2-y1,t)
            for k,x in enumerate([a+thick/2,b-thick/2]):
                solid('Plate','USERDEFINED','ContainmentDoor',f'Door-{label}-{k}',x,y,0,thick,aisle,z)
            panels.append((a,b,y))
    for i,(a,b,y) in enumerate(panels):
        n=(s['aisle_count']+len(panels)-1-i)//len(panels)
        for j in range(n):
            x=a+(j+.5)*(b-a)/n
            for u,v in columns:
                if max(abs(x-u),abs(y-v))<radius+35:
                    x=u+math.copysign(radius+60,x-u)
            head(x,y,s['low_head'],'InAisle')
    # Stack the three networks vertically. If the floor cavity is shallow, lift
    # the power network above the occupied zone and keep water below the floor.
    tw,th=s['tray']
    bw,bh=s['bus']
    od=s['pipe']
    tray_z=-panel-25-th/2
    pipe_z=tray_z-th/2-20-od/2
    bus_z=min(tray_z-th/2-s['spacing']-10,pipe_z-od/2-20)-bh/2
    if Z-s['drop']-s['standoff']-s['clear']>=bh+od+80:
        bus_z=s['clear']+bh/2+15
        pipe_z=bus_z+bh/2+40+od/2
    if bus_z-bh/2<10-s['void']:bus_z=s['clear']+bh/2+10
    if pipe_z-od/2<10-s['void']:raise ValueError('Insufficient plenum depth')
    networks=[('CableCarrierSegment','CABLETRAYSEGMENT','CableTray',tw,th,tray_z,s['power_entry'],goals),
              ('CableSegment','BUSBARSEGMENT','Busway',bw,bh,bus_z,s['power_entry'],goals),
              ('PipeSegment','RIGIDSEGMENT','CHW',od,None,pipe_z,s['water_entry'],goals+water)]
    for kind,pre,service,w,h,z,entry,targets in networks:
        # A paired header covers opposing rows within their specified reach.
        spine=min(row[1] for row in rows)-w/2-50
        margin=min(220,.1*s['reach'])
        branches=list(corridors(targets,[(y,col/2+100) for y in Y],w,s['reach']-margin))
        def run(role,x,y,u,v):
            if (x,y)==(u,v):return
            spec['parts'].append(dict(kind='Ifc'+kind,name=f'{service}-{role}',system=service,
                pre=pre,obj=service,width=w,height=h,path=[[x,y,z],[u,v,z]],
                psets={'Pset_DCM_Pathway':{'Service':service,'Elevation':float(z),'Width':float(w)}}))
        levels=[entry]+[y for y,_ in branches]
        run('Trunk',spine,min(levels)-w/2,spine,max(levels)+w/2)
        run('Entry',0,entry,spine,entry)
        for i,(y,end) in enumerate(branches):
            run('Header'+str(i+1),spine,y,end,y)
    return spec


async def from_drawings(task,parts,ask):
    """Separate short, checkable takeoffs from algorithmic IFC generation."""
    data={}
    for sheets,query in [(('A-601',),SCHEDULE),(('A-101','A-301','A-602'),LAYOUT),
                         (('E-','M-','F-'),NETWORK)]:
        subset=[]
        for j in range(0,len(parts),2):
            if any(t in parts[j]['text'].upper() for t in sheets):
                subset.extend(parts[j:j+2])
        issue=''
        for attempt in range(2):
            raw=await ask('Transcribe engineering drawings. Return only strict compact JSON, no markdown.',
                [{'type':'text','text':task+'\n'+query+issue}]+(subset or parts))
            try:
                partial=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
                if query==SCHEDULE:parse(dict(partial,tile=1))
                if query==LAYOUT and len(partial['row_chain'])<len(data['rows']):
                    raise ValueError('Row chain needs as many dimensions as rows')
                data.update(partial)
                break
            except (TypeError,ValueError,KeyError,IndexError) as e:
                issue='\nRecheck and retranscribe. '+str(e)[:200]+'\nPrevious: '+raw[:1900]
        else:raise ValueError('Could not read '+sheets[0]+issue[:100])
    best=None
    feedback=''
    for attempt in range(3):
        try:
            spec=assemble(data)
            report=bimkit.make_scene(spec,bimkit.Inspection()).report()
            print('Row coordination',report['networks'],report['clashes'],len(report['disconnected']),
                  report['examples'][:4],flush=True)
            if best is None or report['clashes']<best[0]:
                best=(report['clashes'],spec)
            if not report['clashes']:break
            feedback=json.dumps(report['examples'][:10])
        except (KeyError,IndexError,TypeError,ValueError,AttributeError,ZeroDivisionError) as e:
            feedback=str(e)[:300]
        if attempt==2:break
        prompt=('Check this takeoff against the drawings and correct the misread fields. '
                'Return only a JSON object with changed top-level keys. Preserve the schema. '
                'For rows supply the full corrected list. Issues: '+feedback+'\n'+json.dumps(data))
        raw=await ask('Review the dimension chains and equipment schedule. Reply in JSON.',
                       [{'type':'text','text':prompt}]+parts)
        try:data.update(json.loads(raw[raw.index('{'):raw.rindex('}')+1]))
        except (ValueError,TypeError):break
    if best is None:raise ValueError(feedback)
    return best[1]
