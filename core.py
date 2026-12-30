"""Local storage, exact product URLs and deterministic per-variant state."""
import json
import re
import sqlite3
from urllib.parse import urlsplit,parse_qs

def link(text):
    m=re.search(r'https?://[a-zA-Z0-9./?_=+%&~:#@-]+',text)
    if m:
        u=urlsplit(m[0])
        if u.netloc in ('e.tb.cn','m.tb.cn','s.tb.cn') and re.fullmatch(r'/h\.[\w-]+/?',u.path):
            return 'https://'+u.netloc+u.path+('?'+u.query if u.query else '')
        if u.netloc in ('item.taobao.com','detail.tmall.com','item.m.taobao.com','detail.m.tmall.com','h5.m.taobao.com'):
            i=parse_qs(u.query).get('id',[''])[0]
            if re.fullmatch('[0-9]{5,22}',i):
                return ('https://detail.tmall.com' if 'tmall' in u.netloc else 'https://item.taobao.com')+'/item.htm?id='+i
        host=u.netloc
        if host in ('mobile.yangkeduo.com','mobile.pinduoduo.com') and u.path in ('/goods.html','/goods2.html'):
            q=parse_qs(u.query,keep_blank_values=True)
            if 'goods_id' in q:
                ids=q['goods_id']
                if len(ids)==1 and re.fullmatch('[0-9]{5,22}',ids[0]):
                    return 'https://mobile.yangkeduo.com/goods.html?goods_id='+ids[0]
            elif len(q.get('ps',[]))==1 and re.fullmatch('[a-zA-Z0-9_-]{4,80}',q['ps'][0]):
                return 'https://'+host+u.path+'?ps='+q['ps'][0]
        if host=='p.pinduoduo.com' and re.fullmatch(r'/[a-zA-Z0-9_-]{4,80}/?',u.path):
            return 'https://'+host+u.path
        if host in ('u.jd.com','3.cn','v.douyin.com') and re.fullmatch(r'/[\w-]{3,80}/?',u.path):
            return 'https://'+host+u.path
        if host in ('item.jd.com','item.m.jd.com'):
            sku=re.fullmatch(r'/(?:product/)?([0-9]{5,22})\.html',u.path)
            if sku:return 'https://item.jd.com/'+sku[1]+'.html'
            if host=='item.jd.com' and re.fullmatch(r'/product/[\w-]{8,80}\.html',u.path):
                return 'https://item.jd.com'+u.path
        if host in ('live.douyin.com','www.douyin.com','www.douyinmall.com','douyinmall.com'):
            if re.fullmatch(r'/\d{4,24}/?' if host=='live.douyin.com' else r'/(product|goods|item)/\d{5,24}/?',u.path):
                return 'https://'+host+u.path.rstrip('/')
        if host in ('haohuo.jinritemai.com','haohuo.snssdk.com','goods.jinritemai.com','www.douyinmall.com') and u.path in ('/ecommerce/trade/detail/index.html','/views/product/detail','/product/detail','/product'):
            q=parse_qs(u.query)
            for key in ('id','product_id','productId'):
                if re.fullmatch(r'[0-9]{5,24}',q.get(key,[''])[0]):
                    return 'https://'+host+u.path+'?'+key+'='+q[key][0]
    raise ValueError('请粘贴淘宝、天猫、京东、拼多多、抖音商品或直播间的网页链接')

def platform(url):
    host=urlsplit(url).hostname or ''
    if host in ('mobile.yangkeduo.com','mobile.pinduoduo.com','p.pinduoduo.com'):return 'pdd'
    if host in ('u.jd.com','3.cn','item.jd.com','item.m.jd.com'):return 'jd'
    if host=='live.douyin.com':return 'live'
    if host.endswith(('.douyin.com','.jinritemai.com','.snssdk.com','.douyinmall.com')) or host=='douyinmall.com':return 'dy'
    return 'tb'

def product_key(url):
    if platform(url)=='tb' and '?id=' in url:return ('tb',url.split('?id=')[-1])
    return (platform(url),url)

def price(text):
    s=re.sub(r'\s+','',text)
    if re.fullmatch(r'[¥￥]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?',s):
        x=float(s.lstrip('￥¥').replace(',',''))
        return x if x>0 else None

def classify(text,buy):
    if re.search('不可配送|无法配送|不支持配送|不配送|不发货|不在配送',text): return '不可配送'
    if re.search('预售|付定金|订金|付尾款',text): return '预售'
    if re.search('预约|即将开售|开售提醒|未开售',text): return '待开售'
    if '已下架' in text: return '已下架'
    no=re.search('无货|售罄|售完|缺货|到货通知|到货提醒|已抢光|补货中|卖光',text.replace('即将售罄',''))
    yes=re.search('有货|即将售罄|库存充足|仅剩[1-9]|库存[：: ]*[1-9]|剩余[1-9]|现货',text)
    if no: return '待核实' if yes or buy else '缺货'
    if buy and yes: return '延迟发货' if re.search('延迟发货|延期发货',text) else '有货'
    return '待核实'

def transition(state,status,value,limit=0,drop=False,first=False,release=False):
    if status in ('待核实 · 拼单入口','待核实 · 单买入口'):
        if release and state.get('pending') and not limit and not state.get('entry_sent'):
            state['entry_sent']=True
            return status.split(' · ')[1]+'恢复，库存待核实'
        return ''
    if status=='待核实 · 去抢购':
        if release and state.get('pending') and not limit:
            state.update(pending=False,last=status)
            return '抢购入口恢复，库存待核实'
        return ''
    if status in ('缺货','已下架','待开售','预售','暂不可选'):
        state.pop('entry_sent',None)
        state.update(last=status,pending=status in ('缺货','暂不可选') or release,above=False)
        return ''
    if status not in ('有货','延迟发货'): return ''
    if 'last' not in state: state['pending']=first
    old=state.get('last')
    state['last']=status
    if limit and value is None: return ''
    above=bool(limit and value>limit)
    discount=drop and state.get('above') and not above and limit
    state['above']=above
    if above: return ''
    if state.pop('pending',False):
        if old=='暂不可选':return '恢复可选'
        return '已可买' if not old or old in ('有货','延迟发货') else ('补货' if old=='缺货' else '恢复可买')
    return '降价' if discount else ''

class Store:
    def __init__(self,path):
        self.cx=sqlite3.connect(path)
        self.cx.executescript('''
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS usage(k TEXT,t REAL);
        CREATE TABLE IF NOT EXISTS history(t TEXT,what TEXT,detail TEXT);
        ''')
    def get(self,k,default):
        row=self.cx.execute('SELECT v FROM kv WHERE k=?',(k,)).fetchone()
        return json.loads(row[0]) if row else default
    def put(self,k,v):
        with self.cx:
            self.cx.execute('INSERT OR REPLACE INTO kv VALUES (?,?)',(k,json.dumps(v,ensure_ascii=False)))
    def left(self,k,now):
        return max(0,5-self.cx.execute('SELECT COUNT(*) FROM usage WHERE k=? AND t>?',(k,now-86400)).fetchone()[0])
    def reserve(self,k,now):
        with self.cx:
            self.cx.execute('DELETE FROM usage WHERE t<=?',(now-86400,))
            if not self.left(k,now): return False
            self.cx.execute('INSERT INTO usage VALUES (?,?)',(k,now))
            return True
    def log(self,t,what,detail):
        with self.cx:
            self.cx.execute('INSERT INTO history VALUES(?,?,?)',(t,what,detail))
            self.cx.execute('DELETE FROM history WHERE rowid <= (SELECT MAX(rowid) FROM history)-2000')
    def recent(self):
        return self.cx.execute('SELECT * FROM history ORDER BY rowid DESC LIMIT 300').fetchall()
    def close(self): self.cx.close()
