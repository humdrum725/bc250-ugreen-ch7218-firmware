"""carry.py REF NEW [show] < 'addr|text' : explain the open functions of NEW from REF (needs step.py REF NEW first).
No real change -> taken over. Changed -> needs a text; 'addr|=name|what|status' gives a new name. show = print the open ones with their changes."""
import sys,json,os
D=os.path.dirname(os.path.abspath(__file__)); ref,new=sys.argv[1:3]; show='show' in sys.argv
db=json.load(open(D+'/db.json')); J=json.load(open(f'{D}/steps/{ref}-{new}.json'))
L=[l.split('\t') for l in open(D+'/functions.tsv').read().splitlines()]; R={r[0]:r for r in L}
at={v:{a:i for i,e in db.items() for a in e['at'].get(v,[])} for v in(ref,new)}
say={} if show else dict(l.rstrip('\n').split('|',1) for l in sys.stdin if '|' in l)
auto=done=0; left=[]
for a,i in sorted(at[new].items()):
    r=R[i]
    if r[7]!='todo': say.pop(a,None); continue
    b=J['map'].get(a); q=R.get(at[ref].get(b)) if b else None; c=J['ch'].get(a,[])
    if a in say:
        t=say.pop(a)
        if t.startswith('='): r[4],r[5],r[7]=t[1:].split('|')
        else: r[4]=q[4]; r[5]=f'Same as {q[4]} at {ref}:{b}; change: {t}'; r[7]=q[7]
        r[6]=f'code read {new}:{a}'; done+=1
    elif q and q[7]!='todo' and not c:
        r[4]=q[4]; r[5]=(q[5] if q[5].startswith('Same as') else f'Same as {q[4]} at {ref}:{b}; only table or variable addresses moved'); r[6]=f'lined up with {ref}:{b}'; r[7]=q[7]; auto+=1
    else: left.append((a,b,q,c,r[2]))
if not show: open(D+'/functions.tsv','w').write('\n'.join('\t'.join(r) for r in L)+'\n')
print(f'{new}: taken over {auto}, explained {done}, open {len(left)}; unused {list(say)}')
sh=lambda t:t.replace('MOVX A,@DPTR','A=@').replace('MOVX @DPTR,A','@=A').replace('MOV DPTR,#0x','DP=').replace('INC DPTR','DP++')
for a,b,q,c,n in left:
    print(f'## {a} n={n} ref {b} {q[4] if q else "NEW"}'+(' (open)' if q and q[7]=='todo' else ''))
    if show:
        for o,w in c: print((f'  - {sh(o)[:700]}\n' if o else '')+(f'  + {sh(w)[:1500]}' if w else ''))
