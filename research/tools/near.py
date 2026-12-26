"""near.py VERSION [max_changed]: unexplained functions against the closest explained one; prints only real changes.
Removes two harmless differences: scratch RAM moved by 0x0d in 09.x, and table addresses loaded into R4-R7.
AUTO = nothing else changed. DATA? = small, never called, does not end like code."""
import json,sys,re,difflib,os,collections
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D); import show
v=sys.argv[1]; mx=int(sys.argv[2]) if len(sys.argv)>2 else 45; db,T=show.db,show.T
def N(b,ver):
    s=0x0d if ver.startswith('09') else 0; o=[]
    for x in b:
        x=re.sub(r'^[0-9a-f]{4} ','',x)
        def m(k):
            a=int(k[1],16); return f'v{a-s:02x}' if 0x52+s<=a<0x80 else k[0]
        x=re.sub(r'(?<![#0-9a-fx])0x([0-9a-f]{2})\b',m,x) if not re.search(r'\b0xe|\b0xa8',x) else x
        if not 'DPTR,#' in x: x=re.sub(r'(?<!#)0x[0-9a-f]{4}\b','ADDR',x)
        o.append(x)
    return o
c={}
def L(i):
    if i not in c:
        q=db[i]['first'].split(':'); c[i]=N(show.body(*q),q[0])
    return c[i]
known=[i for i in db if T[i][7]!='todo' and db[i]['n']]; big=[];auto=[];data=[]
for i in [i for i in db if v in db[i]['at'] and T[i][7]=='todo']:
    a=db[i]['at'][v][0]; raw=show.body(v,a); b=N(raw,v)
    if not b: continue
    if not db[i]['callers'] and len(b)<25 and not re.match(r'(RET|RETI|LJMP|SJMP|AJMP|JMP)',b[-1]): data.append(a); continue
    sb=set(b); best=(0,None)
    for k in known:
        if not(0.4<db[k]['n']/len(b)<2.5): continue
        l=set(L(k)); q=2*len(sb&l)/(len(sb)+len(l))
        if q>best[0]: best=(q,k)
    k=best[1]
    if not k: big.append((a,len(b),'-')); continue
    l=L(k); ops=[o for o in difflib.SequenceMatcher(None,l,b,autojunk=False).get_opcodes() if o[0]!='equal']
    kk=lambda x:re.sub(r'(MOV R[4-7],#).*',r'\1',x)
    ops=[o for o in ops if [kk(x) for x in l[o[1]:o[2]]]!=[kk(x) for x in b[o[3]:o[4]]] or not all('MOV R' in x for x in l[o[1]:o[2]])]
    ch=sum(max(o[2]-o[1],o[4]-o[3]) for o in ops); src=f"{T[k][4]} ({db[k]['first']})"
    if not ops: auto.append(a); print(f'## {a} n={len(b)} ~ {src}, AUTO'); continue
    if ch>mx or ch>0.55*len(b): big.append((a,len(b),T[k][4],ch)); continue
    print(f'## {a} n={len(b)} ~ {src}, {ch} changed')
    for t,i1,i2,j1,j2 in ops: print('  @'+(raw[j1] if j1<len(raw) else 'end')[:4]+' - '+'; '.join(l[i1:i2])[:400]+'\n   + '+'; '.join(x[5:] for x in raw[j1:j2])[:900])
print('DATA?:',data); print('NEEDS FULL READ:',big)
