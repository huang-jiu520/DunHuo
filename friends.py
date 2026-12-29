"""Recipient IDs are opaque. Only Windows Credential Manager stores tokens."""
import uuid,time,re
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QComboBox,QMessageBox
from ui import row,button,label,table,fill
import notify

class Recipients:
    def load_friends(self):
        self.friends=self.db.get('friends',{})
        if not self.offline:
            for rid in self.friends:
                try:
                    value=notify.credential(rid)
                    if value:self.secrets[rid]=value
                except Exception:self.db.log('—','凭据','无法读取朋友令牌，请在通知设置中检查')
    def add_friend(self,k,name,value):
        name=name.strip();value=value.strip()
        if not name or len(name)>20 or name.startswith(('SCT','SPT_')):raise ValueError('请填写 1 至 20 字的昵称，勿使用令牌。')
        if k not in ('sc','wx') or not re.fullmatch(r'SPT_[^\s,，;；]+' if k=='wx' else r'SCT[A-Za-z0-9_-]+',value):
            raise ValueError('请检查令牌格式，WxPusher 使用 SPT_，Server酱使用 SCT。')
        if value in self.secrets.values():raise ValueError('此令牌已保存，请勿重复添加。')
        if any(p['name']==name and p['k']==k for p in self.friends.values()):raise ValueError('同一渠道内请使用不同昵称。')
        rid='friend-'+uuid.uuid4().hex
        notify.credential(rid,value)
        updated={**self.friends,rid:dict(name=name,k=k)}
        try:self.db.put('friends',updated)
        except Exception:
            notify.credential(rid,'')
            raise
        self.secrets[rid]=value;self.friends=updated
        return rid
    def remove_friend(self,rid):
        notify.credential(rid,'')
        if self.worker:self.worker.revoked.add(rid)
        self.secrets.pop(rid,None);self.friends.pop(rid,None)
        self.db.put('friends',self.friends)
        for t in self.tasks:
            t['friends']=[key for key in t.get('friends',[]) if key!=rid]
        self.save()

class Manage(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.w=owner;self.setWindowTitle('共同收件人');self.resize(710,465)
        v=QVBoxLayout(self);v.setContentsMargins(22,22,22,22);v.setSpacing(12)
        v.addWidget(label('一起蹲货','h'))
        v.addWidget(label('只添加朋友授权的令牌。保存后，到「监控任务 → 编辑」勾选对应朋友。','small'))
        self.channel=QComboBox();self.channel.addItem('WxPusher','wx');self.channel.addItem('Server酱','sc')
        self.name=QLineEdit();self.name.setPlaceholderText('朋友昵称');self.name.setMaxLength(20)
        self.token=QLineEdit();self.token.setEchoMode(QLineEdit.Password);self.token.setPlaceholderText('粘贴 SPT_ 或 SCT 令牌')
        row(v,self.channel,(self.name,1),(self.token,2),button('添加',self.add,True))
        self.grid=table(['收件人','通知方式','关联任务','凭据 / 微信剩余次数'],[160,120,100,182])
        v.addWidget(self.grid)
        self.info=label('朋友的通知独立启用。只发勾选商品，不发登录、验证或结算信息。','small')
        self.info.setWordWrap(True);v.addWidget(self.info)
        row(v,button('单独试发',self.test),button('移除收件人',self.delete),None,button('完成',self.accept,True))
        self.refresh()
    def refresh(self):
        self.ids=list(self.w.friends);self.grid.setRowCount(len(self.ids))
        for i,rid in enumerate(self.ids):
            p=self.w.friends[rid]
            status='已保存' if p['k']=='wx' else str(self.w.db.left(rid,time.time()))+' / 5 次'
            fill(self.grid,i,[p['name'],notify.NAMES[p['k']],sum(rid in t.get('friends',[]) for t in self.w.tasks),status if rid in self.w.secrets else '未读取，请移除后重加'])
        if self.ids:self.grid.selectRow(len(self.ids)-1)
    def add(self):
        try:self.w.add_friend(self.channel.currentData(),self.name.text(),self.token.text())
        except ValueError as e:self.info.setText(str(e));return
        except Exception:self.info.setText('写入失败，请检查 Windows 凭据管理器。');return
        self.name.clear();self.token.clear();self.refresh()
        self.info.setText('已添加，尚未关联商品。请在对应任务中勾选。')
    def test(self):
        i=self.grid.currentRow()
        if i<0:return
        rid=self.ids[i];p=self.w.friends[rid]
        if QMessageBox.question(self,'试发确认','向「'+p['name']+'」发送一条蹲货助手测试消息？')!=QMessageBox.Yes:return
        self.w.send(p['k'],'蹲货助手 · 测试','这是一条共同蹲货通知测试。','',target=rid,test=True)
        self.info.setText('请到「检查与推送记录」核对该收件人的结果。')
        self.refresh()
    def delete(self):
        i=self.grid.currentRow()
        if i<0:return
        rid=self.ids[i]
        if QMessageBox.question(self,'移除','删除「'+self.w.friends[rid]['name']+'」的凭据并取消所有关联？')!=QMessageBox.Yes:return
        try:self.w.remove_friend(rid)
        except Exception:self.info.setText('移除失败，请检查本机凭据和数据库。');return
        self.refresh();self.info.setText('已移除。')
