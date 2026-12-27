#!/usr/bin/env python3
"""freesync-hdmi-dv: does the adapter listen for the right packet type? NOT modelled: how the chip really captures packets."""
import os,random,sys
D=os.path.dirname(os.path.abspath(__file__)); exec(open(D+'/emu51.py').read()); ok=[]
I=open(sys.argv[1],'rb').read(); O=open(sys.argv[2],'rb').read() if sys.argv[2:] else None   # optional: a build with the old freesync-hdmi
def rep(g,n): ok.append(bool(g)); print('PASS' if g else 'FAIL',n,flush=True)
def new(img=I,amd=1):
    b=bytearray(img); b[0x27a0]=0x22; c=CPU(b); c.sfr[0x81]=0x70; c.x[0x50f2]=0x1a if amd else 0x1b; c.x[0x2253]=0x81; c.x[0x2579]=8; return c
def go(c,pc,end):
    c.pc=pc; n=0; sp=c.sfr[0x81]
    while c.pc!=end:
        c.step(); n+=1
        if n>9999: raise SystemExit(f'HANG {c.pc:04x}')
    return c.sfr[0x81]==sp
def cap(c,vendor,fs):        # model of the capture: only the selected type is seen
    s=c.x[0x2253]; c.x[0x2113]=s; hit=(s==0x81 and vendor) or (s==0x83 and fs); c.x[0x211a]=0x1c if hit else 0x0c
    if s==0x83 and fs: c.x[0x2141:0x2149]=bytes([0x1a,0,0,0,0,7,0x30,0x78])
def secs(c,s,vendor,fs,vrr):
    log=[]
    for t in range(int(s*128)):
        c.r[8]=(c.r[8]+1)&255; cap(c,vendor,fs); c.x[0x24bb]=c.x[0x24bb]&0xf7|(8 if vrr else 0)
        if not go(c,0x26d,0x270): raise SystemExit('stack')
        if not log or log[-1][1]!=c.x[0x2253]: log.append((round(t/128,2),c.x[0x2253]))
    return log
def start(c): c.x[0x24bb]=3; r=go(c,0x25d6,0x25d9); return r and c.r[0x0a]==0xc8 and c.x[0x2253]==0x81
c=new(); rep(start(c),'picture start: type 81, stock instruction kept, stack ok')
l=secs(c,10,0,1,1); rep(l[-1][1]==0x83 and 2.5<l[-1][0]<3.3 and c.x[0x24bb]&0x20 and c.x[0x2601]==0x83 and sum(c.x[0x2601:0x260d])%256==0,f'VRR game, no Dolby: FreeSync type after {l[-1][0]} s, FreeSync packet sent, checksum ok')
l=secs(c,2,0,1,0); rep(l[-1][1]==0x81 and not c.x[0x24bb]&0x20,f'VRR off: back to 81 after {l[-1][0]} s, FreeSync packet stopped')
l=secs(c,10,0,1,1); rep(l[-1][1]==0x83 and c.x[0x24bb]&0x20,'VRR on again: FreeSync back')
c=new(); start(c); l=secs(c,30,1,0,0); rep(l==[(0,0x81)],'Dolby film, VRR off (the 20:43 case): always 81')
c=new(); start(c); l=secs(c,30,1,1,1); rep(l==[(0,0x81)] and not c.x[0x24bb]&0x20,'Dolby film with VRR on (the 20:40 case): always 81')
start(c); l=secs(c,30,1,1,1); rep(l==[(0,0x81)],'picture restarts during the film: still 81')
start(c); l=secs(c,10,0,1,1); rep(l[-1][1]==0x83 and l[-1][0]<3.3,'film over, back to the desktop with VRR: FreeSync again')
c=new(); start(c); secs(c,2,0,1,1); l=secs(c,20,1,1,1); rep(l==[(0,0x81)],'Dolby label 2 s late: still caught')
c=new(); start(c)
for i in range(40): secs(c,1,0,1,1) if i%2 else secs(c,.5,1,1,1)
rep(c.x[0x2253]==0x81,'label seen now and then (gaps of 1 s): stays 81')
c=new(amd=0); start(c); l=secs(c,30,0,1,1); rep(l==[(0,0x81)],'source that is not AMD: always 81, as stock')
c=new(); start(c); secs(c,5,0,1,1); l=secs(c,10,1,1,1); rep(l==[(0,0x83)],'KNOWN LIMIT: label starts during VRR without a new picture: not seen')
random.seed(3); bad=0
for i in range(300 if O else 0):          # fs_poll path identical to 51 for any state
    a,b=new(O),new(I)
    v={k:random.randrange(256) for k in (0x24bb,0x211a,0x2579,*range(0x2141,0x2149),*range(0x2601,0x260d))}; v[0x2113]=v[0x2253]=random.choice((0x81,0x83)); t=random.choice((0,16,5,0x20))
    for c in (a,b):
        for k,w in v.items(): c.x[k]=w
        c.r[8]=t; go(c,0x26d,0x270)
    bad+=a.x[0x2579]!=b.x[0x2579] or a.x[0x24bb]!=b.x[0x24bb] or a.x[0x2601:0x260d]!=b.x[0x2601:0x260d]
if O: rep(not bad,'FreeSync packet and switches identical to the build before it in 300 random states')
w=[]; c=new()
for k in range(0x10000): c.wr[k]=lambda a,v:w.append(a)
start(c); 
for v,f,r in ((0,1,1),(1,1,1),(0,0,0)): secs(c,5,v,f,r)
print('addresses written:',' '.join(f'{x:04x}' for x in sorted(set(w)))); print('ALL PASS' if all(ok) else 'FAILED',len(ok))
