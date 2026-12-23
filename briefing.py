"""Prepare primary records and editable notes inside the task workspace."""
import re
from pathlib import PurePosixPath


def edited_note(document,changes):
    """Apply a bounded set of line edits against the original draft, preserving everything else."""
    lines=document.splitlines()
    updates={}
    if not isinstance(changes,list) or not changes:return None
    for item in changes:
        if not isinstance(item,dict):return None
        line=item.get("line")
        if type(line)!=int or not 1<=line<=len(lines) or line in updates:return None
        value=item.get("text")
        if not isinstance(value,str) or not value.strip() or len(value)>5500:return None
        if item.get("mode")=="after":
            value=lines[line-1]+"\n"+value
        elif item.get("mode")!="replace":return None
        old=lines[line-1].strip()
        if old.startswith("|") and value.splitlines()[0].count("|")!=old.count("|"):return None
        updates[line]=value
    result="\n".join(updates.get(i,row) for i,row in enumerate(lines,1))
    if .85*len(document)<=len(result)<1.65*len(document):return result


def document_path(request, workdir):
    root = PurePosixPath(workdir)
    if not any(root.is_relative_to(p) for p in ("/filesystem", "/app/files")):
        return
    pattern = (r"(?:sav(?:e|ed)(?:\s+(?:the\s+)?(?:finished\s+)?(?:it|record|memo|letter|report|document|note))?"
               r"\s+(?:as|to)|(?:word\s+)?document\s+named|deliver(?:able)?\s+to)\s+"
               r"[ *\x22'\x60]*([^*\x22'\x60\n]{1,210}?\.docx)\b")
    for name in reversed(re.findall(pattern, request, re.I)):
        path = root/name.strip()
        if ".." not in path.parts and (path.is_relative_to(root) or path.is_relative_to('/filesystem')):
            return str(path)
    if re.search(r"\bmemo(randum)?\b", request, re.I) and re.search(r"under [\x60]*output/", request, re.I):
        return str(root/"output"/"Technical_Memorandum.docx")


DOSSIER = r"""
from pathlib import Path
import re,sys,csv,collections,math
out=Path(sys.argv[1])
request=sys.stdin.read()
preferred=re.findall(r'\b\d{3}\b',' '.join(re.findall(r'^SOURCES.*$',request,re.M)))
def words(s):
    return set(re.findall('[a-z0-9]{3,}',s.lower()))
docs=[]
for key,name,size,status in list(csv.reader((out/'index.csv').open()))[1:]:
    p=out/key
    if not p.is_file() or not p.stat().st_size: continue
    text=re.sub('[ \t]+',' ',p.read_text(errors='replace'))
    docs.append((key,name,text,words(name),words(text[:50000])))
df=collections.Counter(w for _,_,_,a,b in docs for w in a|b)
terms=words(request)
weights={w:math.log((1+len(docs))/(1+df[w]))+.25 for w in terms}
def score(d):
    key,name,text,a,b=d
    s=sum(weights[w] for w in b&terms)+sum(weights[w]*5 for w in a&terms)
    if Path(name).name.lower() in request.lower(): s+=150
    if key[:-4] in preferred:s+=max(30,240-9*preferred.index(key[:-4]))
    if re.search(r'standard|procedure|govern|sop\b|manual|criteria|design.basis|specification|addend|template|register|protocol|amend|tariff|policy|qa/|rfi|bulletin|correction',name,re.I): s+=20
    if re.search(r'\.(csv|txt)$|log\.|setup|runs?|settings|output|observation|calculation|sheet|result|monitor|test|detail|drawings|section|appendix|field',name,re.I): s+=16
    if re.search('superseded|obsolete|archive|cancelled',name,re.I): s-=40
    if re.search(r'\.(pdf|eml|docx)$|drawing|spec|detail|minutes|reference|checklist|dict|qa|sop|correspondence|dispos|inspection',name,re.I):
        s+=14
    if re.search(r'revision|revis|approval|attachment|correction|clarification|terms|comment|addend|govern|rfi|standard',name,re.I): s+=16
    return -s,key
docs.sort(key=score)
seen=set()
pool=[]
for key,name,text,a,b in docs:
    if text in seen: continue
    seen.add(text)
    lines=text.splitlines()
    pool.append((key,name,lines))
def pack(entries,budget):
    chunks=[]
    used=0
    for i,(key,name,lines) in enumerate(entries):
        # Reserve space for every file. Rank containing paragraphs, with adjacent rows for context.
        available=budget-used
        remaining=len(entries)-i
        numerical=bool(re.search(r'\b(?:mesh|convergence|transient|resolution|plume|validation|solver)\b',request,re.I))
        primary=bool(re.search(r'[/\\](case|logs|verification|reports|data)[/\\]|(?:log\.|Dict\b|grid|setup|settings)',name,re.I))
        boost=2.9 if numerical and primary else 1.7 if i<10 else 1.12
        room=min(31000,int((available/remaining)*boost))
        if room<100:break
        joined='\n'.join(lines)
        if len(joined)>room:
            def merit(j):
                s=lines[j]
                overlap=words(s)&terms
                score=sum(weights[w] for w in overlap)
                if re.search(r'\b(shall|must|except|hold|subject to|contingent|require[ds]?|prior to|approved|condition|prohibit|before|pending|notice|in lieu|deadline|revoked|revised|supersede|bound|maximum|minimum|waiver|correction|revision)\b',s,re.I):
                    score+=2.2
                if re.search(r'\d+[./-]\d+',s):score+=.4
                if numerical and re.search(r'local|region|sampling|refin|background|cell|resolved|energy|diameter|'
                    r'heat release|temperature|ambient|atmospher|elevation|pressure|turbul|probe|radiation|'
                    r'spectrum|wavelength|angular|solver|time.?step|relaxation|tolerance|frequency|courant|'
                    r'iterations|boundary|zone|method|validation|period|precision|wind speed',s,re.I):
                    score+=3.2
                return -score
            ranked=sorted(range(len(lines)),key=merit)
            ids=set()
            count=0
            for k in list(range(min(3,len(lines))))+ranked:
                for j in [k,k-1,k+1]:
                    if j<0 or j>=len(lines) or j in ids: continue
                    delta=len(lines[j])+1
                    if count+delta<=room:
                        ids.add(j)
                        count+=delta
                if count>=room-60:break
            joined='(excerpt)\n'+('\n'.join(lines[j] for j in sorted(ids)) or joined[:room])
        chunk='\n=== '+key+' '+name+' ===\n'+joined
        chunks.append(chunk)
        used+=len(chunk)
    return ''.join(chunks)
(out/'dossier.txt').write_text(pack(pool,208000))
for i in (0,1):
    (out/('audit%d.txt'%i)).write_text(pack(pool[i::2],159000))
print(len(pool),len(docs))
"""

CROSS_REFERENCES=r"""
from pathlib import Path
import re,sys,csv,math,collections
scratch=Path(sys.argv[1])
task,_,notes=sys.stdin.read().partition('\n--LEADS--\n')
def anchors(text):
    clean=re.sub(r'\b[A-Z]{1,3}\d+=','',text)
    codes=re.findall(r'(?<!\w)(?:[A-Za-z]{1,10}[-_/]?\d[\w-]{1,24}|\d+[A-Za-z]{2,}\d[\w-]*)(?!\w)',clean)
    names=re.findall(r'\b[A-Z][A-Za-z]{3,}\b',clean)
    return set(v.lower() for v in codes+names)
lead=anchors(task)
terms=lead|anchors(notes)
corpus=[]
seen=set()
for key,name,size,status in list(csv.reader((scratch/'index.csv').open()))[1:]:
    path=scratch/key
    if not path.is_file():continue
    lines=path.read_text(errors='replace')
    if not lines or lines in seen:continue
    seen.add(lines)
    rows=lines.splitlines()
    corpus.append((name,rows,[anchors(line)&terms for line in rows]))
df=collections.Counter(t for _,_,tags in corpus for t in set().union(*tags))
weight={t:math.log((len(corpus)+2)/(n+1))*(4 if t in lead else 1) for t,n in df.items()}
ranked=[]
for i,(name,rows,tags) in enumerate(corpus):
    for j,t in enumerate(tags):
        special=bool(re.search(r'calendar|agenda|filing|resolution|condition|determination|approval|'
            r'letter|hearing|addendum|amendment|[Ss]ervice [Aa]greement|[Ii]nspection|[Mm]inutes|'
            r'correspondence|[Rr]evision|log\.|verification|field.report|recorded|commission|site.met|'
            r'one.line|protection|test.report|settings|reference.case|laboratory',name,re.I))
        mandatory=re.search(r'\b(?:days?|deadline|due|resolution|refinement|zone|notwithstanding|'
            r'prohibited|subject to|prior to|mandatory|approval|waiver|prerequisite|requires?|submission|'
            r'hearing|calibration|pending|sample|measured|accepted|frequency|density|installed|authorized|'
            r'issued|executed|amended|notice|shall|approved|effective|access|operating|recorded|clearance)\b',
            rows[j],re.I)
        if not t and not (mandatory and special):continue
        value=sum(weight[w] for w in t)
        if mandatory and special:value+=8
        if re.search(r'substitut|amend|pending|revise|hold|supersed|replac|revoke|clearance|prohibit|require|condition|deviat|shall|except|missing|discrep|as.built|field|adopt|suspend|defect|reject|approval|dispute|cancel|satisf|contingen|calibrat|measur|witness|addition|addend',rows[j],re.I):
            value+=5
        if re.search(r'\.(eml|csv|xlsx|xlsm|tsv|txt)$',name,re.I):value+=1.5
        ranked.append((-value,i,j))
selected=collections.defaultdict(set)
sizes=collections.Counter()
budget=61000
for _,i,k in sorted(ranked):
    if budget<100:break
    rows=corpus[i][1]
    if sizes[i]>5600:continue
    for j in [k,k-1,k+1]:
        if 0<=j<len(rows) and j not in selected[i]:
            selected[i].add(j)
            length=min(1700,len(rows[j]))+10
            sizes[i]+=length
            budget-=length
out=[]
for i,ids in selected.items():
    name,rows,_=corpus[i]
    out.append('\n'+name)
    out.extend(str(j+1)+' '+rows[j][:1700] for j in sorted(ids))
(scratch/'matches.txt').write_text('\n'.join(out))
print(len(out))
"""


PLATES=r"""
from pathlib import Path
import json,sys,csv,re
out,root=map(Path,sys.argv[1:3])
q=sys.stdin.read().lower()
scans=q.startswith('scans-only\n')
def words(x):return set(re.findall(r'[a-z0-9]{3,}',x.lower()))
stack=[]
for key,name,size,status in list(csv.reader((out/'index.csv').open()))[1:]:
    p=root/name
    if not p.is_file() or p.is_symlink() or str(p.resolve())!=str(p) or p.stat().st_size>15000000:
        continue
    ext=p.suffix.lower()
    if scans and (ext!='.pdf' or status=='text'):continue
    if ext not in ('.jpeg','.jpg','.png','.pdf'):continue
    if re.search(r'archive|superseded|obsolete',name,re.I):continue
    desc=(out/key).read_text(errors='replace')[:6500] if (out/key).exists() else ''
    s=len(words(name)&words(q))*7+len(words(desc)&words(q))
    if re.search(r'drawing|detail|plan\b|section|one.?line|schematic|diagram|profile|sketch|figure|exhibit',name,re.I):s+=18
    if ext!='.pdf' or not desc.strip():s+=20
    if p.name.lower() in q:s+=42
    if key[:-4] in re.findall(r'\b\d{3}\b',' '.join(re.findall(r'^plates.*$',q,re.M))):s+=160
    stack.append((s,p))
results=[]
for _,p in sorted(stack,reverse=True)[:8 if scans else 5]:
    try:
        import shutil,subprocess,io
        if p.suffix.lower()=='.pdf' and shutil.which('pdftoppm'):
            data=subprocess.check_output(['pdftoppm','-jpeg','-singlefile','-scale-to','1800',str(p)],timeout=5)
        elif p.suffix.lower()!='.pdf':
            from PIL import Image
            b=io.BytesIO()
            with Image.open(p) as im:
                im.thumbnail((1850,1850))
                im.convert("RGB").save(b,format='JPEG',quality=85)
            data=b.getvalue()
        else:
            import fitz
            with fitz.open(p) as pdf:
                page=pdf[0]
                factor=min(3.0,1850/max(page.rect.height,page.rect.width))
                pix=page.get_pixmap(matrix=fitz.Matrix(factor,factor),alpha=False)
                data=pix.tobytes('jpeg',jpg_quality=82)
        if not data.startswith(bytes([255,216])):continue
        if len(data)>1300000:continue
        filename='plate'+str(len(results))+'.jpg'
        (out/filename).write_bytes(data)
        results.append([filename,str(p.relative_to(root))])
    except Exception:
        continue
print(json.dumps(results))
"""


RENDER = r"""
from pathlib import Path
import sys,re,zipfile
sys.path.insert(0,sys.argv[2])
from designio import memo
from docx import Document
p=Path(sys.argv[1])
text=sys.stdin.read().strip()
assert len(text)>350
def clean(t):
    return re.sub(r'\*\*(.*?)\*\*',r'\1',t).replace(chr(96),'').strip()
blocks=[]
pending=[]
for line in text.splitlines()+['']:
    line=line.strip()
    if line.startswith('|') and line.count('|')>1:
        if not re.fullmatch(r'[-| :]+',line):pending.append([clean(c) for c in line.strip('|').split('|')])
        continue
    if pending:
        width=max(map(len,pending))
        blocks.append([row+['']*(width-len(row)) for row in pending])
        pending=[]
    if not line or line.startswith(chr(96)*3) or line=='---': continue
    blocks.append(('# ' if line.startswith('#') else '')+clean(line.lstrip('#')))
title=blocks.pop(0).lstrip('# ') if blocks and isinstance(blocks[0],str) else p.stem
memo(p,title,blocks)
assert zipfile.ZipFile(p).testzip() is None
doc=Document(p)
print(p,len(doc.paragraphs),len(doc.tables))
"""
