"""Read the rendered purchase area only. Never click a checkout control."""
from contextlib import contextmanager
from pathlib import Path
import os,re,time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, Error
from core import classify,price,link
import win32con,win32gui,win32process

class MonitorWindow:
    """Only control the window of this monitor's private browser process."""
    def __init__(self,ctx):
        self.ctx=ctx
        client=ctx.browser.new_browser_cdp_session()
        try:
            processes=client.send('SystemInfo.getProcessInfo')['processInfo']
            self.pid=next(p['id'] for p in processes if p['type']=='browser')
        finally:
            client.detach()
        self.hwnd=None
        for _ in range(15):
            handles=[]
            def collect(h,_):
                try:
                    if self.owns(h) and win32gui.IsWindowVisible(h):
                        handles.append(h)
                except win32gui.error:pass
                return True
            win32gui.EnumWindows(collect,None)
            if len(handles)==1:
                self.hwnd=handles[0]
                return
            time.sleep(.08)
        raise RuntimeError('Monitor window unavailable')

    def owns(self,h):
        return (win32process.GetWindowThreadProcessId(h)[1]==self.pid
                and win32gui.GetClassName(h)=='Chrome_WidgetWin_1'
                and not win32gui.GetWindow(h,win32con.GW_OWNER))

    def set_hidden(self,hidden):
        if not self.ctx.browser.is_connected() or not self.owns(self.hwnd):
            raise RuntimeError('Monitor window closed')
        win32gui.ShowWindow(self.hwnd,win32con.SW_HIDE if hidden else win32con.SW_RESTORE)
        if bool(win32gui.IsWindowVisible(self.hwnd))==hidden:
            raise RuntimeError('Window did not change visibility')

@contextmanager
def session(path,headless=False,minimized=False):
    with sync_playwright() as pw:
        exe=next((str(f) for sub in ['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe']
                  for key in ['PROGRAMFILES(X86)','PROGRAMFILES','LOCALAPPDATA']
                  if (f:=Path(os.environ.get(key,'C:/Program Files'))/sub).is_file()),None)
        if not exe: raise ValueError('请先安装 Edge 或 Chrome')
        args=['--no-first-run','--disable-notifications']
        if minimized and not headless:args.append('--start-minimized')
        ctx=pw.chromium.launch_persistent_context(str(Path(path).absolute()),executable_path=exe,headless=headless,
            no_viewport=not headless,locale='zh-CN',timeout=25000,args=args)
        ctx.set_default_timeout(5500)
        try: yield ctx
        finally:
            try: ctx.close()
            except Error: pass

READ=r"""() => {
 const visible=e=>e && e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
 const query=(s,root=document)=>[...root.querySelectorAll(s)].filter(visible);
 const txt=e=>(e?.innerText||'').trim();
 const norm=s=>s.trim().replace(/\s+/g,' ');
 const text=txt(document.body).slice(0,4500);
 const blocked=/登录|登陆/.test(document.title)&&!/商品|天猫|淘宝网.+店/.test(document.title) ||
    /登录后继续访问|请先登录后查看/.test(text)||location.hostname.startsWith('login.');
 const verify=/滑动验证|拖动滑块|安全验证|访问被限制|访问过于频繁|请完成验证/.test(text+document.title);
 const map=new Map();
 const nodes=query('[class*="valueItem--"],[class*="valueItem_"],[class*="skuItemValue"],[class*="sku-value-item"]')
    .filter(e=>!e.matches('span,img') && !e.querySelector('[class*="valueItem--"],[class*="valueItem_"]'));
 for(const e of nodes){
    let name=norm(e.querySelector('span[title]')?.title || e.title || txt(e).split('\n')[0] || e.querySelector('img')?.alt || '');
    if(!name || name.length>180) continue;
    const box=e.closest('[class*="skuItem--"],[class*="skuItem_"],[class*="sku-item-group"]')||e.parentElement;
    if(!map.has(box))map.set(box,[]);
    map.get(box).push({name,el:e,selected:/isSelected|(?:^|\s)selected(?:--|_| |$)/i.test(e.className)||e.getAttribute('aria-checked')==='true',
        disabled:/disabled|soldout|outOfStock/i.test(e.className)||e.getAttribute('aria-disabled')==='true'});
 }
 const groups=[...map.values()];
 const buttons=query('button,[role="button"],[class*="buyNow"],[class*="buyBtn"],[class*="btn--"]')
   .filter(e=>/^(立即购买|马上抢|立即抢购|立即下单|加入购物车|预售|支付定金|到货通知|到货提醒|已售罄|暂时缺货|开售提醒|立即预约)$/.test(txt(e)));
 const buy=buttons.some(e=>/^(立即购买|马上抢|立即抢购|立即下单)$/.test(txt(e))&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&!/disabled/i.test(e.className)&&getComputedStyle(e).pointerEvents!=='none');
 const lines=text.split('\n').map(s=>s.trim()).filter(Boolean);
 const stock=lines.filter(s=>s.length<46&&/^(?:数量\s*)?(?:有货|库存|无货|现货|仅剩|剩余\d|即将售罄|已售罄|已售完|暂时缺货|缺货|到货提醒|该地区无货|当前地区无货|不可配送|无法配送|不支持配送|已下架|预售|付定金|延迟发货|延期发货|即将开售|预约中)/.test(s));
 const hints=query('[class*="quantity"],[class*="stock"],[class*="inventory"],[class*="deliveryTip"],[class*="soldOut"]').map(txt).filter(s=>s.length<100);
 let prices=query('[class*="price" i]').filter(e=>!e.closest('del,s,[class*="originPrice" i],[class*="oldPrice" i],[class*="recommend" i],[class*="valueItem"]'))
   .map(e=>txt(e).replace(/\s+/g,'')).filter(s=>/^[¥￥]\d[\d,.]*$/.test(s));
 let area=query('[class*="price" i]').map(txt).filter(s=>s.length<85).slice(0,10).join(' ');
 if(!prices.length) prices=lines.slice(0,80).filter(s=>/^[¥￥]\s*\d[\d,.]*$/.test(s));
 const amount=/券后|起购|会员价|预计到手|补贴后|到手价|[0-9]起|[0-9]\s*[-~至]\s*[¥￥]?\d/.test(area)||new Set(prices).size!==1?'':prices[0];
 const shop=txt(query('[class*="shopName" i],a[href*=".tmall.com/shop/"],[class*="storeName" i]')[0]).split('\n')[0].slice(0,55);
 const region=txt(query('[class*="deliveryAddr" i],[class*="addressName" i],[class*="deliveryTo" i],[class*="addressText" i]')[0]).slice(0,60);
 const title=txt(query('h1,[class*="mainTitle" i]')[0])||document.title.replace(/-(tmall.com天猫|淘宝网|天猫)$/,'');
 return {groups,blocked,verify,shop,region,title,buy,amount,areaFound:buttons.length>0||hints.length>0,hint:[...stock,...hints,...buttons.map(txt)].join(' '),
 offline:/宝贝已下架|商品已下架|商品不存在|宝贝不存在/.test(text.slice(0,700))};
}"""
SNAP="() => {const r=("+READ+")();r.groups=r.groups.map(g=>g.map(({el,...x})=>x));return r}"
def snapshot(page):
    r=page.evaluate(SNAP)
    if r['verify']: raise ValueError('需要验证，请在监控窗口完成后继续')
    if r['blocked']: raise ValueError('需要登录，请在监控窗口扫码后继续')
    return r

def ready(r):
    return r['groups'] or r['buy'] or (r['areaFound'] and classify(r['hint'],False) in ('缺货','待开售','预售'))

def discover(page):
    r=snapshot(page)
    if r['offline']: raise ValueError('商品已下架或不存在')
    if not ready(r): raise ValueError('未识别购买区域，请登录后重试或检查链接')
    groups=[[x['name'] for x in g] for g in r['groups']]
    if any(len(g)!=len(set(g)) for g in groups): raise ValueError('规格名称重复，无法安全区分')
    return dict(title=r['title'][:120],shop=r['shop'],groups=groups)

def inspect_item(page,choice):
    r=snapshot(page)
    switched=False
    if len(choice)!=len(r['groups']): raise ValueError('规格分组已变化，请重新读取')
    for idx,name in enumerate(choice):
        r=snapshot(page)
        group=r['groups'][idx]
        matched=[j for j,x in enumerate(group) if x['name']==name]
        if len(matched)!=1: raise ValueError('未找到唯一匹配规格，请重新读取')
        j=matched[0]
        if group[j]['disabled']: return ('暂不可选' if len(choice)==1 else '待核实'),None
        if group[j]['selected']: continue
        before=(r['hint'],r['amount'],r['buy'])
        handle=page.evaluate_handle("([i,j,name])=>{const x=("+READ+")().groups[i][j];return x.name===name&&!x.disabled?x.el:null}",[idx,j,name])
        try:
            if not handle.as_element(): raise ValueError('规格已变化')
            handle.as_element().click(timeout=3500)
        finally: handle.dispose()
        switched=True
        page.wait_for_timeout(650)
    if switched:
        # Only accept settled data after the last change, never the previous option's snapshot.
        page.wait_for_timeout(1350)
    previous=None
    for _ in range(9):
        r=snapshot(page)
        chosen=[[x['name'] for x in g if x['selected']] for g in r['groups']]
        updated=not switched or (r['hint'],r['amount'],r['buy'])!=before
        if chosen==[[x] for x in choice] and updated:
            now=classify(r['hint'],r['buy']),price(r['amount'])
            if previous==now and now[0]!='待核实': return now
            previous=now
        else: previous=None
        page.wait_for_timeout(400)
    return '待核实',None

def resolve(page,url):
    url=link(url)
    page.goto(url,wait_until='domcontentloaded',timeout=24000)
    for _ in range(34):
        try:
            r=snapshot(page)
            if ready(r) or r['offline']:
                actual=link(page.url)
                if urlsplit(actual).hostname not in ('item.taobao.com','detail.tmall.com'): raise ValueError('短链解析失败')
                if '?id=' in url and actual.split('=')[-1]!=url.split('=')[-1]: raise ValueError('跳转到其他商品，已停止')
                page.wait_for_timeout(900)
                return actual
        except Error:
            if page.is_closed(): raise
        page.wait_for_timeout(400)
    raise ValueError('未读到商品，请检查登录状态或改用电脑端商品链接')

def scan(page,url,choices=None,source=None):
    import core
    if core.platform(url)!='tb':
        from shops import scan_shop
        return scan_shop(page,url,choices,source)
    actual=resolve(page,url)
    before=snapshot(page)
    if choices is None: return dict(discover(page),url=actual)
    if before['offline']: return {'rows':[('已下架',None)]*len(choices),'region':''}
    rows=[inspect_item(page,choice) for choice in choices]
    after=snapshot(page)
    if link(page.url)!=actual or before['region']!=after['region']: raise ValueError('页面或配送地变化，稍后复查')
    return dict(rows=rows,region=after['region'])
