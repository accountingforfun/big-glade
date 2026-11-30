import re,sys,mmap
f=open(sys.argv[1],'rb'); m=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
out=open(sys.argv[2],'w',encoding='utf-8')
for mt in re.finditer(rb'[\x20-\x7e]{6,}',m):
    out.write(mt.group().decode()+'\n')
