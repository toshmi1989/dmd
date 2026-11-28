import re,sys
f,a,b=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); w=int(sys.argv[4]) if len(sys.argv)>4 else 1500
s=open(f,encoding='utf-8').read().split('\n')
def sh(l):
    l=re.sub(r"style=\"[^\"]*\"","",l)
    return re.sub(r"'((?:[^'\\]|\\.){26,})'", lambda m:"'"+(m.group(1).split('|')[-1] if '|' in m.group(1) and '<' not in m.group(1) else m.group(1))[:22]+"…'", l)
for i,l in enumerate(s[a-1:b],a): print(i, sh(l)[:w])
