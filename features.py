"""Manual release checks and local price charts."""
import json,math,re,time
from threading import Thread
from urllib.request import urlopen
from PySide6.QtCore import Qt,Signal,QObject,QPointF
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import QDialog,QVBoxLayout,QComboBox,QWidget,QMessageBox
from ui import label,button,row

VERSION='3.3.0'
HOME='https://github.com/huang-jiu520/DunHuo'
API='https://api.github.com/repos/huang-jiu520/DunHuo/releases/latest'

def newer(item,current):
    tag=item.get('tag_name','')
    if item.get('prerelease') or item.get('draft') or not re.fullmatch(r'v\d+\.\d+\.\d+',tag):
        raise ValueError('invalid release')
    return tuple(map(int,tag[1:].split('.')))>tuple(map(int,current.split('.')))

class Updates(QObject):
    result=Signal(str,bool)
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.btn=button('检查更新',self.check)
        self.result.connect(self.finish)
    def check(self):
        self.btn.setEnabled(False)
        self.btn.setText('查询中…')
        Thread(target=self.fetch,daemon=True).start()
    def fetch(self):
        try:
            with urlopen(API,timeout=10) as res:
                info=json.loads(res.read(512000))
            available=newer(info,VERSION)
            message='新版本 '+info['tag_name']+' 已发布。打开 GitHub 下载页？' if available else '当前已是最新正式版。'
        except Exception:
            message='无法获取版本信息。是否手动打开 GitHub 发布页？'
            available=True
        try:self.result.emit(message,available)
        except RuntimeError:pass
    def finish(self,msg,link):
        self.btn.setEnabled(True)
        self.btn.setText('检查更新')
        if self.w.closing:return
        title='蹲货助手 v'+VERSION
        if link:
            if QMessageBox.question(self.w,title,msg)==QMessageBox.Yes:self.w.open_url(HOME+'/releases/latest')
        else:QMessageBox.information(self.w,title,msg)

def record(task,key,now,status,value):
    if status not in ('有货','延迟发货') or not value or not math.isfinite(value) or value<=0:return
    series=task.setdefault('prices',{}).setdefault(key,[])
    if series and series[-1][1]==value and now-series[-1][0]<3600:return
    series.append([int(now),value])
    del series[:-500]

def date(t):return time.strftime('%m-%d %H:%M',time.localtime(t))

class Plot(QWidget):
    points=()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor('#ffffff'))
        w,h=self.width(),self.height()
        if not self.points:
            p.drawText(self.rect(),Qt.AlignCenter,'暂无价格记录，确认有货且网页显示价格后开始记录。')
            p.end()
            return
        values=[v for t,v in self.points]
        lo,hi=min(values),max(values)
        pad=max((hi-lo)*.12,1 if lo>=10 else .02)
        lo=max(0,lo-pad)
        hi+=pad
        for n in range(5):
            y=22+int((h-64)*n/4)
            p.setPen(QColor('#dceae7'))
            p.drawLine(98,y,w-28,y)
            p.setPen(QColor('#536868'))
            p.drawText(8,y+5,'¥%.2f'%(hi-(hi-lo)*n/4))
        start,end=self.points[0][0],self.points[-1][0]
        p.drawText(98,h-12,date(start))
        if end!=start:p.drawText(w-136,h-12,date(end))
        prev=None
        for t,v in self.points:
            pt=QPointF(98+(w-126)*((t-start)/(end-start) if end!=start else .5),22+(h-64)*(hi-v)/(hi-lo))
            p.setPen(QPen(QColor('#138071'),2))
            if prev is not None:p.drawLine(prev,pt)
            if len(values)<45 or t==end:
                p.setBrush(QColor('#138071'))
                p.drawEllipse(pt,3,3)
            prev=pt
        p.end()

class Chart(QDialog):
    def __init__(self,w,t):
        super().__init__(w)
        self.setWindowTitle('历史价格 · '+t['alias'])
        self.resize(720,440)
        self.setMinimumSize(560,350)
        v=QVBoxLayout(self)
        v.setContentsMargins(22,20,22,20)
        self.series=QComboBox()
        self.range=QComboBox()
        self.range.addItems(['近 7 天','近 30 天','全部记录'])
        self.data=t.get('prices',{})
        for key in self.data:
            region,choice=json.loads(key)
            self.series.addItem((' / '.join(choice) or '默认规格')+' · '+str(region or '默认地区'),key)
        row(v,(self.series,1),self.range)
        self.stats=label('','h')
        v.addWidget(self.stats)
        self.plot=Plot()
        v.addWidget(self.plot,1)
        v.addWidget(label('仅统计本机确认可买时的网页价，非券后实付。相邻采样点间的变化未知。','small'))
        self.series.currentIndexChanged.connect(self.refresh)
        self.range.currentIndexChanged.connect(self.refresh)
        self.refresh()
    def refresh(self):
        days=(7,30,0)[self.range.currentIndex()]
        cutoff=time.time()-days*86400 if days else 0
        a=self.plot.points=sorted((t,v) for t,v in self.data.get(self.series.currentData(),[]) if t>=cutoff)
        values=[v for t,v in a]
        self.stats.setText('最近 ¥%.2f     最低 ¥%.2f     最高 ¥%.2f     %d 条'%(values[-1],min(values),max(values),len(a)) if a else '暂无数据')
        self.plot.update()
