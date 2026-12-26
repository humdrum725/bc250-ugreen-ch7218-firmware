"""note.py VERSION < lines 'addr|name|what|status'   status: done = purpose shown by code; mech = steps fully read, hardware meaning not proven"""
import sys,json,os
D=os.path.dirname(os.path.abspath(__file__)); db=json.load(open(D+'/db.json')); v=sys.argv[1]
at={a:i for i,e in db.items() for a in e['at'].get(v,[])}
L=[l.split('\t') for l in open(D+'/functions.tsv').read().splitlines()]; R={r[0]:r for r in L}
n=0
for l in sys.stdin:
    if not l.strip(): continue
    h,st=l.rstrip('\n').rsplit('|',1); a,name,what=h.split('|',2); assert st in('done','mech'),l
    if a not in at: print('NO FUNCTION AT',a); continue
    r=R[at[a]]; r[4:8]=[name,what,f'code read {v}:{a}',st]; n+=1
open(D+'/functions.tsv','w').write('\n'.join('\t'.join(r) for r in L)+'\n')
t=[r for r in L[1:]]; print('noted',n,'| all versions:',sum(r[7]!='todo' for r in t),'of',len(t),'| instructions',sum(int(r[2]) for r in t if r[7]!='todo'),'of',sum(int(r[2]) for r in t))
