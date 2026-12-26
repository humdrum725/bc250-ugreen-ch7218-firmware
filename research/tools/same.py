"""same.py VERSION < 'addr|what changed'  : note a near copy; name comes from the closest explained function printed by near.py ('addr|=name|what|status' overrides)"""
import sys,re,subprocess,os
v=sys.argv[1]; D=os.path.dirname(os.path.abspath(__file__))
near=dict(re.findall(r'^## ([0-9a-f]{4}) n=\d+ ~ (\S+) \(',open(sys.argv[2]).read(),re.M)); base=dict(re.findall(r'^## ([0-9a-f]{4}) n=\d+ ~ \S+ \((\S+)\)',open(sys.argv[2]).read(),re.M))
T={l.split('\t')[4]:l.split('\t') for l in open(D+'/functions.tsv').read().splitlines()[1:]}
said=dict(l.rstrip('\n').split('|',1) for l in sys.stdin if l.strip()); out=[]
for a,n in near.items():
    w=said.pop(a,'only table or variable addresses moved')
    if w.startswith('='): out.append(a+'|'+w[1:]); continue
    out.append(f'{a}|{n}|Same as {n} at {base[a]}; change: {w}|{T[n][7]}')
if said: print('not in near list:',said)
print(subprocess.run(['python3','-I',D+'/note.py',v],input='\n'.join(out),text=True,capture_output=True).stdout)
