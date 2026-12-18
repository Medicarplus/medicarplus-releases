import sys,glob,subprocess,os
from PIL import Image
f=sys.argv[1]; out=sys.argv[2]; r=sys.argv[3] if len(sys.argv)>3 else '40'
for x in glob.glob('/tmp/pg-*.png'): os.remove(x)
subprocess.run(['pdftoppm','-r',r,'-png',f,'/tmp/pg'],check=True)
fs=sorted(glob.glob('/tmp/pg-*.png'),key=lambda p:int(p.split('-')[-1][:-4]));ims=[Image.open(p) for p in fs]
w=sum(i.width for i in ims)+10*len(ims);h=max(i.height for i in ims)
o=Image.new('RGB',(w,h),'gray');x=0
for i in ims:o.paste(i,(x,0));x+=i.width+10
o.save(out);print(len(ims),'pages')
