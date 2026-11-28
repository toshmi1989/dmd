import json,sys
def sh(v,n=38):
    if isinstance(v,str):
        if '|' in v: v='|'+v.split('|',1)[1]
        return v[:n]
    if isinstance(v,list): return [sh(x,n) for x in v]
    if isinstance(v,dict): return {k:sh(x,n) for k,x in v.items()}
    return v
d=json.load(open(sys.argv[1]))
for k in sys.argv[2:]:
    print('##',k); print(json.dumps(sh(d[k]),ensure_ascii=False,separators=(',',':'))[:int(9000)])
