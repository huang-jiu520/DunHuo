import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from app import Window,QApplication,Editor
import core,browser
from workers import Worker

class Sessions(unittest.TestCase):
    def test_independent(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            try:
                for url in ['https://item.taobao.com/item.htm?id=123456','https://detail.tmall.com/item.htm?id=654321','https://item.jd.com/123456.html','https://live.douyin.com/12345']:
                    w.tasks.append(Editor(dict(title='样例',shop='',url=url,groups=[],choices=[[]])).value())
                with patch.object(w,'run_task') as check,patch.object(w,'alert') as alert:
                    for i in (0,2):
                        w.done(dict(op='check',task=w.tasks[i]),None,'需要登录，请扫码')
                        w.tick()
                        self.assertIs(check.call_args.args[0],w.tasks[i+1 if i else 2])
                    self.assertEqual(len(w.waiting),2)
                    self.assertEqual(alert.call_count,2)
                    w.resume_accounts()
                    self.assertFalse(w.waiting)
                    self.assertFalse(w.paused)
                    w.tick()
                    self.assertIs(check.call_args.args[0],w.tasks[0])
            finally:w.shutdown()

    def test_preserve_tabs(self):
        from threading import Event
        event=Event()
        tabs=[]
        def simulate(page,*args):
            tabs.append(page)
            page.set_content('<title>验证</title>')
            if len(tabs)<=2:raise ValueError('需要登录')
            if len(tabs)==3:
                self.assertEqual(len(set(tabs)),3)
                self.assertTrue(all(not p.is_closed() for p in tabs))
                event.set()
            return {}
        with tempfile.TemporaryDirectory() as tmp,patch.object(browser,'scan',simulate):
            worker=Worker(Path(tmp))
            try:
                for key in ('tb','jd','dy'):
                    worker.queue.put(dict(op='check',url='offline',platform=key))
                self.assertTrue(event.wait(15))
            finally:worker.stop();worker.thread.join(8)
