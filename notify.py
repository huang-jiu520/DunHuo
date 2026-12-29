"""No keys in logs or SQLite. Only the user's selected destinations are used."""
import json, re, ssl, smtplib, socket, gzip, io, http.client
from email.message import EmailMessage
from urllib import request,parse,error
import win32cred

NAMES={'wx':'WxPusher','sc':'Server酱','mail':'邮箱'}
def credential(channel,value=None):
    target='DunHuo.Personal.v1/'+channel
    if value is None:
        try:
            raw=win32cred.CredRead(target,1,0)['CredentialBlob']
            return raw if isinstance(raw,str) else raw.decode('utf-16le')
        except Exception as e:
            if getattr(e,'winerror',None)==1168: return ''
            raise
    if value:
        # pywin32 takes Unicode on write, but returns a binary blob on read.
        win32cred.CredWrite(dict(Type=1,TargetName=target,UserName='DunHuo',CredentialBlob=value,Persist=2),0)
        if credential(channel)!=value:
            raise OSError('Credential verification failed')
    else:
        try: win32cred.CredDelete(target,1,0)
        except Exception as e:
            if getattr(e,'winerror',None)!=1168: raise

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def post(url,payload):
    form='sctapi.ftqq.com' in url
    body=parse.urlencode(payload).encode() if form else json.dumps(payload,ensure_ascii=False).encode()
    req=request.Request(url,body,{'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json; charset=utf-8',
                                  'Accept':'application/json','Accept-Encoding':'identity','User-Agent':'DunHuo/1.2'})
    with request.build_opener(NoRedirect).open(req,timeout=12) as res:
        raw=res.read(65536)
        if res.headers.get('Content-Encoding','').lower()=='gzip' or raw.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw=stream.read(65536)
        return json.loads(raw)

def wx_status(result):
    unknown='推送响应格式不完整，结果未知，请先查看手机消息列表'
    if not isinstance(result,dict):return unknown
    def rejection(obj):
        code=str(obj.get('code',''))
        if not re.fullmatch(r'-?[0-9]{1,8}',code):return unknown
        reason=str(obj.get('msg',''))+str(obj.get('status',''))
        if any(x in reason for x in ('用户不存在','令牌','无效','SPT','过期')):
            return f'服务拒绝（{code}），请重新复制当前 SPT 个人令牌'
        if any(x in reason for x in ('频率','上限','限流','次数')):
            return f'服务拒绝（{code}），请稍后再试或检查额度'
        return f'服务拒绝（{code}），请检查个人令牌与推送设置'
    if str(result.get('code'))!='1000':return rejection(result)
    targets=result.get('data')
    if not isinstance(targets,list) or len(targets)!=1 or not isinstance(targets[0],dict):
        return unknown
    target=targets[0]
    if str(target.get('code'))!='1000':return rejection(target)
    return '已受理' if result.get('success') is not False else unknown

def deliver(channel,key,title,body,url,mail=''):
    title=' '.join(title.split())[:60]
    try:
        if channel=='mail':
            host={'qq.com':'smtp.qq.com','163.com':'smtp.163.com','126.com':'smtp.126.com'}.get(mail.partition('@')[2])
            if not host or not re.fullmatch(r'[\w.+-]+@[\w.]+',mail): return '请填写 QQ、163 或 126 邮箱'
            msg=EmailMessage()
            msg['To']=msg['From']=mail
            msg['Subject']=title
            msg.set_content(body+'\n'+url)
            with smtplib.SMTP_SSL(host,465,timeout=10,context=ssl.create_default_context()) as server:
                server.login(mail,key)
                server.send_message(msg)
        elif channel=='wx':
            if not key.startswith('SPT_'): return '请使用 SPT 个人令牌'
            data=dict(content=body,summary=title,contentType=1,spt=key)
            if url: data['url']=url
            result=post('https://wxpusher.zjiecode.com/api/send/message/simple-push',data)
            return wx_status(result)
        elif channel=='sc':
            if not re.fullmatch(r'SCT[A-Za-z0-9_-]+',key): return '请使用 Turbo 的 SCT 密钥'
            result=post('https://sctapi.ftqq.com/'+key+'.send',dict(title=title,desp=body+('\n\n[查看商品]('+url+')' if url else ''),channel='9'))
            if result.get('code')!=0 or (isinstance(result.get('data'),dict) and result['data'].get('errno',0)!=0):
                return '服务拒绝，请检查密钥或额度'
        else: return '未配置'
        return '已受理'
    except (TimeoutError,socket.timeout): return '超时，结果未知'
    except error.HTTPError as e: return '临时拒绝' if e.code==503 else '请求失败 HTTP '+str(e.code)
    except smtplib.SMTPAuthenticationError: return '邮箱认证失败，请检查授权码'
    except (json.JSONDecodeError,UnicodeDecodeError,gzip.BadGzipFile):
        return '服务未返回有效 JSON，请检查代理或网络，结果未知'
    except ImportError:return '缺少运行模块，请重新解压完整程序包'
    except FileNotFoundError:return '缺少网络运行文件，请重新解压完整程序包，保留 _internal 目录'
    except Exception as exc:
        cause=exc.reason if isinstance(exc,error.URLError) else exc
        if isinstance(cause,ssl.SSLCertVerificationError):return '证书校验失败，请检查系统时间与网络代理'
        if isinstance(cause,ssl.SSLError):return 'TLS 安全连接失败，请检查网络或代理'
        if isinstance(cause,TimeoutError):return '连接超时，结果未知'
        if isinstance(cause,(socket.gaierror,ConnectionRefusedError)):return '连接失败'
        if isinstance(cause,(ConnectionError,http.client.HTTPException)):return '连接中断，结果未知'
        if isinstance(cause,OSError):return '网络错误（系统码 '+str(cause.winerror if hasattr(cause,'winerror') else cause.errno)+'），结果未知'
        return '推送处理失败（'+type(cause).__name__+'），结果未知'
