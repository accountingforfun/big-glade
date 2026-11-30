import sys,struct,re,pickle,capstone,os
sys.path.insert(0,sys.path[0])
os.environ['TGEXE']=sys.path[0]+'/orig.exe'
from tgdis import pe,base,data,name
W=130.0; targets={}
def add(v,l):
    for s in(1,-1): targets[struct.pack('<f',s*v)]=('-' if s<0 else '')+l
add(W,'W');add(W/2,'W/2');add(W/4,'W/4');add(65*2**0.5,'W/2*rt2')
for k in range(14):
    p=2**k; add(p/W,'%d/W'%p)
    if p>4: add(W/p,'W/%d'%p)
text=[s for s in pe.sections if s.Name.startswith(b'.text')][0]
t0=text.PointerToRawData; tv=base+text.VirtualAddress; tb=data[t0:t0+text.Misc_VirtualSize]
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64)
known=set(r[0] for f in ('catalog.pkl',) for r in pickle.load(open(sys.path[0]+'/'+f,'rb')))
# 1) immediates
found=[]
for tb_val,label in targets.items():
    for m in re.finditer(re.escape(tb_val),tb):
        o=m.start()
        for k in range(1,11):
            s=o-k
            ins=next(md.disasm(tb[s:s+16],tv+s),None)
            if ins and ins.size>=k+4 and ins.mnemonic in('mov','movabs') and '0x' in ins.op_str.split(',')[-1] and 'rip' not in ins.op_str:
                found.append((tv+s,ins.mnemonic,ins.op_str,label,'imm'));break
# 2) rip-relative to rdata locations holding target floats
locs={}
rd=[s for s in pe.sections if s.Name.startswith(b'.rdata')][0]
rb=data[rd.PointerToRawData:rd.PointerToRawData+rd.Misc_VirtualSize]
for tb_val,label in targets.items():
    for m in re.finditer(re.escape(tb_val),rb):
        if m.start()%4==0: locs[base+rd.VirtualAddress+m.start()]=label
lo=min(locs)-16; hi=max(locs)+16
for i in range(len(tb)-4):
    rel=struct.unpack_from('<i',tb,i)[0]
    for extra in (0,1):
        t=tv+i+4+extra+rel
        if not(lo<=t<=hi): continue
        for k in range(2,7):
            s=i-k
            ins=next(md.disasm(tb[s:s+16],tv+s),None)
            if not ins or 'rip' not in ins.op_str or ins.size!=k+4+extra or ins.mnemonic=='lea': continue
            mm=re.search(r'(dword|qword|xmmword) ptr \[rip ([+-]) (0x[0-9a-f]+)\]',ins.op_str)
            if not mm: continue
            sz={'dword':4,'qword':8,'xmmword':16}[mm.group(1)]
            tt=ins.address+ins.size+int(mm.group(3),16)*(1 if mm.group(2)=='+' else -1)
            labs=[(j,locs[tt+4*j]) for j in range(sz//4) if tt+4*j in locs]
            if labs: found.append((ins.address,ins.mnemonic,ins.op_str,labs,'mem',tt,sz)); break
new=[f for f in found if f[0] not in known]
pickle.dump(new,open(sys.path[0]+'/raw_new.pkl','wb'))
for f in sorted(set((x[0],x[1],x[2],str(x[3])) for x in new)): print('%x %s %s %s | %s'%(f[0],f[1],f[2][:45],f[3],re.sub(r'17h[0-9a-f]{16}E.*','',name(f[0]))[:100]))
