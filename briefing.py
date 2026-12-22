"""Prepare primary records and editable notes inside the task workspace."""
import re
from pathlib import PurePosixPath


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
def words(s):
    return set(re.findall('[a-z0-9]{3,}',s.lower()))
docs=[]
for key,name,size,status in list(csv.reader((out/'index.csv').open()))[1:]:
    p=out/key
    if not p.is_file() or not p.stat().st_size: continue
    text=p.read_text(errors='replace')
    docs.append((key,name,text,words(name),words(text[:50000])))
df=collections.Counter(w for _,_,_,a,b in docs for w in a|b)
terms=words(request)
weights={w:math.log((1+len(docs))/(1+df[w]))+.25 for w in terms}
def score(d):
    key,name,text,a,b=d
    s=sum(weights[w] for w in b&terms)+sum(weights[w]*5 for w in a&terms)
    if Path(name).name.lower() in request.lower(): s+=150
    if re.search(r'standard|procedure|govern|sop\b|manual|criteria|design.basis|specification|addend|template|register|protocol|amend|tariff|policy|qa/|rfi|bulletin|correction',name,re.I): s+=20
    if re.search('superseded|obsolete|archive|cancelled',name,re.I): s-=40
    if re.search(r'\.(pdf|eml|docx)$|drawing|spec|detail|minutes|reference|checklist|dict|qa|sop|correspondence|dispos|inspection',name,re.I):
        s+=14
    if re.search(r'revision|revis|approval|attachment|correction|clarification|terms|comment|addend|govern|rfi|standard',name,re.I): s+=16
    return -s,key
docs.sort(key=score)
seen=set()
chunks=[]
balance=296000
for i,(key,name,text,_,_) in enumerate(docs):
    if balance<500: break
    if text in seen: continue
    seen.add(text)
    room=min(balance,15500 if i<7 else (8850 if i<18 else 6100))
    # Bracket the relevant file with rows that would otherwise vanish below a long schedule.
    if name.lower().endswith(('.eml','.txt','.docx')) and len(text)<22000:
        room=min(balance,len(text)+1)
    if len(text)>room:
        lines=text.splitlines()
        rank=sorted(range(len(lines)),key=lambda j: -sum(weights[w] for w in words(lines[j])&terms))
        ids=set()
        used=0
        for k in list(range(min(6,len(lines))))+list(range(max(0,len(lines)-5),len(lines)))+rank:
            for j in [k,k-1,k+1]:
                if j<0 or j>=len(lines) or j in ids:continue
                n=len(lines[j])+1
                if used+n<room: ids.add(j); used+=n
            if used>room-80:break
        text="(excerpt)\n"+("\n".join(lines[j] for j in sorted(ids)) or text[:room])
    chunks.append('\n=== '+key+' '+name+' ===\n'+text)
    balance-=len(chunks[-1])
(out/'dossier.txt').write_text(''.join(chunks))
print(len(chunks),len(docs))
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
