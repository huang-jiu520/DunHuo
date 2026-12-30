from PySide6.QtCore import QObject,Signal
from queue import Queue,Empty
from threading import Thread
from contextlib import ExitStack
import time
import notify

UNLOAD_DELAY=15
CLOSE_DELAY=180

class Worker(QObject):
    done=Signal(object,object,str)
    sent=Signal(object,str)
    visibility=Signal(object)
    def __init__(self,root):
        super().__init__()
        self.root=root
        self.queue=Queue()
        self.revoked=set()
        self.keep_session=False
        self.thread=Thread(target=self.run,daemon=True)
        self.thread.start()
        self.channels={name:Queue() for name in notify.NAMES}
        self.senders=set()
    def push(self,name,job):
        if name not in self.senders:
            Thread(target=self.sender,args=(name,),daemon=True).start()
            self.senders.add(name)
        self.channels[name].put(job)
    def sender(self,name):
        while True:
            job=self.channels[name].get()
            if not job: return
            if job.get('target') in self.revoked:continue
            try: msg=notify.deliver(name,*job['args'])
            except Exception: msg='发送失败'
            self.sent.emit(job,msg)
            if name=='wx':time.sleep(.55)
    def run(self):
        ctx=page=window=None
        hidden=True
        idle_since=None
        unloaded=False
        last_product=None
        assisted=None
        baseline=[]
        pending={}
        browser=None
        def set_visibility(value):
            nonlocal window
            try:
                if window is None:window=browser.MonitorWindow(ctx)
                window.set_hidden(value)
                self.visibility.emit(value)
                return True
            except Exception:
                window=None
                self.visibility.emit(None)
                return False
        with ExitStack() as stack:
            while True:
                try:
                    wait=None if idle_since is None else max(.1,(CLOSE_DELAY if unloaded else UNLOAD_DELAY)-(time.monotonic()-idle_since))
                    job=self.queue.get(timeout=wait)
                except Empty:
                    if unloaded and (pending or self.keep_session):
                        idle_since=time.monotonic()
                        continue
                    if assisted and ctx and any(p not in baseline for p in ctx.pages):
                        idle_since=time.monotonic()
                        continue
                    if not unloaded:
                        unloaded=True
                        try:
                            if page and not page.is_closed():
                                page.goto('about:blank',wait_until='commit',timeout=3000)
                        except Exception:pass
                    else:
                        stack.close()
                        window=ctx=page=idle_since=None
                        self.visibility.emit(None)
                    continue
                if not job:break
                if job['op']=='resume':
                    for tab in pending.values():
                        try:
                            if not tab.is_closed():tab.close()
                        except Exception:pass
                    pending.clear()
                    hidden=True
                    if ctx and set_visibility(True):idle_since=time.monotonic()
                    continue
                if browser is None:
                    import browser
                idle_since=None
                try:
                    if job['op']=='visibility':
                        hidden=job['hidden']
                        if not ctx or not ctx.browser or not ctx.browser.is_connected():
                            self.visibility.emit(None)
                            self.done.emit(job,{},'监控窗口已关闭，下次检查会重新打开。')
                        elif set_visibility(hidden):
                            if not hidden and unloaded and last_product and page.url=='about:blank':
                                page.goto(last_product,wait_until='commit',timeout=15000)
                                unloaded=False
                            self.done.emit(job,{},'')
                        else:
                            self.done.emit(job,{},'无法切换专用浏览器窗口，请重新打开登录窗口。')
                        if hidden and ctx and last_product:idle_since=time.monotonic()
                        continue
                    if not ctx or not ctx.browser or not ctx.browser.is_connected():
                        stack.close()
                        window=None
                        assisted=None
                        pending.clear()
                        ctx=stack.enter_context(browser.session(self.root/'browser',minimized=hidden and job['op']!='login'))
                        page=None
                    if not page or page.is_closed():
                        page=(next((p for p in ctx.pages if p not in pending.values()),None) if page is None else None) or ctx.new_page()
                    if job['op']=='assist':
                        import assist
                        if assisted and any(p not in baseline and p!=page for p in ctx.pages):
                            raise ValueError('已有辅助购买页面，请先关闭该标签页再试。')
                        baseline=list(ctx.pages)
                        assisted=ctx.new_page()
                        try:
                            price=assist.prepare(assisted,job['task'],job['choice'])
                        except Exception as exc:
                            if str(exc).startswith(('需要登录','需要验证')):
                                set_visibility(False)
                            else:assisted.close()
                            assisted=None
                            raise
                        hidden=False
                        set_visibility(False)
                        assisted.bring_to_front()
                        self.done.emit(job,dict(price=price),'')
                    elif job['op']=='total':
                        import assist
                        if not assisted:raise ValueError('请先使用辅助购买')
                        result=assist.checkout(ctx,baseline,job['task'],job['choice'])
                        self.done.emit(job,dict(summary=result),'')
                    elif job['op']=='login':
                        hidden=True
                        last_product=None
                        set_visibility(False)
                        page.bring_to_front()
                        if job.get('url') or not any(s in page.url for s in ('login.taobao.com','login.tmall.com','passport','punish','captcha')):
                            page.goto(job.get('url','https://login.taobao.com/'),wait_until='domcontentloaded',timeout=25000)
                        self.done.emit(job,{},'')
                    else:
                        if job.get('after_login'):hidden=True
                        if hidden and not pending:set_visibility(True)
                        source=job.get('task',{}).get('source')
                        last_product=source or job['url']
                        result=browser.scan(page,job['url'],job.get('choices'),source)
                        if hidden and not pending:set_visibility(True)
                        if hidden:idle_since=time.monotonic();unloaded=False
                        self.done.emit(job,result,'')
                except ValueError as exc:
                    if str(exc).startswith(('需要登录','需要验证')):
                        hidden=True
                        last_product=None
                        if job['op']=='check' and job.get('platform') and page and not page.is_closed():
                            # Keep the actual challenge and its redirect URL intact.
                            challenge=page
                            pending[job['platform']]=challenge
                            try:
                                page=ctx.new_page()
                                challenge.bring_to_front()
                            except Exception:page=None
                        set_visibility(False)
                    elif hidden:idle_since=time.monotonic();unloaded=False
                    self.done.emit(job,None,str(exc) if type(exc) is ValueError else '页面内容暂时无法识别')
                except browser.Error as exc:
                    if hidden and job['op']!='login':idle_since=time.monotonic();unloaded=False
                    if 'closed' in str(exc):self.visibility.emit(None)
                    msg='浏览器已关闭，请重试' if 'closed' in str(exc) else '浏览器超时或连接异常，请检查网络和登录状态'
                    self.done.emit(job,None,msg)
                except Exception:
                    self.done.emit(job,None,'读取失败，请检查商品页面后重试')
    def stop(self):
        self.queue.put(None)
        for channel in self.channels.values():channel.put(None)
        self.thread.join(1.8)
