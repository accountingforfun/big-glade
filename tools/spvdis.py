import struct,sys
OPS={5:'Name',6:'MemberName',15:'EntryPoint',16:'ExecutionMode',19:'TypeVoid',20:'TypeBool',21:'TypeInt',22:'TypeFloat',23:'TypeVector',24:'TypeMatrix',25:'TypeImage',26:'TypeSampler',27:'TypeSampledImage',28:'TypeArray',29:'TypeRuntimeArray',30:'TypeStruct',32:'TypePointer',33:'TypeFunction',41:'ConstantTrue',42:'ConstantFalse',43:'Constant',44:'ConstantComposite',54:'Function',55:'FunctionParameter',56:'FunctionEnd',57:'FunctionCall',59:'Variable',61:'Load',62:'Store',65:'AccessChain',71:'Decorate',72:'MemberDecorate',77:'VectorExtractDynamic',79:'VectorShuffle',80:'CompositeConstruct',81:'CompositeExtract',82:'CompositeInsert',86:'SampledImage',87:'ImageSampleImplicitLod',88:'ImageSampleExplicitLod',95:'ImageFetch',98:'ImageRead',104:'ImageQuerySize',109:'ConvertFToU',110:'ConvertFToS',111:'ConvertSToF',112:'ConvertUToF',113:'UConvert',114:'SConvert',115:'FConvert',124:'Bitcast',126:'SNegate',127:'FNegate',128:'IAdd',129:'FAdd',130:'ISub',131:'FSub',132:'IMul',133:'FMul',134:'UDiv',135:'SDiv',136:'FDiv',137:'UMod',138:'SRem',139:'SMod',141:'FMod',142:'VectorTimesScalar',145:'MatrixTimesVector',148:'Dot',164:'LogicalEqual',166:'LogicalOr',167:'LogicalAnd',168:'LogicalNot',169:'Select',170:'IEqual',171:'INotEqual',172:'UGreaterThan',173:'SGreaterThan',174:'UGreaterThanEqual',175:'SGreaterThanEqual',176:'ULessThan',177:'SLessThan',178:'ULessThanEqual',179:'SLessThanEqual',180:'FOrdEqual',182:'FOrdNotEqual',184:'FOrdLessThan',186:'FOrdGreaterThan',188:'FOrdLessThanEqual',190:'FOrdGreaterThanEqual',194:'ShiftRightLogical',195:'ShiftRightArithmetic',196:'ShiftLeftLogical',197:'BitwiseOr',198:'BitwiseXor',199:'BitwiseAnd',200:'Not',245:'Phi',246:'LoopMerge',247:'SelectionMerge',248:'Label',249:'Branch',250:'BranchConditional',251:'Switch',252:'Kill',253:'Return',254:'ReturnValue',12:'ExtInst',11:'ExtInstImport',4433:'OpDemote'}
GLSL={1:'Round',4:'FAbs',8:'Floor',9:'Ceil',10:'Fract',13:'Sin',14:'Cos',26:'Pow',27:'Exp',31:'Sqrt',37:'FMin',38:'UMin',39:'SMin',40:'FMax',41:'UMax',42:'SMax',43:'FClamp',44:'UClamp',45:'SClamp',46:'FMix',48:'Step',49:'SmoothStep',50:'Fma',66:'Length',67:'Distance',69:'Normalize'}
def dis(b,start,end=None):
    import struct as _s
    if end is None and start>=4: end=start+4*_s.unpack_from("<I",b,start-4)[0]
    end=end or len(b)
    words=lambda p,n: struct.unpack_from('<%dI'%n,b,p)
    names={};consts={};types={};out=[]
    p=start+20
    while p+4<=end:
        w=struct.unpack_from('<I',b,p)[0];op=w&0xffff;n=w>>16
        if n==0 or p+4*n>end: break
        a=words(p+4,n-1) if n>1 else ()
        nm=OPS.get(op,'op%d'%op)
        if op==5: names[a[0]]=b[p+8:p+4*n].split(b'\0')[0].decode(errors='replace')
        elif op==22: types[a[0]]='f%d'%a[1]
        elif op==21: types[a[0]]='i%d'%a[1]
        elif op==23: types[a[0]]='v%d%s'%(a[2],types.get(a[1],'?'))
        elif op==43:
            t=types.get(a[0],'')
            consts[a[1]]=(struct.unpack('<f',struct.pack('<I',a[2]))[0] if t=='f32' else a[2])
        out.append((op,nm,a))
        p+=4*n
    def r(i):
        if i in consts: return repr(consts[i]) if isinstance(consts[i],int) else '%g'%consts[i]
        return names.get(i,'%%%d'%i)
    return out,r,names,consts
if __name__=='__main__':
    b=open(sys.argv[1],'rb').read()
    i=b.find(b'\x03\x02\x23\x07')
    mods=[]
    while i>=0: mods.append(i); i=b.find(b'\x03\x02\x23\x07',i+4)
    for mi,m in enumerate(mods):
        out,r,names,consts=dis(b,m)
        print('#### module',mi,'entry',[ (o[2][0], b'') for o in out if o[0]==15][:1], [names.get(o[2][1]) for o in out if o[0]==15])
        infn=False
        for op,nm,a in out:
            if op==54: infn=True; print('\nFUNCTION',r(a[1]))
            if not infn: continue
            if op in(71,72,5,6): continue
            if op==12: print('  %s = %s %s(%s)'%(r(a[1]),'ext',GLSL.get(a[3],a[3]),', '.join(r(x) for x in a[4:])))
            elif op in(62,): print('  store %s <- %s'%(r(a[0]),r(a[1])))
            elif op in(248,): print(' L%d:'%a[0])
            elif op in (249,250,247,246,253,56): print('  %s %s'%(nm,' '.join(str(x) for x in a)))
            elif len(a)>=2: print('  %s = %s %s'%(r(a[1]),nm,', '.join(r(x) for x in a[2:])))
            else: print('  ',nm,a)
