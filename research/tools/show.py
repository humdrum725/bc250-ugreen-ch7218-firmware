import re,sys,json,os
D=os.path.dirname(os.path.abspath(__file__)); db=json.load(open(D+'/db.json'))
T={l.split('\t')[0]:l.split('\t') for l in open(D+'/functions.tsv').read().splitlines()[1:]}
def body(v,a):
    out=[];on=False
    x=f'{D}/extra/{v}-disassembly.txt'; L=open(x).readlines() if os.path.exists(x) else []
    for l in L+['; ---- end\n']+(open(y,errors='replace').readlines() if os.path.exists(y:=f'{D}/../notebook/{v}-disassembly.txt') else []):
        if l.startswith('; ----'): 
            if on: break
            on=l.rstrip().endswith('CODE:'+a); continue
        if on and l.strip(): out.append(l.rstrip())
    return out
if __name__=='__main__':
    v,lo,hi,skip,take=sys.argv[1],*map(int,sys.argv[2:6])
    L=[(i,e) for i,e in db.items() if v in e['at'] and lo<=e['n']<=hi and T[i][7]=='todo']; L.sort(key=lambda x:-len(x[1]['callers']))
    print(len(L),'match')
    for i,e in L[skip:skip+take]:
        a=e['at'][v][0]; b=body(v,a)
        print(f"#{i} {a} callers {len(e['callers'])} vers {len(e['at'])}: "+'; '.join(re.sub(r'^[0-9a-f]{4} ','',x).replace('DPTR,#0x','DP,').replace('@DPTR','@DP') for x in b))
