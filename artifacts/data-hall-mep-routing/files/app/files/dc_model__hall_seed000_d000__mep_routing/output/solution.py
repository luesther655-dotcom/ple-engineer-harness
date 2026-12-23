"""Deterministic axis-aligned IFC4 primitives. Spatial inputs are in millimetres."""
import sys
import uuid
import math
import itertools
from collections import Counter, defaultdict


class Scene:
    def __init__(self, name='Project'):
        import ifcopenshell
        import ifcopenshell.guid
        self.guid=ifcopenshell.guid
        self.model=ifcopenshell.file(schema='IFC4')
        self.items=[]
        self.bounds=[]
        self.counter=0
        self.schema=ifcopenshell.ifcopenshell_wrapper.schema_by_name("IFC4")
        create=self.model.create_entity
        self.world=self.place((0,0,0))
        self.context=create('IfcGeometricRepresentationContext',ContextType='Model',
                            CoordinateSpaceDimension=3,Precision=1e-5,WorldCoordinateSystem=self.world)
        unit=create('IfcSIUnit',UnitType='LENGTHUNIT',Prefix='MILLI',Name='METRE')
        self.project=self.root('IfcProject',Name=name,RepresentationContexts=[self.context],
                               UnitsInContext=create('IfcUnitAssignment',Units=[unit]))
        parent=self.project
        for kind in ['IfcSite','IfcBuilding','IfcBuildingStorey']:
            node=self.root(kind,Name=kind[3:],CompositionType='ELEMENT',
                           ObjectPlacement=create('IfcLocalPlacement',RelativePlacement=self.world))
            self.root('IfcRelAggregates',RelatingObject=parent,RelatedObjects=[node])
            parent=node
        self.storey=parent
        self.storey.Elevation=0.0

    def root(self,kind,**attributes):
        self.counter+=1
        gid=self.guid.compress(uuid.uuid5(uuid.NAMESPACE_OID,kind+str(self.counter)).hex)
        return self.model.create_entity(kind,GlobalId=gid,**attributes)

    def place(self,xyz,axis=(0,0,1),ref=(1,0,0)):
        f=self.model
        return f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(tuple(map(float,xyz))),
               f.createIfcDirection(tuple(map(float,axis))),f.createIfcDirection(tuple(map(float,ref))))

    def attach(self,item,title,values):
        create=self.model.create_entity
        props=[]
        for key,val in values.items():
            if isinstance(val,tuple):
                t,val=val
            else:
                t={int:'IfcInteger',float:'IfcReal',bool:'IfcBoolean'}.get(type(val),'IfcLabel')
            if t in ('IfcText','IfcLabel','IfcIdentifier'):val=str(val)
            props.append(create('IfcPropertySingleValue',Name=key,NominalValue=create(t,val)))
        if props:
            self.root('IfcRelDefinesByProperties',RelatedObjects=[item],
                      RelatingPropertyDefinition=self.root('IfcPropertySet',Name=title,HasProperties=props))

    def classify(self,kind,pre,obj):
        """Resolve IFC enumeration labels and preserve custom type names on the object."""
        try:
            entity=self.schema.declaration_by_name(kind)
            if entity.is_abstract() or 'Representation' not in {v.name() for v in entity.all_attributes()}:
                raise ValueError(kind)
        except (ValueError,RuntimeError,AttributeError):
            alias=str(kind).removeprefix('Ifc').upper()
            for candidate in ('IfcCableSegment','IfcPipeSegment','IfcDuctSegment','IfcCableCarrierSegment',
                              'IfcFlowMeter','IfcFurniture','IfcElectricDistributionBoard','IfcSanitaryTerminal'):
                decl=self.schema.declaration_by_name(candidate)
                enum=next((a for a in decl.all_attributes() if a.name()=='PredefinedType'),None)
                if enum and alias in enum.type_of_attribute().declared_type().enumeration_items():
                    return candidate,alias,obj
            return 'IfcBuildingElementProxy','USERDEFINED',obj or kind
        attr=next((a for a in entity.all_attributes() if a.name()=='PredefinedType'),None)
        if not attr:
            return kind,None,obj or pre
        if pre:
            options=attr.type_of_attribute().declared_type().enumeration_items()
            pre=str(pre).strip('. ').upper()
            if pre not in options:
                obj=obj or pre
                pre='USERDEFINED' if 'USERDEFINED' in options else 'NOTDEFINED'
        return kind,pre,obj

    def box(self,kind,name,center,size,angle=0,pre=None,obj=None,psets=None,axis='z',round_section=False):
        # Extrusion uses the local Z direction. Right-angle plan rotations preserve the centre.
        f=self.model
        dx,dy,dz=map(float,size)
        assert min(dx,dy,dz)>0,(name,size)
        u,v,w,normal,ref={'z':(dx,dy,dz,(0,0,1),(1,0,0)),
                          'x':(dy,dz,dx,(1,0,0),(0,1,0)),
                          'y':(dz,dx,dy,(0,1,0),(0,0,1))}[axis]
        if round_section:
            assert abs(u-v)<1e-5,(name,size)
            profile=f.create_entity('IfcCircleProfileDef',ProfileType='AREA',Radius=u/2)
        else:
            profile=f.create_entity('IfcRectangleProfileDef',ProfileType='AREA',XDim=u,YDim=v)
        local=self.place([-a*w/2 for a in normal],normal,ref)
        solid=f.createIfcExtrudedAreaSolid(profile,local,f.createIfcDirection((0.,0.,1.)),w)
        rep=f.createIfcShapeRepresentation(self.context,'Body','SweptSolid',[solid])
        a=math.radians(angle)
        c,s=math.cos(a),math.sin(a)
        pl=self.place(center,ref=(c,s,0))
        args=dict(Name=str(name),ObjectPlacement=f.createIfcLocalPlacement(None,pl),
                  Representation=f.create_entity('IfcProductDefinitionShape',Representations=[rep]))
        kind,pre,obj=self.classify(kind,pre,obj)
        if pre is not None:args['PredefinedType']=pre
        if obj or pre=='USERDEFINED':args['ObjectType']=obj or str(name)
        item=self.root(kind,**args)
        for title,values in (psets or {}).items():
            self.attach(item,title,values)
        self.items.append(item)
        span=[abs(c)*dx+abs(s)*dy,abs(s)*dx+abs(c)*dy,dz]
        self.bounds.append((str(name),tuple((x-r/2,x+r/2) for x,r in zip(center,span))))
        return item

    def run(self,kind,name,a,b,width,height=None,**opts):
        axes=[i for i in range(3) if abs(a[i]-b[i])>1e-5]
        assert len(axes)==1,(name,a,b)
        i=axes[0]
        size=[width,width,height if height is not None else width]
        size[i]=abs(a[i]-b[i])
        return self.box(kind,name,[(x+y)/2 for x,y in zip(a,b)],size,
                        axis='xyz'[i],round_section=height is None,**opts)

    def clashes(self,tol=0):
        # Conservative AABB overlap screen. Review intentional contacts and cylinders manually.
        active=[]
        for name,ext in sorted(self.bounds,key=lambda item:item[1][0][0]):
            active=[(n,b) for n,b in active if b[0][1]>ext[0][0]+tol]
            for other,prev in active:
                overlap=[min(u[1],v[1])-max(u[0],v[0]) for u,v in zip(prev,ext)]
                if min(overlap)>tol:yield other,name,tuple(round(d,2) for d in overlap)
            active.append((name,ext))

    def save(self,path):
        if self.items:
            self.root('IfcRelContainedInSpatialStructure',RelatingStructure=self.storey,RelatedElements=self.items)
        self.model.write(str(path))


def projections(center,size,angle):
    c=abs(math.cos(math.radians(angle)))
    s=abs(math.sin(math.radians(angle)))
    dx,dy,dz=map(float,size)
    span=(c*dx+s*dy,s*dx+c*dy,dz)
    if len(center)!=3 or min(dx,dy,dz)<=0 or not all(math.isfinite(x) for x in (*span,*center)):
        raise ValueError("Invalid dimensions")
    return tuple((v-w/2,v+w/2) for v,w in zip(center,span))


class Inspection:
    """Use the builder's own expanded placements without requiring a CAD runtime."""
    def __init__(self):
        self.solids=[]

    def box(self,kind,name,center,size,angle=0,**kw):
        if len(self.solids)>=2500:
            raise ValueError("Use smaller assemblies for detailed inspection")
        ext=projections(center,size,angle)
        self.solids.append((self.part,str(name),ext,self.group))

    def run(self,kind,name,a,b,width,height=None,**kw):
        (axis,)=[i for i in range(3) if abs(a[i]-b[i])>1e-5]
        size=[width,width,float(height or width)]
        size[axis]=abs(a[axis]-b[axis])
        self.box(kind,name,[(u+v)/2 for u,v in zip(a,b)],size)

    def report(self):
        groups=defaultdict(list)
        parent=list(range(len(self.solids)))
        def find(i):
            while i!=parent[i]:
                parent[i]=parent[parent[i]]
                i=parent[i]
            return i
        counts=Counter()
        example={}
        active=[]
        for i,(p,name,box,g) in sorted(enumerate(self.solids),key=lambda x:x[1][2][0][0]):
            if g:
                groups[g].append(i)
            active=[j for j in active if self.solids[j][2][0][1]>=box[0][0]-.01]
            for j in active:
                op,oname,other,og=self.solids[j]
                overlap=[min(a[1],b[1])-max(a[0],b[0]) for a,b in zip(box,other)]
                if g and g==og and min(overlap)>=-.01 and sum(x>.01 for x in overlap)>=2:
                    parent[find(i)]=find(j)
                if min(overlap)>0.1:
                    key=tuple(sorted([p,op]))
                    counts[key]+=1
                    example.setdefault(key,[name,oname,[round(x,2) for x in overlap]])
            active.append(i)
        disconnected={}
        for group,ids in groups.items():
            pieces=defaultdict(list)
            for i in ids:
                pieces[find(i)].append(self.solids[i][1])
            if len(pieces)>1:
                disconnected[group]=[names[0] for names in pieces.values()]
        return dict(solids=len(self.solids),networks={g:len(ids) for g,ids in groups.items()},
                    clashes=sum(counts.values()),disconnected=disconnected,
                    examples=[[list(k),v,example[k]] for k,v in counts.most_common(50)])


def make_scene(spec,scene=None):
    """Expand compact translated arrays, polylines and assemblies."""
    import itertools
    if scene is None:scene=Scene()
    routes=defaultdict(list)
    for part,item in enumerate(spec['parts']):
        scene.part=part
        scene.group=str(item.get('system') or item['kind']) if 'path' in item else ''
        stride=item.get('repeat',[])
        if len(stride)>4 or math.prod(int(r[0]) for r in stride)>2500 or any(not 1<=int(r[0])<=2500 for r in stride):
            raise ValueError("Invalid repeat count")
        excluded={tuple(idx) for idx in item.get('omit',[])}
        for indices in itertools.product(*(range(int(row[0])) for row in stride)):
            if tuple(i+1 for i in indices) in excluded:
                continue
            shift=[sum(float(r[k+1])*i for i,r in zip(indices,stride)) for k in range(3)]
            def move(pt):
                return tuple(float(v)+d for v,d in zip(pt,shift))
            def text(v):
                for j,i in enumerate(indices):
                    v=v.replace('{'+str(j)+'}',str(i+1))
                return v
            cls=item['kind']
            name=text(str(item['name']))
            if indices and '{' not in item['name']:
                name+='-'+'-'.join(str(i+1) for i in indices)
            args=dict(pre=item.get('pre'),obj=item.get('obj'),
                      psets={key:{k:text(v) if isinstance(v,str) else v for k,v in props.items()}
                             for key,props in item.get('psets',{}).items()})
            if 'path' not in item:
                scene.box(cls,name,move(item['center']),item['size'],angle=item.get('angle',0),**args)
                continue
            points=list(map(move,item['path']))
            width=float(item['width'])
            height=item.get('height')
            lengths=[width,width,float(height or width)]
            for j,(a,b) in enumerate(zip(points,points[1:])):
                axes=[i for i in range(3) if abs(a[i]-b[i])>1e-5]
                if not axes:continue
                if len(axes)!=1:raise ValueError(f"Part {part} segment {j} is diagonal")
                axis=axes[0]
                lo,hi=sorted((a[axis],b[axis]))
                # At a bend carry the incoming leg through the full section of the next.
                if j+2<len(points) and abs(points[j+2][axis]-b[axis])<1e-5:
                    if a[axis]<b[axis]:hi+=lengths[axis]/2
                    else:lo-=lengths[axis]/2
                intervals=[(lo,hi)]
                if item.get('trim',True):
                    # Split same-network legs only at physical tee and elbow contacts.
                    for other in routes[scene.group]:
                        if not all(other[k][0]-.01<=a[k]<=other[k][1]+.01
                                   for k in range(3) if k!=axis):
                            continue
                        left,right=other[axis]
                        intervals=[v for x,y in intervals for v in ((x,min(y,left)),(max(x,right),y))
                                   if v[1]-v[0]>.01]
                for num,(x,y) in enumerate(intervals):
                    start,end=list(a),list(b)
                    start[axis],end[axis]=(x,y) if a[axis]<b[axis] else (y,x)
                    label=name if len(points)==2 else name+'-'+str(j+1)
                    if num:label+='-split'+str(num)
                    scene.run(cls,label,start,end,width,height,**args)
                    routes[scene.group].append(tuple((x,y) if k==axis else
                        (a[k]-lengths[k]/2,a[k]+lengths[k]/2) for k in range(3)))
    return scene


def deliver(spec):
    scene=make_scene(spec)
    print('Items',len(scene.items))
    from itertools import islice
    print('Review possible intersections',list(islice(scene.clashes(1),12)))
    scene.save(sys.argv[1] if len(sys.argv)>1 else 'output/model.ifc')



if __name__=="__main__":
    deliver({'parts': [{'kind': 'IfcSlab', 'name': 'Access_Floor', 'pre': 'FLOOR', 'center': [13500, 10500, -17.5], 'size': [27000, 21000, 35], 'psets': {'Pset_SlabCommon': {'Reference': 'AF-01'}}}, {'kind': 'IfcColumn', 'name': 'COL-01', 'pre': 'COLUMN', 'center': [8400, 8400, 1800], 'size': [600, 600, 3600], 'repeat': [[3, 8400, 0, 0], [2, 0, 8400, 0]], 'psets': {'Pset_ColumnCommon': {'Reference': 'COL'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'Perimeter CRAH', 'center': [900, 450, 1000], 'size': [1200, 900, 2000], 'angle': 0, 'repeat': [[4, 8000, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-PERIMETER'}}}, {'kind': 'IfcFurniture', 'name': 'RACK-A{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 3000, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[22, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'A', 'Facing': 'South'}}, 'omit': [[5], [13], [21]]}, {'kind': 'IfcFurniture', 'name': 'RACK-B{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 6000, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[23, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'B', 'Facing': 'North'}}, 'omit': [[5], [13], [21]]}, {'kind': 'IfcFurniture', 'name': 'RACK-C{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 8400, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[22, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'C', 'Facing': 'South'}}, 'omit': [[4], [10], [11], [12], [18], [20], [22]]}, {'kind': 'IfcFurniture', 'name': 'RACK-D{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 11400, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[23, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'D', 'Facing': 'North'}}, 'omit': [[5], [13], [21]]}, {'kind': 'IfcFurniture', 'name': 'RACK-E{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 13800, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[22, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'E', 'Facing': 'South'}}, 'omit': [[5], [13], [21]]}, {'kind': 'IfcFurniture', 'name': 'RACK-F{0}', 'pre': 'USERDEFINED', 'obj': 'Rack', 'center': [2700, 16800, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[22, 600, 0, 0]], 'psets': {'Pset_DCM_Rack': {'Row': 'F', 'Facing': 'North'}}, 'omit': [[5], [10], [11], [13], [18], [22]]}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-A{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [5100, 3000, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[3, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-B{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [5100, 6000, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[3, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-C{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [4500, 8400, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[2, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-D{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [5100, 11400, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[3, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-E{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [5100, 13800, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'repeat': [[3, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-F{0}', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [5100, 16800, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'repeat': [[2, 4800, 0, 0]], 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-01', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 3000, 979.5], 'size': [762, 813, 1959], 'angle': 180, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-01'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-02', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 6000, 979.5], 'size': [762, 813, 1959], 'angle': 0, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-02'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-03', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 8400, 979.5], 'size': [762, 813, 1959], 'angle': 180, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-03'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-04', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 11400, 979.5], 'size': [762, 813, 1959], 'angle': 0, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-04'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-05', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 13800, 979.5], 'size': [762, 813, 1959], 'angle': 180, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-05'}}}, {'kind': 'IfcElectricDistributionBoard', 'name': 'PDU-06', 'pre': 'CONSUMERUNIT', 'obj': 'Power Distribution Unit', 'center': [20781, 16800, 979.5], 'size': [762, 813, 1959], 'angle': 0, 'psets': {'Pset_ElectricalDeviceCommon': {'Reference': 'PDU-06'}}}, {'kind': 'IfcCovering', 'name': 'CAC-BC-Roof-1', 'pre': 'CEILING', 'obj': 'Containment Roof', 'center': [10400, 7200, 2027.75], 'size': [16000, 1400, 55.5], 'psets': {'Pset_CoveringCommon': {'Reference': 'CAC-BC'}}}, {'kind': 'IfcCovering', 'name': 'CAC-DE-Roof-1', 'pre': 'CEILING', 'obj': 'Containment Roof', 'center': [10400, 12600, 2027.75], 'size': [16000, 1400, 55.5], 'psets': {'Pset_CoveringCommon': {'Reference': 'CAC-DE'}}}, {'kind': 'IfcFireSuppressionTerminal', 'name': 'Sprinkler-Ceiling-{0}-{1}', 'pre': 'SPRINKLER', 'obj': 'Pendent Sprinkler', 'center': [1500, 1500, 3574.6], 'size': [80, 80, 50], 'repeat': [[9, 3000, 0, 0], [7, 0, 3000, 0]], 'psets': {'Pset_FireSuppressionTerminalTypeSprinkler': {'SprinklerType': 'PENDENT'}}, 'omit': [[3, 3], [6, 3], [9, 3], [3, 6], [6, 6], [9, 6]]}, {'kind': 'IfcFireSuppressionTerminal', 'name': 'Sprinkler-CAC-BC-{0}', 'pre': 'SPRINKLER', 'obj': 'In-Aisle Sprinkler', 'center': [3000, 7200, 1890], 'size': [80, 80, 50], 'repeat': [[8, 2000, 0, 0]], 'psets': {'Pset_FireSuppressionTerminalTypeSprinkler': {'SprinklerType': 'PENDENT'}}}, {'kind': 'IfcFireSuppressionTerminal', 'name': 'Sprinkler-CAC-DE-{0}', 'pre': 'SPRINKLER', 'obj': 'In-Aisle Sprinkler', 'center': [3000, 12600, 1890], 'size': [80, 80, 50], 'repeat': [[8, 2000, 0, 0]], 'psets': {'Pset_FireSuppressionTerminalTypeSprinkler': {'SprinklerType': 'PENDENT'}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Trunk', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[0, 9900, 2700], [1500, 9900, 2700], [1500, 3000, 2700], [1500, 16800, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-A', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 3000, 2700], [19500, 3000, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-B', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 6000, 2700], [19500, 6000, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-C', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 8400, 2700], [7700, 8400, 2700], [7700, 7700, 2700], [9100, 7700, 2700], [9100, 8400, 2700], [16100, 8400, 2700], [16100, 7700, 2700], [17500, 7700, 2700], [17500, 8400, 2700], [19500, 8400, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-D', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 11400, 2700], [19500, 11400, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-E', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 13800, 2700], [19500, 13800, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcCableCarrierSegment', 'name': 'CT-Row-F', 'pre': 'CABLETRAYSEGMENT', 'system': 'TEL', 'width': 683, 'height': 127, 'path': [[1500, 16800, 2700], [7700, 16800, 2700], [7700, 16100, 2700], [9100, 16100, 2700], [9100, 16800, 2700], [16100, 16800, 2700], [16100, 16100, 2700], [17500, 16100, 2700], [17500, 16800, 2700], [19500, 16800, 2700]], 'psets': {'Pset_CableCarrierSegmentTypeCableTraySegment': {'NominalWidth': 683, 'NominalHeight': 127}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Trunk', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[0, 9900, 2950], [2000, 9900, 2950], [2000, 3000, 2950], [2000, 16800, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-A', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 3000, 2950], [20400, 3000, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-B', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 6000, 2950], [20400, 6000, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-C', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 8400, 2950], [7900, 8400, 2950], [7900, 8950, 2950], [8900, 8950, 2950], [8900, 8400, 2950], [16300, 8400, 2950], [16300, 8950, 2950], [17300, 8950, 2950], [17300, 8400, 2950], [20400, 8400, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-D', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 11400, 2950], [20400, 11400, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-E', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 13800, 2950], [20400, 13800, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcBusbarSegment', 'name': 'BW-Row-F', 'pre': 'BUSBARSEGMENT', 'system': 'PWR', 'width': 128, 'height': 147, 'path': [[2000, 16800, 2950], [7900, 16800, 2950], [7900, 17350, 2950], [8900, 17350, 2950], [8900, 16800, 2950], [16300, 16800, 2950], [16300, 17350, 2950], [17300, 17350, 2950], [17300, 16800, 2950], [20400, 16800, 2950]], 'psets': {'Pset_BusbarSegmentTypeBusbarSegment': {'NominalWidth': 128, 'NominalHeight': 147}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Mains-Underfloor', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[0, 9900, -450], [600, 9900, -450], [600, 450, -450], [25000, 450, -450], [600, 450, -450], [600, 16800, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-A', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 3000, -450], [16000, 3000, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-B', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 6000, -450], [16000, 6000, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-C', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 8400, -450], [7700, 8400, -450], [7700, 7700, -450], [9100, 7700, -450], [9100, 8400, -450], [16100, 8400, -450], [16100, 7700, -450], [17500, 7700, -450], [17500, 8400, -450], [16000, 8400, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-D', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 11400, -450], [16000, 11400, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-E', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 13800, -450], [16000, 13800, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcPipeSegment', 'name': 'CHW-Row-F', 'pre': 'RIGIDSEGMENT', 'system': 'CHW', 'width': 168.3, 'path': [[600, 16800, -450], [7700, 16800, -450], [7700, 16100, -450], [9100, 16100, -450], [9100, 16800, -450], [16100, 16800, -450], [16100, 16100, -450], [17500, 16100, -450], [17500, 16800, -450], [16000, 16800, -450]], 'psets': {'Pset_PipeSegmentTypeRigidSegment': {'OutsideDiameter': 168.3}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-C3', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [15300, 8400, 1000], 'size': [600, 1200, 2000], 'angle': 180, 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}, {'kind': 'IfcUnitaryEquipment', 'name': 'CRAH-F3', 'pre': 'AIRCONDITIONINGUNIT', 'obj': 'In-Row CRAH', 'center': [15300, 16800, 1000], 'size': [600, 1200, 2000], 'angle': 0, 'psets': {'Pset_UnitaryEquipmentTypeAirConditioningUnit': {'Reference': 'CRAH-INROW'}}}]})
