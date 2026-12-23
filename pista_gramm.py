from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn, json, os, time, re
from urllib.parse import urlparse

app = FastAPI()
DB = "data.json"
USERS, ROOMS, MSGS, DEL = {}, {}, {}, {}
SOCKETS = {}
os.environ.setdefault("PORT", "8000")

try:
    d = json.load(open(DB, encoding="utf-8"))
    USERS, ROOMS, MSGS, DEL = d.get("u",{}), d.get("r",{}), d.get("m",{}), d.get("d",{})
    for u in USERS.values(): u["online"] = False
except Exception: pass

if "global" not in ROOMS:
    ROOMS["global"] = {"id":"global","type":"group","name":"Общий чат — PiSTA","desc":"Главный чат","owner":"sys","priv":False,"pwd":"","members":[]}

def save():
    try: json.dump({"u":USERS,"r":ROOMS,"m":MSGS,"d":DEL}, open(DB,"w",encoding="utf-8"), ensure_ascii=False)
    except Exception: pass

def h(s): return hashlib.sha256(s.encode()).hexdigest()

URL_RE = re.compile(r'https?://[^\s<>"\']+', re.I)
SAFE = {"youtube.com","youtu.be","vk.com","github.com","wikipedia.org","google.com","yandex.ru","mail.ru","t.me","telegram.org","gosuslugi.ru","bandlab.com","stepik.org","habr.com","discord.com"}
BAD = ["bit.ly","tinyurl","goo.gl","free","bonus","crypto","wallet","login","verify","steamcommunity","nitro","robux","casino","bet","win","xn--"]
BAD_TLD = (".xyz",".top",".click",".buzz",".gq",".ml",".cf",".tk",".zip",".mov")

def check_url(url):
    p = urlparse(url); dom = (p.hostname or "").lower()
    if re.match(r'^\d+\.\d+\.\d+\.\d+$', dom): return {"url":url,"dom":dom,"s":"danger","r":"IP-адрес вместо сайта"}
    if p.scheme == "http": return {"url":url,"dom":dom,"s":"warn","r":"Нет HTTPS"}
    low = url.lower()
    for b in BAD:
        if b in low: return {"url":url,"dom":dom,"s":"danger","r":f"Подозрительно: {b}"}
    for t in BAD_TLD:
        if dom.endswith(t): return {"url":url,"dom":dom,"s":"danger","r":f"Плохой домен {t}"}
    if any(dom==x or dom.endswith("."+x) for x in SAFE): return {"url":url,"dom":dom,"s":"safe","r":"Известный безопасный сайт"}
    return {"url":url,"dom":dom,"s":"safe","r":"HTTPS, выглядит обычно"}

def links(t): return [check_url(u) for u in URL_RE.findall(t)]

async def send(uid, obj):
    for ws in list(SOCKETS.get(uid,set())):
        try: await ws.send_json(obj)
        except Exception: pass

async def bcast(obj, skip=None):
    for uid in list(SOCKETS):
        if uid != skip: await send(uid, obj)

async def bcast_users():
    await bcast({"t":"users","users":[{"uid":u["uid"],"name":u["name"],"bio":u.get("bio",""),"avatar":u.get("avatar",""),"online":u.get("online",False)} for u in USERS.values()]})

async def bcast_rooms():
    await bcast({"t":"rooms","rooms":[{"id":r["id"],"type":r["type"],"name":r["name"],"desc":r.get("desc",""),"owner":r.get("owner",""),"priv":r.get("priv",False),"cnt":len(r.get("members",[]))} for r in ROOMS.values()]})

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><rect width="200" height="200" fill="#000"/><g fill="none" stroke="#f00" stroke-width="12" stroke-linecap="round"><path d="M100 175V130M55 165Q100 145 145 165M100 130C100 95 48 100 36 42M100 130C100 95 68 98 62 36M100 130C100 95 85 92 82 34M100 130C100 95 115 92 118 34M100 130C100 95 132 98 138 36M100 130C100 95 152 100 164 42M55 118C35 112 22 92 20 68M145 118C165 112 178 92 180 68"/></g></svg>"""

HTML = r"""<!DOCTYPE html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="theme-color" content="#000"><title>PiSTA Gramm</title>
<link rel="manifest" href="/manifest.json"><link rel="icon" href="/icon.svg">
<style>
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
body{font-family:system-ui,sans-serif;background:#000;color:#fff;height:100dvh;display:flex;flex-direction:column;overflow:hidden}
#login{position:fixed;inset:0;background:#000;z-index:100;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px}
#login img{width:100px;height:100px}#login h1{color:#f00;font-size:30px;font-weight:900;margin:8px 0}
#login p{color:#999;font-size:13px;margin-bottom:16px}
input,button{font-family:inherit}
.inp{width:100%;padding:12px;border-radius:10px;border:2px solid #f00;background:#111;color:#fff;font-size:15px;outline:none;margin-bottom:8px}
.btn{width:100%;padding:13px;border:none;border-radius:10px;background:#f00;color:#fff;font-weight:800;font-size:15px;cursor:pointer;margin-bottom:8px}
.btn2{width:100%;padding:11px;border:2px solid #444;border-radius:10px;background:#141414;color:#fff;font-weight:700;cursor:pointer;margin-bottom:8px}
header{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-bottom:3px solid #f00;background:#000}
.brand{display:flex;align-items:center;gap:8px}.brand img{width:34px}.brand b{color:#f00;font-size:19px}
.me{display:flex;align-items:center;gap:8px;cursor:pointer}.me span{color:#f00;font-weight:700;font-size:13px;max-width:100px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.av{width:44px;height:44px;border-radius:50%;border:2px solid #f00;background:#fff;color:#000;font-weight:900;display:flex;align-items:center;justify-content:center;overflow:hidden;flex-shrink:0}
.av.sm{width:34px;height:34px;font-size:12px}.av img,.av svg{width:100%;height:100%;object-fit:cover}
main{flex:1;overflow-y:auto;padding-bottom:72px}.pad{padding:14px}
.row{display:flex;align-items:center;gap:12px;padding:11px 14px;border-bottom:1px solid #1c1c1c;cursor:pointer}
.row:active{background:#151515}.col{flex:1;min-width:0}.name{font-weight:800;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub{font-size:12px;color:#999;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mini{background:#1b1b1b;border:1px solid #444;color:#ddd;border-radius:8px;padding:5px 8px;font-size:12px;cursor:pointer}
.mini.r{border-color:#f00;color:#f66}
.tabs{display:flex;gap:16px;padding:10px 14px;border-bottom:1px solid #222;font-weight:700;font-size:13px;color:#888;overflow-x:auto}
.tabs b{color:#f00;border-bottom:3px solid #f00;padding-bottom:4px;cursor:pointer}
#chat{position:fixed;inset:0;background:#000;z-index:40;display:none;flex-direction:column}
.chead{display:flex;align-items:center;gap:8px;padding:10px;border-bottom:3px solid #f00}
.back{background:none;border:2px solid #f00;color:#f00;border-radius:8px;padding:5px 10px;font-weight:900;cursor:pointer}
#msgs{flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px}
.mw{display:flex;flex-direction:column;max-width:86%}.mw.mine{align-self:flex-end;align-items:flex-end}.mw.theirs{align-self:flex-start}
.au{font-size:11px;color:#f00;font-weight:700;margin:0 4px 2px}
.mb{padding:9px 12px;border-radius:14px;font-size:14px;white-space:pre-wrap;word-break:break-word}
.mine .mb{background:#f00;border-top-right-radius:4px}.theirs .mb{background:#181818;border:1px solid #333;border-top-left-radius:4px}
.mt{font-size:10px;color:#888;margin-top:2px;display:flex;gap:6px;align-items:center}.mine .mt{color:#fbb}
.lc{display:flex;gap:8px;align-items:center;margin-top:5px;padding:7px 9px;border-radius:9px;background:#111;border-left:4px solid #2ecc71;text-decoration:none;color:#fff;max-width:300px}
.lc.warn{border-left-color:#f1c40f}.lc.danger{border-left-color:#f00}
.lc div{min-width:0;flex:1}.lc b{font-size:12px;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lc small{font-size:10px;color:#aaa;display:block}.lc i{font-size:10px;font-weight:800;font-style:normal;padding:2px 5px;border-radius:5px;background:#222}
.ibar{display:flex;gap:8px;padding:10px;border-top:2px solid #f00;background:#0a0a0a}
.ibar input{flex:1;padding:11px 14px;border-radius:20px;border:1px solid #333;background:#141414;color:#fff;outline:none}
.ibar button{padding:0 16px;border:none;border-radius:20px;background:#f00;color:#fff;font-weight:900}
nav{position:fixed;left:0;right:0;bottom:0;height:62px;background:#0a0a0a;border-top:2px solid #f00;display:flex;z-index:30}
nav button{flex:1;background:none;border:none;color:#888;font-size:11px;font-weight:700;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px}
nav button.on{color:#f00}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:8px 0}
.ic{aspect-ratio:1;border-radius:50%;border:3px solid #333;background:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;overflow:hidden;cursor:pointer}
.ic.on{border-color:#f00;box-shadow:0 0 8px #f00}.ic svg,.ic img{width:100%;height:100%}
.mod{position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:80;display:none;align-items:center;justify-content:center;padding:16px}
.mbox{background:#111;border:2px solid #f00;border-radius:14px;padding:16px;width:100%;max-width:350px}
</style></head><body>
<div id="login"><img src="/icon.svg"><h1>PiSTA Gramm</h1><p>Введи имя и заходи</p>
<input class="inp" id="ln" maxlength="28" placeholder="Например: Андрей Николаев"><button class="btn" onclick="login()">Войти</button></div>

<header><div class="brand"><img src="/icon.svg"><b>PiSTA Gramm</b></div>
<div class="me" onclick="tab('prof')"><span id="hname">...</span><div class="av sm" id="hav"></div></div></header>

<main>
<div id="t-chats"><div class="tabs"><b>Чаты</b></div><div id="chats"></div></div>
<div id="t-chans" style="display:none"><div class="pad"><button class="btn" onclick="show('m-ch')">+ Создать канал</button><button class="btn2" onclick="show('m-join')">🔒 Войти в приватный канал</button></div><div id="chans"></div></div>
<div id="t-people" style="display:none"><div class="tabs"><b>Люди</b></div><div id="people"></div></div>
<div id="t-prof" style="display:none"><div class="pad">
<h3 style="color:#f00;margin-bottom:10px">Настройки</h3>
<input class="inp" id="pname" maxlength="28" placeholder="Имя"><input class="inp" id="pbio" maxlength="60" placeholder="О себе">
<button class="btn" onclick="saveProf()">Сохранить имя и био</button>
<button class="btn2" onclick="setAv('')">Без иконки (буквы из имени: АН)</button>
<button class="btn2" onclick="document.getElementById('f').click()">Загрузить своё фото</button>
<input type="file" id="f" accept="image/*" style="display:none" onchange="upAv(event)">
<div style="color:#999;font-size:12px;margin-top:8px">Или выбери иконку:</div><div class="grid" id="pres"></div>
<button class="btn2" onclick="install()">📲 Установить на Android</button>
</div></div>
</main>

<nav><button class="on" id="n-chats" onclick="tab('chats')">💬<span>Чаты</span></button>
<button id="n-chans" onclick="tab('chans')">📢<span>Каналы</span></button>
<button id="n-people" onclick="tab('people')">👥<span>Люди</span></button>
<button id="n-prof" onclick="tab('prof')">⚙️<span>Профиль</span></button></nav>

<div id="chat"><div class="chead"><button class="back" onclick="closeChat()">←</button><div class="av sm" id="cav"></div><div class="col name" id="ctitle"></div><button class="mini r" onclick="delCur()">🗑</button></div>
<div id="msgs"></div><div class="ibar"><input id="mi" placeholder="Сообщение..." autocomplete="off"><button onclick="send()">➤</button></div></div>

<div class="mod" id="m-ch"><div class="mbox"><h3 style="color:#f00;margin-bottom:8px">Новый канал</h3>
<input class="inp" id="cn" placeholder="Название"><input class="inp" id="cd" placeholder="Описание">
<label style="font-size:13px;color:#aaa"><input type="checkbox" id="cp"> Приватный (по паролю)</label>
<input class="inp" id="cpw" type="password" placeholder="Пароль (если приватный)" style="margin-top:8px">
<button class="btn" onclick="createCh()">Создать</button><button class="btn2" onclick="hideAll()">Отмена</button></div></div>

<div class="mod" id="m-join"><div class="mbox"><h3 style="color:#f00;margin-bottom:8px">Приватный канал</h3>
<input class="inp" id="jn" placeholder="Название канала"><input class="inp" id="jpw" type="password" placeholder="Пароль">
<button class="btn" onclick="joinCh()">Войти</button><button class="btn2" onclick="hideAll()">Отмена</button></div></div>

<script>
const uid=localStorage.getItem('pu')||('u_'+Math.random().toString(36).slice(2,9));localStorage.setItem('pu',uid);
let me={uid,name:'',bio:'',avatar:'',blocked:[]},users={},rooms={},ws=null,cur='global',msgs=[],dlg=null;
const PRES=['<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><path d="M50 85V60M50 60C35 45 20 45 16 20M50 60C40 42 32 40 30 18M50 60V18M50 60C60 42 68 40 70 18M50 60C65 45 80 45 84 20" stroke="#f00" stroke-width="7" fill="none" stroke-linecap="round"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/><text x="50" y="72" font-size="60" text-anchor="middle" fill="#000">A</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/><text x="50" y="72" font-size="60" text-anchor="middle">✳</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/><circle cx="50" cy="50" r="25" fill="none" stroke="#000" stroke-width="6"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#fff"/><circle cx="50" cy="45" r="20" fill="#ff1493"/><rect x="40" y="62" width="20" height="25" rx="8" fill="#ff1493"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#111"/><polygon points="50,15 62,42 90,42 66,58 75,86 50,68 25,86 34,58 10,42 38,42" fill="#f00"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><circle cx="50" cy="50" r="35" fill="#f00"/><circle cx="50" cy="50" r="15" fill="#000"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#1a0033"/><path d="M30 30L50 18L70 30V60L50 82L30 60Z" fill="#f0c"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#001a1a"/><circle cx="50" cy="50" r="28" fill="#0fc"/></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#220000"/><text x="50" y="70" font-size="50" text-anchor="middle">👹</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#002200"/><text x="50" y="70" font-size="50" text-anchor="middle">👽</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><text x="50" y="70" font-size="50" text-anchor="middle">🔥</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><text x="50" y="70" font-size="50" text-anchor="middle">💀</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><text x="50" y="70" font-size="50" text-anchor="middle">😈</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><text x="50" y="70" font-size="50" text-anchor="middle">🐱</text></svg>','<svg viewBox="0 0 100 100"><rect width="100" height="100" fill="#000"/><text x="50" y="70" font-size="50" text-anchor="middle">⚡</text></svg>'];
function ini(n){let p=(n||'').trim().split(/\s+/).filter(Boolean);if(!p.length)return'?';return p.length==1?p[0].slice(0,2).toUpperCase():(p[0][0]+p[1][0]).toUpperCase()}
function avH(u){let a=(u&&u.avatar)||'';if(a.startsWith('p:'))return'<div class="av">'+PRES[+a.slice(2)]+'</div>';if(a.startsWith('data:')||a.startsWith('http'))return'<div class="av"><img src="'+a+'"></div>';return'<div class="av">'+ini(u?u.name:'?')+'</div>'}
function avInto(el,u){let a=(u&&u.avatar)||'';if(a.startsWith('p:'))el.innerHTML=PRES[+a.slice(2)]||ini(u.name);else if(a.startsWith('data:')||a.startsWith('http'))el.innerHTML='<img src="'+a+'">';else el.textContent=ini(u?u.name:'?')}
function esc(s){return(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}
function tm(){let d=new Date();return d.getHours().toString().padStart(2,'0')+':'+d.getMinutes().toString().padStart(2,'0')}
function upH(){document.getElementById('hname').textContent=me.name||'Я';avInto(document.getElementById('hav'),me)}
function tab(t){['chats','chans','people','prof'].forEach(x=>{document.getElementById('t-'+x).style.display=x==t?'block':'none';document.getElementById('n-'+x).classList.toggle('on',x==t)});if(t=='prof'){document.getElementById('pname').value=me.name;document.getElementById('pbio').value=me.bio||'';drawPres()}if(t=='chans')drawChans();if(t=='people')drawPeople()}
function drawPres(){let g=document.getElementById('pres');g.innerHTML='';PRES.forEach((s,i)=>{let b=document.createElement('div');b.className='ic'+(me.avatar=='p:'+i?' on':'');b.innerHTML=s;b.onclick=()=>{me.avatar='p:'+i;sendProf();drawPres();upH()};g.appendChild(b)})}
function setAv(v){me.avatar=v;sendProf();drawPres();upH()}
function upAv(e){let f=e.target.files[0];if(!f)return;let r=new FileReader();r.onload=ev=>{let im=new Image;im.onload=()=>{let c=document.createElement('canvas');c.width=c.height=128;let x=c.getContext('2d'),s=Math.min(im.width,im.height);x.drawImage(im,(im.width-s)/2,(im.height-s)/2,s,s,0,0,128,128);me.avatar=c.toDataURL('image/jpeg',.8);sendProf();drawPres();upH()};im.src=ev.target.result};r.readAsDataURL(f)}
function saveProf(){me.name=document.getElementById('pname').value.trim()||me.name;me.bio=document.getElementById('pbio').value.trim();sendProf();upH();alert('Сохранено!')}
function sendProf(){if(ws&&ws.readyState==1)ws.send(JSON.stringify({t:'prof',name:me.name,bio:me.bio,avatar:me.avatar,blocked:me.blocked}))}

function drawChats(){let el=document.getElementById('chats');el.innerHTML='';let del=dlg?dlg.del:[];let arr=Object.values(rooms).filter(r=>!del.includes(r.id)&&(r.id=='global'||r.type=='dm'&&r.id.includes(uid)||r.owner==uid||!r.priv||users[r.id]));if(!arr.length){el.innerHTML='<div class="pad" style="color:#777">Пусто</div>';return}
arr.forEach(r=>{let d=document.createElement('div');d.className='row';let t=r.name,s=r.desc||(r.type=='dm'?'Личный чат':'Канал'),a={name:r.name,avatar:''};if(r.id.startsWith('dm:')){let o=r.id.replace('dm:','').split(':').find(x=>x!=uid)||'';a=users[o]||a;t=a.name;s=(me.blocked||[]).includes(o)?'🚫 Заблокирован':(a.online?'в сети':'не в сети')}
d.innerHTML=avH(a)+'<div class="col"><div class="name">'+esc(t)+'</div><div class="sub">'+esc(s)+'</div></div><button class="mini r" onclick="event.stopPropagation();delChat(\''+r.id+'\')">🗑</button>';d.onclick=()=>openChat(r.id);el.appendChild(d)})}
function drawPeople(){let el=document.getElementById('people');el.innerHTML='';let arr=Object.values(users).filter(u=>u.uid!=uid);if(!arr.length){el.innerHTML='<div class="pad" style="color:#777">Пока никого</div>';return}
arr.forEach(u=>{let b=(me.blocked||[]).includes(u.uid),d=document.createElement('div');d.className='row';d.innerHTML=avH(u)+'<div class="col"><div class="name">'+esc(u.name)+'</div><div class="sub">'+(u.online?'🟢 в сети':'⚪ не в сети')+(u.bio?' • '+esc(u.bio):'')+'</div></div><button class="mini '+(b?'':'r')+'" onclick="event.stopPropagation();block(\''+u.uid+'\','+(!b)+')">'+(b?'Разблок.':'🚫')+'</button>';d.onclick=()=>{if(b)return alert('Заблокирован');openChat('dm:'+[uid,u.uid].sort().join(':'))};el.appendChild(d)})}
function block(id,on){if(on){if(!me.blocked.includes(id))me.blocked.push(id)}else me.blocked=me.blocked.filter(x=>x!=id);sendProf();drawPeople()}
function drawChans(){let el=document.getElementById('chans');el.innerHTML='';let arr=Object.values(rooms).filter(r=>r.type=='channel');if(!arr.length){el.innerHTML='<div class="pad" style="color:#777">Каналов пока нет</div>';return}
arr.forEach(r=>{let d=document.createElement('div');d.className='row';d.innerHTML='<div class="col"><div class="name">'+esc(r.name)+(r.priv?' 🔒':' 🌐')+'</div><div class="sub">'+esc(r.desc||'')+' • участников: '+(r.cnt||1)+'</div></div><button class="mini" onclick="openChat(\''+r.id+'\')">Открыть</button>';el.appendChild(d)})}
function show(id){document.getElementById(id).style.display='flex'}function hideAll(){document.querySelectorAll('.mod').forEach(m=>m.style.display='none')}
function createCh(){ws.send(JSON.stringify({t:'mkch',name:document.getElementById('cn').value,desc:document.getElementById('cd').value,priv:document.getElementById('cp').checked,pwd:document.getElementById('cpw').value}));hideAll()}
function joinCh(){ws.send(JSON.stringify({t:'joinch',name:document.getElementById('jn').value,pwd:document.getElementById('jpw').value}));hideAll()}
function delChat(id){ws.send(JSON.stringify({t:'delchat',room:id}));closeChat()}
function delCur(){if(confirm('Удалить чат?'))delChat(cur)}

function openChat(id){cur=id;let r=rooms[id]||{name:'Чат',avatar:''};let a={name:r.name,avatar:''};if(id.startsWith('dm:')){let o=id.replace('dm:','').split(':').find(x=>x!=uid)||'';a=users[o]||a}r=a;document.getElementById('ctitle').textContent=a.name;avInto(document.getElementById('cav'),a);document.getElementById('msgs').innerHTML='';document.getElementById('chat').style.display='flex';if(ws)ws.send(JSON.stringify({t:'hist',room:id}));document.getElementById('mi').focus()}
function closeChat(){document.getElementById('chat').style.display='none'}
function linkCard(l){let lbl=l.s=='safe'?'Безопасно':l.s=='warn'?'Осторожно':'Опасно';return'<a class="lc '+l.s+'" href="'+esc(l.url)+'" target="_blank" rel="noopener" onclick="return chk(\''+l.s+'\')"><div><b>'+esc(l.dom||l.url)+'</b><small>'+esc(l.r)+'</small></div><i>'+lbl+'</i></a>'}
function chk(s){if(s=='danger')return confirm('⚠️ Ссылка опасная! Всё равно открыть?');if(s=='warn')return confirm('Ссылка подозрительная. Открыть?');return true}
function drawMsgs(){let b=document.getElementById('msgs');b.innerHTML='';msgs.forEach(m=>{let mine=m.u==uid,w=document.createElement('div');w.className='mw '+(mine?'mine':'theirs');w.innerHTML=(!mine?'<div class="au">'+esc(m.n)+'</div>':'')+'<div class="mb">'+esc(m.t)+'</div>'+(m.l&&m.l.length?m.l.map(linkCard).join(''):'')+'<div class="mt">'+m.tm+' <button class="mini" onclick="delMsg(\''+m.id+'\')">🗑</button></div>';b.appendChild(w)});b.scrollTop=b.scrollHeight}
function delMsg(id){ws.send(JSON.stringify({t:'delmsg',room:cur,id:id}))}
function send(){let i=document.getElementById('mi'),t=i.value.trim();if(!t||!ws||ws.readyState!=1)return;ws.send(JSON.stringify({t:'msg',room:cur,text:t,tm:tm()}));i.value='';i.focus()}
document.getElementById('mi').addEventListener('keydown',e=>{if(e.key=='Enter')send()});

function login(){let n=document.getElementById('ln').value.trim();if(!n)return alert('Введи имя');me.name=n;localStorage.setItem('pn',n);document.getElementById('login').style.display='none';upH();conn()}
function conn(){let p=location.protocol=='https:'?'wss':'ws';ws=new WebSocket(p+'://'+location.host+'/ws/'+uid);ws.onopen=()=>{sendProf();if(document.getElementById('chat').style.display=='flex')ws.send(JSON.stringify({t:'hist',room:cur}))};ws.onclose=()=>setTimeout(conn,1500);ws.onmessage=e=>{let d=JSON.parse(e.data);if(d.t=='users'){users={};d.users.forEach(u=>users[u.uid]=u);drawPeople();drawChats()}else if(d.t=='rooms'){rooms={};d.rooms.forEach(r=>rooms[r.id]=r);drawChats();drawChans()}else if(d.t=='prof'){me=Object.assign(me,d);upH()}else if(d.t=='dlg'){dlg=d;drawChats()}else if(d.t=='hist'&&d.room==cur){msgs=d.messages;drawMsgs()}else if(d.t=='msg'&&d.room==cur){msgs.push(d.message);drawMsgs()}else if(d.t=='err'){alert(d.text)}}}
let saved=localStorage.getItem('pn');if(saved){document.getElementById('ln').value=saved;document.getElementById('login').style.display='none';me.name=saved;upH();conn()}
let inst=null;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();inst=e});function install(){if(inst)inst.prompt();else alert('В Chrome: меню ⋮ → Установить приложение')}
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
</script></body></html>"""

MANIFEST = {"name":"PiSTA Gramm","short_name":"PiSTA","start_url":"/","display":"standalone","background_color":"#000","theme_color":"#000","icons":[{"src":"/icon.svg","sizes":"any","type":"image/svg+xml"}]}
SW = "self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('activate',e=>self.clients.claim());"

@app.get("/")
async def root(): return HTMLResponse(HTML)
@app.get("/manifest.json")
async def man(): return JSONResponse(MANIFEST)
@app.get("/sw.js")
async def sw(): return HTMLResponse(SW, media_type="application/javascript")
@app.get("/icon.svg")
async def ico(): return HTMLResponse(LOGO, media_type="image/svg+xml")

@app.websocket("/ws/{uid}")
async def ws_ep(ws: WebSocket, uid: str):
    await ws.accept(); SOCKETS.setdefault(uid,set()).add(ws)
    if uid not in USERS: USERS[uid] = {"uid":uid,"name":"Пользователь","bio":"","avatar":"","online":True,"blocked":[]}
    USERS[uid]["online"] = True
    u = USERS[uid]
    await ws.send_json({"t":"prof","name":u["name"],"bio":u.get("bio",""),"avatar":u.get("avatar",""),"blocked":u.get("blocked",[])})
    await ws.send_json({"t":"dlg","del":DEL.get(uid,[])})
    await bcast_users(); await bcast_rooms()
    try:
        while True:
            d = await ws.receive_json(); t = d.get("t")
            if t == "prof":
                USERS[uid]["name"] = str(d.get("name","")).strip()[:28] or "Пользователь"
                USERS[uid]["bio"] = str(d.get("bio",""))[:60]
                av = str(d.get("avatar","")); USERS[uid]["avatar"] = av if len(av) <= 150000 else ""
                bl = d.get("blocked",[]); USERS[uid]["blocked"] = bl if isinstance(bl,list) else []
                save(); await ws.send_json({"t":"prof","name":USERS[uid]["name"],"bio":USERS[uid]["bio"],"avatar":USERS[uid]["avatar"],"blocked":USERS[uid]["blocked"]}); await bcast_users()
            elif t == "msg":
                room = str(d.get("room","global")); text = str(d.get("text","")).strip()
                if not text or room not in ROOMS: continue
                if room.startswith("dm:"):
                    o = [x for x in room.replace("dm:","").split(":") if x != uid]
                    if o and (uid in USERS.get(o[0],{}).get("blocked",[]) or o[0] in USERS[uid].get("blocked",[])):
                        await ws.send_json({"t":"err","text":"Пользователь заблокирован"}); continue
                m = {"id":str(time.time())+uid[-3:],"u":uid,"n":USERS[uid]["name"],"t":text[:2000],"tm":str(d.get("tm",""))[:8],"l":links(text)}
                MSGS.setdefault(room,[]).append(m); MSGS[room] = MSGS[room][-300:]; save()
                await bcast({"t":"msg","room":room,"message":m})
            elif t == "hist":
                room = str(d.get("room","global")); await ws.send_json({"t":"hist","room":room,"messages":MSGS.get(room,[])[-150:]})
            elif t == "delmsg":
                room = str(d.get("room","global")); mid = str(d.get("id",""))
                MSGS[room] = [m for m in MSGS.get(room,[]) if m["id"] != mid]; save()
                await bcast({"t":"hist","room":room,"messages":MSGS.get(room,[])[-150:]})
            elif t == "mkch":
                name = str(d.get("name","")).strip()[:40]; pwd = str(d.get("pwd",""))
                if not name: continue
                cid = "ch_" + str(int(time.time()*1000))
                ROOMS[cid] = {"id":cid,"type":"channel","name":name,"desc":str(d.get("desc",""))[:60],"owner":uid,"priv":bool(d.get("priv")),"pwd":h(pwd) if d.get("priv") else "","members":[uid]}
                save(); await bcast_rooms()
            elif t == "joinch":
                name = str(d.get("name","")).strip().lower(); pwd = str(d.get("pwd",""))
                f = next((r for r in ROOMS.values() if r["type"]=="channel" and r["name"].lower()==name), None)
                if not f: await ws.send_json({"t":"err","text":"Канал не найден"}); continue
                if f.get("priv") and f.get("pwd") != h(pwd): await ws.send_json({"t":"err","text":"Неверный пароль"}); continue
                if uid not in f["members"]: f["members"].append(uid)
                save(); await bcast_rooms()
            elif t == "delchat":
                rid = str(d.get("room","")); lst = DEL.setdefault(uid,[])
                if rid not in lst: lst.append(rid)
                save(); await ws.send_json({"t":"dlg","del":lst})
    except WebSocketDisconnect:
        SOCKETS.get(uid,set()).discard(ws)
        if not SOCKETS.get(uid):
            SOCKETS.pop(uid,None)
            if uid in USERS: USERS[uid]["online"] = False; save()
            await bcast_users()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT","8000")))
