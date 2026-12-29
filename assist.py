"""A separate product tab with read-only checks. No checkout or payment clicks."""
import re
from urllib.parse import urlsplit
from decimal import Decimal
import core

def total(text):
    if re.search(r'定金|预售|尾款|分期首付|订金',text):return None
    hits=re.findall(r'(?m)^[ \t]*(?:实付款|实际支付金额|实付金额|应付总额|应付金额|合计应付|实付|需付款)[：:\s]*[￥¥]\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)[ \t]*元?[ \t]*$',text)
    if len(hits)==1:return core.price(hits[0])

def compare(amount,limit):
    if not amount:return '金额待核实，请在平台手动检查实付、优惠及运费。'
    if not limit:return f'实付 ¥{amount:.2f}，未设置总价上限。'
    diff=Decimal(str(amount))-Decimal(str(limit))
    if diff>0:return f'实付 ¥{amount:.2f}，超出总价上限 ¥{diff:.2f}，建议停止购买。'
    return f'实付 ¥{amount:.2f}，未超过总价上限 ¥{limit:.2f}。请核对数量和地址。'

def read_total(page,title,choice):
    # Filter inside the browser. Shipping address and contact data stay in the tab.
    lines=page.evaluate(r"""([name,sku])=>{
        const norm=s=>s.replace(/\s+/g,'').toLowerCase();
        const text=document.body.innerText;
        const clean=norm(text);
        if(!name||!clean.includes(norm(name)))return '';
        if(!/提交订单|确认订单|确认购买/.test(text)||/定金|预售|尾款|分期首付|订金/.test(text))return '';
        const lines=text.split('\n').map(s=>s.trim());
        const options=lines.filter(s=>!norm(s).includes(norm(name)))
            .flatMap(s=>s.split(/[，,;；|]/)).map(s=>norm(s).replace(/^[^:：]{1,15}[:：]/,''));
        if(!sku.every(s=>options.includes(norm(s))))return '';
        const amounts=[];
        for(let i=0;i<lines.length;i++){
            if(!/^(实付款|实际支付金额|实付金额|应付总额|应付金额|合计应付|实付|需付款)([：:\s¥￥]|$)/.test(lines[i]))continue;
            let line=lines[i];
            if(!/\d/.test(line))line+=lines[i+1]||'';
            if(!/\d/.test(line))line+=lines[i+2]||'';
            amounts.push(line.slice(0,90));
        }
        return amounts.length===1?amounts[0]:'';
    }""",[title,choice])
    return total(lines)

def prepare(page,task,choice):
    import browser
    if choice not in task['choices']:raise ValueError('请重新选择已监控的规格')
    url=core.link(task['url'])
    if core.platform(url)!='tb':raise ValueError('目前仅淘宝、天猫支持自动选择规格')
    actual=browser.resolve(page,url)
    s=browser.snapshot(page)
    if task.get('shop') and task['shop']!=s['shop']:raise ValueError('店铺发生变化或无法核实，已停止辅助')
    if s['title'][:120]!=task['title']:raise ValueError('商品标题已变化，请重新读取规格')
    status,value=browser.inspect_item(page,choice)
    if core.link(page.url)!=actual:raise ValueError('商品发生变化，请重新确认')
    if status!='有货':raise ValueError('当前状态为'+status+'，未确认现货，已停止辅助')
    if value is None:raise ValueError('网页价格不明确，已停止辅助')
    if task['limit'] and value>task['limit']:raise ValueError(f'当前网页价 ¥{value:.2f} 超过限价，已停止辅助')
    return value

def checkout(ctx,baseline,task,choice):
    # Only consider the assisted tab and new order tabs on known marketplace hosts.
    def safe(p):
        u=urlsplit(p.url)
        return u.scheme=='https' and u.hostname in ('buy.taobao.com','buy.tmall.com','order.tmall.com','trade.taobao.com','confirmorder.tmall.com','trade.tmall.com','item.taobao.com','detail.tmall.com')
    pages=[p for p in ctx.pages if p not in baseline and safe(p)]
    totals=[v for p in pages if (v:=read_total(p,task['title'],choice)) is not None]
    return compare(totals[0] if len(totals)==1 else None,task.get('budget',0))
