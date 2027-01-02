import sys, struct
sys.path.insert(0, sys.argv[2])
import os; os.environ["QT_QPA_PLATFORM"]="offscreen"
import nce_financials as n
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import QBuffer, QByteArray
a=QApplication([]); QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeuib.ttf")
ic=n.app_icon(); im=[]
for z in (16,24,32,48,64,128,256):
    b=QByteArray(); q=QBuffer(b); q.open(QBuffer.WriteOnly); ic.pixmap(z,z).save(q,"PNG"); im.append((z,bytes(b)))
off=6+16*len(im); h=struct.pack("<HHH",0,1,len(im)); body=b""
for z,b in im: h+=struct.pack("<BBBBHHII",z%256,z%256,0,0,1,32,len(b),off+len(body)); body+=b
open(sys.argv[1]+r"\app.ico","wb").write(h+body)

