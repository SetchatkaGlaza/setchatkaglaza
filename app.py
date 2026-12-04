#!/usr/bin/env python3
"""Сервер сайта SetchatkaGlaza: отдаёт сайт и принимает заявки.

Без сторонних библиотек (только стандартный Python 3.10+).

Переменные окружения (задаются в Amvera → «Переменные»):
  TG_BOT_TOKEN  — токен бота от @BotFather (добавлять как «Секрет»)
  TG_CHAT_ID    — куда присылать заявки (бот подскажет номер по команде /id)
  PORT          — порт (по умолчанию 80)
  DATA_DIR      — папка для копии заявок (по умолчанию /data, если доступна)
  DEMO=1        — режим проверки без бота: заявки только печатаются в лог
  SITE_URL      — адрес сайта для ссылок на заявки (по умолчанию https://setchatkaglaza.site)

Что умеет бот:
  • о заявке с сайта бот присылает только уведомление БЕЗ персональных данных
    и кнопку «Открыть заявку»: сама заявка хранится на сервере в России и
    открывается на сайте по секретной ссылке (/l/<код>);
  • клиенту, который пишет боту, бот отвечает кнопками «Оставить заявку на сайте»
    и «Написать Валерию» (пересылка сообщений выключена, см. BOT_RELAY);
  • /id — показывает номер чата (нужен для TG_CHAT_ID).
"""
import gzip
import html
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOKEN = os.environ.get('TG_BOT_TOKEN', '').strip()
CHAT_ID = os.environ.get('TG_CHAT_ID', '').strip()
PORT = int(os.environ.get('PORT', '80'))
DEMO = os.environ.get('DEMO', '') == '1'
# Пересылка сообщений из бота Валерию. Выключена по умолчанию: так персональные данные
# клиентов не передаются сервером в Telegram (иностранный сервис). Включить: BOT_RELAY=1
RELAY = os.environ.get('BOT_RELAY', '') == '1'
SITE_URL = os.environ.get('SITE_URL', 'https://setchatkaglaza.site').rstrip('/')


def _data_dir():
    for p in (os.environ.get('DATA_DIR'), '/data', str(ROOT / '.data')):
        if not p:
            continue
        try:
            Path(p).mkdir(parents=True, exist_ok=True)
            t = Path(p) / '.w'
            t.write_text('1'); t.unlink()
            return Path(p)
        except Exception:
            continue
    return None


DATA = _data_dir()
LOCK = threading.Lock()


def msk(fmt):
    return time.strftime(fmt, time.gmtime(time.time() + 3 * 3600))


def log(*a):
    print(msk('%Y-%m-%d %H:%M:%S'), *a, flush=True)


# ------------------------------------------------------------------ Telegram
def tg(method, **params):
    if not TOKEN:
        return None
    data = json.dumps(params).encode()
    req = urllib.request.Request(f'https://api.telegram.org/bot{TOKEN}/{method}', data=data,
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=params.get('timeout', 0) + 15) as r:
            res = json.loads(r.read().decode())
            return res.get('result') if res.get('ok') else None
    except Exception as e:
        if method != 'getUpdates':
            log('tg error', method, type(e).__name__)
        return None


# связь «сообщение у Валерия → чат клиента», чтобы ответы доходили клиенту
MAP_FILE = DATA / 'replies.json' if DATA else None
REPLY_MAP = {}
if MAP_FILE and MAP_FILE.exists() and not RELAY:
    try:
        MAP_FILE.unlink()  # пересылка выключена: старые номера чатов больше не нужны, удаляем
    except Exception:
        pass
if MAP_FILE and MAP_FILE.exists():
    try:
        REPLY_MAP = json.loads(MAP_FILE.read_text())
    except Exception:
        REPLY_MAP = {}


def remember(owner_msg_id, client_chat):
    with LOCK:
        REPLY_MAP[str(owner_msg_id)] = client_chat
        if len(REPLY_MAP) > 3000:
            for k in list(REPLY_MAP)[:1000]:
                REPLY_MAP.pop(k, None)
        if MAP_FILE:
            try:
                MAP_FILE.write_text(json.dumps(REPLY_MAP))
            except Exception:
                pass


def who(u):
    name = ' '.join(x for x in (u.get('first_name'), u.get('last_name')) if x) or 'Без имени'
    s = html.escape(name)
    if u.get('username'):
        s += f' (@{html.escape(u["username"])})'
    return s


WELCOME = ('Здравствуйте! 👋\n\nЭто бот <b>Валерия Корепина</b> (SetchatkaGlaza): сайты, интернет-магазины и Telegram-боты.\n\n'
           'Напишите прямо сюда, что хотите сделать: сообщение сразу придёт Валерию, и он ответит вам лично. '
           'Обычно в течение часа.')


WELCOME_SAFE = ('Здравствуйте! 👋\n\nЭто бот <b>Валерия Корепина</b> (SetchatkaGlaza): сайты, интернет-магазины и Telegram-боты.\n\n'
                'Чтобы обсудить проект, оставьте заявку на сайте или напишите Валерию лично. Обычно он отвечает в течение часа.')
SAFE_KB = {'inline_keyboard': [[{'text': '📝 Оставить заявку на сайте', 'url': f'{SITE_URL}/#contact'}],
                               [{'text': '✈️ Написать Валерию', 'url': 'https://t.me/Setchatka_Glaza'}]]}


def handle_update(up):
    m = up.get('message')
    if not m or 'chat' not in m:
        return
    chat = m['chat']['id']
    text = (m.get('text') or '').strip()
    is_owner = CHAT_ID and str(chat) == CHAT_ID

    if text.startswith('/id'):
        tg('sendMessage', chat_id=chat, text=f'Номер этого чата: <code>{chat}</code>', parse_mode='HTML')
        return

    if is_owner:
        rep = m.get('reply_to_message')
        if rep and str(rep.get('message_id')) in REPLY_MAP:
            target = REPLY_MAP[str(rep['message_id'])]
            ok = tg('copyMessage', chat_id=target, from_chat_id=chat, message_id=m['message_id'])
            tg('sendMessage', chat_id=chat, reply_to_message_id=m['message_id'],
               text='✅ Отправил клиенту' if ok else '⚠️ Не получилось отправить: клиент мог остановить бота')
        elif text.startswith('/start'):
            tg('sendMessage', chat_id=chat, parse_mode='HTML',
               text='Бот работает ✅\nСюда приходят уведомления о заявках с сайта (без личных данных).\n'
                    'Нажмите «Открыть заявку», чтобы увидеть имя и контакт.')
        return

    if not RELAY:
        tg('sendMessage', chat_id=chat, text=WELCOME_SAFE, parse_mode='HTML', reply_markup=SAFE_KB)
        return
    if text.startswith('/start'):
        tg('sendMessage', chat_id=chat, text=WELCOME, parse_mode='HTML')
        return
    if not CHAT_ID:
        return
    head = f'💬 <b>Сообщение боту</b> от {who(m.get("from", {}))}'
    if text:
        u = m.get('from', {})
        kb = {'inline_keyboard': [[{'text': '👤 Открыть профиль', 'url': f'https://t.me/{u["username"]}' if u.get('username') else f'tg://user?id={u.get("id", chat)}'}]]}
        sent = tg('sendMessage', chat_id=CHAT_ID, parse_mode='HTML', reply_markup=kb,
                  text=f'{head}\n\n{html.escape(text)[:3500]}\n\n<i>Ответьте на это сообщение, и бот передаст ответ.</i>')
    else:
        tg('sendMessage', chat_id=CHAT_ID, text=head, parse_mode='HTML')
        sent = tg('copyMessage', chat_id=CHAT_ID, from_chat_id=chat, message_id=m['message_id'])
    if sent:
        remember(sent['message_id'], chat)
        tg('sendMessage', chat_id=chat, text='Передал Валерию ✅ Он ответит здесь же, обычно в течение часа.')


def poll():
    tg('deleteWebhook')
    off = 0
    while True:
        ups = tg('getUpdates', offset=off, timeout=50, allowed_updates=['message'])
        if ups is None:
            time.sleep(5)
            continue
        for up in ups:
            off = up['update_id'] + 1
            try:
                handle_update(up)
            except Exception as e:
                log('update error', type(e).__name__, e)


# ------------------------------------------------------------------ заявки с сайта
RATE = {}
FIELDS = {'name': 80, 'contact': 120, 'type': 60, 'budget': 40, 'about': 2000, 'page': 200}


def lead_notice(d):
    """Сообщение в Telegram без персональных данных: только номер и время."""
    rows = [f'🔥 <b>Новая заявка №{d["n"]} с сайта</b>', '',
             f'<i>{msk("%d.%m.%Y %H:%M")} (МСК)</i>',
             '<i>Имя и контакты открываются по кнопке ниже: они хранятся на сервере в России.</i>']
    return '\n'.join(rows)


def contact_links(c):
    """Кнопки для страницы заявки: Telegram / WhatsApp / звонок / почта."""
    c = c.strip()
    m = re.fullmatch(r'(?:https?://)?(?:t\.me/|@)([A-Za-z0-9_]{4,32})', c)
    if m:
        return [('✈️ Написать в Telegram', f'https://t.me/{m.group(1)}')]
    if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', c):
        return [('✉️ Написать на почту', f'mailto:{c}')]
    digits = re.sub(r'\D', '', c)
    if 10 <= len(digits) <= 15:
        if len(digits) == 11 and digits[0] == '8':
            digits = '7' + digits[1:]
        elif len(digits) == 10 and digits[0] == '9':
            digits = '7' + digits
        return [('📞 Позвонить', f'tel:+{digits}'), ('💬 WhatsApp', f'https://wa.me/{digits}'),
                ('✈️ Telegram по номеру', f'https://t.me/+{digits}')]
    return []


def read_leads():
    if not DATA or not (DATA / 'leads.jsonl').is_file():
        return []
    out = []
    with open(DATA / 'leads.jsonl', encoding='utf-8') as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


KEEP_DAYS = 365  # срок хранения заявок, как в политике конфиденциальности


def purge_old():
    """Удаляет заявки старше KEEP_DAYS дней."""
    if not DATA or not (DATA / 'leads.jsonl').is_file():
        return
    edge = msk_days_ago(KEEP_DAYS)
    with LOCK:
        leads = read_leads()
        keep = [x for x in leads if x.get('at', '9') >= edge]
        if len(keep) != len(leads):
            tmp = DATA / 'leads.jsonl.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                for x in keep:
                    f.write(json.dumps(x, ensure_ascii=False) + '\n')
            tmp.replace(DATA / 'leads.jsonl')
            log('удалено старых заявок:', len(leads) - len(keep))


def msk_days_ago(days):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time() + 3 * 3600 - days * 86400))


def save_lead(d):
    """Записывает заявку на сервер (Amvera, Россия). Возвращает True, если записано."""
    if not DATA:
        return False
    try:
        with LOCK:
            leads = read_leads()
            d['n'] = max([int(x.get('n') or 0) for x in leads] + [len(leads)]) + 1
            with open(DATA / 'leads.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(d, ensure_ascii=False) + '\n')
        return True
    except Exception as e:
        log('save error', e)
        return False


def delete_lead(key):
    with LOCK:
        leads = read_leads()
        keep = [x for x in leads if x.get('key') != key]
        if len(keep) == len(leads):
            return False
        tmp = DATA / 'leads.jsonl.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            for x in keep:
                f.write(json.dumps(x, ensure_ascii=False) + '\n')
        tmp.replace(DATA / 'leads.jsonl')
        return True


PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{title}</title><style>
body{{margin:0;background:#07060d;color:#e9e6f5;font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:560px;margin:0 auto;padding:28px 18px 60px}}h1{{font-size:24px;margin:0 0 4px}}
.d{{color:#8d86a5;font-size:14px;margin-bottom:22px}}.c{{background:#12101f;border:1px solid #262338;border-radius:16px;padding:6px 18px;margin-bottom:18px}}
.r{{padding:12px 0;border-bottom:1px solid #1f1c30}}.r:last-child{{border:0}}.k{{color:#8d86a5;font-size:13px}}.v{{font-size:17px;white-space:pre-wrap;word-break:break-word}}
.b{{display:block;text-align:center;padding:14px;border-radius:12px;background:#8b5cf6;color:#fff;text-decoration:none;font-weight:700;margin:10px 0}}
.b.s{{background:#1d1a2e}}button.del{{width:100%;margin-top:26px;padding:12px;border-radius:12px;border:1px solid #4c1d2b;background:none;color:#fb7185;font:inherit;cursor:pointer}}
</style></head><body><main>{body}</main></body></html>"""


def lead_page(d):
    e = lambda k: html.escape(str(d.get(k, '')))
    rows = []
    for k, label in (('name', 'Имя'), ('contact', 'Связь'), ('type', 'Что нужно'), ('budget', 'Бюджет'), ('about', 'О задаче')):
        if d.get(k):
            rows.append(f'<div class="r"><div class="k">{label}</div><div class="v">{e(k)}</div></div>')
    btns = ''.join(f'<a class="b{" s" if i else ""}" href="{html.escape(u)}" target="_blank" rel="noopener noreferrer">{t}</a>'
                   for i, (t, u) in enumerate(contact_links(d.get('contact', ''))))
    body = (f'<h1>Заявка №{e("n")}</h1><div class="d">{e("at")} (МСК)</div>'
            f'<div class="c">{"".join(rows)}</div>{btns}'
            f'<form method="post" action="/l/{e("key")}/del" onsubmit="return confirm(\'Удалить заявку навсегда?\')">'
            '<button class="del" type="submit">🗑 Удалить заявку</button></form>')
    return PAGE.format(title=f'Заявка №{e("n")}', body=body)


def valid_contact(v):
    """Телефон, ник Telegram (с @ или t.me/) или почта. Иначе — пустая строка."""
    v = v.strip()
    m = re.fullmatch(r'(?:@|(?:https?://)?t\.me/)([A-Za-z][A-Za-z0-9_]{4,31})', v, re.I)
    if m:
        return '@' + m.group(1)
    if re.fullmatch(r'[^\s@]+@[^\s@]+\.[A-Za-zА-Яа-я]{2,}', v):
        return v
    if re.fullmatch(r'[\d\s()+\-.]+', v):
        d = re.sub(r'\D', '', v)
        ru = (len(d) == 11 and d[0] in '78' and d[1] == '9') or (len(d) == 10 and d[0] == '9')
        intl = v.startswith('+') and 10 <= len(d) <= 15
        if (ru or intl) and len(set(d[1:])) > 2 and '1234567890' not in d and '0123456789' not in d:
            return v
    return ''


def process_lead(raw, ip):
    try:
        d = json.loads(raw.decode('utf-8'))
        assert isinstance(d, dict)
    except Exception:
        return 400, {'ok': False, 'error': 'bad_json'}
    if d.get('website'):  # ловушка для спам-ботов
        return 200, {'ok': True}
    if float(d.get('t') or 0) < 2.5:  # форму заполнили слишком быстро — робот
        return 200, {'ok': True}
    clean = {k: str(d.get(k) or '').strip()[:n] for k, n in FIELDS.items()}
    vc = valid_contact(clean['contact'])
    if not vc:
        return 422, {'ok': False, 'error': 'contact'}
    clean['contact'] = vc
    now = time.time()
    hits = [t for t in RATE.get(ip, []) if now - t < 600]
    if len(hits) >= 5:
        return 429, {'ok': False, 'error': 'rate'}
    RATE[ip] = hits + [now]
    clean['at'] = msk('%Y-%m-%d %H:%M:%S')
    clean['key'] = secrets.token_urlsafe(18)
    purge_old()
    saved = save_lead(clean)
    if DEMO and not TOKEN:
        log('DEMO lead:', json.dumps(clean, ensure_ascii=False))
        return 200, {'ok': True, 'demo': True}
    if not (TOKEN and CHAT_ID):
        return 503, {'ok': False, 'error': 'not_configured'}
    if not saved:
        # без записи в российскую базу заявку не принимаем и в Telegram ничего не шлём
        return 503, {'ok': False, 'error': 'storage'}
    kb = {'inline_keyboard': [[{'text': '📂 Открыть заявку', 'url': f'{SITE_URL}/l/{clean["key"]}'}]]}
    sent = tg('sendMessage', chat_id=CHAT_ID, text=lead_notice(clean), parse_mode='HTML',
              disable_web_page_preview=True, reply_markup=kb)
    if not sent:
        return 502, {'ok': False, 'error': 'telegram'}
    return 200, {'ok': True}


# ------------------------------------------------------------------ раздача сайта
ALLOWED = {'.html', '.css', '.js', '.webp', '.jpg', '.jpeg', '.png', '.svg', '.ico', '.mp4', '.webm',
           '.woff2', '.woff', '.webmanifest', '.txt', '.xml', '.json'}
BLOCKED = {'requirements.txt', 'amvera.yml', 'app.py'}
COMPRESS = {'.html', '.css', '.js', '.svg', '.json', '.webmanifest', '.xml', '.txt'}
mimetypes.add_type('application/manifest+json', '.webmanifest')
mimetypes.add_type('image/webp', '.webp')
mimetypes.add_type('font/woff2', '.woff2')
mimetypes.add_type('video/webm', '.webm')
GZ_CACHE = {}


class H(BaseHTTPRequestHandler):
    server_version = 'SG'
    sys_version = ''
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *a):
        if os.environ.get('ACCESS_LOG'):
            log(self.address_string(), fmt % a)

    def ip(self):
        return (self.headers.get('X-Forwarded-For') or self.client_address[0]).split(',')[0].strip()

    def send_json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def send_html(self, code, text):
        b = text.encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Robots-Tag', 'noindex, nofollow')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        m = re.fullmatch(r'/l/([A-Za-z0-9_-]{20,40})/del', self.path.split('?')[0])
        if m:
            ok = DATA is not None and delete_lead(m.group(1))
            msg = '<h1>Заявка удалена</h1><div class="d">Данные стёрты с сервера.</div>' if ok else '<h1>Заявка не найдена</h1>'
            return self.send_html(200 if ok else 404, PAGE.format(title='Заявка', body=msg))
        if self.path.split('?')[0] != '/api/lead':
            return self.send_json(404, {'ok': False})
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > 16000:
            return self.send_json(413, {'ok': False})
        code, obj = process_lead(self.rfile.read(n), self.ip())
        self.send_json(code, obj)

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        path = urllib.parse.unquote(self.path.split('?')[0].split('#')[0])
        m = re.fullmatch(r'/l/([A-Za-z0-9_-]{20,40})', path)
        if m:
            d = next((x for x in read_leads() if x.get('key') == m.group(1)), None)
            if not d:
                return self.send_html(404, PAGE.format(title='Заявка', body='<h1>Заявка не найдена</h1><div class="d">Возможно, она уже удалена.</div>'))
            return self.send_html(200, lead_page(d))
        if path == '/api/health':
            return self.send_json(200, {'ok': True, 'bot': bool(TOKEN), 'chat': bool(CHAT_ID), 'demo': DEMO})
        if path.endswith('/'):
            path += 'index.html'
        rel = path.lstrip('/')
        f = (ROOT / rel).resolve()
        bad = (ROOT not in f.parents and f != ROOT) or any(p.startswith('.') for p in Path(rel).parts) \
            or f.name in BLOCKED or f.suffix.lower() not in ALLOWED
        if bad or not f.is_file():
            f = ROOT / '404.html'
            if not f.is_file():
                return self.send_json(404, {'ok': False})
            return self.send_file(f, 404, head)
        self.send_file(f, 200, head)

    def send_file(self, f, code, head):
        ext = f.suffix.lower()
        ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ext in ('.js', '.json', '.svg', '.webmanifest'):
            ctype += '; charset=utf-8'
        st = f.stat()
        etag = f'"{int(st.st_mtime)}-{st.st_size}"'
        cache = 'no-cache' if ext == '.html' else ('public, max-age=31536000, immutable' if '?v=' in self.path
                                                   else 'public, max-age=604800')
        if os.environ.get('NOCACHE'):
            cache = 'no-store'
        if self.headers.get('If-None-Match') == etag and not os.environ.get('NOCACHE'):
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', cache)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        size = st.st_size
        rng = self.headers.get('Range')
        if rng and code == 200 and ext in ('.mp4', '.webm'):
            m = re.match(r'bytes=(\d*)-(\d*)', rng)
            if m:
                a = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2) or 0))
                b = int(m.group(2)) if m.group(1) and m.group(2) else size - 1
                b = min(b, size - 1)
                if a > b:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header('Content-Type', ctype)
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Content-Range', f'bytes {a}-{b}/{size}')
                self.send_header('Content-Length', str(b - a + 1))
                self.send_header('Cache-Control', cache)
                self.send_header('ETag', etag)
                self.end_headers()
                if not head:
                    with open(f, 'rb') as fh:
                        fh.seek(a)
                        left = b - a + 1
                        while left > 0:
                            chunk = fh.read(min(262144, left))
                            if not chunk:
                                break
                            try:
                                self.wfile.write(chunk)
                            except (BrokenPipeError, ConnectionResetError):
                                return
                            left -= len(chunk)
                return
        body = None
        gz = ext in COMPRESS and 'gzip' in (self.headers.get('Accept-Encoding') or '')
        if gz:
            key = (str(f), st.st_mtime)
            body = GZ_CACHE.get(key)
            if body is None:
                body = gzip.compress(f.read_bytes(), 6)
                GZ_CACHE[key] = body
            size = len(body)
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', cache)
        self.send_header('ETag', etag)
        if ext in ('.mp4', '.webm'):
            self.send_header('Accept-Ranges', 'bytes')
        if gz:
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Vary', 'Accept-Encoding')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        self.end_headers()
        if head:
            return
        try:
            if body is not None:
                self.wfile.write(body)
            else:
                with open(f, 'rb') as fh:
                    while True:
                        chunk = fh.read(262144)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    log(f'Сайт запущен на порту {PORT}. Бот: {"да" if TOKEN else "нет"}, чат: {"да" if CHAT_ID else "нет"}, '
        f'копии заявок: {DATA or "не сохраняются"}{", DEMO" if DEMO else ""}')
    if TOKEN:
        threading.Thread(target=poll, daemon=True).start()
    try:
        Server(('0.0.0.0', PORT), H).serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
