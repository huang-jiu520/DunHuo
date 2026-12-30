from PySide6.QtWidgets import QVBoxLayout,QWidget,QLineEdit,QMessageBox,QTabWidget
from ui import button,check,label,row
import notify,time,re
from pathlib import Path
from PySide6.QtCore import QFile,QFileInfo,QStandardPaths
import sys

def ensure_shortcut(desktop,target):
    path=desktop/'蹲货助手.lnk'
    if not target.is_file():raise FileNotFoundError
    if path.exists():
        current=QFileInfo(str(path)).symLinkTarget()
        if current and Path(current)==target:return False
        raise FileExistsError
    if not QFile.link(str(target),str(path)):raise OSError
    if Path(QFileInfo(str(path)).symLinkTarget())!=target:raise OSError
    return True

class Settings(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        v=QVBoxLayout(self);v.setContentsMargins(0,16,0,6);v.setSpacing(14)
        self.options={};self.keys={}
        cfg=owner.cfg
        for k,text,default in [('popup','桌面通知',True),('sound','提示音',True),('private','远程只发任务名和状态',False),('allwx','普通商品也发微信',False),('startup','登录 Windows 后启动',False)]:
            self.options[k]=check(text,cfg.get(k,default))
        row(v,label('本机提醒','h'),None,button('创建桌面快捷方式',self.shortcut),button('测试本机',owner.localtest))
        row(v,*self.options.values(),None)
        v.addSpacing(7)
        row(v,label('本人手机与邮箱','h'),None,button('＋ 共同收件人',self.manage,True))
        v.addWidget(label('选中多个渠道可同时推送。密钥保存在 Windows 凭据管理器。留空沿用已保存的密钥。','small'))
        self.mail=QLineEdit(cfg.get('address',''));self.mail.setPlaceholderText('本人 QQ / 163 / 126 邮箱，发给自己')
        for k,tip in [('wx','SPT_ 开头的个人令牌'),('sc','SCT 开头的 Turbo SendKey'),('mail','SMTP 授权码，非登录密码')]:
            enabled=check(notify.NAMES[k],cfg.get(k,False));self.options[k]=enabled;enabled.setMinimumWidth(118)
            secret=QLineEdit();secret.setEchoMode(QLineEdit.Password);secret.setPlaceholderText(tip)
            self.keys[k]=secret
            row(v,enabled,(secret,1),button('保存并试发',lambda key=k:self.test(key)),button('清除',lambda key=k:self.erase(key)))
            if k=='mail':v.addWidget(self.mail)
            if k=='sc':
                self.quota=label('','small');v.addWidget(self.quota)
        self.hint=label('试发会向对应账号发送一条测试消息。受理后请在手机上确认实际送达。','small')
        self.hint.setWordWrap(True)
        v.addWidget(self.hint);v.addStretch()
        row(v,button('获取 WxPusher 令牌',lambda:owner.open_url('https://wxpusher.zjiecode.com/docs/')),
            button('Server酱官网',lambda:owner.open_url('https://sct.ftqq.com/')),None,button('保存设置',self.persist,True))
        self.refresh()
    def shortcut(self):
        if not getattr(sys,'frozen',False):
            self.hint.setText('请从打包后的蹲货助手中创建快捷方式。');return
        try:
            folder=QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
            if not folder:raise OSError
            created=ensure_shortcut(Path(folder),Path(sys.executable))
            self.hint.setText('已创建桌面快捷方式。' if created else '桌面已有当前程序的快捷方式。')
        except FileExistsError:self.hint.setText('桌面已有同名文件，请核对后手动改名。未覆盖。')
        except OSError:self.hint.setText('创建失败，请检查桌面文件夹和写入权限。')
    def manage(self):
        from friends import Manage
        dialog=Manage(self.owner)
        try:dialog.exec()
        finally:
            dialog.token.clear()
            dialog.deleteLater()
    def refresh(self):
        self.quota.setText('微信服务号  ·  本机过去 24 小时还可尝试 '+str(self.owner.db.left('sc',time.time()))+' / 5 次，含测试和重试。超额自动跳过。')
        for k,field in self.keys.items():
            if k in self.owner.secrets:field.setPlaceholderText('已保存  ••••••••    输入新值可替换')
    def persist(self):
        owner=self.owner
        cfg={k:c.isChecked() for k,c in self.options.items()}
        cfg['address']=self.mail.text().strip()
        if cfg['mail'] and not cfg['address'].endswith(('@qq.com','@163.com','@126.com')):
            self.hint.setText('请填写本人 QQ、163 或 126 邮箱');return False
        if cfg['mail'] and owner.cfg.get('address')!=cfg['address'] and not self.keys['mail'].text().strip():
            self.hint.setText('邮箱变更时需重新填写授权码');return False
        values={k:field.text().strip() for k,field in self.keys.items()}
        for k,val in values.items():
            if val and k in ('wx','sc') and any(v==val and rid!=k for rid,v in owner.secrets.items()):
                self.hint.setText('令牌已属于其他收件人，请勿重复添加。');return False
            if cfg[k] and not val and k not in owner.secrets:
                self.hint.setText('请填写 '+notify.NAMES[k]+' 凭据');return False
            if k=='sc' and val and not re.fullmatch(r'SCT[A-Za-z0-9_-]+',val):
                self.hint.setText('Server酱请填写 SCT 开头的 SendKey，不要粘贴网址。');return False
            if k=='wx' and val and not re.fullmatch(r'SPT_[^\s,，;；]+',val):
                self.hint.setText('WxPusher 请只粘贴 SPT_ 开头的个人令牌，不要填写链接、UID 或应用令牌。');return False
        for k,val in values.items():
            if not val:continue
            try:notify.credential(k,val)
            except Exception as exc:
                code=getattr(exc,'winerror',None)
                self.hint.setText(notify.NAMES[k]+' 凭据写入或读回失败，请检查 Windows 凭据管理器。'+
                                  (f'错误码 {code}' if code else ''))
                return False
            owner.secrets[k]=val;self.keys[k].clear();self.refresh()
        try:
            if cfg['startup'] or owner.cfg.get('startup',False):owner.autostart(cfg['startup'])
        except OSError:
            self.hint.setText('凭据已处理，启动项设置失败。请检查 Windows 启动项权限。');return False
        try:owner.db.put('config',cfg)
        except Exception:
            self.hint.setText('凭据已处理，本机设置数据库写入失败。');return False
        owner.cfg=cfg
        self.refresh();self.hint.setText('设置已保存。试发结果会显示在这里和记录页。')
        return True
    def test(self,k):
        if not self.options[k].isChecked():
            self.hint.setText('请先勾选要试发的渠道');return
        if self.persist():
            self.hint.setText('正在试发…')
            self.owner.send(k,'补货助手 · 测试','这是你手动发送的通知测试，未操作任何商品。','',test=True)
    def erase(self,k):
        if QMessageBox.question(self,'清除凭据','清除本机已保存的 '+notify.NAMES[k]+' 凭据？')!=QMessageBox.Yes:return
        try:notify.credential(k,'')
        except Exception:self.hint.setText('系统无法清除凭据');return
        self.owner.secrets.pop(k,None);self.options[k].setChecked(False)
        self.keys[k].clear();self.keys[k].setPlaceholderText('未配置')
        self.owner.cfg[k]=False;self.owner.db.put('config',self.owner.cfg)
        self.hint.setText('已清除')
