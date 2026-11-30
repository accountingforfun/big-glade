import sys,struct
sys.path.insert(0,sys.path[0])
from tgdis import pe,base,data,name,rd
tg=[int(x,16) for x in sys.argv[1:]]
print(rd(tg[0]-4,16).hex(' '))
text=[s for s in pe.sections if s.Name.startswith(b'.text')][0]
t0=text.PointerToRawData; tv=base+text.VirtualAddress; tb=data[t0:t0+text.SizeOfRawData]
lo,hi=min(tg)-8,max(tg)+8
for i in range(len(tb)-4):
    rel=struct.unpack_from('<i',tb,i)[0]
    for extra in (0,1,4):
        t=tv+i+4+extra+rel
        if lo<=t<=hi: print('%x (+%d) -> %x in %s'%(tv+i,extra,t,name(tv+i)[:150]))
