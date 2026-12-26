"""gaps.py VERSION IMAGE : every byte no listed instruction covers. Tries each gap as code (clean decode, sane jumps, ends with RET/JMP) ;
prints gaps as CODE? or data. --seeds prints only the start addresses of code gaps, for cover.py --seed=."""
import sys,os,re
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D); import cover
def lines(v):
    for f in (f'{D}/../notebook/{v}-disassembly.txt',f'{D}/extra/{v}-disassembly.txt'):
        if os.path.exists(f):
            for l in open(f,errors='replace'):
                if re.match('[0-9a-f]{4} ',l): yield int(l[:4],16)
v,img=sys.argv[1:3]; r=open(img,'rb').read(); n=(r[0]|r[1]<<8) or len(r)-2; m=r[2:]+b'\0'*4
L=set(lines(v)); cov=bytearray(n)
for a in L:
    for i in range(a,min(n,cover.dec(m,a)[1])): cov[i]=1
def code(a,e):
    """longest clean run of whole functions from a"""
    s=a; I=[]; T=[]; last=None
    while a<e:
        if not any(m[a:a+4]): break
        t,b,tg=cover.dec(m,a); op=t.split()[0]
        if op=='DB' or b>e: break
        I.append(a)
        if tg is not None: T.append((op,tg))
        a=b
        if op in('RET','RETI','LJMP','AJMP','SJMP','JMP'): last=(a,len(I),len(T))
    if not last or last[1]<3: return None
    a,k,j=last; J=set(I[:k])
    if any(tg not in J and tg not in L for op,tg in T[:j]): return None
    txt=[cover.dec(m,x)[0] for x in I[:k]]
    good=sum(bool(re.match(r'MOVX|MOV DPTR|LCALL|RET|CLR A|INC DPTR|MOV A,R|MOV R\d,A|SUBB|JNB 0xe|CLR CY|ADD',t)) for t in txt)
    return (a,k) if good/k>.35 else None
i=0; seeds=[]; data=0; codeb=0
while i<n:
    if cov[i]: i+=1; continue
    j=i
    while j<n and not cov[j]: j+=1
    c=code(i,j) if j-i>=5 else None
    if c: seeds.append(i); codeb+=c[0]-i; k=c[0]; '--seeds' in sys.argv or print(f'CODE? {i:04x}-{c[0]:04x} {c[1]} instructions'); i=k; continue
    data+=j-i
    if '--seeds' not in sys.argv and j-i>4: print(f'data  {i:04x}-{j:04x} {j-i:4} {m[i:i+20].hex()} '+''.join(chr(x) if 32<=x<127 else '.' for x in m[i:min(j,i+40)]))
    i=j
if '--seeds' in sys.argv: print(' '.join(f'--seed={s:x}' for s in seeds))
else: print(v,'length',n,'listed',sum(cov),'uncalled code',codeb,'data',data)
