"""Read only the visible product page. Never click a purchase control."""
import re
from core import price, classify

MODES=['拼单','单买']
PANEL=r"""()=>{
 const norm=s=>(s||'').replace(/[\u200b-\u200f\ufeff\s]/g,'');
 const text=e=>norm(e?.innerText);
 const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible'&&getComputedStyle(e).opacity!=='0';
 const lines=(document.querySelector('main')||document.body).innerText.split('\n').map(norm).filter(Boolean);
 const top=lines.slice(0,22).join(' ');
 if(!top||/^(加载中[.。…]*|请稍候)$/.test(top))return {loading:true};
 if(/安全验证|滑块验证|完成验证|访问过于频繁|请进行验证/.test(document.title+top))return {auth:'需要验证'};
 if(/请先登录|登录后查看|手机登录|扫码登录/.test(top)||document.title==='登录')return {auth:'需要登录'};
 const title=text(document.querySelector('h1,[class*="goodsTitle" i],[class*="goods-name" i]'))||norm(document.title);
 const gone=lines.find(s=>/^(?:该)?商品已(?:售罄|下架|售完)[，,。]?推荐以下相似商品/.test(s));
 if(gone)return {title:'',stock:gone,actions:[[],[]],app:false};
 const cut=lines.findIndex(s=>/^(猜你喜欢|相似商品|相关推荐|商品推荐|商品评价|店铺推荐|商品详情)$/.test(s));
 const main=lines.slice(0,cut<0?30:Math.min(30,cut));
 const stock=main.filter(s=>/^(?:该|此|本)?(?:商品|宝贝)?(?:已下架|已售罄|已售完|已抢光|已卖光|售罄|暂时无货|缺货|补货中|到货提醒|有货|库存充足|库存[：:]?\d+件?|仅剩\d+件?|预售|暂不支持配送|不可配送|即将开售|延迟发货)[！!。]?$/.test(s)).join(' ');
 const app=lines.some(s=>/^(?:请|前往|立即|去)?(?:打开|下载)拼多多(?:app)?(?:查看|购买|抢购|下单|参与拼单|查看更多|查看详情)/i.test(s));
 const actions=[[],[]];
 for(let e of document.querySelectorAll('button,[role=button],a,div,span')){
   if(e.childElementCount>5||e.closest('aside,article,[class*="recommend" i],[class*="goodsCard" i]')||!visible(e))continue;
   let s=text(e);
   if(s.length>32)continue;
   let match=s.match(/^(?:[¥￥]?\d+(?:\.\d+)?起?)?(发起拼单|立即拼单|去拼单|参与拼单|拼单购买|单独购买|单买|单独购|单独买|单件购买)$/);
   if(!match)continue;
   let b=e.closest('button,[role=button],a')||e;
   if(cut>=0&&!e.closest('footer')||!e.closest('button,[role=button],a,footer')&&!/buy|bottom|footer/i.test(e.className)){
     let fixed=false;
     for(let x=e;x&&x!==document.body;x=x.parentElement)if(['fixed','sticky'].includes(getComputedStyle(x).position))fixed=true;
     if(!fixed)continue;
   }
   if(b.closest('[disabled],[aria-disabled=true],[class*="disabled" i]')||getComputedStyle(b).pointerEvents==='none')continue;
   let amount='';
   for(let x=b,n=0;x&&n<3;n++,x=x.parentElement){
     let a=text(x);
     if(a.length>32)break;
     let r=a.match(/^([¥￥]?\d+(?:\.\d{1,2})?)(?:发起拼单|立即拼单|去拼单|参与拼单|拼单购买|单独购买|单买|单独购|单独买|单件购买)$/);
     if(r){amount=r[1];break;}
   }
   actions[match[1].startsWith('单')?1:0].push(amount);
 }
 return {title,stock,app,actions};
}"""

def read(page,choices=None):
    raw=page.evaluate(PANEL)
    if raw.get('loading'):raise ValueError('拼多多商品页未加载，请确认登录后重试')
    if raw.get('auth'):raise ValueError(raw['auth']+'，请在拼多多窗口完成后继续')
    stock=raw['stock']
    def row(mode):
        buttons=raw['actions'][MODES.index(mode)]
        if '已下架' in stock:return '已下架',None
        if re.search('缺货|卖光|售罄|已售完|已抢光|到货提醒|无货|补货中|库存[：:]?0',stock):return '缺货',None
        if raw['app'] or not buttons:return '待核实',None
        amount=price(buttons[0]) if len(set(buttons))==1 else None
        status=classify(stock,True)
        if status=='待核实':return '待核实 · '+mode+'入口',None
        return status,amount
    modes=[c[0] for c in choices] if choices else MODES
    return dict(title=raw['title'][:110],groups=[MODES],shop='拼多多 · 商品页',region='',rows=[row(m) for m in modes])
