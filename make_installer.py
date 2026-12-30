"""Build with x64 Python 3.12 on Windows, from the fresh PyInstaller output only."""
import ctypes, os, uuid, tempfile, shutil, msilib as m
from msilib import schema, sequence
from pathlib import Path

version='3.2.1'
name='蹲货助手'
base=Path('dist/v3.2.1')/name
out=Path('蹲货助手-3.2.1-Windows-x64.msi')
upgrade='{C46C8C53-AAC3-45FE-94C6-EAECE932CD2A}'
def guid(key):
    return '{'+str(uuid.uuid5(uuid.UUID(upgrade),key)).upper()+'}'

def database():
    db=m.init_database(str(out),schema,'DunHuo',guid(version),version,'DunHuo')
    db.Close()
    api=ctypes.WinDLL('msi')
    h=ctypes.c_uint()
    def check(rc):
        if rc:raise ctypes.WinError(rc)
    check(api.MsiOpenDatabaseW(str(out.absolute()),1,ctypes.byref(h)))
    try:
        with tempfile.TemporaryDirectory(dir='build') as d:
            p=Path(d).absolute()/'cp.idt'
            p.write_bytes(b'\r\n\r\n936\t_ForceCodepage\r\n')
            check(api.MsiDatabaseImportW(h,str(p.parent),p.name))
            check(api.MsiDatabaseCommit(h))
    finally:api.MsiCloseHandle(h)
    db=m.OpenDatabase(str(out),m.MSIDBOPEN_TRANSACT)
    si=db.GetSummaryInformation(20)
    for key,v in [(m.PID_CODEPAGE,936),(m.PID_TEMPLATE,'x64;2052'),(m.PID_WORDCOUNT,10),(m.PID_PAGECOUNT,500)]:
        si.SetProperty(key,v)
    si.Persist()
    for key,value in [('ProductLanguage','2052'),('ProductName',name)]:
        q=db.OpenView(f"UPDATE `Property` SET `Value`='{value}' WHERE `Property`='{key}'")
        q.Execute(None);q.Close()
    return db

def build():
    assert m.AMD64 and (base/(name+'.exe')).is_file()
    shutil.copyfile('使用说明.md',base/'使用说明.md')
    for doc in ('LICENSE','THIRD_PARTY.md'):
        shutil.copyfile(doc,base/doc)
    shutil.copytree('notices',base/'notices',dirs_exist_ok=True)
    db=database()
    def add(table,*rows):m.add_data(db,table,rows)
    add('Property',('UpgradeCode',upgrade),('INSTALLLEVEL','1'),('ARPNOMODIFY','1'),('ARPPRODUCTICON','Main.ico'),
        ('LIMITUI','1'),('SecureCustomProperties','OLDER;NEWER;TRIAL33;FUTURE'))
    add('Icon',('Main.ico',m.Binary('bag.ico')))
    # Only the two retired preview builds may migrate back to the 3.2 line.
    add('Upgrade',(upgrade,None,version,None,1,None,'OLDER'),
        (upgrade,version,'3.3.0',None,2,None,'NEWER'),
        (upgrade,'3.3.0','3.3.1',None,769,None,'TRIAL33'),
        (upgrade,'3.3.1',None,None,2,None,'FUTURE'))
    add('LaunchCondition',('Installed OR VersionNT64','请使用 64 位 Windows。'),('Installed OR (NOT NEWER AND NOT FUTURE)','已安装更高版本。'))
    for table in ('InstallExecuteSequence','AdminExecuteSequence','AdminUISequence','InstallUISequence'):
        rows=[(a,c,1450 if a=='RemoveExistingProducts' else n) for a,c,n in getattr(sequence,table) if n>0]
        add(table,*rows)
    add('Directory',('TARGETDIR',None,'SourceDir'),('LocalAppDataFolder','TARGETDIR','.'),('Programs','LocalAppDataFolder','Programs'),
        ('INSTALLDIR','Programs','DunHuo'),('DesktopFolder','TARGETDIR','.'),('ProgramMenuFolder','TARGETDIR','.'))
    add('Feature',('Main',None,name,None,1,1,'INSTALLDIR',0))
    dirs={Path('.'):'INSTALLDIR'}
    def directory(p):
        if p not in dirs:
            parent=directory(p.parent)
            ident='D'+str(len(dirs))
            dirs[p]=ident
            add('Directory',(ident,parent,'DIR'+str(len(dirs))+'|'+p.name))
        return dirs[p]
    files=sorted(f.relative_to(base) for f in base.rglob('*') if f.is_file())
    assert all((f.parts[0] in ('_internal','notices') or str(f) in (name+'.exe','使用说明.md','LICENSE','THIRD_PARTY.md')) and
        f.suffix.lower() not in ('.db','.sqlite','.log','.cookie','.lock','.ini') for f in files)
    with tempfile.TemporaryDirectory(dir='build') as stage:
        items=[]
        for i,f in enumerate(files,1):
            ident='F'+str(i)
            component='C'+str(i)
            source=base/f
            staged=Path(stage)/ident
            try:os.link(source,staged)
            except OSError:shutil.copyfile(source,staged)
            items.append((str(staged),ident))
            add('Component',(component,guid(f.as_posix()),directory(f.parent),256,None,ident))
            add('FeatureComponents',('Main',component))
            short=ident+('.EXE' if f.suffix=='.exe' else '.DAT')
            add('File',(ident,component,short+'|'+f.name,source.stat().st_size,None,None,512,i))
            if str(f)==name+'.exe':
                add('Component',('DesktopLink',guid('DesktopLink'),'INSTALLDIR',260,None,'DesktopMarker'))
                add('FeatureComponents',('Main','DesktopLink'))
                add('Registry',('DesktopMarker',1,r'Software\DunHuo\Installer','DesktopShortcut','1','DesktopLink'))
                for loc in ('DesktopFolder','ProgramMenuFolder'):
                    owner='DesktopLink' if loc=='DesktopFolder' else component
                    add('Shortcut',('Link'+loc,loc,'DunHuo|'+name,owner,'[#'+ident+']',None,'多平台补货监控',None,'Main.ico',0,1,'INSTALLDIR'))
        db.Commit()
        cab=str(Path(stage)/'data.cab')
        m.FCICreate(cab,items)
        add('Media',(1,len(items),None,'#data.cab',None,None))
        m.add_stream(db,'data.cab',cab)
        db.Commit()
        db.Close()
    print(out,len(files),out.stat().st_size)
if __name__=='__main__':build()
