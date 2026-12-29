import unittest, json, tempfile, os
from unittest.mock import patch
from pathlib import Path
import core as c

class Tests(unittest.TestCase):
    def test_release(self):
        for s in ['预售','待开售','已下架']:
            state={}
            c.transition(state,s,None)
            self.assertFalse(c.transition(state,'有货',99))
            c.transition(state,s,None,release=True)
            self.assertEqual(c.transition(state,'有货',99,release=True),'恢复可买')
    def test_disabled_to_buyable(self):
        state={}
        self.assertFalse(c.transition(state,'暂不可选',None))
        self.assertFalse(c.transition(state,'待核实',None))
        self.assertEqual(c.transition(state,'有货',100),'恢复可选')
        self.assertFalse(c.transition(state,'有货',100))
    def test_link(self):
        self.assertEqual(c.link('【淘宝】 https://e.tb.cn/h.abc?tk=ab 「样例」'),'https://e.tb.cn/h.abc?tk=ab')
        self.assertEqual(c.link('https://detail.tmall.com/item.htm?x=3&id=123456789&tk=test'),'https://detail.tmall.com/item.htm?id=123456789')
        for bad in ['http://taobao.com.bad.example/?id=1','https://evil.com@item.taobao.com/item.htm?id=3','file:///c:/a']:
            with self.assertRaises(ValueError): c.link(bad)
    def test_stock(self):
        for x,b,result in [('即将售罄(限购3件)',True,'有货'),('即将售罄',False,'待核实'),('已售罄',False,'缺货'),('缺货 到货提醒',False,'缺货'),('无法配送',True,'不可配送'),('预售 支付定金',True,'预售'),('有货 已售罄',True,'待核实'),('有货',False,'待核实'),('有货',True,'有货')]:
            self.assertEqual(c.classify(x,b),result)
    def test_transition(self):
        state={}
        def see(s,p=99,**kw):
            return c.transition(state,s,p,**kw)
        self.assertFalse(see('有货'))
        self.assertFalse(see('缺货'))
        self.assertFalse(see('待核实'))
        self.assertFalse(see('有货',None,limit=100))
        self.assertFalse(see('有货',120,limit=100))
        self.assertTrue(see('有货',limit=100))
        self.assertFalse(see('有货',limit=100))
        self.assertFalse(see('有货',120,limit=100))
        self.assertFalse(see('有货',limit=100))
        self.assertTrue(c.transition({},'有货',50,first=True))
        self.assertFalse(see('有货',120,limit=100,drop=True))
        self.assertTrue(see('有货',100,limit=100,drop=True))
    def test_store(self):
        with tempfile.TemporaryDirectory() as d:
            db=c.Store(Path(d)/'test.db')
            db.put('tasks',[{'state':{'a':'缺货'}}])
            db.close()
            db=c.Store(Path(d)/'test.db')
            self.assertEqual(db.get('tasks',[])[0]['state']['a'],'缺货')
            for i in range(5): self.assertTrue(db.reserve('one',1000+i))
            self.assertFalse(db.reserve('one',1007))
            self.assertTrue(db.reserve('one',87401))
            db.close()
    def test_price(self):
        self.assertEqual(c.price('￥2,099.50'),2099.5)
        for s in ['￥1599起','券后￥1599','¥100-200','￥100 ￥200','会员价199']:
            self.assertIsNone(c.price(s))

class Web(unittest.TestCase):
    def test_fixture(self):
        from browser import session,discover,inspect_item
        with tempfile.TemporaryDirectory() as d, session(d,True) as ctx:
            page=ctx.new_page()
            page.set_content("""<title>内存-tmall.com天猫</title><h1>内存</h1>
            <div class="price--a">￥2099</div>
            <div class="skuItem--a"><span>颜色分类</span><div class="content--x">
            <div class="valueItem--x isSelected--x"><span title="16G">16G</span></div>
            <div class="valueItem--x"><span title="16G*2">16G*2</span></div></div></div>
            <div class="quantity--x">即将售罄(限购3件)</div><button>立即购买</button>
            <script>document.querySelectorAll('.valueItem--x').forEach(x=>x.onclick=()=>{
            document.querySelector('.isSelected--x').classList.remove('isSelected--x');x.classList.add('isSelected--x');
            setTimeout(()=>{document.querySelector('.quantity--x').innerText='已售罄';
            document.querySelector('button').disabled=true;document.querySelector('.price--a').innerText='￥3699'},1550)})</script>""")
            self.assertEqual(discover(page)['groups'],[['16G','16G*2']])
            self.assertEqual(inspect_item(page,['16G']),('有货',2099))
            self.assertEqual(inspect_item(page,['16G*2']),('缺货',3699))
            with self.assertRaises(ValueError): inspect_item(page,['16'])
            page.set_content('<div class="valueItem--x disabled--x"><span title="16G">16G</span></div>')
            self.assertEqual(inspect_item(page,['16G']),('暂不可选',None))
            page.set_content('<title>登录</title><p>扫码登录</p>')
            with self.assertRaisesRegex(ValueError,'登录'): discover(page)
    def test_nosku(self):
        from browser import session,discover,inspect_item
        with tempfile.TemporaryDirectory() as d, session(d,True) as ctx:
            page=ctx.new_page()
            page.set_content('<title>内存</title><button disabled>已售罄</button>')
            self.assertEqual(discover(page)['groups'],[])
            self.assertEqual(inspect_item(page,[]),('缺货',None))

class Push(unittest.TestCase):
    def test_https_opener_and_json(self):
        import notify,gzip
        from unittest.mock import MagicMock
        opener=notify.request.build_opener(notify.NoRedirect)
        body=b'{"code":1000,"data":[{"code":1000}]}'
        with patch.object(notify.request,'build_opener',return_value=opener),patch.object(opener,'open') as send:
            reply=send.return_value.__enter__.return_value
            for raw in [body,b'\xef\xbb\xbf'+body,gzip.compress(body)]:
                reply.read.return_value=raw
                reply.headers={}
                self.assertEqual(notify.deliver('wx','SPT_fake','标题','消息',''),'已受理')
                req=send.call_args.args[0]
                self.assertTrue(req.full_url.startswith('https://wxpusher.zjiecode.com/'))
                self.assertNotIn('SPT_fake',req.full_url)
                self.assertEqual(json.loads(req.data)['spt'],'SPT_fake')
            send.side_effect=FileNotFoundError('SPT_fake')
            msg=notify.deliver('wx','SPT_fake','标题','消息','')
            self.assertIn('运行文件',msg)
            self.assertNotIn('SPT_fake',msg)
    def test_no_false_acceptance(self):
        import notify
        for result in ({'code':1000,'data':None},{'code':1000,'data':[]},
                       {'code':1000,'data':1},{'code':1000,'data':[{}]},None,
                       {'code':1000,'data':[{'code':1000},{'code':1001}]}):
            with self.subTest(result=result),patch.object(notify,'post',return_value=result):
                msg=notify.deliver('wx','SPT_fake','标题','消息','')
                self.assertNotIn('已受理',msg)
                self.assertNotIn('发送异常',msg)
    def test_safe_details(self):
        import notify,ssl
        from urllib.error import URLError
        for problem,expect in [(json.JSONDecodeError('SPT_fake','',0),'JSON'),
                               (URLError(ssl.SSLCertVerificationError('SPT_fake')),'证书'),
                               (URLError(TimeoutError('SPT_fake')),'超时'),
                               (ConnectionResetError('SPT_fake'),'连接'),
                               (ModuleNotFoundError('SPT_fake'),'模块')]:
            with self.subTest(problem=expect),patch.object(notify,'post',side_effect=problem):
                msg=notify.deliver('wx','SPT_fake','标题','消息','')
                self.assertIn(expect,msg)
                self.assertNotIn('SPT_fake',msg)
        with patch.object(notify,'post',return_value={'code':1001,'msg':'用户不存在，请检查你的SPT SPT_fake'}):
            msg=notify.deliver('wx','SPT_fake','标题','消息','')
            self.assertIn('1001',msg)
            self.assertNotIn('SPT_fake',msg)
    def test_send(self):
        import notify
        with patch.object(notify,'post',return_value={'code':1000,'data':[{'code':1000}]}) as f:
            self.assertEqual(notify.deliver('wx','SPT_fake','标题','消息',''), '已受理')
            self.assertEqual(f.call_args.args[1]['spt'],'SPT_fake')
            f.return_value={'code':1000,'data':[{'code':1001}]}
            self.assertIn('拒绝',notify.deliver('wx','SPT_fake','a','b',''))
            f.return_value={'code':0}
            self.assertEqual(notify.deliver('sc','SCT123','a','b',''),'已受理')
            f.side_effect=TimeoutError()
            self.assertIn('超时',notify.deliver('wx','SPT_fake','a','b',''))
            self.assertEqual(f.call_count,4)
