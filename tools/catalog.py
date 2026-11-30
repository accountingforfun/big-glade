# Sweep .text of the ORIGINAL exe with capstone, record every instruction whose
# rip-relative memory operand or immediate holds a world-size-derived float.
import sys,struct,re,pefile,capstone,bisect,pickle,math
EXE=sys.path[0]+'/orig.exe'
pe=pefile.PE(EXE,fast_load=True); base=pe.OPTIONAL_HEADER.ImageBase
data=open(EXE,'rb').read()
def foff(rva): return pe.get_offset_from_rva(rva)
W=130.0
targets={}
def add(v,label):
    for s in (1,-1): targets[struct.unpack('<f',struct.pack('<f',s*v))[0]]=('-' if s<0 else '')+label
add(W,'W'); add(W/2,'W/2'); add(W/4,'W/4')
for k in range(0,14):
    p=2**k; add(p/W,'%d/W'%p); add(W/p,'W/%d'%p) if p>4 else None
add(W*W,'W^2'); add(W*2,'2W'); add(W*1.5,'1.5W')
tset=set(struct.pack('<f',v) for v in targets)
def classify(b):
    out=[]
    for i in range(0,len(b)-3,4):
        if b[i:i+4] in tset: out.append((i//4,targets[struct.unpack('<f',b[i:i+4])[0]]))
    return out
text=[s for s in pe.sections if s.Name.startswith(b'.text')][0]
tv=base+text.VirtualAddress
# function starts from .pdata
pd=[s for s in pe.sections if s.Name.startswith(b'.pdata')][0]
pdb=data[pd.PointerToRawData:pd.PointerToRawData+pd.Misc_VirtualSize]
funcs=sorted(set(struct.unpack_from('<II',pdb,i) for i in range(0,len(pdb)-11,12)))
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64)
rip=re.compile(r'(byte|word|dword|qword|xmmword|ymmword) ptr \[rip ([+-]) (0x[0-9a-f]+)\]')
SZ={'byte':1,'word':2,'dword':4,'qword':8,'xmmword':16,'ymmword':32}
res=[]
for n,(b0,e0) in enumerate(funcs):
    if b0<text.VirtualAddress or e0>text.VirtualAddress+text.Misc_VirtualSize: continue
    code=data[foff(b0):foff(b0)+(e0-b0)]
    for ins in md.disasm(code,base+b0):
        ops=ins.op_str
        m=rip.search(ops)
        if m:
            t=ins.address+ins.size+int(m.group(3),16)*(1 if m.group(2)=='+' else -1)
            sz=SZ[m.group(1)]
            if sz>=4 and ins.mnemonic not in('lea',):
                try: b=data[foff(t-base):foff(t-base)+sz]
                except Exception: continue
                c=classify(b)
                if c: res.append((ins.address,ins.size,ins.mnemonic,ops,'mem',t,sz,c))
        elif ', 0x' in ops and ins.mnemonic in ('mov','movabs'):
            imm=int(ops.rsplit(', ',1)[1],16)
            if imm<2**32:
                b=struct.pack('<I',imm)
                c=classify(b)
                if c: res.append((ins.address,ins.size,ins.mnemonic,ops,'imm',None,4,c))
            else:
                b=struct.pack('<Q',imm&(2**64-1)); c=classify(b)
                if c: res.append((ins.address,ins.size,ins.mnemonic,ops,'imm64',None,8,c))
    if n%20000==0: print(n,len(funcs),len(res),flush=True)
pickle.dump(res,open(sys.path[0]+'/catalog.pkl','wb'))
print('done',len(res))
