import sys,struct,re,capstone
f=sys.argv[1]; b=open(f,"rb").read(); pe=struct.unpack_from("<I",b,0x3c)[0]; n=struct.unpack_from("<H",b,pe+6)[0]; o=pe+24+struct.unpack_from("<H",b,pe+20)[0]
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64); z=y=0
for i in range(n):
    nm=b[o+40*i:o+40*i+8].rstrip(b"\0").decode(); vs,va,rs,ro=struct.unpack_from("<IIII",b,o+40*i+8)
    if nm!=".text": continue
    s=b[ro:ro+min(rs,vs)]
    for m in re.finditer(rb"\x62[\xf1\xf2\x71\xb1\xe1\xd1\x91][\x04-\xff]",s):
        q=next(md.disasm(s[m.start():m.start()+15],0,1),None)
        if q and "zmm" in q.op_str: z+=1
    y=len(re.findall(rb"\xc5[\xf8-\xff][\x10\x11\x28\x29\x6f\x7f]",s)); print(f,"text MB",round(len(s)/1e6,1),"zmm instructions",z,"AVX-like",y)
