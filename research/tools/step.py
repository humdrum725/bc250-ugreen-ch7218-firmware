"""step.py REF NEW : line up NEW with REF (an already explained neighbor) instruction by instruction, give NEW the function borders of REF
(rewrites extra/NEW-disassembly.txt) and print only what really changed to steps/REF-NEW.txt."""
import re,sys,os,subprocess,tempfile
sys.path.insert(0,'.'); import show
ref,new=sys.argv[1:3]
def load(v):
    I={};own={}
    for p in (f'../notebook/{v}-disassembly.txt',f'extra/{v}-disassembly.txt'):
        if not os.path.exists(p): continue
        cur=None
        for l in open(p,errors='replace'):
            m=re.match(r'; ---- (\S+) @ CODE:([0-9a-f]{4})',l)
            if m: cur=int(m[2],16); continue
            m=re.match(r'([0-9a-f]{4}) (\S.*)',l)
            if m: a=int(m[1],16); I.setdefault(a,m[2].strip()); own.setdefault(a,cur)
    return I,own
R,ro=load(ref); W,_=load(new); ka=sorted(R); kb=sorted(W)
def n(t):
    t=re.sub(r'#0x0+(?=[0-9a-f])','#0x',t).replace('0xe0,','A,') if 0 else re.sub(r'#0x0+(?=[0-9a-f])','#0x',t)
    if 'DPTR,#' not in t: t=re.sub(r'(?<!#)0x[0-9a-f]{4}\b','ADDR',t)
    elif int(re.search(r'#0x([0-9a-f]+)',t)[1],16)<0xb000 and not re.search(r'#0x([1235][0-9a-f]{3}|[47][0-9a-f]{2}|c[01][0-9a-f])$',t): t='MOV DPTR,#TABLE'
    return re.sub(r'(?<![#0-9a-fA-Fx])0x([5-7][0-9a-f])\b','SCR',t)
def dif(x,y):
    d=tempfile.mkdtemp(); 
    for f,z in(('a',x),('b',y)): open(d+'/'+f,'w').write('\n'.join(z)+'\n')
    return subprocess.run(['diff','-d','--old-line-format=-\n','--new-line-format=+\n','--unchanged-line-format==\n',d+'/a',d+'/b'],capture_output=True,text=True).stdout.split()
D=dif([n(R[a]) for a in ka],[n(W[a]) for a in kb]); i=j=0; mp={}; chunks=[]; cur=None
for c in D:
    if c=='=':
        mp[kb[j]]=ka[i]; i+=1; j+=1; cur=None; continue
    if cur is None: cur=([],[]); chunks.append(cur)
    if c=='-': cur[0].append(ka[i]); i+=1
    else: cur[1].append(kb[j]); j+=1
# a function that hardly matches was moved or rewritten: do not trust its borders
import collections
sz=collections.Counter(ro.values()); hit=collections.Counter(ro[a] for a in mp.values())
weak={f for f in sz if hit[f]<0.6*sz[f]}; mp={b:a for b,a in mp.items() if ro[a] not in weak}
# function borders
F={};last=None;order=[]; back={v:k for k,v in mp.items()}
_calls={int(m[1],16) for t in W.values() if (m:=re.match(r'[AL]CALL 0x([0-9a-f]{4})',t))}
_jt={int(m[1],16) for t in W.values() if (m:=re.match(r'LJMP 0x([0-9a-f]{4})',t))}; _prev={b:a for a,b in zip(kb,kb[1:])}
for b in kb:
    if b in mp: last=('r',ro[mp[b]])
    elif b in _calls or last is None or (b in _jt and re.match('RET|LJMP|SJMP',W[_prev[b]])) or (last[0]=='r' and re.match('RET|LJMP|SJMP',W[_prev[b]]) and b-_prev[b]<4 and _prev[b] in mp and not any(re.search(f'0x{b:04x}$',t) for t in W.values())): last=('n',b)
    F.setdefault(last,[]).append(b)
with open(f'extra/{new}-disassembly.txt','w') as f:
    for k,L in sorted(F.items(),key=lambda x:x[1][0]):
        s=back.get(k[1],L[0]) if k[0]=='r' else L[0]
        if s not in L: s=L[0]
        f.write(f'; ---- FUN_CODE_{s:04x} @ CODE:{s:04x}\n'); 
        for a in L: f.write(f'{a:04x} {W[a]}\n')
json_map={}
nm={int(a,16):show.T[i][4] for i,e in show.db.items() for a in e['at'].get(ref,[])}
os.makedirs('steps',exist_ok=True); k=0; tot=0
with open(f'steps/{ref}-{new}.txt','w') as f:
    from collections import defaultdict
    CH=defaultdict(list); newown={}
    for kk0,L in F.items():
        st=(back.get(kk0[1],L[0]) if kk0[0]=='r' else L[0]); st=st if st in L else L[0]
        for a in L: newown[a]=st
        json_map[f'{st:04x}']=f'{kk0[1]:04x}' if kk0[0]=='r' else None
    for o,w in chunks:
        # only a table pointer in R4-R7 moved?
        kk=lambda t:re.sub(r'(MOV R[4-7],#).*',r'\1',n(t))
        if len(o)==len(w) and all(re.match(r'MOV R[4-7],#',R[x]) for x in o) and [kk(R[x]) for x in o]==[kk(W[x]) for x in w]: continue
        fn=ro[o[0]] if o else ro.get(mp.get(max((b for b in mp if b<w[0]),default=0)),None)
        if not w and re.match(r'(data|table|empty|script|usb_update_script|cc_state|frl_tables|dpcd_tables|voltage_lim|manufacturer|reset_vector|vdm_data)',nm.get(fn,'?')): continue
        if [re.sub(r'#0x[0-9a-f]+','#',R[x]) for x in o]==[re.sub(r'#0x[0-9a-f]+','#',W[x]) for x in w] and len(o)==1 and re.search('DPTR,#0x[1-9][0-9a-f]{3}$',W[w[0]]) and abs(int(R[o[0]][-4:],16)-o[0])<0x1200: continue
        q=newown[w[0]] if w else newown.get(next((back[x] for x in sorted(back) if o and x>o[-1] and ro[x]==ro[o[0]]),next((back[x] for x in sorted(back,reverse=True) if o and x<o[0] and ro[x]==ro[o[0]]),None)))
        CH[f'{q:04x}' if q is not None else 'gone:'+(f'{fn:04x}' if fn is not None else '?')].append(('; '.join(R[x] for x in o),'; '.join(W[x] for x in w)))
        k+=1; tot+=max(len(o),len(w)); g=lambda L,S:'; '.join(S[x] for x in L)
        f.write(f"## {nm.get(fn,'?')} ref {o[0] if o else 0:04x} new {w[0] if w else 0:04x}\n"+(f'  - {g(o,R)}\n' if o else '')+(f'  + {g(w,W)}\n' if w else ''))
import json; json.dump(dict(map=json_map,ch=CH),open(f'steps/{ref}-{new}.json','w'))
print(ref,'->',new,'same',len(mp),'of',len(kb),'| real changes',k,'places,',tot,'instructions')
