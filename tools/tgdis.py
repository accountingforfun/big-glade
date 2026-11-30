import sys,pefile,capstone,bisect,struct
import os; EXE=os.environ.get("TGEXE","C:/Program Files (x86)/Steam/steamapps/common/Tiny Glade/tiny-glade.exe")
pe=pefile.PE(EXE,fast_load=True); base=pe.OPTIONAL_HEADER.ImageBase
data=open(EXE,'rb').read()
syms=[]
for l in open(sys.path[0]+'/syms.txt',encoding='utf-8'):
    a,n=l.rstrip('\n').split(' ',1); syms.append((int(a,16),n))
syms.sort(); addrs=[a for a,_ in syms]
def name(a):
    i=bisect.bisect_right(addrs,a)-1
    if i<0: return '?'
    return '%s+%x'%(syms[i][1][:110],a-syms[i][0]) if a!=syms[i][0] else syms[i][1][:110]
def foff(va): return pe.get_offset_from_rva(va-base)
def rd(va,n): return data[foff(va):foff(va)+n]
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64); md.detail=False
def dis(va,n,full=False):
    for ins in md.disasm(rd(va,n),va):
        extra=''
        if 'rip +' in ins.op_str or 'rip -' in ins.op_str:
            import re
            m=re.search(r'rip ([+-]) (0x[0-9a-f]+)',ins.op_str)
            t=ins.address+ins.size+(int(m.group(2),16)*(1 if m.group(1)=='+' else -1))
            try:
                b=rd(t,8); extra=' ; [%x] f32=%g,%g'%(t,*struct.unpack('<ff',b))
            except Exception: extra=' ; [%x]'%t
        if ins.mnemonic in('call','jmp') and ins.op_str.startswith('0x'):
            extra=' ; '+name(int(ins.op_str,16))
        print('%x: %-8s %s%s'%(ins.address,ins.mnemonic,ins.op_str,extra))
        if ins.mnemonic in ('ret','int3') and len(sys.argv)<4 and not full: break
if __name__=='__main__':
    dis(int(sys.argv[1],16),int(sys.argv[2],16) if len(sys.argv)>2 else 0x400)
