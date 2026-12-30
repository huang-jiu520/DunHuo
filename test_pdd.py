import tempfile, unittest
import core, shops, browser

class Pdd(unittest.TestCase):
    url='https://mobile.yangkeduo.com/goods.html?goods_id=123456789'
    def test_links(self):
        self.assertEqual(core.link('拼多多 '+self.url+'&share_uid=99 复制'),self.url)
        self.assertEqual(core.link('https://mobile.pinduoduo.com/goods2.html?goods_id=123456789'),self.url)
        for short in ['https://p.pinduoduo.com/Ab_cd89','https://mobile.yangkeduo.com/goods.html?ps=ABc123_4']:
            self.assertEqual(core.link(short+('&' if '?' in short else '?')+'user=1'),short)
            self.assertEqual(core.platform(short),'pdd')
        for raw in [self.url.replace('.com','.com.evil.com'),self.url+'&goods_id=543210','https://mobile.yangkeduo.com/login.html?goods_id=123456789']:
            with self.assertRaises(ValueError):core.link(raw)

    def test_panel(self):
        with tempfile.TemporaryDirectory() as tmp,browser.session(tmp,True) as ctx:
            page=ctx.new_page()
            def read(body):
                page.set_content('<main><h1>年末现货热卖</h1>'+body+'</main><aside><button>有货</button></aside>')
                return shops.read(page,'pdd')['rows']
            self.assertEqual(read('<div>库存充足</div><button>¥39 单独购买</button><button>¥29 发起拼单</button>'),[('有货',29),('有货',39)])
            self.assertEqual(read('<button>¥29起 发起拼单</button>')[0],('待核实 · 拼单入口',None))
            self.assertEqual(read('<div>该商品已售罄</div><div>猜你喜欢</div><button>¥9 发起拼单</button>'),[('缺货',None)]*2)
            self.assertEqual(read('<span>商品已售罄，推荐以下相似商品</span><div>有货</div><button>¥9 发起拼单</button>'),[('缺货',None)]*2)
            self.assertEqual(read('<div>猜你喜欢</div><div>有货</div><button>¥9 发起拼单</button>'),[('待核实',None)]*2)
            self.assertEqual(read('<div>有货</div><button disabled>¥29 发起拼单</button>')[0],('待核实',None))
            self.assertEqual(read('<div>有货</div><button>¥29起 发起拼单</button>')[0],('有货',None))
            self.assertEqual(read('<div>请打开拼多多App查看</div><button>¥29 发起拼单</button>')[0],('待核实',None))
            with self.assertRaisesRegex(ValueError,'需要登录'):read('<div>请先登录</div>')
            with self.assertRaisesRegex(ValueError,'需要验证'):read('<div>安全验证</div>')
    def test_recovery(self):
        state={}
        core.transition(state,'缺货',None)
        for limit,release in [(20,True),(0,False)]:
            self.assertFalse(core.transition(state,'待核实 · 拼单入口',None,limit,release=release))
        self.assertIn('库存待核实',core.transition(state,'待核实 · 拼单入口',None,release=True))
        self.assertFalse(core.transition(state,'待核实 · 拼单入口',None,release=True))
        self.assertEqual(core.transition(state,'有货',19),'补货')
    def test_navigation(self):
        with tempfile.TemporaryDirectory() as tmp,browser.session(tmp,True) as ctx:
            page=ctx.new_page()
            def respond(route):
                if 'ps=' in route.request.url:
                    route.fulfill(content_type='text/html',body=f'<script>location.replace("{self.url}&share_uid=example")</script>')
                else:route.fulfill(content_type='text/html; charset=utf-8',body='<h1>测试商品</h1><div>有货</div><button>¥49 单独购买</button><button>¥39 发起拼单</button>')
            page.route('**/*',respond)
            data=browser.scan(page,'https://mobile.yangkeduo.com/goods2.html?ps=Sample123')
            self.assertEqual(data['source'],self.url)
            self.assertEqual(data['initial'],[('有货',39),('有货',49)])
            self.assertEqual(browser.scan(page,self.url,[['单买']])['rows'],[('有货',49)])
