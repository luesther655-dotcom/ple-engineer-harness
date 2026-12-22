"""Read relevant issue history from the task's own application tools."""
import asyncio
import json
import re
import math
from collections import Counter


def unpack(raw):
    for _ in range(9):
        if isinstance(raw, str):
            try:
                raw=json.loads(raw)
            except ValueError:
                return {}
        elif isinstance(raw,dict):
            if raw.get("isError"):
                return {}
            if raw.get("structuredContent"):
                raw=raw["structuredContent"]
            elif isinstance(raw.get("content"),list) and raw["content"] and isinstance(raw["content"][0],dict):
                raw=raw["content"][0].get("text","")
            elif set(raw)=={"result"}:
                raw=raw["result"]
            else:
                return raw
        else:
            return {}
    return raw if isinstance(raw,dict) else {}


def keywords(text):
    words=set(re.findall(r'[a-z0-9]{3,}',text.lower()))
    return words-set("the for all not one and have with our from any there has must who about also that this their what which can date only".split())


def rank(items,query):
    def fields(x):
        return " ".join(str(x.get(k,"")) for k in ["subject","title","description","path","from","to","project","name"])
    terms=keywords(query)
    counts=Counter(w for item in items for w in keywords(fields(item)))
    def value(item):
        text=fields(item)
        overlap=keywords(text)&terms
        s=sum(math.log((len(items)+1)/counts[w])+1 for w in overlap)
        if re.search('revision|correct|amend|update|change|clarif|errat|waiver|hold|criteria|exception|policy|approval|priority|effective|closure|checklist|standard|notice|protocol|procedure|deviation|supersed',text,re.I):
            s+=3
        return -s
    return sorted(items,key=value)


def encode(value):
    def prune(v):
        if isinstance(v,dict):
            return {k:prune(a) for k,a in v.items() if a not in (None, [], {}, "") and k.lower() not in
                    ("base64","content_bytes","content_b64","html_body","body_html","raw_headers","data_base64")}
        if isinstance(v,list):
            return [prune(a) for a in v]
        if isinstance(v,str):
            return re.sub(r'\s+',' ',v)[:6200]
        return v
    return json.dumps(prune(value),ensure_ascii=False,separators=(',',':'))


async def collect(mcp,query):
    if not mcp.catalog:
        return ""
    pool=asyncio.Semaphore(4)
    async def get(suffix,params):
        entry=next((t for t in mcp.catalog if t.get("name","").lower().endswith(suffix)),None)
        if not entry:
            return {}
        schema=(entry.get("inputSchema") or {}).get("properties",{})
        for name in ("request","input"):
            if name in schema:
                params={name:params}
                break
        try:
            async with pool,asyncio.timeout(6):
                data=await mcp._call(entry["server"],entry["name"],params)
            return unpack(data)
        except (ValueError,TypeError,TimeoutError):
            return {}

    async def load(kind,tool,params,key,detail,identifier,arg,limit,capacity):
        result=await get(tool,dict(page_size=80) if kind=="Cases" else params)
        if kind=="Cases" and not result.get(key):
            result=await get(tool,params)
        items=[a for a in (result.get(key) or []) if isinstance(a,dict)]
        if kind=='Cases' and len(items)==params['page_size']:
            seen={a.get('id') for a in items}
            for i in range(2,5):
                page=await get(tool,dict(params,page=i))
                batch=[a for a in (page.get(key) or []) if isinstance(a,dict) and a.get('id') not in seen]
                items.extend(batch)
                seen.update(a.get('id') for a in batch)
                if len(batch)<params['page_size']:
                    break
        if not items:
            return ""
        selected=rank(items,query)[:limit]
        if detail:
            fetched=await asyncio.gather(*(get(detail,{arg:a[identifier]}) if identifier in a else
                                           asyncio.sleep(0,result={}) for a in selected))
        else:
            fetched=[{} for _ in selected]
        lines=[encode(b if b and not b.get("error") else a) for a,b in zip(selected,fetched)]
        print(f"records {kind} listed={len(items)} read={sum(map(bool,fetched))}",flush=True)
        return "\n"+kind+" (selected records, check dates and revisions)\n"+"\n".join(lines)[:capacity]
    requests=[
        load("Mail","list_mails",dict(limit=20),"mails","read_mail","mail_id","mail_id",20,34000),
        load("Wiki","list_pages",dict(limit=100),"pages","get_page","id","id",18,43000),
        load("Cases","list_work_packages",dict(page_size=20),"work_packages",None,"","",50,31000),
    ]
    parts=await asyncio.gather(*requests,return_exceptions=True)
    for x in parts:
        if isinstance(x,Exception):
            print('records unavailable',type(x).__name__,flush=True)
    return "".join(x for x in parts if isinstance(x,str))
