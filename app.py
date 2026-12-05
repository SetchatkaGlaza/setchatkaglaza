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
  LEADS_OPEN=1  — открыть приём заявок через форму (включать ПОСЛЕ отправки уведомления в Роскомнадзор)
  ADMIN_PASSWORD — пароль для страниц заявок /leads (секрет)
  OPERATOR_ADDRESS — адрес оператора для акта об уничтожении (необязательно)

Что умеет бот:
  • о заявке с сайта бот присылает только уведомление БЕЗ персональных данных
    и кнопку «Открыть заявку»: сама заявка хранится на сервере в России и
    открывается на сайте по секретной ссылке (/l/<код>);
  • клиенту, который пишет боту, бот отвечает кнопками «Оставить заявку на сайте»
    и «Написать ВКонтакте» (пересылка сообщений выключена, см. BOT_RELAY);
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
                'Чтобы обсудить проект, напишите Валерию лично в Telegram или ВКонтакте, позвоните +7 951 741-46-22 или напишите на korepin.eil@yandex.ru. Обычно он отвечает в течение часа.')
SAFE_KB = {'inline_keyboard': [[{'text': '✈️ Написать Валерию', 'url': 'https://t.me/setchatka_glaza'}],
                               [{'text': '💬 ВКонтакте', 'url': 'https://vk.ru/setchatka_glaza'}],
                               [{'text': '📇 Все контакты на сайте', 'url': f'{SITE_URL}/#contact'}]]}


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
import base64
import hashlib
import hmac

# Форма принимает заявки только когда LEADS_OPEN=1 (включить ПОСЛЕ отправки уведомления в Роскомнадзор).
LEADS_OPEN = os.environ.get('LEADS_OPEN', '') == '1'
# Пароль для просмотра заявок на сайте (Amvera → Переменные → секрет ADMIN_PASSWORD).
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', '')
OPERATOR = 'Корепин Валерий Дмитриевич'
OPERATOR_ADDRESS = os.environ.get('OPERATOR_ADDRESS', '')
CONSENT_VERSION = 'редакция от 05.12.2026'
SYSTEM_NAME = 'база заявок сайта setchatkaglaza.site (сервер ООО «Амвера», г. Москва)'
CATEGORIES = 'имя; номер телефона или адрес электронной почты; сведения о задаче, указанные в заявке'
KEEP_DAYS = 365          # срок хранения заявок (как в политике и согласии)
JOURNAL_DAYS = 3 * 365   # журнал уничтожения хранится 3 года (приказ РКН № 179, п. 8)
SALT = secrets.token_bytes(16)  # IP не храним: для защиты от спама — только хэш в памяти
RATE = {}
AUTH_FAILS = {}
FIELDS = {'name': 80, 'contact': 120, 'type': 60, 'budget': 40, 'about': 2000, 'page': 200}


def ip_key(ip):
    return hmac.new(SALT, ip.encode(), hashlib.sha256).hexdigest()[:16]


def now_msk():
    return msk('%Y-%m-%d %H:%M:%S')


def days_ago(days):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time() + 3 * 3600 - days * 86400))


def lead_notice(d):
    """Сообщение в Telegram без персональных данных: только номер и время."""
    return '\n'.join([f'🔥 <b>Новая заявка №{d["n"]} с сайта</b>', '',
                      f'<i>{msk("%d.%m.%Y %H:%M")} (МСК)</i>',
                      '<i>Имя и контакт открываются по кнопке ниже (нужен пароль). Данные хранятся на сервере в России.</i>'])


def contact_links(c):
    """Кнопки на странице заявки: только звонок или письмо (российские каналы)."""
    c = c.strip()
    if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', c):
        return [('✉️ Написать на почту', f'mailto:{c}')]
    digits = re.sub(r'\D', '', c)
    if 10 <= len(digits) <= 15:
        if len(digits) == 11 and digits[0] == '8':
            digits = '7' + digits[1:]
        elif len(digits) == 10 and digits[0] == '9':
            digits = '7' + digits
        return [('📞 Позвонить', f'tel:+{digits}')]
    return []


# --- хранилище (файлы в /data на сервере Amvera) ---
def _read(name):
    f = DATA / name if DATA else None
    if not f or not f.is_file():
        return []
    out = []
    with open(f, encoding='utf-8') as fh:
        for line in fh:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def _write(name, rows):
    tmp = DATA / (name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as fh:
        for x in rows:
            fh.write(json.dumps(x, ensure_ascii=False) + '\n')
    tmp.replace(DATA / name)


def _append(name, row):
    with open(DATA / name, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')


def read_leads():
    return _read('leads.jsonl')


def subject_info(d):
    who = d.get('name') or 'имя не указано'
    return f'заявка №{d.get("n", "?")} от {str(d.get("at", ""))[:10]}, {who}'


def journal(event, d, reason='', method=''):
    """Журнал регистрации событий (создание и уничтожение заявок)."""
    _append('journal.jsonl', {'at': now_msk(), 'event': event, 'n': d.get('n'), 'subject': subject_info(d),
                              'categories': CATEGORIES, 'system': SYSTEM_NAME, 'reason': reason, 'method': method})


METHOD = 'удаление записи из базы данных с перезаписью файла базы'


def destroy(pred, reason):
    """Удаляет заявки, для которых pred(x) истинно, и записывает это в журнал. Возвращает число удалённых."""
    if not DATA:
        return 0
    with LOCK:
        leads = read_leads()
        gone = [x for x in leads if pred(x)]
        if gone:
            _write('leads.jsonl', [x for x in leads if not pred(x)])
            for x in gone:
                journal('уничтожение', x, reason, METHOD)
            # журнал старше 3 лет больше не нужен
            j = _read('journal.jsonl')
            edge = days_ago(JOURNAL_DAYS)
            keep = [r for r in j if r.get('at', '9') >= edge]
            if len(keep) != len(j):
                _write('journal.jsonl', keep)
        return len(gone)


def purge_old():
    edge = days_ago(KEEP_DAYS)
    n = destroy(lambda x: x.get('at', '9') < edge, 'истёк срок хранения (1 год)')
    if n:
        log('удалено старых заявок:', n)


def save_lead(d):
    """Записывает заявку на сервер (Amvera, Россия). Возвращает True, если записано."""
    if not DATA:
        return False
    try:
        with LOCK:
            leads = read_leads()
            last = max([int(x.get('n') or 0) for x in leads] +
                       [int(r.get('n') or 0) for r in _read('journal.jsonl')] + [0])
            d['n'] = last + 1
            _append('leads.jsonl', d)
            journal('получение заявки (сбор и запись)', d)
        return True
    except Exception as e:
        log('save error', e)
        return False


def startup_cleanup():
    """Заявки старого формата (до перехода на безопасную схему) были только тестовыми: удаляем."""
    n = destroy(lambda x: not x.get('key'), 'тестовые заявки до перехода на новую схему хранения')
    if n:
        log('удалено тестовых заявок старого формата:', n)
    purge_old()


# --- страницы для Валерия (защищены паролем) ---
PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{title}</title><style>
body{{margin:0;background:#07060d;color:#e9e6f5;font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:640px;margin:0 auto;padding:28px 18px 60px}}h1{{font-size:24px;margin:0 0 4px}}a{{color:#c4b5fd}}
.d{{color:#8d86a5;font-size:14px;margin-bottom:22px}}.c{{background:#12101f;border:1px solid #262338;border-radius:16px;padding:6px 18px;margin-bottom:18px}}
.r{{padding:12px 0;border-bottom:1px solid #1f1c30}}.r:last-child{{border:0}}.k{{color:#8d86a5;font-size:13px}}.v{{font-size:17px;white-space:pre-wrap;word-break:break-word}}
.b{{display:block;text-align:center;padding:14px;border-radius:12px;background:#8b5cf6;color:#fff;text-decoration:none;font-weight:700;margin:10px 0}}
.del{{margin-top:26px;border:1px solid #4c1d2b;border-radius:14px;padding:14px}}select,button{{font:inherit}}
select{{width:100%;padding:10px;border-radius:10px;background:#12101f;color:#e9e6f5;border:1px solid #262338;margin:8px 0}}
button.x{{width:100%;padding:12px;border-radius:12px;border:1px solid #4c1d2b;background:none;color:#fb7185;cursor:pointer}}
.li{{display:block;text-decoration:none;color:inherit;background:#12101f;border:1px solid #262338;border-radius:14px;padding:12px 16px;margin:8px 0}}
.nav{{display:flex;gap:14px;flex-wrap:wrap;margin:6px 0 20px;font-size:14px}}
</style></head><body><main>{body}</main></body></html>"""

NAV = '<div class="nav"><a href="/leads">Все заявки</a><a href="/leads/act">Акт об уничтожении</a></div>'

REASONS = {
    'goal': 'достигнута цель обработки (заявка обработана)',
    'revoke': 'отзыв согласия или требование субъекта об уничтожении',
    'spam': 'заявка не содержит обращения (спам или тест)',
}


def lead_page(d):
    e = lambda k: html.escape(str(d.get(k, '')))
    rows = []
    for k, label in (('name', 'Имя'), ('contact', 'Связь'), ('type', 'Что нужно'), ('budget', 'Бюджет'), ('about', 'О задаче')):
        if d.get(k):
            rows.append(f'<div class="r"><div class="k">{label}</div><div class="v">{e(k)}</div></div>')
    cons = d.get('consent') or {}
    rows.append(f'<div class="r"><div class="k">Согласие</div><div class="v">дано {html.escape(str(cons.get("at", d.get("at", ""))))}, '
                f'{html.escape(str(cons.get("v", "")))}</div></div>')
    btns = ''.join(f'<a class="b" href="{html.escape(u)}">{t}</a>' for t, u in contact_links(d.get('contact', '')))
    opts = ''.join(f'<option value="{k}">{v[0].upper() + v[1:]}</option>' for k, v in REASONS.items())
    body = (f'{NAV}<h1>Заявка №{e("n")}</h1><div class="d">{e("at")} (МСК)</div>'
            f'<div class="c">{"".join(rows)}</div>{btns}'
            f'<form class="del" method="post" action="/l/{e("key")}/del" onsubmit="return confirm(\'Удалить заявку навсегда?\')">'
            f'<b>Удалить заявку</b><select name="reason">{opts}</select>'
            '<button class="x" type="submit">🗑 Удалить навсегда</button></form>')
    return PAGE.format(title=f'Заявка №{e("n")}', body=body)


def list_page():
    leads = sorted(read_leads(), key=lambda x: x.get('at', ''), reverse=True)
    items = ''.join(f'<a class="li" href="/l/{html.escape(x["key"])}"><b>№{x.get("n")}</b> · {html.escape(str(x.get("at", ""))[:16])}'
                    f' · {html.escape(x.get("name") or "без имени")}</a>' for x in leads if x.get('key'))
    body = f'{NAV}<h1>Заявки</h1><div class="d">Всего: {len(leads)}. Старше 1 года удаляются автоматически.</div>' + (items or '<p>Заявок пока нет.</p>')
    return PAGE.format(title='Заявки', body=body)


def act_page(q):
    """Акт об уничтожении + выгрузка из журнала за период (приказ Роскомнадзора № 179)."""
    today = msk('%Y-%m-%d')
    first = msk('%Y-%m-01')
    frm = (q.get('from') or [first])[0][:10]
    to = (q.get('to') or [today])[0][:10]
    rows = [r for r in _read('journal.jsonl') if r.get('event') == 'уничтожение' and frm <= r.get('at', '')[:10] <= to]
    e = html.escape
    tr = ''.join(f'<tr><td>{i}</td><td>{e(r["subject"])}</td><td>{e(r["categories"])}</td><td>{e(r["reason"])}</td>'
                 f'<td>{e(r["at"])}</td></tr>' for i, r in enumerate(rows, 1))
    jr = ''.join(f'<tr><td>{e(r["at"])}</td><td>{e(r["event"])}</td><td>{e(r["subject"])}</td><td>{e(r["categories"])}</td>'
                 f'<td>{e(r["reason"])}</td></tr>' for r in rows)
    addr = e(OPERATOR_ADDRESS) or '______________________________________________'
    doc = f"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow">
<title>Акт об уничтожении персональных данных</title><style>
body{{font:14px/1.5 'Times New Roman',serif;color:#000;background:#fff;max-width:900px;margin:20px auto;padding:0 20px}}
table{{border-collapse:collapse;width:100%;margin:10px 0}}td,th{{border:1px solid #000;padding:4px 6px;vertical-align:top;text-align:left}}
h2{{text-align:center;font-size:17px;margin:24px 0 6px}}.np{{background:#f3f0ff;padding:10px;border-radius:8px;font-family:sans-serif}}
@media print{{.np{{display:none}}}}</style></head><body>
<div class="np"><form>Период: с <input type="date" name="from" value="{frm}"> по <input type="date" name="to" value="{to}">
<button>Показать</button> · <a href="#" onclick="print();return false">Печать / сохранить PDF</a> · <a href="/leads">к заявкам</a></form></div>
<h2>АКТ<br>об уничтожении персональных данных</h2>
<p>г. Вологда &nbsp;&nbsp;&nbsp; Дата составления: «___» ____________ 20___ г.</p>
<p><b>Оператор:</b> {OPERATOR}, самозанятый (плательщик налога на профессиональный доход). Адрес: {addr}.</p>
<p><b>Лица, обрабатывающие персональные данные по поручению оператора:</b> нет (обработка оператору не поручалась).</p>
<p><b>Информационная система, из которой уничтожены данные:</b> {e(SYSTEM_NAME)}.</p>
<p><b>Способ уничтожения:</b> {METHOD}.</p>
<p><b>Период:</b> с {frm} по {to}. Уничтожено записей: {len(rows)}.</p>
<table><tr><th>№</th><th>Субъект (информация, позволяющая определить лицо)</th><th>Категории уничтоженных данных</th><th>Причина уничтожения</th><th>Дата уничтожения</th></tr>
{tr or '<tr><td colspan="5">За период данные не уничтожались</td></tr>'}</table>
<p>Персональные данные уничтожил: {OPERATOR}, оператор (самозанятый) &nbsp;&nbsp; Подпись: ______________</p>
<h2>ВЫГРУЗКА<br>из журнала регистрации событий в информационной системе персональных данных</h2>
<p>Система: {e(SYSTEM_NAME)}. Период: с {frm} по {to}.</p>
<table><tr><th>Дата и время (МСК)</th><th>Событие</th><th>Субъект</th><th>Категории данных</th><th>Причина</th></tr>
{jr or '<tr><td colspan="5">Событий уничтожения за период нет</td></tr>'}</table>
<p>Акт и выгрузка хранятся 3 года с даты уничтожения (приказ Роскомнадзора от 28.10.2022 № 179).</p>
</body></html>"""
    return doc


def check_auth(handler):
    """True — пароль верный. Иначе сам отправляет ответ 401/429/503."""
    if not ADMIN_PASSWORD:
        handler.send_html(503, PAGE.format(title='Нужен пароль', body='<h1>Задайте пароль</h1><div class="d">В Amvera → Переменные добавьте секрет ADMIN_PASSWORD и перезапустите сайт.</div>'))
        return False
    k = ip_key(handler.ip())
    nowt = time.time()
    fails = [t for t in AUTH_FAILS.get(k, []) if nowt - t < 600]
    if len(fails) >= 10:
        handler.send_html(429, PAGE.format(title='Подождите', body='<h1>Слишком много попыток</h1><div class="d">Попробуйте через 10 минут.</div>'))
        return False
    h = handler.headers.get('Authorization', '')
    if h.startswith('Basic '):
        try:
            pw = base64.b64decode(h[6:]).decode('utf-8').split(':', 1)[1]
            if hmac.compare_digest(pw.encode(), ADMIN_PASSWORD.encode()):
                AUTH_FAILS.pop(k, None)
                return True
        except Exception:
            pass
        AUTH_FAILS[k] = fails + [nowt]
    b = PAGE.format(title='Вход', body='<h1>Нужен пароль</h1>').encode()
    handler.send_response(401)
    handler.send_header('WWW-Authenticate', 'Basic realm="SetchatkaGlaza", charset="UTF-8"')
    handler.send_header('Content-Type', 'text/html; charset=utf-8')
    handler.send_header('Content-Length', str(len(b)))
    handler.send_header('Cache-Control', 'no-store')
    handler.end_headers()
    handler.wfile.write(b)
    return False


def valid_contact(v):
    """Только телефон или почта (российские каналы связи). Иначе — пустая строка."""
    v = v.strip()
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
    if not (LEADS_OPEN or DEMO):
        return 503, {'ok': False, 'error': 'closed'}
    try:
        d = json.loads(raw.decode('utf-8'))
        assert isinstance(d, dict)
    except Exception:
        return 400, {'ok': False, 'error': 'bad_json'}
    if d.get('website'):  # ловушка для спам-ботов
        return 200, {'ok': True}
    if float(d.get('t') or 0) < 2.5:  # форму заполнили слишком быстро — робот
        return 200, {'ok': True}
    if d.get('agree') is not True:  # без согласия ничего не сохраняем
        return 422, {'ok': False, 'error': 'agree'}
    clean = {k: str(d.get(k) or '').strip()[:n] for k, n in FIELDS.items()}
    vc = valid_contact(clean['contact'])
    if not vc:
        return 422, {'ok': False, 'error': 'contact'}
    clean['contact'] = vc
    k = ip_key(ip)
    nowt = time.time()
    hits = [t for t in RATE.get(k, []) if nowt - t < 600]
    if len(hits) >= 5:
        return 429, {'ok': False, 'error': 'rate'}
    RATE[k] = hits + [nowt]
    clean['at'] = now_msk()
    clean['consent'] = {'v': CONSENT_VERSION, 'at': clean['at'], 'how': 'отметка в форме на сайте (consent.html)'}
    clean['key'] = secrets.token_urlsafe(18)
    purge_old()
    if not save_lead(clean):
        # без записи в российскую базу заявку не принимаем и в Telegram ничего не шлём
        return 503, {'ok': False, 'error': 'storage'}
    if DEMO and not TOKEN:
        log('DEMO: заявка №', clean['n'], 'сохранена')
        return 200, {'ok': True, 'demo': True}
    if not (TOKEN and CHAT_ID):
        return 200, {'ok': True}  # заявка сохранена, её видно на странице /leads
    kb = {'inline_keyboard': [[{'text': '📂 Открыть заявку', 'url': f'{SITE_URL}/l/{clean["key"]}'}]]}
    tg('sendMessage', chat_id=CHAT_ID, text=lead_notice(clean), parse_mode='HTML',
       disable_web_page_preview=True, reply_markup=kb)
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
            if not check_auth(self):
                return
            n = int(self.headers.get('Content-Length') or 0)
            form = urllib.parse.parse_qs(self.rfile.read(min(n, 2000)).decode('utf-8', 'ignore')) if n > 0 else {}
            reason = REASONS.get((form.get('reason') or ['goal'])[0], REASONS['goal'])
            ok = destroy(lambda x: x.get('key') == m.group(1), reason) > 0
            msg = (NAV + '<h1>Заявка удалена</h1><div class="d">Данные стёрты с сервера, запись об уничтожении сделана в журнале.</div>') if ok \
                else (NAV + '<h1>Заявка не найдена</h1>')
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
        if m or path in ('/leads', '/leads/', '/leads/act'):
            if not check_auth(self):
                return
            if path.startswith('/leads/act'):
                return self.send_html(200, act_page(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)))
            if not m:
                return self.send_html(200, list_page())
            d = next((x for x in read_leads() if x.get('key') == m.group(1)), None)
            if not d:
                return self.send_html(404, PAGE.format(title='Заявка', body=NAV + '<h1>Заявка не найдена</h1><div class="d">Возможно, она уже удалена.</div>'))
            return self.send_html(200, lead_page(d))
        if path == '/api/health':
            return self.send_json(200, {'ok': True, 'bot': bool(TOKEN), 'chat': bool(CHAT_ID), 'demo': DEMO,
                                        'form': LEADS_OPEN or DEMO, 'admin': bool(ADMIN_PASSWORD)})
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
    log(f'Приём заявок: {"открыт" if (LEADS_OPEN or DEMO) else "ЗАКРЫТ (LEADS_OPEN не задан)"}, пароль для заявок: {"задан" if ADMIN_PASSWORD else "НЕ задан"}')
    try:
        startup_cleanup()
    except Exception as e:
        log('cleanup error', e)
    if TOKEN:
        threading.Thread(target=poll, daemon=True).start()
    try:
        Server(('0.0.0.0', PORT), H).serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
