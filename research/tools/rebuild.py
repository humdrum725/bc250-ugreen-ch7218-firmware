"""rebuild.py VERSION IMAGE : read every listed instruction, make its bytes again with our own assembler and compare them
with the image. Bytes that no instruction covers are data (gaps.py shows them). Proves that the listing IS the firmware."""
import sys,re,show
from cover import O,dec
v,img=sys.argv[1:3]; m=open(img,'rb').read()[2:]; N={'DPL':0x82,'DPH':0x83,'B':0xf0,'PSW':0xd0,'SP':0x81,'ACC':0xe0}
def norm(s):
    s=s.split(';')[0].strip(); op,_,a=s.partition(' ')
    a=[x.strip() for x in a.split(',')] if a else []
    if op in('PUSH','POP') and a==['A']: a=['ACC']            # Ghidra writes address E0 as A
    if op in('ADD','ADDC','SUBB','ORL','ANL','XRL','XCH') and a==['A','A']: a=['A','ACC']
    f=lambda x: (x[0] if x[0] in'#/' else '')+(lambda y:f'{int(y,16):x}' if re.fullmatch('0x[0-9a-fA-F]+',y) else f'{N[y]:x}' if y in N else y)(x.lstrip('#/'))
    return op,tuple(f(x) for x in a)
IDX={}                                          # (operation, operand shape) -> opcode
shape=lambda op,a:(op,tuple('#' if x[0]=='#' else '/' if x[0]=='/' else x if re.fullmatch(r'@?(A|R\d|DPTR|CY|A\+DPTR|A\+PC|AB)',x) else 'n' for x in a))
for c,t in enumerate(O):
    op,a=t.partition(' ')[::2]; a=a.split(',') if a else []
    IDX.setdefault((op,tuple('#' if x[0]=='#' else '/' if x[0]=='/' else x if x[0]=='@' or x in('A','CY','DPTR','AB') or re.fullmatch(r'R\d',x) else 'n' for x in a)),[]).append(c)
def asm(a,s):
    op,x=norm(s); out=[]
    for c in IDX.get(shape(op,x),[]):
        if op=='MOV' and c==0x85: return [bytes([c,int(x[1],16),int(x[0],16)])]
        b=[c]; ops=O[c].partition(' ')[2].split(','); L=dec(bytes([c,0,0,0])*2,0)[1]
        for o,y in zip(ops,x):
            n=int(y.lstrip('#/'),16) if o in('L','#L','a','r','#i','d','b','/b') else None
            if o in('L','#L'): b+=[n>>8,n&255]
            elif o=='a':
                if (n&0xf800)!=((a+2)&0xf800): break
                b[0]=(c&0x1f)|(n>>8&7)<<5; b.append(n&255)
            elif o=='r': b.append((n-(a+L))&255)
            elif n is not None: b.append(n&255)
        else: out.append(bytes(b))
    return out
cov=set(); bad=[]; ins={}
for i,e in show.db.items():
    for s in e['at'].get(v,[]):
        for l in show.body(v,s): ins[int(l[:4],16)]=l[5:].strip()
for a,s in ins.items():
    c=asm(a,s); hit=[b for b in c if m[a:a+len(b)]==b]
    if hit: cov|=set(range(a,a+len(hit[0])))
    else: bad.append((a,s,m[a:a+3].hex()))
print(v,len(ins),'instructions,',len(cov),'bytes made again and equal,',len(bad),'different',bad[:6])
