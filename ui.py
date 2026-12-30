import itertools, time
from PySide6.QtCore import Qt,QTime,QSize
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QCheckBox,
    QLineEdit,QTimeEdit,QSpinBox,QDoubleSpinBox,QWidget,QListWidget,QListWidgetItem,QMessageBox,
    QComboBox,QTableWidget,QHeaderView,QAbstractItemView,QTableWidgetItem)
from PySide6.QtGui import QPixmap,QPainter,QIcon,QColor,QPen,QFont

STYLE="""
QWidget {font: 10pt "Microsoft YaHei UI";color:#172f35}
QMainWindow,QDialog,#base {background:#f4f7f8}
QFrame#card,QWidget#panel {background:white;border-radius:12px;border:1px solid #dae5e6}
QLabel{background:transparent;border:none}
QLabel#h {font-size:19px;font-weight:700;color:#123139}
QLabel#small {font-size:12px;color:#526d75}
QLabel#brand {font-size:23px;font-weight:700}
QLabel#status {background:#def5ec;color:#086854;padding:7px 14px;border-radius:14px;font-weight:600}
QPushButton {background:white;border:1px solid #ccdcdc;border-radius:7px;padding:8px 15px;font-weight:500}
QPushButton:hover {background:#e6f5f2;border-color:#65b8a9}
QPushButton:pressed {background:#caeae4}
QPushButton#primary {background:#087869;color:white;border:1px solid #087869;font-weight:600}
QPushButton#primary:hover {background:#006458}
QPushButton:disabled {color:#819599;background:#edf2f3;border-color:#dae4e6}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QTimeEdit {background:white;border-radius:6px;border:1px solid #ccdcdc;padding:7px;selection-background-color:#138071}
QLineEdit:focus {border-color:#0c9985}
QTableWidget,QListWidget {background:white;outline:0;border:1px solid #dbe5e7;border-radius:8px;selection-background-color:#ddf4ee;selection-color:#143c36;alternate-background-color:#f9fbfb}
QTableWidget::item {padding:5px;border-bottom:1px solid #edf2f3}
QListWidget::item {padding:5px}
QHeaderView::section {background:#e9f0f1;color:#435e65;padding:10px 6px;border:none;text-align:left;font-weight:600}
QTabWidget::pane {border:none}
QTabBar::tab {background:transparent;color:#526e72;padding:10px 17px;margin-right:6px;border-bottom:3px solid transparent;font-size:15px}
QTabBar::tab:selected {border-bottom:3px solid #087869;color:#006d5f;font-weight:700}
QCheckBox {spacing:6px}
QToolTip{background:#173b40;color:white;padding:5px}
"""
def icon():
    image=QPixmap(96,96)
    image.fill(Qt.transparent)
    p=QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor('#077666'));p.setPen(Qt.NoPen);p.drawRoundedRect(2,2,92,92,24,24)
    p.setPen(QPen(QColor('#ffffff'),6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.drawRoundedRect(23,34,50,40,7,7);p.drawArc(36,19,24,29,0,180*16)
    p.setPen(QPen(QColor('#adf3c3'),6,Qt.SolidLine,Qt.RoundCap))
    p.drawLine(37,54,45,62);p.drawLine(45,62,60,46);p.end()
    return QIcon(image)

def label(text,kind=''):
    w=QLabel(text);w.setObjectName(kind);w.setTextFormat(Qt.PlainText)
    return w
def button(text,fn,primary=False):
    b=QPushButton(text);b.clicked.connect(lambda _:fn())
    b.setCursor(Qt.PointingHandCursor)
    if primary:b.setObjectName('primary')
    return b
def check(text,value=False):
    x=QCheckBox(text);x.setChecked(value);return x
def row(box,*items):
    r=QHBoxLayout();r.setSpacing(10)
    for x in items:
        if x is None:r.addStretch()
        elif isinstance(x,str):r.addWidget(label(x))
        elif isinstance(x,tuple):r.addWidget(*x)
        else:r.addWidget(x)
    box.addLayout(r)
    return r
def table(headers,widths,stretch=0):
    w=QTableWidget(0,len(headers));w.setHorizontalHeaderLabels(headers)
    w.verticalHeader().hide();w.setShowGrid(False);w.setAlternatingRowColors(True)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setSelectionMode(QAbstractItemView.SingleSelection)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.horizontalHeader().setDefaultAlignment(Qt.AlignVCenter|Qt.AlignLeft)
    for i,width in enumerate(widths):w.setColumnWidth(i,width)
    w.horizontalHeader().setSectionResizeMode(stretch,QHeaderView.Stretch)
    return w
def fill(w,i,values):
    for j,v in enumerate(values):
        cell=QTableWidgetItem(str(v));cell.setToolTip(str(v))
        if j==2 and '有货' in str(v):cell.setForeground(QColor('#087869'))
        if '验证' in str(v) or '失败' in str(v) or '待核实' in str(v):cell.setForeground(QColor('#ad5400'))
        w.setItem(i,j,cell)

class Editor(QDialog):
    def __init__(self,data,parent=None):
        super().__init__(parent)
        self.data=data;self.setWindowTitle('监控设置');self.resize(690,610)
        layout=QVBoxLayout(self);layout.setContentsMargins(24,22,24,22);layout.setSpacing(12)
        layout.addWidget(label('选择监控规格','h'))
        title=label((data['shop'] or '店铺未识别')+'  /  '+data['title'],'small')
        title.setWordWrap(True);layout.addWidget(title)
        import core
        if core.platform(data['url'])=='pdd':
            result=dict(zip((c[0] for c in data.get('choices',[])),data.get('result',[])))
            line='    '.join(m+' · '+result.get(m,r)[0] for m,r in zip(data['groups'][0],data['initial']))
            layout.addWidget(label(line+'    仅按购买方式监控，具体款式请在 App 核对。','small'))
        if data.get('initial') and not data['groups']:
            status=(data.get('result') or data['initial'])[0][0]
            layout.addWidget(label('读取结果  ·  '+status+('    仅监控入口变化，具体尺码和价格请在 App 核实' if '去抢购' in status else ''),'small'))
        self.alias=QLineEdit(data.get('alias',data['title'][:24]));self.alias.setMaxLength(45)
        row(layout,'任务名称',(self.alias,1))
        self.items=QListWidget();self.items.setMinimumHeight(130)
        groups=data['groups']
        self.pickers=[]
        if len(groups)>1:
            for g in groups:
                picker=QComboBox();picker.addItems(g);self.pickers.append(picker)
            row(layout,*[(x,1) for x in self.pickers],button('添加组合',self.combo))
            layout.addWidget(label('逐个添加你需要的组合。只检查已勾选的组合。','small'))
            for c in data.get('choices',[]):self.option(c,True)
        else:
            for c in ([[x] for x in groups[0]] if groups else [[]]):
                self.option(c,c in data.get('choices',[]) or not groups or len(groups[0])==1)
        layout.addWidget(self.items,1)
        self.limit=QDoubleSpinBox();self.limit.setRange(0,9999999);self.limit.setSpecialValueText('不限价')
        self.limit.setValue(data.get('limit',0));self.limit.setPrefix('¥ ');self.limit.setMinimumWidth(146)
        self.seconds=QSpinBox();self.seconds.setRange(30,86400);self.seconds.setValue(data.get('seconds',300 if data.get('initial') else 60));self.seconds.setSuffix(' 秒')
        row(layout,'网页价上限',self.limit,None,'检查间隔',self.seconds)
        self.begin=QTimeEdit(QTime.fromString(data.get('begin','00:00'),'HH:mm'))
        self.end=QTimeEdit(QTime.fromString(data.get('end','00:00'),'HH:mm'))
        for x in [self.begin,self.end]:x.setDisplayFormat('HH:mm')
        row(layout,'每天检查时段',self.begin,'至',self.end,label('起止相同为全天，可跨午夜','small'),None)
        self.flags={}
        for k,text in [('first','首次已有货也通知'),('drop','降到限价时提醒'),('spot','仅现货'),('important','重点商品 · 加发微信')]:
            self.flags[k]=check(text,data.get(k,False))
        row(layout,*self.flags.values())
        self.flags['release']=check('开售、原链接重新上架或购买入口恢复时提醒',data.get('release',bool(data.get('initial'))))
        layout.addWidget(self.flags['release'])
        self.budget=QDoubleSpinBox();self.budget.setRange(0,9999999);self.budget.setSpecialValueText('不限制')
        self.budget.setPrefix('¥ ');self.budget.setValue(data.get('budget',0));self.budget.setMinimumWidth(140)
        self.auto=check('符合提醒条件时自动打开并选好规格',data.get('auto',False))
        if core.platform(data['url'])=='tb':
            row(layout,'实付总价上限',self.budget,None,self.auto)
            layout.addWidget(label('网页价用于提醒，实付总价仅用于结算页核对。订单由你提交。','small'))
        self.receivers=list(data.get('friends',[]))
        self.people=getattr(parent,'friends',{})
        if self.people:
            self.who=label('','small');self.update_names()
            row(layout,button('选择共同收件人',self.pick_friends),(self.who,1))
        row(layout,None,button('取消',self.reject),button('保存任务',self.finish,True))
    def update_names(self):
        names=[self.people[r]['name'] for r in self.receivers if r in self.people]
        self.who.setText('另发给 '+ '、'.join(names)[:30] if names else '仅本人')
    def pick_friends(self):
        import notify
        d=QDialog(self);d.setWindowTitle('共同收件人');d.resize(460,370)
        v=QVBoxLayout(d)
        v.addWidget(label('勾选后，该商品的提醒会另发给这些朋友。'))
        v.addWidget(label('独立于本人渠道开关和重点设置，遵循远程隐私设置。','small'))
        items=QListWidget();v.addWidget(items)
        for rid,p in self.people.items():
            it=QListWidgetItem(p['name']+'   ·   '+notify.NAMES[p['k']])
            it.setData(Qt.UserRole,rid)
            it.setCheckState(Qt.Checked if rid in self.receivers else Qt.Unchecked)
            items.addItem(it)
        row(v,None,button('取消',d.reject),button('确定',d.accept,True))
        if d.exec()==QDialog.Accepted:
            self.receivers=[items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked]
            self.update_names()
        d.deleteLater()
    def option(self,choice,selected):
        it=QListWidgetItem('   '+'  /  '.join(choice) if choice else '   默认规格')
        it.setData(Qt.UserRole,choice);it.setCheckState(Qt.Checked if selected else Qt.Unchecked)
        self.items.addItem(it)
    def combo(self):
        c=[p.currentText() for p in self.pickers]
        for i in range(self.items.count()):
            if self.items.item(i).data(Qt.UserRole)==c:
                self.items.item(i).setCheckState(Qt.Checked);return
        self.option(c,True)
    def value(self):
        choices=[self.items.item(i).data(Qt.UserRole) for i in range(self.items.count()) if self.items.item(i).checkState()==Qt.Checked]
        return dict(self.data,choices=choices,alias=self.alias.text().strip() or self.data['title'][:24],
            friends=self.receivers,budget=self.budget.value(),auto=self.auto.isChecked(),
            begin=self.begin.time().toString('HH:mm'),end=self.end.time().toString('HH:mm'),
            seconds=self.seconds.value(),limit=self.limit.value(),active=self.data.get('active',True),
            **{k:x.isChecked() for k,x in self.flags.items()})
    def finish(self):
        v=self.value()
        if not v['choices']:return QMessageBox.information(self,'还未选择规格','请至少勾选一个规格。')
        if v['drop'] and not v['limit']:return QMessageBox.information(self,'请填写限价','降价提醒需要设置价格上限。')
        self.accept()
