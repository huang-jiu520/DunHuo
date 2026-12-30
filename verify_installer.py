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
assert props['ProductName']==name and 'ALLUSERS' not in props
assert not rows('CustomAction') and not rows('Registry')
files=rows('File')
exe=next(f[0] for f in files if f[2].endswith('|'+name+'.exe'))
assert {(r[1],r[4]) for r in rows('Shortcut')}=={(d,'[#'+exe+']') for d in ('ProgramMenuFolder','DesktopFolder')}
assert 'RemoveShortcuts' in {r[0] for r in rows('InstallExecuteSequence')}
db.Close()
def hashes(folder):
    assert folder.is_dir()
    return {f.relative_to(folder):hashlib.sha256(f.read_bytes()).digest() for f in folder.rglob('*') if f.is_file()}
before=hashes(base)
after=hashes(Path('build/final33/Programs/DunHuo'))
assert len(files)==len(before) and before==after
print('PASS',len(files),'files, shortcuts, per-user, no custom actions or registry changes')
print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
