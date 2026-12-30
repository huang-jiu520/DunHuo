"""Read only visible product panels. Never infer a sale from a missing live card."""
from urllib.parse import urlsplit
from core import link,platform,price,classify
from playwright.sync_api import Error

PANEL=r"""kind=>{
 const all=(r,s)=>[...r.querySelectorAll(s)].filter(e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden');
 const txt=e=>(e?.innerText||'').replace(/\s+/g,' ').trim();
 const one=(r,s)=>txt(all(r,s)[0]);
 const body=txt(document.body).slice(0,650);
 const auth=/安全验证|滑块验证|完成验证|请验证|访问过于频繁/.test(document.title+body)?'需要验证':
   (/^(passport|login)\./.test(location.hostname)||/登录后继续|登录后查看商品|扫码登录后|登录后购买/.test(body)||/京东.*登录|登录京东/.test(document.title))?'需要登录':'';
 if(auth)return {auth};
 const extract=(r,name)=>{
    const actions=all(r,'button,[role=button],a,#InitCartUrl,.de_btn_bar .btn,.footer__right-buttons__item,[class*="buyBtn" i],[class*="cartBtn" i],[class*="buy-btn" i]')
      .filter(e=>/^(立即购买|加入购物车|马上抢|抢购|去抢购|立即抢购|已售罄|售罄|已抢光|无货|到货通知|预约|立即预约|开售提醒|暂时无货|已下架)$/.test(txt(e)));
    const buy=actions.some(e=>/^(立即购买|加入购物车|马上抢|抢购|去抢购|立即抢购)$/.test(txt(e))&&!e.disabled&&!/disabled|disable-btn/i.test(e.className)&&e.getAttribute('aria-disabled')!=='true'&&getComputedStyle(e).pointerEvents!=='none');
    let hint=all(r,'#store-prompt,#stock-state,[class*="stock" i],[class*="inventory" i],[class*="soldOut" i],[class*="saleStatus" i],[class*="deliveryTip" i]').map(txt).filter(s=>s.length<85);
    hint.push(...actions.map(txt));
    if(kind==='live')hint.push(...(r.innerText||'').split('\n').filter(t=>/^(已售罄|售罄|已抢光|已下架|暂时无货)$/.test(t.trim())));
    const prices=all(r,'.p-price,.price,[class*="price" i]').filter(e=>!e.closest('s,del,[class*="oldPrice" i],[class*="originPrice" i],[class*="coupon" i]')).map(txt).filter(t=>t&&t.length<65);
    const amounts=[...new Set(prices.map(t=>t.replace(/\s/g,'')).filter(t=>/^[¥￥]\d[\d,.]*$/.test(t)))];
    let amount=amounts.length===1&&!/券后|会员价|到手价|[0-9]起|补贴后|[0-9]\s*[-~至]/.test(prices.join(' '))?amounts[0]:'';
    return {name,amount,buy,hint:hint.join(' ')};
 };
 const title=one(document,'.sku-name,h1,.title-info__text,[class*="productTitle" i],[class*="goodsTitle" i]')||document.title;
 let rows=[];
 if(kind==='live'){
   const cards=all(document,'[data-e2e*="product-item"],[class*="product-card" i],[class*="productItem" i],[class*="goods-item" i],[class*="goodsItem" i],[class*="product-item" i],[class*="commodity-item" i]');
   for(const r of cards){
     if(cards.some(other=>other!==r&&r.contains(other)))continue;
     const name=one(r,'h3,h4,[class*="title" i],[class*="name" i],[data-e2e*="title"]');
     if(name && name.length<160)rows.push(extract(r,name));
   }
 }else{
   const root=all(document,'.itemInfo-wrap,#itemInfo,[class*="productInfo" i],[class*="goodsDetailInfo" i],main')[0]||document;
   rows=[extract(root,title)];
    if(kind==='jd'&&/已下架/.test(one(document,'.de_row.notice')))rows=[{name:title,amount:'',hint:'已下架',buy:false}];
    if(kind==='dy'&&one(document,'.title-info__text')&&/去抢购/.test(rows[0].hint)&&/抖音APP/.test(txt(document.body)))rows[0].appOnly=true;
   if(/商品已下架|该商品已售完|商品暂时无货/.test(body)&&!rows[0].buy)rows[0].hint+=' '+body.match(/商品已下架|该商品已售完|商品暂时无货/)[0];
 }
 return {title,rows,region:one(document,'#summary-stock .text,.address-name,[class*="addressText" i]').slice(0,50)};
}"""

def read(page,kind,choices=None):
    if kind=='pdd':
        import pdd
        return pdd.read(page,choices)
    raw=page.evaluate(PANEL,kind)
    if raw.get('auth'):raise ValueError(raw['auth']+'，请在监控窗口完成后继续')
    cards=raw['rows']
    names=[x['name'] for x in cards]
    by_name={x['name']:x for x in cards if names.count(x['name'])==1}
    def status(item):
        if not item:return ('待核实',None)
        if item.get('appOnly'):return '待核实 · 去抢购',None
        hint,buy=item['hint'],item['buy']
        if buy and kind!='jd' and not hint.replace('立即购买','').replace('加入购物车','').strip():
            hint+=' 有货'
        return classify(hint,buy),price(item['amount'])
    if kind=='live':
        if not by_name:raise ValueError('未找到直播商品卡片。请确认正在直播且电脑端可见商品列表。')
        rows=[status(by_name.get(c[0])) for c in choices] if choices else [status(x) for x in by_name.values()]
    else:
        rows=[status(cards[0])]
        if not cards[0]['hint']:
            if kind=='dy':raise ValueError('电脑端未显示抖音购买区，请确认商品可在网页查看')
            raise ValueError('未读到商品购买区，请核实网页、配送地区和登录状态')
    return dict(title=raw['title'][:110],groups=[list(by_name)] if kind=='live' else [],
                shop={'jd':'京东 · 链接款','dy':'抖音 · 页面款','live':'抖音直播 · 商品卡'}[kind],
                rows=rows,region=raw['region'])

def scan_shop(page,url,choices,source=None):
    url=link(url)
    entry=link(source) if source else url
    if url.startswith('https://item.jd.com/') and url.split('/')[-1].split('.')[0].isdigit():
        entry='https://item.m.jd.com/product/'+url.split('/')[-1]
    page.goto(entry,wait_until='domcontentloaded',timeout=24000)
    prior=None
    issue='未识别商品，请尝试粘贴电脑端商品详情链接'
    for _ in range(18):
        page.wait_for_timeout(600)
        try:
            kind=platform(page.url)
            if kind=='pdd':
                path=urlsplit(page.url).path
                if path=='/login.html':raise ValueError('需要登录，请在拼多多窗口登录后重新读取或继续监控')
                if 'verify' in path or 'captcha' in path:raise ValueError('需要验证，请在拼多多窗口完成后继续')
                if path not in ('/goods.html','/goods2.html'):
                    issue='拼多多未返回商品页，请重新分享商品链接'
                    prior=None
                    continue
            if urlsplit(page.url).hostname=='pc-frequent-pro.pf.jd.com' or '频控页' in page.title():
                raise ValueError('京东限制访问频率，京东任务暂停 15 分钟')
            if urlsplit(page.url).hostname=='www.jd.com' and urlsplit(page.url).path in ('','/'):
                raise ValueError('京东返回首页，请先登录京东并复制所选款式的详情页链接')
            if urlsplit(page.url).hostname in ('passport.jd.com','login.jd.com','passport.douyin.com'):
                raise ValueError('需要登录，请在监控窗口完成后继续')
            if '验证' in page.title():raise ValueError('需要验证，请在监控窗口完成后继续')
            if urlsplit(page.url).hostname in ('u.jd.com','v.douyin.com','3.cn'):continue
            if kind=='tb':continue
            info=read(page,kind,choices)
            actual=link(page.url)
            if kind=='pdd':
                if '?goods_id=' not in actual:
                    prior=None
                    issue='拼多多未显示商品编号，请登录后重试或复制商品详情页地址'
                    continue
                if '?goods_id=' in url and actual!=url:raise ValueError('商品链接发生变化，请重新核对后添加')
                if not info['title'] or info['title'] in ('拼多多','商品详情'):
                    info['title']='拼多多商品 '+actual.split('=')[-1]
                entry=actual
            if choices is not None and actual!=url:
                raise ValueError('商品链接发生变化，请重新核对后添加')
            if choices is None and platform(url)!=kind and urlsplit(url).hostname!='v.douyin.com':
                raise ValueError('链接与商品平台不一致')
            if (actual,info)==prior:
                if choices is None:
                    if kind=='jd' and urlsplit(page.url).hostname=='item.m.jd.com':
                        entry=page.url.split('?')[0]
                    return {k:info[k] for k in ('title','groups','shop')} | {'url':actual,'source':entry,'initial':info['rows']}
                return info
            prior=actual,info
        except ValueError as e:
            issue=str(e)
            if issue.startswith(('需要登录','需要验证','京东返回首页')):raise
            prior=None
        except Error:
            if page.is_closed():raise
            prior=None
    raise ValueError(issue)
