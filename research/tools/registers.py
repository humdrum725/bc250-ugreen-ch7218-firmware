"""registers.py : every chip register / RAM address that code loads into DPTR, with the versions and functions using it -> addresses.tsv (names kept)"""
from collections import Counter; import sys,re,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import show
D=os.path.dirname(os.path.abspath(__file__)); U={}; B={}; last=None
for i,e in show.db.items():
    for v,L in e['at'].items():
        fam='03' if v[:2]=='03' else '7217' if v[:4]=='7217' else '07-09'
        for s in L[:1]:
            hi=None; lo=None
            for l in show.body(v,s):
                t=l[5:].strip(); m=re.match(r'MOV DPTR,#0x([0-9a-f]+)$',t)
                b=re.match(r'(ORL|ANL|XRL|CJNE|SUBB|MOV) A,#0x([0-9a-f]+)|(JB|JNB) 0xe(\d)',t)
                if b and last is not None: B[last].append(f'b{b[4]}' if b[4] else {'ORL':'|','ANL':'&','XRL':'==','CJNE':'==','SUBB':'<','MOV':'='}[b[1]]+b[2])
                if m: lo=int(m[1],16); k=None
                elif lo is not None and t=='INC DPTR': lo+=1
                elif lo is not None and re.match(r'MOV (DPL|0x82),#0x',t): lo=(lo&0xff00)|int(t.split('#')[1],16)
                elif lo is not None and t.startswith('MOVX'):
                    k='w' if '@DPTR,A' in t else 'r'; K=(lo,fam if 0x5000<=lo<0x6000 else 'chip'); U.setdefault(K,{}).setdefault(show.T[i][4],[set(),set()]); U[K][show.T[i][4]][0].add(k); U[K][show.T[i][4]][1].add(v); B.setdefault(K,[]).append(k); last=K
                elif 'DPTR' in t and 'MOVX' not in t or re.match(r'(MOV|POP) (DPL|DPH|0x82|0x83)',t) or t.startswith(('ADD','JMP')): lo=None if 'DPTR' in t or 'DP' in t.split(',')[0] else lo
old={}
if os.path.exists(D+'/addresses.tsv'):
    for l in open(D+'/addresses.tsv').read().splitlines()[1:]: r=l.split('\t'); old[r[0],r[1]]=r[2:4]
with open(D+'/addresses.tsv','w') as f:
    f.write('address\tfamily\tname\twhat\tr/w\tbits\tversions\tused by\n')
    for a,fam in sorted(U):
        vs=sorted(set().union(*(x[1] for x in U[a,fam].values()))); rw=''.join(sorted(set().union(*(x[0] for x in U[a,fam].values())))); n=old.get((f'{a:04x}',fam),['','']); bits=' '.join(x for x,_ in Counter(y for y in B.get((a,fam),[]) if y not in 'rw').most_common(7))
        f.write('\t'.join([f'{a:04x}',fam,*n,rw,bits,','.join(vs),','.join(sorted(U[a,fam]))])+'\n')
from collections import Counter
print(len(U),'addresses',Counter(f'{a>>12:x}xxx {f}' for a,f in U))
