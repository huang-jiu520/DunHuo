import tempfile,unittest
import core,browser
from pathlib import Path
class Platforms(unittest.TestCase):
    def test_douyin_entry(self):
        state={}
        self.assertFalse(core.transition(state,'待核实 · 去抢购',None,release=True))
        core.transition(state,'缺货',None)
        self.assertFalse(core.transition(state,'待核实 · 去抢购',None,release=True,limit=500))
        self.assertIn('库存待核实',core.transition(state,'待核实 · 去抢购',None,release=True))
        self.assertFalse(core.transition(state,'待核实 · 去抢购',None,release=True))
    def test_rate_limit(self):
        from app import QApplication,Window
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            w=Window(Path(tmp),offline=True,tray_only=True)
            try:
                w.done({'op':'add'},None,'京东限制访问频率，京东任务暂停 15 分钟')
                w.tasks=[dict(active=True,url=u,begin='00:00',end='00:00',important=False)
                         for u in ['https://item.jd.com/1234567.html','https://item.taobao.com/item.htm?id=234566']]
                with patch.object(w,'run_task') as run:
                    w.tick()
                    run.assert_called_once_with(w.tasks[1])
            finally:w.shutdown()
    def test_mobile(self):
        import shops
        self.assertEqual(core.link('https://haohuo.jinritemai.com/ecommerce/trade/detail/index.html?id=3802358064351412592&from=abc'),'https://haohuo.jinritemai.com/ecommerce/trade/detail/index.html?id=3802358064351412592')
        with tempfile.TemporaryDirectory() as tmp,browser.session(tmp,True) as ctx:
            page=ctx.new_page()
            page.set_content('<h1>镜头</h1><div class="de_row notice">此商品已下架，推荐查看相似商品</div><span>¥9??</span>')
            self.assertEqual(shops.read(page,'jd')['rows'],[('已下架',None)])
            page.set_content('<span class="title-info__text">裙子现货</span><p>前往抖音APP 可查看完整价格</p><div class="footer__right-buttons__item">去抢购</div>')
            r=shops.read(page,'dy')
            self.assertEqual(r['title'],'裙子现货')
            self.assertEqual(r['rows'],[('待核实 · 去抢购',None)])
    def test_idle_release(self):
        import workers
        from unittest.mock import patch
        from threading import Event
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance() or QApplication([])
        blank=Event()
        def simulate(page,*args):
            page.set_content('<p>demo</p>')
            page.on('framenavigated',lambda frame:blank.set() if frame.url=='about:blank' else None)
            return {}
        with tempfile.TemporaryDirectory() as d,patch.object(workers,'UNLOAD_DELAY',.15),patch.object(workers,'CLOSE_DELAY',.6),patch.object(browser,'scan',simulate):
            w=workers.Worker(Path(d))
            try:
                w.queue.put({'op':'check','url':'offline'})
                self.assertTrue(blank.wait(15))
                import time
                time.sleep(1.8)
                self.assertTrue(w.thread.is_alive())
            finally:
                w.stop();w.thread.join(10)
    def test_tray(self):
        from app import QApplication,Window
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=Window(Path(d),offline=True,tray_only=True)
            try:
                self.assertIsNone(w.tabs)
                w.set_browser_state(True)
                w.log('京东','样例')
                w.save()
                w.build_ui()
                w.tabs.setCurrentIndex(2)
                self.assertEqual(w.logs.rowCount(),1)
            finally:w.shutdown()
    def test_links(self):
        for raw,dest in [
            ('https://item.m.jd.com/product/1234567.html?who=2','https://item.jd.com/1234567.html'),
            ('京东 https://item.jd.com/product/EwXbPipUrZ-pmwMFx8nD_w.html?abc=1','https://item.jd.com/product/EwXbPipUrZ-pmwMFx8nD_w.html'),
            ('https://haohuo.jinritemai.com/views/product/detail?id=2345678910&ref=1','https://haohuo.jinritemai.com/views/product/detail?id=2345678910'),
            ('https://live.douyin.com/12345678?abc=2','https://live.douyin.com/12345678'),
            ('分享 https://v.douyin.com/a_b-3/','https://v.douyin.com/a_b-3/')]:
            self.assertEqual(core.link(raw),dest)
        for raw in ('https://item.jd.com.bad.cn/1234.html','https://live.douyin.com/login','http://u.jd.com@evil.com/aaa'):
            with self.assertRaises(ValueError):core.link(raw)
    def test_stock_pages(self):
        import shops
        with tempfile.TemporaryDirectory() as d,browser.session(d,True) as ctx:
            p=ctx.new_page()
            p.set_content('<div class="sku-name">测试内存</div><div id="store-prompt">有货</div><strong class="p-price">￥399</strong><a id="InitCartUrl">加入购物车</a><aside>已售罄</aside>')
            self.assertEqual(shops.read(p,'jd')['rows'],[('有货',399)])
            p.set_content('<h1>测试商品</h1><div class="stock">已售罄</div><button disabled>已售罄</button>')
            self.assertEqual(shops.read(p,'dy')['rows'],[('缺货',None)])
            p.set_content('<div class="product-card"><h3>一号商品</h3><button>已抢光</button></div><div class="product-card"><h3>二号商品</h3><button>立即购买</button></div>')
            r=shops.read(p,'live',[['二号商品'],['旧商品'],['一号商品']])
            self.assertEqual(r['rows'],[('有货',None),('待核实',None),('缺货',None)])
            p.set_content('<p>安全验证</p>')
            with self.assertRaisesRegex(ValueError,'需要验证'):shops.read(p,'jd')
    def test_history_deferred(self):
        from app import QApplication,Window
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=Window(Path(d),offline=True)
            try:
                w.log('测试','延迟读取')
                self.assertEqual(w.logs.rowCount(),0)
                w.tabs.setCurrentIndex(2)
                self.assertEqual(w.logs.rowCount(),1)
            finally:w.shutdown()
