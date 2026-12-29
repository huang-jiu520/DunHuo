import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
from app import Window
import notify, browser


class CredentialTests(unittest.TestCase):
    def test_real_windows_round_trip(self):
        channel='test-'+uuid.uuid4().hex
        try:
            notify.credential(channel,'SPT_offline123')
            self.assertEqual(notify.credential(channel),'SPT_offline123')
            notify.credential(channel,'替换后的测试值')
            self.assertEqual(notify.credential(channel),'替换后的测试值')
        finally:
            notify.credential(channel,'')
        self.assertEqual(notify.credential(channel),'')

    def test_settings(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            win=Window(Path(tmp),offline=True)
            try:
                ui=win.settings
                ui.options['wx'].setChecked(True)
                ui.keys['wx'].setText('AT_wrong')
                with patch('notify.credential') as vault:
                    self.assertFalse(ui.persist())
                    vault.assert_not_called()
                    self.assertIn('SPT',ui.hint.text())
                    ui.keys['wx'].setText('SPT_offline123')
                    vault.side_effect=OSError('SPT_offline123')
                    self.assertFalse(ui.persist())
                    self.assertIn('WxPusher',ui.hint.text())
                    self.assertNotIn('SPT_offline123',ui.hint.text())
                    self.assertTrue(ui.keys['wx'].text())
                    vault.side_effect=None
                    self.assertTrue(ui.persist())
                    self.assertTrue(win.cfg['wx'])
                    self.assertEqual(win.secrets['wx'],'SPT_offline123')
                    self.assertFalse(ui.keys['wx'].text())
            finally:
                win.shutdown()


class BackgroundTests(unittest.TestCase):
    def test_worker_reveals_verification_and_rehides(self):
        from workers import Worker
        from PySide6.QtCore import QEventLoop,QTimer
        app=QApplication.instance() or QApplication([])
        states=[];results=[]
        loop=QEventLoop()
        def received(job,data,error):
            results.append(error)
            loop.quit()
        def simulated(page,*args):
            page.set_content('<div class="stock">有货</div><button>立即购买</button>')
            if not results:raise ValueError('需要验证，请在监控窗口完成后继续')
            return dict(rows=[browser.inspect_item(page,[])],region='')
        with tempfile.TemporaryDirectory() as tmp,patch.object(browser,'scan',simulated):
            worker=Worker(Path(tmp))
            worker.visibility.connect(states.append)
            worker.done.connect(received)
            timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit)
            try:
                for i in range(2):
                    worker.queue.put(dict(op='check',url='offline',choices=[[]]))
                    timer.start(18000);loop.exec();timer.stop()
                    self.assertEqual(len(results),i+1)
                    self.assertEqual(states[-1],bool(i))
                self.assertTrue(results[0].startswith('需要验证'))
                self.assertEqual(results[1],'')
            finally:
                worker.stop()
                worker.thread.join(10)
    def test_local_browser(self):
        import win32gui
        with tempfile.TemporaryDirectory() as tmp,browser.session(tmp,minimized=True) as ctx:
            page=ctx.pages[0]
            window=browser.MonitorWindow(ctx)
            window.set_hidden(True)
            self.assertFalse(win32gui.IsWindowVisible(window.hwnd))
            page.set_content('<div class="stock">有货</div><button>立即购买</button>')
            self.assertEqual(browser.inspect_item(page,[])[0],'有货')
            self.assertFalse(win32gui.IsWindowVisible(window.hwnd))
            window.set_hidden(False)
            self.assertTrue(win32gui.IsWindowVisible(window.hwnd))
            window.set_hidden(True)
            self.assertFalse(win32gui.IsWindowVisible(window.hwnd))
            self.assertEqual(page.title(),'')

    def test_continue_after_login(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            try:
                w.blocked=True
                w.set_browser_state(False)
                with patch.object(w,'launch') as launch:
                    w.toggle()
                    launch.assert_called_once_with({'op':'visibility','hidden':True})
                self.assertFalse(w.blocked)
                w.set_browser_state(True)
                self.assertIn('显示',w.visibility.text())
            finally:
                w.shutdown()
