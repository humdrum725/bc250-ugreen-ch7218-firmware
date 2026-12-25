"""cover.py VERSION IMAGE : follow the code from every entry point with our own small 8051 decoder and
print blocks that no listed function contains (Ghidra missed them). Handles the jump-table helper
(address,value pairs after the call) and the 4 constant bytes after x32_store_const."""
import sys,os,re
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D); import show
T0="""NOP|AJMP a|LJMP L|RR A|INC A|INC d|INC @R0|INC @R1|INC Rn|JBC b,r|ACALL a|LCALL L|RRC A|DEC A|DEC d|DEC @R0|DEC @R1|DEC Rn|JB b,r|AJMP a|RET|RL A|ADD A,#i|ADD A,d|ADD A,@R0|ADD A,@R1|ADD A,Rn|JNB b,r|ACALL a|RETI|RLC A|ADDC A,#i|ADDC A,d|ADDC A,@R0|ADDC A,@R1|ADDC A,Rn|JC r|AJMP a|ORL d,A|ORL d,#i|ORL A,#i|ORL A,d|ORL A,@R0|ORL A,@R1|ORL A,Rn|JNC r|ACALL a|ANL d,A|ANL d,#i|ANL A,#i|ANL A,d|ANL A,@R0|ANL A,@R1|ANL A,Rn|JZ r|AJMP a|XRL d,A|XRL d,#i|XRL A,#i|XRL A,d|XRL A,@R0|XRL A,@R1|XRL A,Rn|JNZ r|ACALL a|ORL CY,b|JMP @A+DPTR|MOV A,#i|MOV d,#i|MOV @R0,#i|MOV @R1,#i|MOV Rn,#i|SJMP r|AJMP a|ANL CY,b|MOVC A,@A+PC|DIV AB|MOV d,d|MOV d,@R0|MOV d,@R1|MOV d,Rn|MOV DPTR,#L|ACALL a|MOV b,CY|MOVC A,@A+DPTR|SUBB A,#i|SUBB A,d|SUBB A,@R0|SUBB A,@R1|SUBB A,Rn|ORL CY,/b|AJMP a|MOV CY,b|INC DPTR|MUL AB|DB|MOV @R0,d|MOV @R1,d|MOV Rn,d|ANL CY,/b|ACALL a|CPL b|CPL CY|CJNE A,#i,r|CJNE A,d,r|CJNE @R0,#i,r|CJNE @R1,#i,r|CJNE Rn,#i,r|PUSH d|AJMP a|CLR b|CLR CY|SWAP A|XCH A,d|XCH A,@R0|XCH A,@R1|XCH A,Rn|POP d|ACALL a|SETB b|SETB CY|DA A|DJNZ d,r|XCHD A,@R0|XCHD A,@R1|DJNZ Rn,r|MOVX A,@DPTR|AJMP a|MOVX A,@R0|MOVX A,@R1|CLR A|MOV A,d|MOV A,@R0|MOV A,@R1|MOV A,Rn|MOVX @DPTR,A|ACALL a|MOVX @R0,A|MOVX @R1,A|CPL A|MOV d,A|MOV @R0,A|MOV @R1,A|MOV Rn,A""".split('|')
O=[]
for t in T0: O+= [t.replace('Rn',f'R{n}') for n in range(8)] if 'Rn' in t else [t]
assert len(O)==256
def dec(m,a):
    t=O[m[a]]; p=a+1; tgt=None; op,_,args=t.partition(' '); out=[]
    if m[a]==0x85: return f'MOV 0x{m[a+2]:02x},0x{m[a+1]:02x}',a+3,None
    for x in args.split(',') if args else []:
        if x in('L','#L'): v=m[p]<<8|m[p+1]; p+=2; tgt=v if x=='L' else None; out.append(('#' if x!='L' else '')+f'0x{v:04x}')
        elif x=='a': v=((a+2)&0xf800)|(m[a]>>5)<<8|m[p]; p+=1; tgt=v; out.append(f'0x{v:04x}')
        elif x=='r': s=m[p]; p+=1; tgt=(p+(s-256 if s>127 else s))&0xffff; out.append(f'0x{tgt:04x}')
        elif x=='#i': out.append(f'#0x{m[p]:x}'); p+=1
        elif x in('d','b','/b'): out.append(('/' if x[0]=='/' else '')+f'0x{m[p]:02x}'); p+=1
        else: out.append(x)
    return (op+' '+','.join(out)).strip(),p,tgt
if __name__=='__main__':
    v,img=sys.argv[1:3]; raw=open(img,'rb').read(); m=raw[2:]+b'\0'*4
    at={a:i for i,e in show.db.items() for a in e['at'].get(v,[])}
    name=lambda x: show.T[at[f'{x:04x}']][4] if f'{x:04x}' in at else ''
    bad=lambda a: bool(re.search('data|table|script|empty_header',name(a) or ''))
    listed=set()
    for a in at: listed|={int(l[:4],16) for l in show.body(v,a)}
    # helpers found by shape, not address
    sw=[a for a in range(len(m)-6) if m[a:a+4]==bytes([0xd0,0x83,0xd0,0x82])]
    starts=set(); X=[int(x[7:],16) for x in sys.argv if x.startswith('--seed=')]; starts|=set(X); todo=[0,3,0xb,0x13]+X+[int(a,16) for a in at if not bad(int(a,16))]; seen={}
    # inline constants / switch detection: a function that pops its return address
    pops=set()
    for a in at:
        b=[l[5:] for l in show.body(v,a)][:4]
        if any('POP DPH' in x or 'POP 0x83' in x for x in b) and any('POP DPL' in x or 'POP 0x82' in x for x in b): pops.add(int(a,16))
    if '--blank' in sys.argv: pops|={a for a in range(len(raw)-8) if m[a:a+4]==bytes([0xd0,0x83,0xd0,0x82])}; pops|={a for a in range(len(raw)-8) if m[a:a+2]==b'\xa8\x82' and a+5 in pops}   # no listing yet: find the helpers by shape
    while todo:
        a=todo.pop()
        while a not in seen and a<len(raw)-2:
            if not any(m[a:a+6]): break
            t,n,tg=dec(m,a); seen[a]=t; op=t.split()[0]
            if tg is not None:
                if op in('LCALL','ACALL') and tg in pops:
                    ops=m[tg:tg+3]
                    if ops[0]==0xa8: n+=4; todo.append(n); break      # MOV R0,DPL = inline constant
                    q=n
                    while q<n+400:
                        w=m[q]<<8|m[q+1]
                        if w==0: todo.append(m[q+2]<<8|m[q+3]); break
                        todo.append(w); q+=3
                    break
                todo.append(tg)
            if op=='JMP':                                   # jump table made of LJMP/AJMP/SJMP/RET right after the JMP
                w=m[max(0,a-14):a]; i=max((k for k in range(len(w)-2) if w[k]==0x90),default=-1)
                if i>=0:
                    q=w[i+1]<<8|w[i+2]; k=0
                    while k<64 and (m[q] in(0x02,0x22,0x80) or m[q]&0x1f==1): starts.add(q); todo.append(q); q=dec(m,q)[1]; k+=1
            if op=='RETI' and m[a-4:a]==bytes([0xc0,0x82,0xc0,0x83]) and m[a-7]==0x90: x=m[a-6]<<8|m[a-5]; todo.append(x); starts.add(x)   # hidden jump
            if op in('LCALL','ACALL') and tg is not None: starts.add(tg)
            if op in('RET','RETI','LJMP','AJMP','SJMP','JMP'): break
            a=n
    miss=sorted(set(seen)-listed); blk=[]
    for a in miss:
        if blk and dec(m,blk[-1][-1])[1]==a: blk[-1].append(a)
        else: blk.append([a])
    print(v,'code found',len(seen),'instructions, not in the listing',len(miss),'in',len(blk),'blocks; helpers',[hex(x) for x in pops])
    if '--list' in sys.argv:                                # write the missed code as functions to extra/
        S=sorted(starts|{b[0] for b in blk}|{int(a,16) for a in at}); os.makedirs(D+'/extra',exist_ok=True); ms=set(miss)
        import bisect; F={}
        for a in miss: F.setdefault(S[bisect.bisect_right(S,a)-1],[]).append(a)
        with open(f'{D}/extra/{v}-disassembly.txt','a') as f:
            for s0,c in sorted(F.items()):
                if len(c)==1 and seen[c[0]].startswith(('LJMP','RET','AJMP')): continue
                f.write(f'; ---- FUN_CODE_{c[0]:04x} @ CODE:{c[0]:04x}\n'+''.join(f'{a:04x} {seen[a]}\n' for a in c))
        print(len(F),'functions written'); sys.exit()
    for b in blk: print(f'@{b[0]:04x}: '+'; '.join(seen[a].replace('MOVX A,@DPTR','A=@').replace('MOVX @DPTR,A','@=A').replace('MOV DPTR,#0x','DP=').replace('INC DPTR','DP++') for a in b))
