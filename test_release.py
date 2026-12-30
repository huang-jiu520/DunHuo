import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from app import Window,QApplication,Editor,QTimer
from PySide6.QtCore import QCoreApplication,QEvent
from friends import Manage

class Release(unittest.TestCase):
    def setUp(self):
        self.qt=QApplication.instance() or QApplication([])
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=Window(Path(tmp.name),offline=True)
        self.addCleanup(self.w.shutdown)
    def test_idle(self):
        w=self.w
        w.offline=False
        w.tasks=[{'active':True}]
        w.sync_timer()
        self.assertTrue(w.timer.isActive())
        w.tasks[0]['active']=False
        w.sync_timer()
        self.assertFalse(w.timer.isActive())
    def test_shortcut(self):
        from settings import ensure_shortcut
        import sys
        desktop=self.w.root
        dest=desktop/'蹲货助手.lnk'
        self.assertTrue(ensure_shortcut(desktop,Path(sys.executable)))
        self.assertTrue(dest.is_file())
        self.assertFalse(ensure_shortcut(desktop,Path(sys.executable)))
        with self.assertRaises(FileExistsError):ensure_shortcut(desktop,Path(__file__))
    def test_dialog_cleanup(self):
        for fn,cls in [(self.w.settings.manage,Manage),(lambda:self.w.editor(dict(title='商品',shop='',groups=[],choices=[[]],url='https://item.jd.com/1234567.html')),Editor)]:
            QTimer.singleShot(1,lambda:self.qt.activeModalWidget().reject())
            fn()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            self.assertFalse(self.w.findChildren(cls))
    def test_invalid_key(self):
        s=self.w.settings
        s.keys['sc'].setText('https://example.org')
        with patch('notify.credential') as cred:
            self.assertFalse(s.persist())
            cred.assert_not_called()
