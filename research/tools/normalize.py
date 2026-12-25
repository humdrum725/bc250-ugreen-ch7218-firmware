"""normalize.py FILE... : our decoder's listing -> Ghidra's spelling (DPL, DPH, A, B, PSW; no leading zeros in #constants), so equal code compares equal."""
import re,sys
N={'0x82':'DPL','0x83':'DPH','0xe0':'A','0xf0':'B','0xd0':'PSW'}
def f(t):
    op,_,a=t.partition(' ')
    if not a: return t
    x=a.split(',')
    bit=op in('JB','JNB','JBC','SETB','CLR','CPL') or 'CY' in x
    x=[N.get(y,y) if not bit and not(op in('CJNE','DJNZ') and i==len(x)-1) and op not in('LJMP','LCALL','AJMP','ACALL','SJMP','JC','JNC','JZ','JNZ') else y for i,y in enumerate(x)]
    return op+' '+','.join(re.sub(r'^#0x0+(?=[0-9a-f])','#0x',y) for y in x)
for p in sys.argv[1:]:
    o=[]
    for l in open(p):
        m=re.match(r'([0-9a-f]{4}) (.*)',l); o.append(f'{m[1]} {f(m[2].strip())}\n' if m else l)
    open(p,'w').writelines(o)
