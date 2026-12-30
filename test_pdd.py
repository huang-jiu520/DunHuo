import unittest,tempfile
from pathlib import Path
import core
from app import Window,QApplication

class Retired(unittest.TestCase):
    def test_archived(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            old=dict(url='https://mobile.yangkeduo.com/goods.html?goods_id=123456',active=True,prices={'demo':[[1,20]]})
            with self.assertRaisesRegex(ValueError,'停止支持'):core.link(old['url'])
            db=core.Store(root/'monitor.db')
            db.put('tasks',[old])
            db.close()
            w=Window(root,offline=True)
            try:
                self.assertFalse(w.tasks)
                w.save()
                self.assertEqual(w.db.get('tasks',[]),[old])
            finally:w.shutdown()
