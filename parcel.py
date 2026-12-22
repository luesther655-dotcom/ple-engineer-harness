"""IFC4 swept-solid site massing with metric world coordinates."""
import json
import math
import base64
import uuid


def measure(spec):
    """A cost-free preflight for box clearances and network connections."""
    import math
    from itertools import combinations
    boxes={}
    dimensions={}
    for obj in spec['buildings']:
        if 'rect' in obj:
            x,y,r,t=map(float,obj['rect'])
        else:
            xs,ys=zip(*obj['polygon'])
            x,y,r,t=min(xs),min(ys),max(xs),max(ys)
        label=obj['name']
        if label in boxes:raise ValueError('duplicate building name: '+label)
        boxes[label]=(x,y,r,t)
        dimensions[label]=[round((r-x)*(t-y),3),round(max(r-x,t-y)/min(r-x,t-y),3)]
    def gap(first,second):
        l,d,r,u=first
        x,y,X,Y=second
        return math.hypot(max(x-r,l-X,0),max(y-u,d-Y,0))
    def overlap(a,b):
        return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])
    gaps={}
    errors=[]
    for a,b in combinations(boxes,2):
        gaps[a+' to '+b]=round(gap(boxes[a],boxes[b]),2)
        if overlap(boxes[a],boxes[b]):errors.append((a,b))
    lengths={}
    clearances={}
    def paths(data):
        if isinstance(data,dict):
            for key,value in data.items():
                if isinstance(value,list) and len(value)>1 and all(
                    isinstance(p,list) and len(p)==2 and all(isinstance(x,(int,float)) for x in p) for p in value):
                    yield str(data.get('id',key)),value,data
                else:
                    yield from paths(value)
        elif isinstance(data,list):
            for node in data:yield from paths(node)
    for name,points,props in paths(spec.get('psets',{})):
        typ=str(props.get('type',''))
        lengths[name]=round(sum(math.dist(a,b) for a,b in zip(points,points[1:])),2)
        for a,b in zip(points,points[1:]):
            if a[0]!=b[0] and a[1]!=b[1]:continue
            x,y=map(min,zip(a,b))
            X,Y=map(max,zip(a,b))
            for key,rect in boxes.items():
                dist=gap(rect,(x,y,X,Y))
                table=clearances.setdefault(name,{})
                table[key]=round(min(table.get(key,1e9),dist),3)
                if 'road' in typ.lower() and (overlap(rect,(x,y,X,Y)) or dist<float(props.get('width_m',0))/2):
                    errors.append((key,name))
    return dict(box_area_aspect=dimensions,separation=gaps,path_length=lengths,
                distance_to_axis_aligned_segments=clearances,possible_clashes=errors)


def build(site):
    steps=[]
    def emit(kind, *args):
        steps.append('#%d=%s(%s);'%(len(steps)+1,kind.upper(),','.join(args)))
        return '#%d'%len(steps)
    def txt(s):
        raw=str(s).replace("'","''")
        return "'"+''.join(c if 32<=ord(c)<127 and c!='\\' else '\\X2\\'+c.encode('utf-16-be').hex().upper()+'\\X0\\' for c in raw)+"'"
    def uid():
        data=uuid.uuid5(uuid.NAMESPACE_URL,'IfcSite-'+str(len(steps))).bytes
        return txt(base64.b64encode(b'\0\0'+data).decode()[2:].translate(
            str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/',
                          '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$')))
    def num(x):
        assert math.isfinite(float(x))
        return ('%.7f'%float(x)).rstrip('0')
    def seq(items):
        return '('+','.join(items)+')'
    def xyz(*values):
        return seq(map(num,values))
    def axes(z):
        return emit('IfcAxis2Placement3D',emit('IfcCartesianPoint',xyz(0,0,z)),'$','$')
    def attach(target,sets):
        for title,props in sets.items():
            values=[]
            for key,value in props.items():
                if isinstance(value,(list,dict)):
                    value=json.dumps(value,separators=(',',':'),ensure_ascii=True)
                if type(value)==int:typed='IFCINTEGER(%d)'%value
                elif type(value)==float:typed='IFCREAL('+num(value)+')'
                elif type(value)==bool:typed='IFCBOOLEAN('+('.T.' if value else '.F.')+')'
                else:typed='IFCTEXT('+txt(value)+')'
                values.append(emit('IfcPropertySingleValue',txt(key),'$',typed,'$'))
            if values:
                ps=emit('IfcPropertySet',uid(),'$',txt(title),'$',seq(values))
                emit('IfcRelDefinesByProperties',uid(),'$','$','$',seq([target]),ps)
    def link(parent,children):
        if children:emit('IfcRelAggregates',uid(),'$','$','$',parent,seq(children))
    world=axes(0)
    place=emit('IfcLocalPlacement','$',world)
    context=emit('IfcGeometricRepresentationContext','$',txt('Model'),'3','0.00001',world,'$')
    units=emit('IfcUnitAssignment',seq([emit('IfcSIUnit','*','.LENGTHUNIT.','$','.METRE.')]))
    project=emit('IfcProject',uid(),'$',txt('Massing'),'$','$','$','$',seq([context]),units)
    root=emit('IfcSite',uid(),'$',txt(site.get('name','Site')),'$','$',place,'$','$','.ELEMENT.','$','$','$','$','$')
    link(project,[root])
    attach(root,site.get('psets',{}))
    zaxis=emit('IfcDirection',xyz(0,0,1))
    objects=[]
    for item in site['buildings']:
        if 'rect' in item:
            l,b,r,t=map(float,item['rect'])
            assert r>l and t>b
            vertices=[(l,b),(r,b),(r,t),(l,t)]
        else:
            vertices=item['polygon']
            if vertices[-1]==vertices[0]:vertices=vertices[:-1]
        assert len(vertices)>=3
        points=[emit('IfcCartesianPoint',xyz(x,y)) for x,y in vertices]
        line=emit('IfcPolyline',seq(points+[points[0]]))
        profile=emit('IfcArbitraryClosedProfileDef','.AREA.','$',line)
        z=float(item.get('base',0))
        height=float(item['height'])
        if height==0:
            z,height=-.25,.25
        assert height>0
        solid=emit('IfcExtrudedAreaSolid',profile,axes(z),zaxis,num(height))
        shape=emit('IfcShapeRepresentation',context,txt('Body'),txt('SweptSolid'),seq([solid]))
        body=emit('IfcProductDefinitionShape','$','$',seq([shape]))
        obj=emit('IfcBuilding',uid(),'$',txt(item['name']),'$','$',place,body,'$','.ELEMENT.','$','$','$')
        objects.append(obj)
        levels=item.get('levels',[])
        if isinstance(levels,int):
            levels=[z+i*height/levels for i in range(levels)]
        link(obj,[emit('IfcBuildingStorey',uid(),'$',txt('Level '+str(i+1)),'$','$',place,'$','$','.ELEMENT.',num(e))
                  for i,e in enumerate(levels)])
        attach(obj,item.get('psets',{}))
    assert objects
    link(root,objects)
    header="""ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('site.ifc','2026-01-01T00:00:00',('Designer'),('Design'),'Python','Site','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
    return header+'\n'.join(steps)+'\nENDSEC;\nEND-ISO-10303-21;\n'
