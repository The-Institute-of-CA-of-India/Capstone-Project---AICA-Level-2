from PyInstaller.utils.hooks import collect_data_files
import os
R=os.path.abspath(os.path.join(SPECPATH,'..','MSMEDesk'))
D=[(os.path.join(R,x),x) for x in ('templates','dummy_data','dummy_data_2_no_bills','dummy_data_3_excel')]+[(os.path.join(R,x),'.') for x in ('Quick_guide.pdf','How_to_use.pdf','app.ico')]+collect_data_files('customtkinter')+collect_data_files('docx')+collect_data_files('reportlab')
a=Analysis([os.path.join(R,'app.py')],pathex=[R],datas=D,hiddenimports=[],noarchive=True,excludes=['pandas','numpy','pytest','IPython','matplotlib','setuptools','pip','PyInstaller'])
a.binaries=[x for x in a.binaries if '_avif' not in x[0] and not x[0].lower().startswith(('api-ms-win','ucrtbase')) and 'objectify' not in x[0] and '_difflib' not in x[0]]
a.datas=[x for x in a.datas if 'tzdata' not in x[0] and not ('pdfminer' in x[0] and x[0].endswith('.gz'))]  # Chinese, Japanese and Korean tables of pdfminer are left out
pyz=PYZ(a.pure)
e=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MSME Compliance Desk',console=False,icon=os.path.join(SPECPATH,'app.ico'),version=os.path.join(SPECPATH,'version.txt'),upx=False)
COLLECT(e,a.binaries,a.datas,name='MSME Compliance Desk',upx=False)
