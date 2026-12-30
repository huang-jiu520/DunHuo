"""Check the MSI tables and compare all files extracted by msiexec /a."""
from make_installer import base,out,name,m
from pathlib import Path
import hashlib

db=m.OpenDatabase(str(out),m.MSIDBOPEN_READONLY)
def rows(table):
    view=db.OpenView('SELECT * FROM `'+table+'`')
    view.Execute(None)
    result=[]
    while rec:=view.Fetch():
        result.append(tuple(rec.GetString(i+1) for i in range(rec.GetFieldCount())))
    view.Close()
    return result
props=dict(rows('Property'))
assert ('3.3.0','3.3.1','769','TRIAL33') in {(r[1],r[2],r[4],r[6]) for r in rows('Upgrade')}
assert props['ProductName']==name and 'ALLUSERS' not in props
assert not rows('CustomAction')
assert rows('Registry')==[('DesktopMarker','1',r'Software\DunHuo\Installer','DesktopShortcut','1','DesktopLink')]
assert any(r[0]=='DesktopLink' and r[5]=='DesktopMarker' for r in rows('Component'))
assert ('Main','DesktopLink') in rows('FeatureComponents')
files=rows('File')
exe=next(f[0] for f in files if f[2].endswith('|'+name+'.exe'))
assert {(r[1],r[4]) for r in rows('Shortcut')}=={(d,'[#'+exe+']') for d in ('ProgramMenuFolder','DesktopFolder')}
assert any(r[1]=='DesktopFolder' and r[3]=='DesktopLink' for r in rows('Shortcut'))
assert {'CreateShortcuts','RemoveShortcuts','WriteRegistryValues','RemoveRegistryValues'} <= {r[0] for r in rows('InstallExecuteSequence')}
db.Close()
def hashes(folder):
    assert folder.is_dir()
    return {f.relative_to(folder):hashlib.sha256(f.read_bytes()).digest() for f in folder.rglob('*') if f.is_file()}
before=hashes(base)
after=hashes(Path('build/final321/Programs/DunHuo'))
assert len(files)==len(before) and before==after
print('PASS',len(files),'files, desktop and menu shortcuts, per-user marker, no custom actions')
print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
