import os,unittest,tempfile
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch,Mock
from app import Window,QApplication,Editor
import browser,notify

class Team(unittest.TestCase):
    def test_revoked(self):
        from workers import Worker
        from queue import Queue
        w=Mock(revoked={'old'},channels={'sc':Queue()})
        for who in ('old','bad','next'):
            w.channels['sc'].put(dict(target=who,args=(who,)))
        w.channels['sc'].put(None)
        with patch('notify.deliver',side_effect=[Exception(),'成功']) as deliver:
            Worker.sender(w,'sc')
            self.assertEqual([c.args[1] for c in deliver.call_args_list],['bad','next'])
    def test_routing(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            try:
                w.cfg={'wx':True}
                w.secrets={'wx':'SPT_my'}
                with patch('notify.credential') as vault:
                    a=w.add_friend('wx','小明','SPT_friend')
                    b=w.add_friend('wx','小青','SPT_other')
                    with self.assertRaises(ValueError):w.add_friend('wx','重复','SPT_friend')
                    with self.assertRaises(ValueError):w.add_friend('wx','重复','SPT_my')
                    self.assertNotIn('SPT_',str(w.db.get('friends',{})))
                    task=dict(title='样例',shop='店',url='https://item.taobao.com/item.htm?id=1234567',groups=[],choices=[[]],friends=[a])
                    self.assertEqual(Editor(task,w).value()['friends'],[a])
                    with patch.object(w,'send') as send:
                        w.alert('【补货】样例','消息','',False,False,'样例',[a,a])
                        self.assertEqual(send.call_count,2)
                        self.assertEqual(send.call_args.kwargs['target'],a)
                        send.reset_mock()
                        w.alert('登录','失败','',False,True,'',[a,b])
                        self.assertEqual(send.call_count,1)
                    w.tasks=[Editor(task,w).value()]
                    w.remove_friend(a)
                    self.assertNotIn(a,w.tasks[0]['friends'])
                    self.assertNotIn(a,w.secrets)
                    self.assertTrue(b in w.secrets)
            finally:w.shutdown()
    def test_quota(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True)
            try:
                with patch('notify.credential'):
                    a=w.add_friend('sc','一','SCTkey1')
                    b=w.add_friend('sc','二','SCTkey2')
                    w.worker=Mock();w.offline=False
                    for _ in range(6):w.send('sc','a','b','',target=a)
                    w.send('sc','a','b','',target=b)
                    self.assertEqual(w.worker.push.call_count,6)
                    self.assertEqual(w.worker.push.call_args.args[1]['args'][0],'SCTkey2')
            finally:w.shutdown()
    def test_price(self):
        import assist
        self.assertEqual(assist.total('运费 ¥10\n商品小计 ¥200\n应付总额：￥210.00\n提交订单'),210)
        for line in ['预计实付 ¥50','实付 ¥90起','实付 ¥90\n实付 ¥99','券后价 ¥15','应付金额 ¥12.345','定金 ¥1\n实付 ¥1','实付 ¥99-120']:
            self.assertIsNone(assist.total(line),line)
        self.assertIn('超出',assist.compare(101,100))
        self.assertIn('待核实',assist.compare(None,100))
    def test_order(self):
        import assist
        with tempfile.TemporaryDirectory() as tmp,browser.session(tmp,True) as ctx:
            page=ctx.new_page()
            page.set_content('<div>镜头套装测试商品</div><div>黑色 16G</div><div>实付款：￥1,399.00</div><button onclick="document.title=1">提交订单</button>')
            self.assertEqual(assist.read_total(page,'镜头套装测试商品',['黑色 16G']),1399)
            self.assertIsNone(assist.read_total(page,'镜头套装测试商品',['白色 16G']))
            self.assertEqual(page.title(),'')
            page.set_content('<div>镜头套装测试商品</div><div>黑色 16G*2</div><div>实付款：￥1399</div><button>提交订单</button>')
            self.assertIsNone(assist.read_total(page,'镜头套装测试商品',['黑色 16G']))
