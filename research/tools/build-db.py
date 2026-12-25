#!/usr/bin/env python3
"""Builds db.json: every DIFFERENT function over all versions once, where it occurs, its callers/callees, registers and calls.
Status lives in functions.tsv (id, name, what, evidence, status) and is never overwritten here."""
import re,glob,json,hashlib,collections,os
D=os.path.dirname(os.path.abspath(__file__)); V={}
for p in sorted(glob.glob(D+'/../notebook/*-disassembly.txt'))+sorted(glob.glob(D+'/extra/*-disassembly.txt')):   # extra/ = functions Ghidra missed (addfn.py)
    v=os.path.basename(p)[:8]; F=V.get(v,{}); cur=None
    for l in open(p,errors='replace'):
        m=re.match(r'; ---- (\S+) @ CODE:([0-9a-f]{4})',l)
        if m: cur=m[2]; F[cur]=[]; continue
        m=re.match(r'([0-9a-f]{4}) (\S.*)',l)
        if m and cur: F[cur].append((m[1],m[2].strip()))
    V[v]=F
norm=lambda b: '\n'.join(re.sub(r'(?<!#)0x[0-9a-f]{4}\b','ADDR',t) if 'DPTR,#' not in t else t for _,t in b)
order=['07.00.54','07.00.69','07.00.40','09.09.85','09.09.81','09.09.64','09.09.57','09.08.62','09.08.51','09.07.00','03.09.48','7217C002','7217C001']
db={}; loc={}
for v in order:
    for a,b in V[v].items():
        i=hashlib.sha1(norm(b).encode()).hexdigest()[:10]; loc[v,a]=i
        e=db.setdefault(i,dict(first=f'{v}:{a}',at={},n=len(b),regs=[],calls=[],callers=[])); e['at'].setdefault(v,[]).append(a)
        if e['first']==f'{v}:{a}': e['regs']=sorted({m for _,t in b for m in re.findall(r'DPTR,#0x([0-9a-f]+)',t)})
for v in order:
    for a,b in V[v].items():
        for _,t in b:
            m=re.match(r'(?:LCALL|ACALL|LJMP|AJMP) 0x([0-9a-f]{4})',t)
            if m and (v,m[1]) in loc and m[1]!=a:
                x,y=loc[v,a],loc[v,m[1]]
                if y not in db[x]['calls']: db[x]['calls'].append(y)
                if x not in db[y]['callers']: db[y]['callers'].append(x)
json.dump(db,open(D+'/db.json','w'),indent=0)
T=D+'/functions.tsv'; old={}
if os.path.exists(T): old={l.split('\t')[0]:l for l in open(T).read().splitlines()[1:]}
with open(T,'w') as f:
    f.write('id\tfirst_seen\tinstructions\tversions\tname\twhat\tevidence\tstatus\n')
    for i,e in db.items(): f.write(old.get(i,f"{i}\t{e['first']}\t{e['n']}\t{len(e['at'])}\t\t\t\ttodo")+'\n')
print(len(db),'different functions,',sum(e['n'] for e in db.values()),'instructions')
c=collections.Counter(e['first'][:8] for e in db.values()); k=collections.Counter()
for e in db.values(): k[e['first'][:8]]+=e['n']
for v in order: print(v,c[v],k[v])
R=collections.Counter(r for e in db.values() for r in e['regs'] if len(r)==4 and r[0]=='2'); print('chip registers (0x2xxx) used:',len(R)); print('in 54:',len({r for e in db.values() if '07.00.54' in e['at'] for r in e['regs'] if len(r)==4 and r[0]=='2'}))
