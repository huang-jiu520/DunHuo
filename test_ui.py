import os,unittest,tempfile
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from PySide6.QtWidgets import QApplication
from app import Window,Editor,inside

class UI(unittest.TestCase):
    def test_schedule(self):
        t=dict(begin='22:30',end='01:00')
        self.assertTrue(inside(t,'23:59'))
        self.assertTrue(inside(t,'00:48'))
        self.assertFalse(inside(t,'01:00'))
        self.assertFalse(inside(t,'21:00'))
    def test_multiple_channels(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            sent=[]
            w.cfg={'private':True,'wx':True,'mail':True,'sc':True}
            w.send=lambda *args: sent.append(args)
            w.alert('【补货】内存','私人商品信息','https://example.org',False,False,'示例')
            self.assertEqual([v[0] for v in sent],['wx','mail'])
            self.assertTrue(all(v[3]=='' and v[2]=='【补货】示例' for v in sent))
            sent.clear()
            w.alert('【补货】内存','商品信息','',True,False,'示例')
            self.assertEqual([v[0] for v in sent],['wx','sc','mail'])
            w.shutdown()
    def test_restore(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            task=dict(url='https://item.taobao.com/item.htm?id=12345678',title='内存',shop='店铺',groups=[['16G','16G*2']],choices=[['16G']])
            editor=Editor(task)
            t=editor.value()
            self.assertEqual(t['choices'],[['16G']])
            w.tasks.append(t)
            w.done({'task':t,'op':'check'},None,'浏览器超时或连接异常，请检查网络和登录状态')
            self.assertFalse(w.blocked)
            captured=[]
            w.alert=lambda *args:captured.append(args)
            for label in ['缺货','待核实','有货','有货']:
                w.apply_result(t,dict(rows=[(label,99)],region='本地'))
            self.assertEqual(len(captured),1)
            w.save()
            w.shutdown()
            w=Window(Path(tmp),offline=True)
            self.assertEqual(w.tasks[0]['title'],'内存')
            w.alert=lambda *args:captured.append(args)
            w.apply_result(w.tasks[0],dict(rows=[('有货',99)],region='本地'))
            self.assertEqual(len(captured),1)
            w.shutdown()
