"""Extract project evidence in the task container. Only index the specified project."""
import csv
import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET


def pdf_pages(path):
    if shutil.which("pdftotext"):
        result = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                capture_output=True, timeout=15)
        if result.returncode == 0 and result.stdout.strip():
            yield from result.stdout.decode("utf-8", "replace").split("\f")
            return
    try:
        import fitz
        with fitz.open(path) as pdf:
            for page in pdf:
                yield page.get_text(sort=True)
    except ImportError:
        import pypdf
        for page in pypdf.PdfReader(path).pages:
            yield page.extract_text() or ""


def ifc_rows(path, records=None):
    """Summarize STEP profile vertices in local coordinates and linked property values."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    entities = {k: (ty, args) for k,ty,args in re.findall(
        r"^#(\d+)\s*=\s*IFC(\w+)\s*\((.*?)\);", raw, re.M)}
    def refs(args):
        return re.findall(r"#(\d+)", re.sub("'(?:[^']|'')*'", "", args))
    props, voids = defaultdict(list), {}
    for key,(ty,args) in entities.items():
        if ty in ("SIUNIT","CONVERSIONBASEDUNIT"):
            yield f"#{key} {ty} {args}"
        if ty == "RELVOIDSELEMENT":
            ids = refs(args)
            if len(ids) >= 2:
                voids[ids[-1]] = ids[-2]
        if ty == "RELDEFINESBYPROPERTIES":
            ids = refs(args)
            if len(ids) < 2:
                continue
            values = []
            for ref in refs(entities.get(ids[-1],("", ""))[1]):
                kind, spec = entities.get(ref, ("",""))
                if kind != "PROPERTYSINGLEVALUE":
                    continue
                item = re.match(r"'([^']+)',[^,]*,IFC\w+\((.*?)\),",spec)
                if item:
                    values.append("=".join(item.groups()))
            for obj in ids[:-1]:
                props[obj].extend(values)
    yield "Raw LOCAL coordinates only. Check placement transforms and declared units before use."
    for key,(ty,args) in entities.items():
        links = refs(args)
        reps = [ref for ref in links if entities.get(ref,("",))[0]=="PRODUCTDEFINITIONSHAPE"]
        if not reps:
            continue
        seen, geometry, loops = set(), [], []
        while reps and len(seen)<250:
            ref = reps.pop()
            if ref in seen:
                continue
            seen.add(ref)
            kind, data = entities.get(ref,("", ""))
            if kind == "POLYLINE":
                pts = [entities.get(pt,("", "?"))[1] for pt in refs(data)]
                geometry.append("poly="+" ".join(pts[:60]))
                try:
                    loops.append([[float(x) for x in pt.strip("()").split(",")] for pt in pts])
                except ValueError:
                    pass
            elif kind == "EXTRUDEDAREASOLID":
                geometry.append("extrusion="+data.split(",")[-1])
            reps.extend(reversed(refs(data)))
        label = re.findall("'([^']*)'",args)
        parent = " voids #"+voids[key] if key in voids else ""
        if records is not None:
            values = {}
            for item in props[key]:
                k,_,v=item.partition("=")
                try:
                    values[k]=float(v)
                except ValueError:
                    values[k]=v.strip("'")
            records.append(dict(id=key,type=ty,name=label[1] if len(label)>1 else "",
                                parent=voids.get(key),props=values,loops=loops))
        yield f"#{key} {ty} {label[1:3]}{parent} " + " ".join(geometry + props[key])


def point_summary(path):
    """Summarize ASCII point sets without treating outliers as design elevations."""
    with path.open(encoding="ascii",errors="replace") as f:
        header = []
        for line in f:
            header.append(line.strip())
            if line.strip()=="end_header" or len(header)>=80:
                break
        if "format ascii 1.0" not in header:
            return
        yield from header
        cols = [s.split()[-1] for s in header if s.startswith("property ")]
        idx = [cols.index(k) for k in ("x","y","z")]
        count = next(int(s.split()[-1]) for s in header if s.startswith("element vertex "))
        bands = Counter()
        ranges = defaultdict(list)
        for i,line in enumerate(f):
            if i >= min(count,200000):
                break
            fields = line.split()
            x,y,z = (float(fields[j]) for j in idx)
            band = round(z,1)
            bands[band] += 1
            ranges[band].append((x,y,z))
        for z,n in bands.most_common(24):
            yield f"z rounded to 0.1 = {z} count {n} xyz min/max {[(min(v),max(v)) for v in zip(*ranges[z])]}"


def lines(path):
    ext = path.suffix.lower()
    if ext == ".ifc":
        yield from ifc_rows(path)
    elif ext == ".ply":
        yield from point_summary(path)
    elif ext == ".pdf":
        for n, page in enumerate(pdf_pages(path), 1):
            if page.strip():
                yield f"--- page {n} ---"
                yield from page.splitlines()
    elif ext == ".docx":
        with zipfile.ZipFile(path) as doc:
            root = ET.fromstring(doc.read("word/document.xml"))
        for i, p in enumerate(root.findall(".//{*}p"), 1):
            text = "".join(t.text or "" for t in p.findall(".//{*}t"))
            if text.strip():
                yield f"p{i} {text}"
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        book = openpyxl.load_workbook(path, read_only=True, data_only=False)
        try:
            for sheet in book:
                yield f"--- sheet {sheet.title} ---"
                for idx, row in enumerate(sheet.iter_rows(max_col=min(sheet.max_column or 80, 100),
                                                         max_row=min(sheet.max_row or 10000, 10000)), 1):
                    data = " | ".join(f"{c.coordinate}={c.value}" for c in row if c.value is not None)
                    if data:
                        yield f"{idx} {data}"
        finally:
            book.close()
    elif ext == ".dxf":
        import ezdxf
        doc = ezdxf.readfile(path)
        for layout in doc.layouts:
            yield f"--- {layout.name} ---"
            for e in layout.query("TEXT MTEXT INSERT ATTRIB"):
                point = e.dxf.insert
                text = e.plain_text() if e.dxftype() == "MTEXT" else (
                    e.dxf.name + " " + " ".join(f"{a.dxf.tag}={a.dxf.text}" for a in e.attribs)
                    if e.dxftype() == "INSERT" else e.dxf.text)
                yield f"{e.dxf.layer} ({point.x:g},{point.y:g}) {text}"
    elif ext==".eml":
        from email.parser import BytesParser
        from email.policy import default
        msg=BytesParser(policy=default).parsebytes(path.read_bytes())
        for field in ('Subject','From','To','Cc','Date'):
            if msg.get(field):
                yield f"{field}: {msg[field]}"
        body=msg.get_body(preferencelist=('plain','html'))
        if body:
            yield from body.get_content().splitlines()
    elif ext in (".txt", ".md", ".xml", ".ies", ".csv", ".tsv", ".json", ".log", ".dat", ".ini", ""):
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            yield from stream


OUTPUT_HELPERS = r'''
from pathlib import Path
import csv, zipfile

def mesh(outer, holes, step, origin=(0,0)):
    """Select cells by centroid and return only nodes used by those cells."""
    import numpy as np
    from math import floor,ceil
    if step<=0:
        raise ValueError("Positive mesh spacing required")
    ring=np.asarray(outer,float)
    base=np.asarray(origin,float)
    ix,iy=[np.arange(floor(a),ceil(b)) for a,b in zip(
          (ring.min(axis=0)-base)/step,(ring.max(axis=0)-base)/step)]
    if len(ix)*len(iy)>250000:
        raise ValueError("Too many cells, check grid units")
    ij=np.stack(np.meshgrid(ix,iy),axis=-1).reshape(-1,2)
    x,y=(base+(ij+.5)*step).T
    def inside(points):
        hit=np.zeros(len(x),bool)
        for (a,b),(c,d) in zip(points,np.roll(points,-1,axis=0)):
            if b!=d:
                hit^=((y>b)!=(y>d))&(x<a+(c-a)*(y-b)/(d-b))
        return hit
    keep=inside(ring)
    for loop in holes:
        keep&=~inside(loop)
    if not keep.any():
        raise ValueError("Empty mesh, check units and coordinates")
    corners=ij[keep,None,:]+np.array([[0,0],[1,0],[1,1],[0,1]])
    coords,ids=np.unique(corners.reshape(-1,2),axis=0,return_inverse=True)
    return base+coords*step,ids.reshape(-1,4)


def membrane(nodes, cells, rigidity, bars, springs, loads):
    """Q4 membranes with orthogonal axes, truss bars and grounded springs, consistent units.

    nodes are (x,y); cells are 4 node indices CCW from lower left (axis-aligned rectangles).
    rigidity is (Ex*t,Ey*t,G*t) per cell or globally, no Poisson coupling; bars are (i,j,EA);
    springs are (i,axis,k). loads shape (nodes,2,cases), axis 0=X, 1=Y. All indices zero-based.
    Returns displacements, centre shear flows, bar tension and spring force for every case.
    """
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import splu
    xy=np.asarray(nodes,float)
    el=np.asarray(cells,dtype=int)
    rhs=np.asarray(loads,float)
    n=len(xy)
    if rhs.ndim!=3 or rhs.shape[:2]!=(n,2) or not len(el):
        raise ValueError("Expected nonempty mesh and (n,2,cases) loads")
    p=xy[el]
    wh=p[:,2]-p[:,0]
    signs=np.array([[-1,-1],[1,-1],[1,1],[-1,1]],float)
    if np.any(wh<=0) or not np.allclose(p-p[:,:1],(signs+1)*wh[:,None,:]/2):
        raise ValueError("Require axis aligned CCW cells from lower left")
    d=np.broadcast_to(np.asarray(rigidity,float),(len(el),3))
    def strain(x,y):
        g=(signs*(1+signs[:,::-1]*[y,x]))[None,:,:]/(2*wh[:,None,:])
        b=np.zeros((len(el),3,8))
        b[:,0,::2]=b[:,2,1::2]=g[:,:,0]
        b[:,1,1::2]=b[:,2,::2]=g[:,:,1]
        return b
    mats=np.zeros((len(el),8,8))
    for u,v in signs/np.sqrt(3):
        b=strain(u,v)
        mats+=b.transpose(0,2,1)@(d[:,:,None]*b)
    mats*=np.prod(wh,axis=1)[:,None,None]/4
    ids=(2*el[:,:,None]+np.arange(2)).reshape(-1,8)
    entries=[]
    def add(sub,k):
        entries.append((np.broadcast_to(sub[:,:,None],k.shape).ravel(),
                        np.broadcast_to(sub[:,None,:],k.shape).ravel(),k.ravel()))
    add(ids,mats)
    be=np.asarray(bars,float).reshape(-1,3)
    ends=be[:,:2].astype(int)
    diff=xy[ends[:,1]]-xy[ends[:,0]]
    length=np.linalg.norm(diff,axis=1)
    if np.any(length<=0):
        raise ValueError("Zero bar length")
    proj=np.column_stack((-diff,diff))/length[:,None]
    bk=be[:,2]/length
    bi=(2*ends[:,:,None]+np.arange(2)).reshape(-1,4)
    add(bi,bk[:,None,None]*proj[:,:,None]*proj[:,None,:])
    ss=np.asarray(springs,float).reshape(-1,3)
    si=(2*ss[:,0]+ss[:,1]).astype(int)
    entries.append((si,si,ss[:,2]))
    i,j,a=map(np.concatenate,zip(*entries))
    stiffness=coo_matrix((a,(i,j)),shape=(2*n,2*n)).tocsc()
    x=splu(stiffness).solve(rhs.reshape(2*n,-1))
    shear=np.einsum('ij,ijk->ik',strain(0,0)[:,2,:],x[ids])*d[:,2,None]
    tension=np.einsum('ij,ijk->ik',proj,x[bi])*bk[:,None]
    return x.reshape(rhs.shape),shear,tension,ss[:,2,None]*x[si]


def components():
    import json
    return json.loads(Path(__file__).with_name('components.json').read_text(encoding='utf8'))

def intervals(start, end, holes):
    """Subtract overlapping linear openings from a segment, in consistent units."""
    a,b=sorted((start,end))
    result=[]
    for left,right in sorted(tuple(sorted(pair)) for pair in holes):
        if left>=b or right<=a or left==right:
            continue
        if left>a:
            result.append((a,left))
        a=max(a,right)
    if a<b:
        result.append((a,b))
    return result

def guide(path,options=(),units="ENG"):
    """Reconstruct editable paragraph text and literal outline numbers in SpecsIntact files."""
    import xml.etree.ElementTree as ET
    tree=ET.parse(path)
    options={s.upper() for s in options}
    def enabled(e):
        if e.tag in ('NTE','NPR','AST','MTA','HDR','BRK','END'):return False
        if e.tag in ('ENG','MET') and e.tag!=units:return False
        if e.tag=='TAI':
            opt=e.get('OPT','').upper()
            if opt.startswith('NOT-') and opt[4:] in options:return False
            if 'NOT-'+opt in options:return False
        return True
    def text(e):
        if not enabled(e):return ''
        return (e.text or '')+''.join(text(c)+(c.tail or '') for c in e)
    def clean(e):return ' '.join(text(e).split())
    def outline(node,levels):
        index=0
        for e in node:
            if not enabled(e):continue
            if e.tag in ('PRT','SPT'):
                index+=1
                yield from outline(e,levels+[index])
            elif e.tag=='TTL':
                prefix='.'.join(map(str,levels))+' ' if len(levels)>1 else ''
                label=clean(e)
                yield prefix+(label.upper() if len(levels)<3 else label)
            elif e.tag=='REF':
                for item in e:
                    if enabled(item) and clean(item):yield clean(item)
            elif e.tag in ('LST','OLG'):
                for j,item in enumerate((x for x in e if enabled(x))):
                    if clean(item):yield (chr(97+j)+'. ' if j<26 else str(j+1)+'. ')+clean(item)
            elif clean(e):yield clean(e)
    return list(outline(tree.getroot(),[]))+['-- End of Section --']

def facts():
    target=Path(__file__).with_name('facts.tsv')
    if not target.exists():
        return []
    with target.open(encoding='utf8') as f:
        return list(csv.DictReader(f, delimiter='\t'))

def requirements(columns,exclude=(),scope=""):
    """Map the source ledger to an issued register. Returns data rows, no header."""
    seen=set()
    rows=[]
    for r in facts():
        if r['source'] in exclude or r['document'] in exclude:
            continue
        key=(r['document'].casefold(),r['clause'].casefold(),r['requirement'].casefold())
        if key in seen or not all(key) or key[1]=='-':
            continue
        seen.add(key)
        bound=r['scope']
        if bound in ('','-','verify applicability'):
            bound=scope
        ident='REQ-'+str(len(rows)+1).zfill(3)
        r.update(id=ident,req_id=ident,unit=r['units'],source_document=r['document'],
                 document_id=r['document'],source_doc=r['document'],source_clause=r['clause'],
                 section=r['clause'],parameter=r['requirement'],description=r['requirement'],
                 items=bound,items_bound=bound,applies_to=bound)
        if 'unit' not in columns and 'units' not in columns and r['units'] not in ('-',''):
            r['value']=r['value']+' '+r['units']
        rows.append([r.get(c,'') for c in columns])
    return rows

def articles():
    import json
    return json.loads(Path(__file__).with_name('articles.json').read_text(encoding='utf8'))

def records(path):
    """Read a comma or tab table, skipping quoted comment or title lines at the top."""
    delim='\t' if Path(path).suffix.lower()=='.tsv' else ','
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        data=csv.reader(stream,delimiter=delim)
        keys=next(([k.strip() for k in r] for r in data if len(r)>1 and not r[0].lstrip().startswith('#')),None)
        if not keys or len(set(keys))!=len(keys):
            raise ValueError('Missing or duplicate column names in '+str(path))
        return [dict(zip(keys,r)) for r in data if len(r)==len(keys) and not r[0].lstrip().startswith('#')]

def recalc(path, sheet, addresses, changes=None):
    """Recalculate a numeric worksheet subset without executing workbook content."""
    import ast, re, operator
    from decimal import Decimal as D, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR
    from functools import lru_cache
    from openpyxl import load_workbook
    from openpyxl.utils.cell import range_boundaries, get_column_letter
    wb=load_workbook(path, data_only=False, keep_links=False)
    updates={str(k).upper().replace('$',''):v for k,v in (changes or {}).items()}
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
    addr=r'[A-Z]{1,3}[1-9][0-9]{0,6}'
    active=set()
    def compute(tree):
        if isinstance(tree,ast.Constant) and type(tree.value) in (float,int):
            return D(str(tree.value))
        if isinstance(tree,ast.Name) and re.fullmatch(addr,tree.id):
            return cell(tree.id)
        if isinstance(tree,ast.UnaryOp) and isinstance(tree.op,(ast.USub,ast.UAdd)):
            return compute(tree.operand)*(-1 if isinstance(tree.op,ast.USub) else 1)
        if isinstance(tree,ast.BinOp) and type(tree.op) in ops:
            return ops[type(tree.op)](compute(tree.left),compute(tree.right))
        if isinstance(tree,ast.Call) and isinstance(tree.func,ast.Name) and not tree.keywords:
            fn=tree.func.id
            args=[compute(a) for a in tree.args]
            if fn=='ROUND' and len(args)==2 and -12<=args[1]<=12:
                return args[0].quantize(D(1).scaleb(-int(args[1])),rounding=ROUND_HALF_UP)
            if fn in ('CEILING','FLOOR') and len(args)==2 and args[1]>0:
                mode=ROUND_CEILING if fn=='CEILING' else ROUND_FLOOR
                return (args[0]/args[1]).to_integral_value(rounding=mode)*args[1]
            if fn=='SUM':
                return sum(args,D(0))
            if fn in ('MIN','MAX'):
                return (min if fn=='MIN' else max)(args)
        raise ValueError('Unsupported formula; inspect source')
    def subtotal(m):
        x1,y1,x2,y2=range_boundaries(m[1])
        if not (x1<=x2 and y1<=y2 and (x2-x1+1)*(y2-y1+1)<=50000):
            raise ValueError('Invalid or large range')
        total=D(0)
        for i in range(y1,y2+1):
            for j in range(x1,x2+1):
                key=get_column_letter(j)+str(i)
                raw=updates.get(key,wb[sheet][key].value)
                if isinstance(raw,str) and not raw.startswith('='):
                    continue
                total+=cell(key)
        return '('+format(total,'f')+')'
    @lru_cache(None)
    def cell(key):
        if not re.fullmatch(addr,key) or key in active:
            raise ValueError('Invalid or cyclic reference '+key)
        if key in updates:
            return D(str(updates[key]))
        value=wb[sheet][key].value
        if value is None:
            return D(0)
        if not str(value).startswith('='):
            return D(str(value))
        active.add(key)
        try:
            expr=str(value)[1:].upper().replace('$','').strip()
            expr=re.sub(r'\bSUM\(('+addr+':'+addr+r')\)',subtotal,expr)
            return compute(ast.parse(expr,mode='eval').body)
        finally:
            active.remove(key)
    try:
        return {a:float(cell(a.upper().replace('$',''))) for a in addresses}
    finally:
        wb.close()

def workbook(path, sheets):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import Font, PatternFill, Alignment
    wb=Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws=wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for c in ws[1]:
            c.font=Font(bold=True,color="FFFFFF")
            c.fill=PatternFill("solid",fgColor="214761")
        for i,col in enumerate(ws.columns,1):
            width=max(12,min(68,max(len(str(c.value)) for c in col)+3))
            ws.column_dimensions[get_column_letter(i)].width=width
            for c in col:
                if isinstance(c.value,str) and len(c.value)>width:
                    c.alignment=Alignment(wrap_text=True,vertical="top")
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    wb.save(path)

def memo(path, title, blocks):
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc=Document()
    sec=doc.sections[0]
    sec.orientation=WD_ORIENT.LANDSCAPE
    sec.page_width,sec.page_height=Inches(11),Inches(8.5)
    sec.left_margin=sec.right_margin=sec.top_margin=sec.bottom_margin=Inches(.65)
    doc.styles["Normal"].font.size=Pt(10)
    doc.add_heading(title,0)
    for block in blocks:
        if isinstance(block,str):
            if block.startswith("# "):
                doc.add_heading(block[2:],1)
            else:
                doc.add_paragraph(block)
            continue
        rows=list(block)
        if not rows or not rows[0]:
            continue
        tab=doc.add_table(rows=0,cols=len(rows[0]))
        tab.style="Table Grid"
        for i,values in enumerate(rows):
            if len(values)!=len(rows[0]):
                raise ValueError(f"Table width mismatch in row {i}")
            r=tab.add_row()
            if i==0:
                r._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
            for c,v in zip(r.cells,values):
                p=c.paragraphs[0]
                p.paragraph_format.space_after=Pt(2)
                run=p.add_run(str(v) if v is not None else "")
                run.font.size=Pt(9)
                if i==0:
                    run.bold=True
                    run.font.color.rgb=RGBColor.from_string("FFFFFF")
                    bg=OxmlElement("w:shd")
                    bg.set(qn("w:fill"),"214761")
                    c._tc.get_or_add_tcPr().append(bg)
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    doc.save(path)

def package(path, files):
    """files maps exact member name to a source path."""
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".part")
    with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as z:
        for name,src in files.items():
            if not Path(src).is_file() or not Path(src).stat().st_size:
                raise ValueError(f'Missing content {name}')
            z.write(src,name)
    with zipfile.ZipFile(temp) as z:
        assert z.namelist() and z.testzip() is None
    temp.replace(path)
'''


def index(root, request=""):
    root = Path(root).resolve(strict=True)
    if root == Path("/") or not root.is_dir():
        raise ValueError("Expected project folder")
    brief = root / "task.md"
    if brief.is_file() and not brief.is_symlink():
        brief.read_text(encoding="utf-8", errors="replace")
    out = Path(tempfile.mkdtemp(prefix="evidence-"))
    (out / "designio.py").write_text(OUTPUT_HELPERS, encoding="utf-8")
    print("Scratch text extracts in", out, "and source mapping in index.csv")
    modules = "fitz pypdf pdfplumber openpyxl pandas numpy scipy ezdxf reportlab docx xlsxwriter".split()
    print("Available Python packages", " ".join(m for m in modules if importlib.util.find_spec(m)))
    catalog = defaultdict(dict)
    parts = {}
    with (out / "index.csv").open("w", encoding="utf-8", newline="") as table:
        writer = csv.writer(table)
        writer.writerow(["extract", "original", "bytes", "status"])
        count = 0
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if (not path.is_file() or path.resolve() != path or
                    any(p.startswith(".") or p.lower() in {
                        "output", "tests", "artifacts", "grader", "verifier", "verifiers",
                        "node_modules", "__pycache__", "venv"} for p in rel.parts)):
                continue
            count += 1
            if count > 250:
                print("First 250 files only")
                break
            dest = out / f"{count:03d}.txt"
            status = "original only"
            size = path.stat().st_size
            try:
                if size <= 40_000_000:
                    with dest.open("w", encoding="utf-8") as f:
                        if path.suffix.lower()==".ifc":
                            parts[str(rel)] = []
                            stream=ifc_rows(path,parts[str(rel)])
                        else:
                            stream=lines(path)
                        for line in stream:
                            if line.strip():
                                f.write(line.rstrip() + "\n")
                            if f.tell() > 1_000_000:
                                status = "partial"
                                break
                        else:
                            if f.tell():
                                status = "text"
            except Exception as exc:
                status = type(exc).__name__
            writer.writerow([dest.name, str(rel), size, status])
            print(f"{dest.stem} {status} {rel}")
            if dest.exists() and status in ("text", "partial") and not re.search(
                    r"cancelled|superseded|obsolete|archive", str(rel), re.I):
                ranked = bool(re.search(r"vendor|submittal|product|catalog|schedule|price|manufacturer", str(rel), re.I))
                for code in identifiers(dest.read_text(encoding="utf-8")):
                    bucket = catalog[code.split("-")[0]]
                    if code not in bucket or ranked:
                        bucket[code] = dest.stem, ranked
    (out/"components.json").write_text(json.dumps(parts),encoding="utf-8")
    for filename,records in parts.items():
        print("IFC components.json",filename,dict(Counter(x["type"] for x in records)))
    families = {k: v for k, v in catalog.items() if 1 < len(v) <= 150}
    (out / "codes.json").write_text(json.dumps(families), encoding="utf-8")
    highlights = sorted(families, key=lambda k: sum(r for _, r in families[k].values()), reverse=True)
    for prefix in highlights[:8]:
        values = families[prefix]
        if any(r for _,r in values.values()):
            print("Source identifiers", prefix, "from extracts", sorted({v[0] for v in values.values()})[:5],
                  ", ".join(sorted(values)[:22]))
    packet(out, request, root)


CODE_PATTERN = r"(?<![A-Z0-9-])[A-Z]{2,12}-[0-9]{2,7}(?:-[A-Z0-9]{1,10})*(?![A-Z0-9-])"


def identifiers(text):
    return set(re.findall(CODE_PATTERN, text.upper()))


def named_document(name, request):
    """Match a literal input name despite spacing, extension or punctuation."""
    stem = re.sub(r"[^a-z0-9]+", "", Path(name).stem.lower())
    return len(stem) >= 7 and stem in re.sub(r"[^a-z0-9]+", "", request.lower())


def tagged_rows(lines):
    """Rejoin hanging labels in PDF tables without dropping the original extraction."""
    import decimal
    key=re.compile(r"^\s*([A-Za-z]{1,10}(?:[-.]\w+)*?[-.]?\d+[A-Za-z]?)\s+")
    station=re.compile(r"\b\d+\+\d{2}(?:\.\d+)?\b")
    unit=re.compile(r"(?<![\w.])[-+]?\d[\d,]*\.\d+(?!\w)")
    header=""
    for i,line in enumerate(lines):
        if "station" in line.lower() and re.search(r"rim|elev|invert|level",line,re.I):
            header=line
        first=key.match(line)
        if not first or len(re.findall(r"\d+",line)) < 4:
            continue
        column=first.end()
        if column<5:
            continue
        suffix=[]
        for nxt in lines[i+1:i+5]:
            if abs(len(nxt)-len(nxt.lstrip())-column)>2 or len(nxt.strip())>50 or key.match(nxt):
                break
            suffix.append(nxt.strip())
        mark=station.search(line,column)
        delta=""
        if mark and re.search("rim",header,re.I) and re.search("invert",header,re.I):
            nums=unit.findall(line[mark.end():])
            if 2<=len(nums)<=3:
                levels=[decimal.Decimal(x.replace(",","")) for x in nums]
                delta=f" | rim minus lowest invert = {levels[0]-min(levels[1:])}"
        if not suffix and not delta:
            continue
        split = mark.start() if mark else len(line)
        row=" ".join([line[:split],*suffix,line[split:]])
        yield f"L{i+1} " + " ".join(row.split()) + delta


def schedule_groups(rows, rates=(), lines=()):
    """Group like descriptions with their individual measured values and source IDs."""
    groups=defaultdict(dict)
    for row in rows:
        found=re.match(r"L\d+\s+(\S+)\s+(.+?)\s+\d+\+\d{2}.*rim minus lowest invert = ([-\d.]+)",row)
        if not found:
            continue
        tag, description, difference = found.groups()
        for part in re.split(r"\s*\+\s*", description):
            desc = re.sub(r"\s*\([^)]*\)\s*$","",part).strip().casefold()
            if desc:
                groups[desc][tag]=difference
    families=list(trade_families(groups, rates, lines))
    yield from families
    resolved=set()
    for line in families:
        if line.startswith("FAMILY "):
            noun=line.split()[1].rstrip(":")
        elif line.startswith(("Default diameter","CLASS CONFLICT")):
            resolved.add(noun)
    for label,records in sorted(groups.items()):
        if len(records)>1:
            pairs=", ".join(f"{k}={v}" for k,v in records.items())
            yield f"CANDIDATE GROUP {label} | distinct tags {len(records)} | measured depths {pairs}"
            if label.split()[-1] not in resolved:
                yield from marginal_costs(label,records,rates)


def trade_families(groups, rates, lines):
    """Union tagged objects by the head noun and compare drawing notes to the price class."""
    from decimal import Decimal as D
    buckets=defaultdict(dict)
    for label,records in groups.items():
        terms=re.findall(r"[a-z]{4,}",label)
        if terms:
            buckets[terms[-1]][label]=records
    for noun,labels in sorted(buckets.items()):
        word=re.compile(r"\b"+re.escape(noun)+r"s?\b",re.I)
        relevant=[(code,line) for code,line in rates if word.search(line)]
        if not relevant:
            continue
        merged={k:v for data in labels.values() for k,v in data.items()}
        notes=[]
        sizes=set()
        for i,line in enumerate(lines):
            plain=" ".join(line.split())
            if not word.search(plain) or not re.search(r"\b(all|shall|are|unless|typical)\b",plain,re.I):
                continue
            notes.append(f"L{i+1} {plain}")
            dim=re.search(r"(\d+(?:\.\d+)?)[ -]*(feet|foot|ft|inch|inches|in)\s+(?:inside |outside )?diameter",plain,re.I)
            if dim:
                sizes.add(D(dim[1])*(12 if dim[2].lower().startswith("f") else 1))
        if len(labels)<2 and not notes:
            continue
        yield (f"FAMILY {noun}: {len(merged)} unique tags including special descriptions, "
               f"{', '.join(merged)}. Check applicability to each tag. "
               f"Subgroups (do not add again): " + ", ".join(f"{label}={len(v)}" for label,v in labels.items()))
        yield from notes[:4]
        for note in notes[:4]:
            field=re.search(r"\b(type|grade|class)\s+([a-z0-9-]+)\b",note,re.I)
            if not field:
                continue
            for code,text in relevant:
                rule=re.search(r"\b"+field[1]+r"\s+([a-z0-9-]+)\b",text,re.I)
                if rule and field[2].casefold()!=rule[1].casefold():
                    yield (f"CLASS CONFLICT {noun} {field[1]}: drawing {field[2]} vs "
                           f"{code} {rule[1]}. Not an exact match. Where instructed to retain "
                           "unmatched work, flag and carry its original amount; don't reprice "
                           "using a different class or apply inapplicable extras.")
        if len(sizes)==1:
            size=next(iter(sizes))
            matching=[]
            other_sizes=[]
            bases=[]
            for code,line in relevant:
                dim=re.search(r"(\d+(?:\.\d+)?)[ -]*(?:inch|inches|in)\s+dia",line,re.I)
                if not dim or D(dim[1])==size:
                    matching.append((code,line))
                    price=re.search(r"\b(?:EA|Each|No\.)\s+\$\s*([\d,.]+)",line,re.I)
                    if dim and price:
                        bases.append((code,D(price[1].replace(",",""))))
                else:
                    other_sizes.append(code)
            yield f"Default diameter in inches {size}, possible rates: " + ", ".join(c for c,_ in matching)
            if len(bases)==1:
                code,unit_price=bases[0]
                yield (f"SIZE MATCH {noun}: {size} inch diameter, {code} {len(merged)} EA x "
                       f"{unit_price} = {len(merged)*unit_price}. Check unique tags and replace "
                       f"any carried base for the same objects from incompatible sizes "
                       f"({', '.join(other_sizes)}). A specified diameter and stationed count "
                       "are measurable. Price any applicable excess separately below.")
            yield from marginal_costs(noun,merged,matching)


def gradient_runs(lines,rates):
    """Link size and material across notes specifying end levels and grade."""
    from decimal import Decimal as D, ROUND_CEILING
    size=re.compile(r'\b(\d+(?:\.\d+)?)\s*[- ]?\s*(″|"|inches|inch|in\.?|mm)\s+([A-Z]{2,10})\b')
    def key(m):
        return (D(m[1]),'mm' if m[2]=='mm' else 'in',m[3])
    prices={}
    for code,line in rates:
        tag=size.search(line)
        unit=re.search(r'\b(LF|FT|m)\s+\$\s*([\d,]+(?:\.\d+)?)',line)
        if tag and unit:
            prices[key(tag)]=code,unit[1],D(unit[2].replace(',',''))
    if not prices:
        return
    levels=defaultdict(set)
    slopes=defaultdict(set)
    for i,line in enumerate(lines):
        match=size.search(line)
        if not match or key(match) not in prices:
            continue
        target=key(match)
        note=line
        for cont in lines[i+1:i+4]:
            if not cont.strip() or re.match(r'^\s*(?:[•*-]|Detail\b|Sheet\b)',cont) or size.search(cont):
                break
            note+=" "+cont
        note=" ".join(note.split())
        slope=re.search(r'\b(?:sloped?|grade)\b[^\d%]{0,15}(\d+(?:\.\d+)?)\s*%',note,re.I)
        if slope and D(slope[1])>0:
            slopes[target].add((i+1,D(slope[1])))
        if len(re.findall(r'\b(?:invert|elev(?:ation)?|level)\b',note,re.I))>=2:
            nums=re.findall(r'\b(\d[\d,]*\.\d+)\s*(′|\x27|ft\b|m\b)',note)
            if len(nums)==2:
                levels[target].add((i+1,*(D(x.replace(",","")) for x,u in nums),nums[0][1],nums[1][1]))
    for tag in sorted(set(levels)&set(slopes)):
        code,unit,price=prices[tag]
        for line,a,b,u,v in sorted(levels[tag])[:3]:
            if (u=='m')!=(v=='m') or (u=='m')!=(unit=='m') or a==b:
                continue
            for drawing,pct in sorted(slopes[tag])[:3]:
                run=abs(a-b)*100/pct
                ceil=run.to_integral_value(rounding=ROUND_CEILING)
                yield (f"POTENTIAL LINEAR WORK {tag[0]} {tag[1]} {tag[2]}: confirm same endpoints "
                       f"and new vs existing scope. Levels L{line} and gradient L{drawing}: "
                       f"|{a} - {b}| / ({pct}/100) = {run:.4f} {unit}. If rounding up: "
                       f"{code} {ceil} {unit} x {price} = {ceil*price}. Check omission vs original.")


def detail_specs(lines, rates):
    """Pair detail material stacks with similarly named pay items for an exact-scope check."""
    for i,line in enumerate(lines):
        name=re.match(r"^\s*Detail\s*[:—–-]\s*(.+)$",line,re.I)
        if not name:
            continue
        words=set(re.findall(r"[a-z]{4,}",name[1].lower()))
        if not words:
            continue
        matches=[code for code,row in rates if words.issubset(re.findall(r"[a-z]{4,}",row.lower()))]
        if matches:
            yield (f"L{i+1} Verify material and layers before using {', '.join(matches)}: "
                   + " ".join(" ".join(lines[i:i+6]).split())[:470])


def marginal_costs(label, records, rates):
    """Compute potential excess quantities separately per measured object, before rounding."""
    from decimal import Decimal as D
    nouns = {w for w in re.findall(r"[a-z]+",label.lower()) if len(w)>3}
    if not nouns:
        return
    limits,extras={},{}
    for src,text in rates:
        if not nouns.intersection(re.findall(r"[a-z]+",text.lower())):
            continue
        band=re.search(r"(?:depth|height|length)\s*(?:≤|<=|up to|not over)\s*(\d+(?:\.\d+)?)\s*(ft|m|in|mm)\b",text,re.I)
        if band:
            limits[src]=(D(band[1]),band[2])
        rate=re.search(r"\$\s*([\d,]+(?:\.\d+)?)",text)
        if rate and re.search(r"\b(?:additional|extra|beyond|excess)\b",text,re.I):
            extras[src]=D(rate[1].replace(",",""))
    for base,(threshold,unit) in list(limits.items())[:6]:
        over={tag:D(v)-threshold for tag,v in records.items() if D(v)>threshold}
        qty=sum(over.values(),D(0))
        if not qty:
            continue
        charges=", ".join(f"{code} at {price}: {qty*price}" for code,price in list(extras.items())[:4])
        yield (f"Check class and units: base {base}, {threshold} {unit} included per "
               f"object. Positive excess {qty} {unit} across {len(over)} tags. "
               + (f"Separate line required if applicable, unrounded: {charges}. "
                  f"Basis: {', '.join(str(k)+'='+str(v) for k,v in over.items())}."
                  if charges else "Check whether extra pricing is available."))


def data_layout(name, lines):
    if name.lower().endswith((".csv",".tsv")) and lines:
        delim='\t' if name.lower().endswith(".tsv") else ','
        for n,row in enumerate(csv.reader(lines[:30],delimiter=delim)):
            if len(row)>1 and not row[0].lstrip().startswith('#'):
                yield (f"Skip {n} leading records. " if n else "")+"Headers: "+delim.join(row)[:430]
                break
    elif name.lower().endswith((".xlsx",".xlsm")):
        for i,line in enumerate(lines):
            if line.startswith("--- sheet "):
                header=[]
                for row in lines[i+1:i+14]:
                    if row.startswith("--- sheet "):
                        break
                    cols=re.findall(r"(?:^\d+ |\| )([A-Z]+\d+)=([^|]+)",row)
                    words=[(c,v.strip()) for c,v in cols if re.match(r"[a-zA-Z]",v.strip())]
                    if len(words)>len(header) and len(words)*2>=len(cols):
                        header=words
                yield line+" "+" | ".join(c+"="+v for c,v in header)[:420]


def catalog_links(candidates):
    """Join the same model identifier across rating sheets, quotations and data books."""
    links=defaultdict(dict)
    families=defaultdict(set)
    for _,name,key,lines in candidates:
        if not re.search(r"vendor|submittal|catalog|product|manufacturer|procurement|price",name,re.I):
            continue
        sheet=""
        for i,row in enumerate(lines,1):
            if row.startswith("--- "):
                sheet=row.strip("- ")
                continue
            if len(re.findall(r"\d+",row))<4:
                continue
            codes=identifiers(row)
            if len(codes)!=1:
                continue
            code,=codes
            if not re.search(r"\d{2,}",code):
                continue
            families[code.split('-')[0]].add(code)
            links[code].setdefault(key,f"{key} {sheet} L{i} "+" ".join(row.split())[:190])
    for code,rows in sorted(links.items()):
        if len(rows)>1 and len(families[code.split('-')[0]])>1:
            yield "MATCHED MODEL "+code+"\n"+"\n".join(list(rows.values())[:4])


def crosswalk(candidates, request):
    """Keep all line codes under referenced numbered sections together across documents."""
    sections = set(re.findall(r"\b(?:section|chapter|division|part|schedule|table|article)\s+(\d{1,3})\b",request,re.I))
    groups = defaultdict(list)
    tags=[]
    rates=[]
    documents=[]
    for _,name,key,lines in candidates:
        if name.lower().endswith(".pdf"):
            block=list(tagged_rows(lines))
            if block or named_document(name,request):
                documents.append((name,key,block,lines))
        for num,line in enumerate(lines,1):
            match = re.match(r"^\s*(?:\d+\s+[A-Z]{1,3}\d+=)?(\d{1,3})\.(\d{2,4})(?=\s|$)",line)
            if not match or match[1] not in sections or len(line.strip()) < 14:
                continue
            code=match[1]+"."+match[2]
            if "$" in line:
                rates.append((code+"@"+key,line))
            if len(groups[code]) < 6:
                groups[code].append(f"{key} L{num} " + " ".join(line.split())[:360])
    for name,key,block,lines in documents:
        block=(list(gradient_runs(lines,rates))+list(detail_specs(lines,rates))
               +list(schedule_groups(block,rates,lines))+block)
        if not block:
            continue
        tags.append((named_document(name,request),"EXTRACT "+key+" "+name+"\n"+"\n".join(block[:75])))
    items = sorted(groups.items())
    codes="\n".join(row for _,rows in items for row in rows)[:12000]
    layouts=[]
    for _,name,key,lines in sorted(candidates,reverse=True):
        schema=list(data_layout(name,lines))
        if schema:
            layouts.append("EXTRACT "+key+" "+name+"\n"+"\n".join(schema))
    restricted=re.findall(r"\b(?:stay (?:with)?in|restrict(?:ed)? to|only|limit(?:ed)? to|confined to)\s+(?:the\s+)?"
                          r"(?:section|chapter|division|part)\s+(\d{1,3})\b",request,re.I)
    guard=""
    if len(set(restricted))==1 and sections==set(restricted) and rates:
        guard=(f"LIMITED PRICING SCOPE: {restricted[0]}. Verify all new codes belong to this "
               "section. Flag out-of-scope work separately without adding a cost from another "
               "section. Carry through untouched totals as directed. Follow the actual brief.\n")
    return (guard+codes+"\n"+"\n".join(t for _,t in sorted(tags,reverse=True))[:8500]
            +"\n"+"\n".join(catalog_links(candidates))[:4500]
            +"\n"+"\n".join(layouts)[:5400]).strip()


def interfaces(out, candidates):
    """Expose machine-readable input layouts and client-provided output examples."""
    contracts, summaries = {}, []
    for _, name, key, lines in candidates:
        path = Path(name)
        ext = path.suffix.lower()
        if ext not in ('.json','.md','.xml','.csv','.tsv','.xlsx','.xlsm'):
            continue
        text = "\n".join(lines)
        priority = 0
        if ext == '.md' and ('~~~json' in text or chr(96)*3+'json' in text or
                re.search('schema|contract|standard|parameter|template', name, re.I)):
            priority = 4
            for match in re.finditer(r'(?:\x60{3}|~{3})json\s+([\s\S]*?)(?:\x60{3}|~{3})', text, re.I):
                names = re.findall(r'([\w.-]+\.json)\b',text[:match.start()][-500:],re.I)
                if names:
                    try:
                        example = json.loads(match.group(1))
                        contracts[names[-1]] = {'example': example}
                    except ValueError:
                        pass
        elif ext == '.json' and re.search(r'schema|template|contract',name,re.I):
            priority = 5
            try:
                spec = json.loads(text)
                fields = spec.get('columns') if isinstance(spec,dict) else None
                if isinstance(fields,list) and all(isinstance(c,str) for c in fields):
                    label = re.search(r'[\w.-]+\.csv\b',str(spec.get('title','')),re.I)
                    if label:
                        contracts[label.group()] = {'columns': fields}
            except ValueError:
                pass
        elif ext == '.xml':
            priority = 3 if len(text)<44000 else 1
            try:
                tree = ET.fromstring(text)
                ids = [x.attrib.get('id') for x in tree.iter() if x.attrib.get('id')]
                text = f"root={tree.tag} children={len(tree)} ids={ids[:80]}\n"+text
            except ET.ParseError:
                pass
        elif ext in ('.csv','.tsv','.xlsx','.xlsm'):
            priority = 2
            text = str(len(lines))+" nonempty lines\n"+"\n".join(lines[:10]+[x for x in lines[10:] if x.startswith('--- sheet ')][:20])
        if priority:
            cap = 25000 if priority >= 3 else 1300
            summaries.append((priority, f"LAYOUT {key} {name}\n"+text[:cap]))
    (out/'interfaces.json').write_text(json.dumps(contracts),encoding="utf8")
    if summaries:
        return "INPUT LAYOUTS AND CLIENT INTERFACES (respect exact key case and nesting)\n"+(
            "\n".join(x for _,x in sorted(summaries,reverse=True)))[:44500]+"\n"
    return ""


def focus(out, candidates, request):
    """Keep context around clauses and give named files preference over incidental mentions."""
    selected = []
    for score, name, key, lines in candidates:
        priority = 30 if named_document(name, request) else 0
        if name.lower().endswith((".ifc",".ply")):
            priority += 12
        if name.lower().endswith(".dxf"):
            priority+=6
        if re.search(r"allocation|confirmation|amendment|authority|coordination|[\\/](?:site|specs)[\\/].*\.docx",name,re.I):
            priority+=8
        if re.search(r"(?:unit|published|rate)[ _-](?:price|cost|schedule)|price[ _-]schedule", name, re.I):
            priority += 14
        if re.search(r"design[ _-]criteria|project[ _-]?spec|[\\/]owner[\\/]|addend|transmittal|rfi-|template",name,re.I):
            priority += 11
        if re.search(r"basis|procurement|schedule|submittal|vendor|commission|survey|study|amendment|one.line|treatment",name,re.I):
            priority += 4
        if re.search(r"prelim|historical|draft|example|sample",name,re.I):
            priority -= 6
        selected.append((priority,score,name,key,lines))
    # Export whole short documents where possible. Avoid slicing a table at its first row.
    result = []
    paired = crosswalk(candidates,request)
    (out/"items.txt").write_text(paired,encoding="utf-8")
    layout = interfaces(out, candidates)
    left = 140000
    for priority,score,name,key,lines in sorted(selected,reverse=True):
        if left < 600:
            break
        if priority <= 0 and score < 5:
            continue
        limit = 46000 if priority >= 14 else 25000 if priority >= 10 else 4800
        body = "\n".join(" ".join(x.split()) for x in lines)
        limit = min(left,limit)
        if len(body) > limit:
            # Prefer intact sections that the brief refers to before sampling the remainder.
            sections = re.split(r"(?=^--- (?:page|sheet) )", body, flags=re.M)
            labels = set(re.findall(r"\b[A-Za-z]{1,5}-\d{1,5}\b",request.lower()))
            selected = {}
            space = limit
            for i, section in sorted(enumerate(sections),
                    key=lambda p: -len(labels.intersection(re.findall(
                        r"\b[A-Za-z]{1,5}-\d{1,5}\b",p[1].lower())))):
                if section and len(section) <= space:
                    selected[i] = section
                    space -= len(section)
            if selected:
                body = "[partial, see full extract]\n" + "".join(selected[i] for i in sorted(selected))
            else:
                body = body[:limit*2//3]+"\n[...see full extract...]\n"+body[-limit//3:]
        result.append(f"EXTRACT {key} {name}\n{body}")
        left -= len(result[-1].encode("utf-8"))
    if layout:
        result.insert(1,layout)
    (out / "focus.txt").write_text("\n\n".join(result), encoding="utf-8")


def clause_index(name, lines):
    """Locate printed article numbers, preserving the original document wording."""
    if not name.lower().endswith((".pdf",".docx")):
        return
    text=[re.sub(r"^p\d+\s+",""," ".join(x.split())) for x in lines]
    title=next((s for s in text[:5] if s and not s.startswith("---")), "")
    label=re.match(r"(?i)^(section \d\d \d\d \d\d|[a-z]{2,}(?:-[a-z0-9]+)+)(?:\s|$)",title)
    if not label:
        return
    ref=label[1]
    markers=[]
    for idx,line in enumerate(text):
        hit=re.match(r"^(\d{1,2}(?:\.\d{1,3}){1,3})\.?\s+([A-Za-z].+)",line)
        if hit:
            markers.append((idx,hit[1],hit[2]))
        elif head:=re.match(r"^(\d{1,2})\.\s+([A-Z].+)",line):
            markers.append((idx,head[1],head[2]))
        elif line.startswith("--- page") or re.match(r"^PART \d+ ",line):
            markers.append((idx,"",""))
    for (i,number,start),(j,_,_) in zip(markers,markers[1:]+[(len(text),"","")]):
        if not number:
            continue
        passage=" ".join([start]+[t for t in text[i+1:j]
                         if not (t.startswith(ref) and re.search(r"\bpage \d+$",t,re.I))])
        if len(passage)<32 or re.search(r"\.{4,}",passage):
            continue
        yield ref,number,i+1,passage[:550]


def original_totals(root,candidates,request):
    """Compute original subtotals and trace rounding cells before any edits."""
    tools={}
    exec(OUTPUT_HELPERS,tools)
    for _,name,key,lines in candidates:
        if not name.lower().endswith((".xlsx",".xlsm")) or not named_document(name,request):
            continue
        sheet=None
        totals=defaultdict(dict)
        for row in lines:
            if row.startswith("--- sheet "):
                sheet=row[10:-4]
            if not sheet or not re.search(r"(?:\b(?:sub)?total\b|==CEILING\()",row,re.I):
                continue
            for cell,formula in re.findall(r"\b([A-Z]+\d+)==([^|]+)",row):
                totals[sheet][cell]=(" ".join(row.split())[:80],formula.strip())
        for sheet,lookup in list(totals.items())[:6]:
            if not lookup or len(lookup)>100:
                continue
            try:
                values=tools['recalc'](root/name,sheet,lookup)
            except Exception:
                continue
            yield f"RECALCULATED ORIGINAL {key} sheet {sheet}: exact baseline before changes."
            for cell,v in values.items():
                hint,formula=lookup[cell]
                yield f"BASE {cell} = {v:.4f} from {formula} | {hint}"
            yield ("Cross-foot in Python: revised section = original section + sum of net line changes "
                   "= sum of all retained, replaced and added extensions. Recompute linked totals "
                   "using recalc with revised subtotal as override, then apply final rounding only once.")


def packet(out, request="", root=None):
    """Bound the second reading to pertinent passages across multiple documents."""
    candidates = []
    priority = re.compile(r"criteria|basis|standard|requirements|specification|addend|rfi|memo|schedule|cost|estim|policy|authority|govern|design|transmittal", re.I)
    normative = re.compile(r"criteria|basis|standard|requirements|specs?[/_. -]|addend|rfi|mandate|policy|authority|govern|codes?[/_. -]|transmittal|clarification", re.I)
    rule = re.compile(r"shall|must|require|supersed|instead|adopt|limit|at least|maximum|minimum|prohibit|permitted|revision|govern|exception|\d\s*(?:%|°|fps|psf|kW|MPa)|\$\s*\d", re.I)
    with (out / "index.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = row["original"]
            if (row["status"] not in ("text", "partial") or
                    re.search(r"cancelled|superseded|obsolete|archive|(?:^|/)task\.md$", name, re.I)):
                continue
            src = out / row["extract"]
            content = src.read_text(encoding="utf-8").splitlines()
            if not content:
                continue
            score = 3 * bool(priority.search(name)) + int(name.lower().endswith((".docx", ".pdf")))
            if normative.search(name):
                score += 5
            if re.search(r"allocation|confirmation|amendment|governing|service.letter|[\\/]site[\\/].*\.docx",name,re.I):
                score += 6
            if name.lower().endswith(".dxf"):
                score += 4
            score += min(2, sum(bool(rule.search(line)) for line in content[:100]) / 12)
            if named_document(name,request):
                score += 12
            candidates.append((score, name, src.stem, content))
    focus(out, candidates, request)
    if root and re.search(r"\b(?:reconciliation|audit|subtotal|corrected|revised)\b",request,re.I):
        baseline="\n".join(original_totals(root,candidates,request))
        if baseline:
            target=out/"items.txt"
            first,_,rest=target.read_text(encoding="utf8").partition("\n")
            target.write_text(first+"\n"+baseline[:4500]+"\n"+rest,encoding="utf8")
    anchors=[]
    for _,name,key,content in sorted(candidates,reverse=True):
        for ref,number,idx,text in clause_index(name,content):
            anchors.append(dict(source=key,document=ref,clause=number,line=idx,text=text))
            if len(anchors)>=350:
                break
        if len(anchors)>=350:
            break
    (out/"articles.json").write_text(json.dumps(anchors,ensure_ascii=False),encoding="utf8")
    result = {}
    remaining = 101000
    for score, name, key, content in sorted(candidates, reverse=True):
        if remaining < 700:
            break
        indices = set(range(min(10, len(content))))
        for i, line in enumerate(content):
            if rule.search(line):
                indices.update(range(max(i - 2, 0), min(i + 2, len(content))))
        if len(indices) < 25:
            indices.update(range(min(50, len(content))))
        budget = min(remaining, 21000 if score >= 12 or re.search(r"design[ _-]criteria|/owner/",name,re.I)
                     else 7700 if score >= 7 else (4700 if score >= 3 else 1800))
        if name.lower().endswith((".docx",".pdf",".dxf")) and len(content)<650:
            if any(a["source"]==key for a in anchors):
                budget=min(remaining,max(budget,12000 if score>=7 else 5800))
            if sum(len(line)+6 for line in content)<=budget:
                indices.update(range(len(content)))
            else:
                for a in anchors:
                    if a["source"]==key:
                        indices.update(range(a["line"]-1,min(a["line"]+2,len(content))))
        live = sorted(indices)
        if sum(len(content[i]) for i in live) > budget * 2:
            # Avoid spending the entire budget on front matter and table-of-contents lines.
            hits = [i for i in live if rule.search(content[i]) and "....." not in content[i]]
            size = max(10, budget // 180)
            sample = hits if len(hits) <= size else [hits[i*len(hits)//size] for i in range(size)]
            live = sorted(set(live[:5]).union(sample, (i-1 for i in sample if i)))
        excerpt = "\n".join(f"{i+1}: " + " ".join(content[i].split()) for i in live)[:budget]
        result[key] = name + "\n" + excerpt
        remaining -= len(result[key])
    (out / "packet.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    import sys
    index(sys.argv[1], globals().get("REQUEST", ""))
