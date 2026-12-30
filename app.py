import json,os,sys,time,tempfile,winreg,subprocess
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow,QApplication,QWidget,QVBoxLayout,QTabWidget,
 QLineEdit,QMessageBox,QSystemTrayIcon,QMenu,QStackedWidget,QFrame,QDialog)
from PySide6.QtCore import Qt,QTimer,QUrl,QLockFile
from PySide6.QtGui import QDesktopServices
from ui import label,button,row,table,fill,Editor,STYLE,icon
from settings import Settings
from workers import Worker
import notify,core
import features
from friends import Recipients

def stamp():return time.strftime('%m-%d %H:%M:%S')
def account(url):
    key=core.platform(url)
    return 'dy' if key=='live' else key
PLATFORMS={'tb':'淘宝 / 天猫','jd':'京东','dy':'抖音'}
def money(value):return '¥'+format(value,'.2f').rstrip('0').rstrip('.') if value else '待核价'
def inside(task,now):
    a,b=task['begin'],task['end']
    return (a<=now<b) if a<b else (now>=a or now<b)

class Window(QMainWindow,Recipients):
    def __init__(self,root,offline=False,tray_only=False):
        super().__init__()
        self.root=root;self.offline=offline;self.closing=False
        self.setWindowTitle('蹲货助手 '+features.VERSION+'  ·  多平台补货监控');self.setWindowIcon(icon())
        self.resize(1080,745);self.setMinimumSize(940,665)
        self.db=core.Store(root/'monitor.db')
        self.tasks=self.db.get('tasks',[]);self.cfg=self.db.get('config',{})
        self.archived=[t for t in self.tasks if core.platform(t['url'])=='pdd']
        self.tasks=[t for t in self.tasks if core.platform(t['url'])!='pdd']
        self.waiting=set()
        self.probed=set()
        self.purchase=None
        self.jd_until=self.db.get('jd_until',0)
        self.secrets={};self.busy=False;self.paused=False;self.blocked=False
        self.load_friends()
        self.previous=time.time();self.tray=None;self.worker=None;self.browser_hidden=None
        for t in self.tasks:t['due']=0;t['resume']=True
        if not offline:
            for k in notify.NAMES:
                try:
                    key=notify.credential(k)
                    if key:self.secrets[k]=key
                except Exception:self.db.log(stamp(),'凭据','无法加载 '+notify.NAMES[k])
            self.worker=Worker(root);self.worker.done.connect(self.done);self.worker.sent.connect(self.sent)
            self.worker.visibility.connect(self.set_browser_state)
        self.note=label('只读监控  ·  不自动下单。电脑休眠、关机或断网时无法检查。','small')
        self.tabs=None
        if not offline and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.windowIcon(),self);self.tray.setToolTip('蹲货助手')
            self.menu=QMenu(self);self.menu.addAction('打开蹲货助手',self.restore)
            self.menu.addAction('登录完成，重新检查',self.resume_accounts)
            self.menu.addAction('退出监控',self.quit)
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(lambda why:self.restore() if why in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick) else None)
            self.tray.messageClicked.connect(self.restore);self.tray.show()
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        self.sync_timer()
        if self.timer.isActive():QTimer.singleShot(100,self.tick)
        if not tray_only or (not self.tray and not offline):self.build_ui()
    def build_ui(self):
        if self.tabs is not None:return
        base=QWidget();base.setObjectName('base');self.setCentralWidget(base)
        layout=QVBoxLayout(base);layout.setContentsMargins(27,22,27,17);layout.setSpacing(13)
        logo=label('');logo.setPixmap(self.windowIcon().pixmap(42,42))
        self.badge=label('准备就绪','status')
        self.login=button('打开登录窗口',self.signin)
        self.visibility=button('显示监控窗口',self.switch_browser)
        self.visibility.setToolTip('隐藏时继续检查。空闲 15 秒卸载商品页。监控期间保留登录会话，暂停后空闲 3 分钟释放浏览器。')
        self.pause=button('全部暂停',self.toggle)
        self.resume_login=button('登录完成，重新检查',self.resume_accounts,True)
        self.pending_text=label('','small')
        row(layout,logo,label('蹲货助手','brand'),label('  淘宝 · 天猫 · 京东 · 抖音','small'),None,self.badge,self.login,self.visibility,self.pause)
        tabs=self.tabs=QTabWidget();layout.addWidget(tabs,1)
        main=QWidget();tabs.addTab(main,'监控任务')
        v=QVBoxLayout(main);v.setContentsMargins(0,14,0,2);v.setSpacing(14)
        self.entry=QLineEdit();self.entry.setClearButtonEnabled(True)
        self.entry.setPlaceholderText('粘贴淘宝、天猫、京东、抖音商品或直播间链接')
        self.entry.setMinimumHeight(42);self.entry.returnPressed.connect(self.add)
        self.addbtn=button('＋  读取规格',self.add,True);self.addbtn.setMinimumHeight(42)
        row(v,(self.entry,1),self.addbtn)
        self.summary=label('','small')
        self.bulk=button('立即检查',self.check)
        self.edit=button('编辑',self.edit_task);self.onoff=button('暂停任务',self.change)
        self.openbtn=button('打开商品',self.open_item);self.remove=button('移除',self.delete)
        self.preparebtn=button('辅助购买',self.prepare_order,True)
        self.totalbtn=button('核对实付',self.check_total)
        self.preparebtn.setToolTip('淘宝和天猫专用。重新核对网页价格，选择目标规格，不提交订单。')
        self.totalbtn.setToolTip('仅核对最近一次辅助购买的订单确认页。')
        self.chartbtn=button('历史价格',self.chart)
        row(v,self.summary,None,self.chartbtn,self.bulk,self.edit,self.onoff,self.openbtn,self.preparebtn,self.totalbtn,self.remove)
        self.stack=QStackedWidget();v.addWidget(self.stack,1)
        empty=QFrame();empty.setObjectName('card');ev=QVBoxLayout(empty);ev.setSpacing(12);ev.addStretch()
        for s,kind in [('开始关注第一件商品','h'),('1    粘贴分享链接，按需选择平台登录。',''),('2    淘宝可选规格，京东按商品链接监控。抖音试读网页。',''),('3    到「通知设置」配置手机推送，或直接使用桌面提醒。','')]:
            row(ev,None,label(s,kind),None)
        ev.addSpacing(6)
        row(ev,None,button('试用样例链接',self.example),button('设置提醒',lambda:tabs.setCurrentIndex(1),True),None)
        ev.addStretch();self.stack.addWidget(empty)
        self.grid=table(['商品 / 店铺','监控规格','最近结果','网页价','上次成功','计划'],[240,205,125,100,138,112])
        self.grid.itemSelectionChanged.connect(self.actions);self.grid.cellDoubleClicked.connect(lambda *_:self.edit_task())
        self.stack.addWidget(self.grid)
        row(v,(self.pending_text,1),self.resume_login)
        self.note.setWordWrap(True);v.addWidget(self.note)
        self.settings=Settings(self);tabs.addTab(self.settings,'通知设置')
        history=QWidget();hv=QVBoxLayout(history);hv.setContentsMargins(0,16,0,0)
        row(hv,label('最近 300 条记录','h'),None,label('推送已受理后，请在手机上确认是否收到。','small'))
        self.logs=table(['时间','类型','详情'],[158,130,600],2);hv.addWidget(self.logs)
        tabs.addTab(history,'检查与推送记录')
        self.updates=features.Updates(self)
        tabs.setCornerWidget(self.updates.btn)
        tabs.currentChanged.connect(self.history_tab)
        self.render()
    def autostart(self,on):
        cmd=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve())]
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
            if on:winreg.SetValueEx(key,'DunHuoPersonal',0,winreg.REG_SZ,subprocess.list2cmdline(cmd+['--tray']))
            else:
                try:winreg.DeleteValue(key,'DunHuoPersonal')
                except FileNotFoundError:pass
    def restore(self):
        self.build_ui()
        self.showNormal();self.raise_();self.activateWindow()
    def quit(self):
        self.closing=True;self.close();QApplication.instance().quit()
    def closeEvent(self,event):
        if self.tray and not self.closing:
            self.hide();event.ignore()
            self.tray.showMessage('蹲货助手仍在运行','右键托盘图标可退出监控。');return
        self.shutdown();event.accept()
    def shutdown(self):
        if self.db is None:return
        self.closing=True;self.timer.stop()
        if self.tray:self.tray.hide()
        if self.worker:self.worker.stop()
        self.db.close();self.db=None
    def history_tab(self,index):
        self.logs.setRowCount(0)
        if index==2:
            records=self.db.recent()
            self.logs.setRowCount(len(records))
            for i,record in enumerate(records):fill(self.logs,i,record)
    def log(self,what,msg):
        record=(stamp(),what,msg)
        self.db.log(*record)
        if self.tabs is None or self.tabs.currentIndex()!=2:return
        self.logs.insertRow(0);fill(self.logs,0,record)
        if self.logs.rowCount()>300:self.logs.removeRow(300)
    def save(self):
        self.sync_timer()
        self.db.put('tasks',self.tasks+self.archived);self.render()
    def sync_timer(self):
        active=not (self.offline or self.closing or self.paused or self.blocked) and any(t['active'] for t in self.tasks)
        if self.worker:self.worker.keep_session=active
        if active and not self.timer.isActive():self.timer.start(1000)
        elif not active:self.timer.stop()
    def selected(self):
        i=self.grid.currentRow()
        return self.tasks[i] if 0<=i<len(self.tasks) else None
    def chart(self):
        t=self.selected()
        if t:
            dialog=features.Chart(self,t)
            dialog.setAttribute(Qt.WA_DeleteOnClose)
            dialog.show()
    def actions(self):
        self.sync_timer()
        if self.tabs is None:return
        t=self.selected()
        self.chartbtn.setEnabled(bool(t))
        for w in [self.bulk,self.edit,self.onoff,self.openbtn,self.remove]:w.setEnabled(bool(t) and not self.busy)
        if t and account(t['url']) in self.waiting:self.bulk.setEnabled(False)
        self.preparebtn.setEnabled(bool(t and core.platform(t['url'])=='tb') and not self.busy and not self.waiting)
        self.resume_login.setVisible(bool(self.waiting))
        self.resume_login.setEnabled(not self.busy)
        self.pending_text.setVisible(bool(self.waiting))
        self.pending_text.setText('请在专用窗口分别完成登录或验证：'+'、'.join(PLATFORMS[k] for k in sorted(self.waiting)))
        self.totalbtn.setEnabled(bool(self.purchase) and not self.busy)
        self.onoff.setText('恢复任务' if t and not t['active'] else '暂停任务')
        self.login.setEnabled(not self.busy and not self.waiting);self.addbtn.setEnabled(not self.busy and not self.waiting)
        self.visibility.setEnabled(not self.busy and self.browser_hidden is not None)
        self.visibility.setText('隐藏监控窗口' if self.browser_hidden is False else '显示监控窗口')
        self.pause.setEnabled(not (self.blocked and self.busy))
        self.pause.setText('继续监控' if self.paused or self.blocked else '全部暂停')
        self.badge.setText('正在读取' if self.busy else '等待登录 / 验证' if self.blocked else '已暂停' if self.paused else f'{len(self.waiting)} 个平台待登录' if self.waiting else ('监控中' if any(t['active'] for t in self.tasks) else '待启动'))
    def render(self):
        if self.tabs is None:return
        old=self.grid.currentRow()
        self.stack.setCurrentIndex(int(bool(self.tasks)))
        self.grid.setRowCount(len(self.tasks))
        for i,t in enumerate(self.tasks):
            names=[' / '.join(c) or '默认规格' for c in t['choices']]
            result=t.get('result',[])
            shared='  ·  另发 '+str(len(t['friends']))+' 人' if t.get('friends') else ''
            title=('★ ' if t['important'] else '')+t['alias']+'\n'+(t['shop'] or '商品 '+t['url'].split('=')[-1])+shared
            plan='已暂停' if not t['active'] else str(t['seconds'])+' 秒'
            if t['active'] and not inside(t,time.strftime('%H:%M')):plan='等待 '+t['begin']
            if t['active'] and self.jd_until>time.time() and core.platform(t['url'])=='jd':
                plan='冷却至 '+time.strftime('%H:%M',time.localtime(self.jd_until))
            if t.get('limit'):plan+='\n≤ '+money(t['limit'])
            if t['active'] and account(t['url']) in self.waiting:plan='等待登录'
            fill(self.grid,i,[title,'\n'.join(names),t.get('error') or '\n'.join(x[0] for x in result) or '等待检查',
                '\n'.join(money(x[1]) for x in result) or '—',t.get('ok','—').replace(' ','\n'),plan])
            self.grid.setRowHeight(i,max(68,min(215,24*len(names)+16)))
        if self.tasks:self.grid.selectRow(max(0,min(old,len(self.tasks)-1)))
        self.summary.setText(f"{len(self.tasks)} 件商品    /    {sum(len(t['choices']) for t in self.tasks)} 个规格")
        self.actions()
    def example(self):
        self.entry.setText('https://detail.tmall.com/item.htm?id=1054667663533')
        self.note.setText('已填入玖合内存条样例。点击「读取规格」后可选择，不会下单。')
    def resume_accounts(self):
        if self.busy or not self.waiting:return
        if self.worker:self.worker.queue.put({'op':'resume'})
        for t in self.tasks:
            if account(t['url']) in self.waiting:t['due']=0;t['resume']=True
        self.waiting.clear()
        self.render()
    def toggle(self):
        if self.blocked:
            self.blocked=False;self.paused=False
            if self.browser_hidden is False:self.launch(dict(op='visibility',hidden=True))
        else:self.paused=not self.paused
        if not self.paused:
            self.probed.clear()
            for t in self.tasks:t['due']=0;t['resume']=True
        self.actions()
    def set_browser_state(self,hidden):
        self.browser_hidden=hidden
        self.actions()
    def switch_browser(self):
        self.launch(dict(op='visibility',hidden=not self.browser_hidden))
    def open_url(self,url):QDesktopServices.openUrl(QUrl(url))
    def open_item(self):self.open_url(self.selected().get('source') or self.selected()['url'])
    def change(self):
        t=self.selected();t['active']=not t['active'];t['due']=0;t['resume']=True;self.save()
    def delete(self):
        t=self.selected()
        if QMessageBox.question(self,'移除任务','移除「'+t['alias']+'」的监控？')==QMessageBox.Yes:
            self.tasks.remove(t);self.save()
    def edit_task(self):
        if self.busy:return
        t=self.selected()
        if t:self.editor(t)
    def editor(self,t):
        dialog=Editor(t,self)
        try:
            if dialog.exec()!=QDialog.Accepted:return
            new=dialog.value()
        finally:dialog.deleteLater()
        if t in self.tasks:
            if new['choices']!=t['choices']:
                for k in ('result','ok','error'):new.pop(k,None)
            if any(new[k]!=t.get(k,False) for k in ('limit','drop','spot','release')):new['states']={}
            self.tasks[self.tasks.index(t)]=new
        else:self.tasks.append(new);self.entry.clear()
        new['due']=0
        self.save();self.grid.selectRow(self.tasks.index(new))
    def launch(self,job):
        if self.busy or not self.worker:return
        self.busy=True;self.actions()
        self.note.setText({'login':'正在打开独立浏览器…','visibility':'正在切换淘宝窗口…'}.get(job['op'],'正在读取商品页面，请暂时不要操作监控窗口…'))
        self.worker.queue.put(job)
    def signin(self):
        menu=QMenu(self)
        urls={'淘宝 / 天猫':'https://login.taobao.com/','京东':'https://passport.jd.com/new/login.aspx','抖音':'https://www.douyin.com/'}
        for name in urls:menu.addAction(name)
        choice=menu.exec(self.login.mapToGlobal(self.login.rect().bottomLeft()))
        menu.deleteLater()
        if not choice or self.busy:return
        self.blocked=True
        self.launch(dict(op='login',url=urls[choice.text()]))
    def add(self):
        if self.busy or self.waiting:return
        try:url=core.link(self.entry.text())
        except ValueError as e:self.note.setText(str(e));return
        if core.platform(url)=='jd' and time.time()<self.jd_until:
            self.note.setText('京东访问受限，请等冷却结束后添加。');return
        self.launch(dict(op='add',url=url,after_login=self.blocked))
    def check(self):
        t=self.selected()
        if t and core.platform(t['url'])=='jd' and time.time()<self.jd_until:
            self.note.setText('京东访问受限，请等冷却结束后检查。');return
        if t:self.run_task(t)
    def run_task(self,t):
        key=account(t['url'])
        if key not in self.waiting:self.launch(dict(op='check',url=t['url'],choices=t['choices'],task=t,platform=key))
    def prepare_order(self):
        from PySide6.QtWidgets import QInputDialog
        t=self.selected()
        if not t or self.busy:return
        choices=t['choices']
        choice=choices[0]
        if len(choices)>1:
            options=[str(i+1)+'  ·  '+' / '.join(c) for i,c in enumerate(choices)]
            item,ok=QInputDialog.getItem(self,'辅助购买','请选择本次要核查的规格',options,0,False)
            if not ok:return
            choice=choices[options.index(item)]
        self.launch(dict(op='assist',task=t,choice=choice))
    def check_total(self):
        if self.purchase:self.launch(dict(op='total',**self.purchase))
    def tick(self):
        now=time.time()
        if now-self.previous>20 or now<self.previous:
            self.probed.clear()
            for t in self.tasks:t['due']=0;t['resume']=True
        self.previous=now
        if self.busy or self.paused or self.blocked or QApplication.activeModalWidget():return
        due=[t for t in self.tasks if t['active'] and t.get('due',0)<=now and inside(t,time.strftime('%H:%M'))
             and account(t['url']) not in self.waiting
             and (now>=self.jd_until or core.platform(t['url'])!='jd')]
        if due:
            first=min(due,key=lambda t:(account(t['url']) in self.probed,t.get('due',0)-10*t['important']))
            self.probed.add(account(first['url']))
            self.run_task(first)
    def done(self,job,result,error):
        if self.closing:return
        self.busy=False;self.actions()
        t=job.get('task') if job['op']=='check' else None
        if error:
            self.note.setText(error)
            if error.startswith('京东限制'):
                self.jd_until=time.time()+900
                self.db.put('jd_until',self.jd_until)
            if t:
                t['due']=time.time()+max(90,t['seconds']);t['error']=error
            self.log('检查异常',(t['alias']+' · ' if t else '')+error)
            if error.startswith(('需要登录','需要验证')):
                if t:
                    key=account(t['url'])
                    if key not in self.waiting:
                        self.waiting.add(key)
                        self.alert(PLATFORMS[key]+' · '+error.split('，')[0],'请在专用窗口完成后点击「登录完成，重新检查」。','',False,True)
                else:
                    if not self.blocked:self.alert('检查暂停',error,'',False,True)
                    self.blocked=True
            self.save();return
        if job['op']=='assist':
            self.purchase=dict(task=job['task'],choice=job['choice'])
            self.actions()
            msg='已选 '+(' / '.join(job['choice']) or '默认规格')+'，网页价 '+money(result['price'])+'。请自行进入订单确认页，再点「核对实付」。'
            self.note.setText(msg);self.log('辅助购买',msg)
            self.local('辅助购买 · '+job['task']['alias'],msg)
        elif job['op']=='total':
            msg=job['task']['alias']+' · '+result['summary']
            self.note.setText(msg)
            QMessageBox.information(self,'核对实付 · 不会提交订单',msg)
        elif job['op']=='visibility':
            self.note.setText('监控窗口已隐藏，登录或验证时会自动显示。' if job['hidden'] else '监控窗口已显示。')
        elif job['op']=='login':
            self.note.setText('请完成登录，再点击「继续监控」或「读取规格」，监控窗口会自动隐藏。')
        elif job['op']=='add':
            self.blocked=False;self.actions()
            self.note.setText('已读取商品。可用顶部按钮显示或隐藏监控窗口。')
            for old in self.tasks:
                if core.product_key(old['url'])==core.product_key(result['url']):
                    old.update(result)
                    self.editor(old);return
            self.editor(result)
        else:
            self.apply_result(t,result)
    def apply_result(self,t,result):
        now=time.time();last=t.get('checked',0);resumed=t.pop('resume',False)
        t.update(error='',result=result['rows'],checked=now,due=now+t['seconds'])
        details=[];events=[];states=t.setdefault('states',{});candidate=None
        for choice,(status,value) in zip(t['choices'],result['rows']):
            key=json.dumps([result['region'],choice],ensure_ascii=False)
            features.record(t,key,now,status,value)
            state=states.setdefault(key,{})
            kind=core.transition(state,'待核实' if t['spot'] and status=='延迟发货' else status,value,
                                 limit=t['limit'],drop=t['drop'],first=t['first'],release=t.get('release',False))
            line=(' / '.join(choice) or '默认规格')+' · '+status+' · '+money(value)
            details.append(line)
            if kind:
                events.append((kind,line))
                if candidate is None and status=='有货' and value is not None:candidate=choice
        if all(not x[0].startswith('待核实') for x in t['result']):t['ok']=stamp()
        elapsed=round(now-last) if last else 0
        delay=' · 延迟' if elapsed>t['seconds']+15 else ''
        msg=t['alias']+'  ·  '+'  |  '.join(details)
        self.log('检查'+delay,msg+(f'  ·  间隔 {elapsed} 秒' if last else ''))
        self.note.setText(stamp()+'  '+msg[:105]+delay)
        self.save()
        if events:
            title='【'+events[0][0]+'】'+t['alias'][:15]+' '+events[0][1].split(' · ')[0]
            body=('恢复检查时发现  ' if resumed else '')+stamp()+'\n'+t['alias']+'\n'+'\n'.join(k+' · '+s for k,s in events)+'\n网页价仅供参考，请核对结算价。'
            self.alert(title,body,t.get('source') or t['url'],t['important'],False,t['alias'],t.get('friends',[]))
            if candidate is not None and t.get('auto') and t['active'] and not self.paused and not self.waiting and core.platform(t['url'])=='tb':
                self.launch(dict(op='assist',task=t,choice=candidate))
    def localtest(self):
        self.local('蹲货助手 · 通知测试','本机提醒测试，不会向手机发送消息。',True)
    def local(self,title,body,force=False):
        if self.offline:return
        if self.cfg.get('popup',True) or force:
            if self.tray:self.tray.showMessage(title,body[:220],QSystemTrayIcon.Information,12000)
            else:
                box=QMessageBox(QMessageBox.Information,title,body,parent=self)
                box.setAttribute(Qt.WA_DeleteOnClose);box.show()
        if self.cfg.get('sound',True) or force:QApplication.beep()
    def alert(self,title,body,url,important=False,problem=False,alias='',friends=()):
        self.log('提醒',title);self.local(title,body)
        if self.cfg.get('private') and alias:
            title=title.split('】')[0]+'】'+alias;body=title;url=''
        for k in notify.NAMES:
            if not self.cfg.get(k):continue
            if k=='sc' and not (important or self.cfg.get('allwx')):continue
            if problem and k!='wx':continue
            self.send(k,title,body,url)
        if not problem:
            for rid in dict.fromkeys(friends):
                if rid in self.friends:
                    self.send(self.friends[rid]['k'],title,body,url,target=rid)
    def send(self,k,title,body,url,retry=False,target=None,test=False):
        if self.offline or self.closing:return
        target=target or k
        name=notify.NAMES[k]+' · '+self.friends.get(target,{}).get('name','本人')
        if target not in self.secrets:return self.log('未配置',name)
        if k=='sc':
            if not self.db.reserve(target,time.time()):
                if self.tabs is not None:self.settings.hint.setText(name+' 免费额度已用完，已跳过。')
                self.log('跳过',name+' 免费额度已用完');return
            if self.tabs is not None:self.settings.refresh()
        self.worker.push(k,dict(k=k,target=target,name=name,retry=retry or test,args=(self.secrets[target],title,body,url,self.cfg.get('address','') if k=='mail' else '')))
    def sent(self,job,msg):
        if self.closing:return
        k=job['k']
        target=job['target']
        if self.tabs is not None:self.settings.hint.setText(job['name']+' · '+msg)
        self.log(job['name'],msg+' · '+job['args'][1])
        if msg in ('连接失败','临时拒绝') and not job['retry']:
            QTimer.singleShot(8000,lambda:self.send(k,*job['args'][1:4],retry=True,target=target)
                if (self.cfg.get(k) if target==k else target in self.friends) and self.secrets.get(target)==job['args'][0] else None)

def run():
    demo='--self-test' in sys.argv
    application=QApplication(sys.argv);application.setStyle('Fusion');application.setStyleSheet(STYLE)
    if demo:
        # Exercise HTTPS initialization in the frozen app without making a network call.
        import ssl
        ctx_tls=ssl.create_default_context()
        assert ctx_tls.check_hostname and ctx_tls.verify_mode==ssl.CERT_REQUIRED
        notify.request.build_opener(notify.NoRedirect)
        with tempfile.TemporaryDirectory() as d:
            w=Window(Path(d),True);w.setAttribute(Qt.WA_DontShowOnScreen);w.show();application.processEvents()
            w.grab().save('preview.png');w.tabs.setCurrentIndex(1);application.processEvents()
            w.grab().save('preview-settings.png')
            w.shutdown()
            from browser import session,inspect_item,MonitorWindow
            import uuid,win32gui
            channel='self-test-'+uuid.uuid4().hex
            try:
                notify.credential(channel,'SPT_offlineTest')
                assert notify.credential(channel)=='SPT_offlineTest'
            finally:
                notify.credential(channel,'')
            with session(Path(d)/'browser',minimized=True) as ctx:
                monitor=MonitorWindow(ctx)
                monitor.set_hidden(True)
                page=ctx.pages[0];page.set_content('<div class="stock">有货</div><button>立即购买</button>')
                assert inspect_item(page,[])[0]=='有货'
                assert not win32gui.IsWindowVisible(monitor.hwnd)
                import shops
                assert shops.read(page,'jd')['rows'][0][0]=='有货'
                import assist
                assert assist.total('实付款：￥199.99')==199.99
            Path('self-test.txt').write_text('PASS '+features.VERSION+' HTTPS + credential + hidden browser + shops + total '+stamp(),encoding='utf8')
            return 0
    root=Path(os.environ['LOCALAPPDATA'])/'DunHuoPersonal';root.mkdir(exist_ok=True)
    lock=QLockFile(str(root/'running.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(50):
        QMessageBox.information(None,'蹲货助手','助手已经在运行，请从系统托盘打开。');return 0
    w=Window(root,tray_only='--tray' in sys.argv)
    if '--tray' not in sys.argv or not w.tray:w.show()
    else:application.setQuitOnLastWindowClosed(False)
    application.aboutToQuit.connect(w.shutdown)
    return application.exec()
if __name__=='__main__':
    if '--self-test' in sys.argv:
        import traceback
        try:
            sys.exit(run())
        except Exception:
            Path('self-test.txt').write_text(traceback.format_exc(),encoding='utf8')
            sys.exit(1)
    sys.exit(run())
