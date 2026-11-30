import sys,struct
sys.path.insert(0,sys.path[0])
from tgdis import pe,base,data,name
tg=set(int(x,16) for x in sys.argv[1:])
text=[s for s in pe.sections if s.Name.startswith(b'.text')][0]
t0=text.PointerToRawData; tv=base+text.VirtualAddress; tb=data[t0:t0+text.SizeOfRawData]
import re
for m in re.finditer(rb'[\xe8\xe9]',tb):
    i=m.start()
    if i+5>len(tb): break
    t=tv+i+5+struct.unpack_from('<i',tb,i+1)[0]
    if t in tg: print('%x %s -> %x  in %s'%(tv+i,'call' if tb[i]==0xe8 else 'jmp',t,name(tv+i)))
