import struct,sys,pefile
pdb=open(sys.argv[1],'rb').read()
bs,fbm,nb,ndir,_,bma=struct.unpack_from('<6I',pdb,32)
def blk(i): return pdb[i*bs:(i+1)*bs]
ndb=(ndir+bs-1)//bs
dirblocks=struct.unpack_from('<%dI'%ndb,pdb,bma*bs)
d=b''.join(blk(b) for b in dirblocks)[:ndir]
ns=struct.unpack_from('<I',d,0)[0]
sizes=struct.unpack_from('<%dI'%ns,d,4)
off=4+4*ns; streams=[]
for s in sizes:
    if s==0xffffffff: s=0
    n=(s+bs-1)//bs
    bl=struct.unpack_from('<%dI'%n,d,off); off+=4*n
    streams.append((bl,s))
def stream(i):
    bl,s=streams[i]; return b''.join(blk(b) for b in bl)[:s]
dbi=stream(3)
symrec=struct.unpack_from('<H',dbi,20)[0]
sr=stream(symrec)
pe=pefile.PE(sys.argv[2],fast_load=True)
secs=[s.VirtualAddress for s in pe.sections]
base=pe.OPTIONAL_HEADER.ImageBase
out=open(sys.argv[3],'w',encoding='utf-8')
p=0
while p+4<=len(sr):
    ln,kind=struct.unpack_from('<HH',sr,p)
    if kind==0x110E:
        fl,o,seg=struct.unpack_from('<IIH',sr,p+4)
        name=sr[p+14:sr.index(b'\0',p+14)].decode('utf-8','replace')
        if 1<=seg<=len(secs): out.write('%x %s\n'%(base+secs[seg-1]+o,name))
    p+=ln+2
