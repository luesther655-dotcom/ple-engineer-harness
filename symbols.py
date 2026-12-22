"""Count repeated raster symbols against a user-provided legend at printed scale."""

ANALYSE=r"""
from PIL import Image
import sys,csv,json,collections,math
from pathlib import Path
import numpy as np
from scipy import ndimage as nd

folder=Path(sys.argv[1])
files=sorted(p for p in Path('.').rglob('*.png') if p.is_file() and not p.is_symlink()
             and not any(s.startswith('.') or s in {'output','tests','artifacts','grader','verifier'} for s in p.parts))
legend=next((f for f in files if 'legend' in f.name.lower()),None)
if not legend:sys.exit(0)

def components(path):
    with Image.open(path) as im:
        pixels=np.asarray(im.convert('L'))<126
    # Preserve disconnected and dashed marks at candidate centres.
    labels,_=nd.label(pixels,np.ones((3,3)))
    rects=[]
    for y,x in nd.find_objects(labels):
        w,h=x.stop-x.start,y.stop-y.start
        if max(w,h)<5 or max(w,h)>100:continue
        rects.append(((x.start+x.stop)//2,(y.start+y.stop)//2,w,h))
    return pixels,rects

arr,boxes=components(legend)
font=collections.Counter(h for _,_,_,h in boxes).most_common(1)[0][0]
big=[(x,y) for x,y,w,h in boxes if font*1.18<=w<font*3 and h<font*3 and x<arr.shape[1]*.6]
def align(x):
    return sorted(y for u,y in big if abs(u-x)<3)
cx=max((x for x,y in big),key=lambda x:len(align(x)))
ys=align(cx)
pitch=round(float(np.median(np.diff(ys))))
if pitch<=font or len(ys)<4:sys.exit(0)
ys=[int(round(t)) for t in np.linspace(min(ys),max(ys),round((max(ys)-min(ys))/pitch)+1)]
rad=int(font*1.3)
def sample(img,x,y):
    return img[y-rad:y+rad,x-rad:x+rad]
templates=[sample(arr,cx,y) for y in ys]
if any(a.shape!=(rad*2,rad*2) for a in templates):sys.exit(0)
Image.fromarray((~arr[ys[0]-rad*2:ys[-1]+rad*2,cx-rad*2:cx+font*55]*255).astype('uint8')).save(folder/'legend.png')
refs=np.array([a.reshape(-1) for a in templates],dtype='float32')
denom=refs.sum(1)
def match(img,boxes):
    pts=set()
    for x,y,w,h in boxes:
        if w<font*1.12 or w>3*font or h>3*font:continue
        if min(x,y,img.shape[0]-y,img.shape[1]-x)<rad+4:continue
        pts.add((x,y))
    if not pts:return []
    found=[]
    for x,y in sorted(pts):
        tile=sample(img,x,y)
        if tile.sum()<denom.min()*.65:continue
        scores=[]
        for i in range(-2,3):
            for j in range(-2,3):
                p=sample(img,x+i,y+j)
                scores.append(2*(refs@p.reshape(-1).astype('float32'))/(denom+p.sum()))
        peak=np.amax(scores,axis=0)
        k=int(np.argmax(peak))
        if peak[k]>=.77:found.append((round(float(peak[k]),3),x,y,k+1))
    keep=[]
    for v in sorted(found,reverse=True):
        if not any(abs(v[1]-t[1])<rad and abs(v[2]-t[2])<rad for t in keep):
            keep.append(v)
    return sorted(keep,key=lambda v:(v[2],v[1]))
stats={}
with (folder/'symbols.csv').open('w',newline='') as handle:
    w=csv.writer(handle)
    w.writerow(['sheet','legend_row','x_px','y_px','similarity'])
    for f in files:
        if f==legend or not any(t in f.name.lower() for t in ['electrical','device','alarm','power','lighting','enlarged']):continue
        results=match(*components(f))
        stats[f.name]=dict(collections.Counter(v[3] for v in results))
        for score,x,y,k in results:
            w.writerow([f.name,k,x,y,score])
print(json.dumps(dict(legend=str(legend),rows=len(ys),raw_candidates=stats)))
"""
