"""Search for a screened industrial layout on a rectangular parcel with a central access corridor.

The road uses a straight cross street north of the exclusions. Place hazardous
equipment at the far end, and keep future expansion outside first-stage feeds.
Use conservative rectangular bounds for wetlands and the screening embankment.
"""
import itertools
import math
import re


def standards(brief):
    def number(start,end):
        match=re.search(start+r"\s*([\d.]+)\s*"+end,brief,re.I)
        if not match:raise ValueError("missing site standard "+start)
        return float(match[1].rstrip('.'))
    return dict(setback=number('set back (?:not less than|at least)','m'),
        hazard=number(r'Class H-1[^:\n]*:',r'm to any occupied'),
        coverage=number(r'footprint[^.\n]*?shall not exceed','percent')/100,
        basin=number('surface area of (?:not less than|at least)','percent')/100,
        access=number('hazardous-use structures: within','m'),
        limit=number('shall not exceed',r'dB'),
        max_height=number(r'no structure shall exceed','m in height'),
        overall=number(r'weighted utility quantity[^\n]*?shall not exceed',r'\.'),
        early=number(r'Phase 1 roadway length[^\n]*?shall not exceed',r'\.'))


def envelope(poly):
    x,y=zip(*poly)
    return min(x),min(y),max(x),max(y)


def plan(data):
    site=data['site']
    rules=standards(data['brief_document'])
    left,bottom,right,top=envelope(site['parcel'])
    if not all(x in [left,right] and y in [bottom,top] for x,y in site['parcel']):
        raise ValueError('Non-rectangular parcel')
    if not any(site['parcel'][i][1]==site['parcel'][(i+1)%len(site['parcel'])][1]==bottom
               for i in site['frontage_edge']):raise ValueError('Requires south frontage')
    items=data['program']
    by_type={v['type']:v for v in items}
    halls=sorted((v for v in items if v['type']=='data_hall'),key=lambda h:-h['phase'])
    sub,gen,cool,screen,pond=(by_type[t] for t in (
        'substation','generator_yard','cooling_plant','berm','stormwater_retention'))
    if not halls or len(halls)+5!=len(items):raise ValueError('Unsupported program')
    early=next(h for h in halls if h['phase']==1)
    masks=[]
    for e in site['exclusions']:
        x,y,u,v=envelope(e['polygon'])
        b=e['buffer_m']
        masks.append((x-b,y-b,u+b,v+b))
    entry=next(e['point'] for e in site['utility_entries'] if e['kind']=='power')
    width=site.get('road_width_m',6.5)
    edges=[left]+sorted(x for rect in masks for x in rect[::2] if left<x<right)+[right]
    slots=[(u-x,(x+u)/2) for x,u in zip(edges,edges[1:])
           if u-x>width+1 and not any(a<(x+u)/2<b for a,_,b,_ in masks)]
    _,gate=max(slots)
    low=min(m[1] for m in masks)
    high=max(m[3] for m in masks)
    ymax=top-rules['setback']-.5
    xmax=right-rules['setback']-.5
    program_area=sum(v['min_area_m2'] for v in items if v not in [pond,screen])
    if program_area>rules['coverage']*(right-left)*(top-bottom):raise ValueError('Coverage')
    best=None
    def area(v):return v['min_area_m2']+.2
    def mid(b):return [(b[0]+b[2])/2,(b[1]+b[3])/2]
    for lateral,margin,apron,depth,plant_order in itertools.product(
        [width/2+1,width/2+3,width/2+5],[.5,3,6,10,15],[width/2+2,width/2+4,10],
        [1,.95,.9],[(sub,cool),(cool,sub)]):
        road_y=high+lateral
        pad_y=road_y+apron
        x=left+rules['setback']+margin
        boxes={}
        for item in halls+list(plant_order):
            a=area(item)
            dy=min(ymax-pad_y,math.sqrt(a)*1.35)*depth
            if dy<=0 or max(a/dy**2,dy**2/a)>item.get('aspect_max',3):break
            boxes[item['id']]=[x,pad_y,x+a/dy,pad_y+dy]
            x+=a/dy+2
        if len(boxes)!=len(items)-3:continue
        gy=road_y+rules['access']-1.5
        size=math.sqrt(area(gen))
        gx=xmax-size
        if gx-x+2<rules['hazard']+.5 or gy+size>ymax or gy-pad_y<5:continue
        boxes[gen['id']]=[gx,gy,xmax,gy+size]
        # Continuous L berm across the south and west lines of sight.
        a=gx-10
        b=road_y+width/2+1.5
        c=xmax+2
        d=gy+size+2
        t=min(gy-b-1,8)
        if t<=0 or t*(c-a+d-b-t)<screen['min_area_m2']:continue
        berm=[[a,b],[c,b],[c,b+t],[a+t,b+t],[a+t,d],[a,d]]
        boxes[screen['id']]=[a,b,c,d]
        s=boxes[sub['id']]
        el=mid(s)
        if entry[1]<road_y or entry[0]<el[0]:continue
        networks=[]
        graph={'nodes':[v['id'] for v in items]+['Utility'],'edges':[]}
        def line(pts,phase,kind='road',**attrs):
            name='Link'+str(len(networks)+1)
            networks.append(dict(id=name,type=kind,geom=pts,phase=phase,**attrs))
            return name
        def feed(src,dst,geom,phase,kind):
            via=line(geom,phase,'mv_power')
            graph['edges'].append(dict(u=src,v=dst,type=kind,via=via))
        line([[gate,bottom],[gate,road_y]],1,width_m=width)
        # Serve all permanent installations along the same horizontal street.
        west=min(gate,boxes[early['id']][2]-4)
        line([[gate,road_y],[gx+size/2,road_y]],1,width_m=width)
        if west<gate-.5:line([[gate,road_y],[west,road_y]],1,width_m=width)
        # Keep feeders in the road reservation until the final bus approach.
        lane=min(entry[1],road_y)
        start=[entry] if entry[1]-lane<.5 else [entry,[entry[0],lane]]
        feed('Utility',sub['id'],start+[[el[0],lane],el],1,'utility_feed')
        for h in reversed(halls):
            z=boxes[h['id']]
            if h['phase']==1:
                pts=[el,[z[2]-2,el[1]]]
            else:
                u=z[2]-3
                line([[west,road_y],[u,road_y]],h['phase'],width_m=width)
                west=u
                # Terminate outside the footprints and use the road reserve.
                pts=[[el[0],pad_y-1],[el[0],road_y+1],[u,road_y+1],[u,pad_y-1]]
            feed(sub['id'],h['id'],pts,h['phase'],'power_feed')
        def length(net):
            return sum(math.dist(p,q) for p,q in zip(net['geom'],net['geom'][1:]))
        if any(math.dist(p,q)<.5 for n in networks for p,q in zip(n['geom'],n['geom'][1:])):continue
        def cost(phase):
            return sum(data['objective']['weights']['mv_cable_length' if n['type']=='mv_power' else 'road_length']*length(n)
                       for n in networks if n['phase']<=phase)
        full=cost(max(h['phase'] for h in halls))
        if cost(1)>rules['early'] or full>rules['overall']:continue
        paved=sum(length(n)*width for n in networks if n['type']=='road')
        reserve=max(area(pond),math.ceil((program_area+paved)*rules['basin']*1.12))
        pd=low-bottom-10
        if pd<=0 or left+5+reserve/pd>=gate-width:continue
        boxes[pond['id']]=[left+5,bottom+5,left+5+reserve/pd,low-5]
        buildings=[]
        for item in items:
            key=item['id']
            l,y,r,u=boxes[key]
            footprint=(r-l)*(u-y)
            count=math.ceil(item.get('min_gfa_m2',0)/footprint)
            height=4*max(1,count)
            if item==screen:height=5.25
            if item==pond:height=0
            layout=dict(LayoutId=key,LayoutType=item['type'],Phase=item['phase'])
            if count:layout.update(GrossFloorAreaM2=float(footprint*count))
            poly={'polygon':berm} if item==screen else {'rect':boxes[key]}
            buildings.append(dict(name=key,height=height,levels=count,psets={'DCD_Layout':layout},**poly))
        if any(v['height']>rules['max_height'] for v in buildings):continue
        def screened(point,source):
            # Test intersection with either arm of the berm.
            for box in ([a,b,c,b+t],[a,b,a+t,d]):
                lo,hi=0.,1.
                for i in range(2):
                    delta=source[i]-point[i]
                    if not delta:
                        if not box[i]<=point[i]<=box[i+2]:hi=-1
                        continue
                    uv=[(box[j]-point[i])/delta for j in (i,i+2)]
                    lo,hi=max(lo,min(uv)),min(hi,max(uv))
                if lo<hi:return True
            return False
        def sound(p,phase):
            total=0
            for v,building in zip(items,buildings):
                if 'sound_power_db' not in v or v['phase']>phase:continue
                source=mid(boxes[v['id']])
                dist=math.hypot(math.dist(source,p),building['height']-1.5)
                loss=10 if building['height']<=5.25 and screened(p,source) else 0
                total+=10**((v['sound_power_db']-20*math.log10(dist)-11-loss)/10)
            return 10*math.log10(total)
        points=[v['point'] for v in site['receptors']]
        if any(not screened(p,mid(boxes[gen['id']])) for p in points):continue
        maximum=max(sound(p,99) for p in points)
        if maximum>rules['limit']-.1:continue
        candidate=dict(name=data.get('id','Campus'),buildings=buildings,
                       psets={'DCD_Networks':{'json':dict(networks=networks,graph=graph)}})
        if best is None or full<best[0]:
            best=(full,candidate,cost(1),maximum)
    if not best:raise ValueError('No screened layout fits the selected corridor')
    print('Site costs, peak dBA',round(best[2],2),round(best[0],2),round(best[3],2),flush=True)
    return best[1]
