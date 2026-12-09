/* SetchatkaGlaza · Валерий Корепин — интерактив визитки (без библиотек) */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;
  const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  let W = innerWidth, H = innerHeight;
  addEventListener('resize', () => { W = innerWidth; H = innerHeight; }, { passive: true });

  /* ---------- разбивка заголовков на слова ---------- */
  $$('[data-split]').forEach(el => {
    let i = 0;
    const walk = node => {
      [...node.childNodes].forEach(n => {
        if (n.nodeType === 3) {
          const frag = document.createDocumentFragment();
          n.textContent.split(/(\s+)/).forEach(part => {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(' ')); return; }
            const w = document.createElement('span'); w.className = 'w';
            const wi = document.createElement('span'); wi.className = 'wi'; wi.style.setProperty('--i', i++);
            wi.textContent = part; w.appendChild(wi); frag.appendChild(w);
          });
          n.replaceWith(frag);
        } else if (n.nodeType === 1) walk(n);
      });
    };
    walk(el); el.classList.add('split');
  });

  /* ---------- первый экран появляется сразу, без заставки ---------- */
  requestAnimationFrame(() => requestAnimationFrame(() => {
    $$('.hero [data-split], .hero [data-r]').forEach(el => el.classList.add('in'));
  }));

  /* ---------- появление при прокрутке ---------- */
  const io = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return;
    e.target.classList.add('in'); io.unobserve(e.target);
  }), { rootMargin: '0px 0px -8% 0px', threshold: .1 });
  $$('[data-r], [data-split]').forEach(el => { if (!el.closest('.hero')) io.observe(el); });

  /* ---------- счётчики ---------- */
  const count = el => {
    const end = +el.dataset.count, dur = 1400, s = performance.now();
    const step = t => { const p = clamp((t - s) / dur, 0, 1); el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); };
    el.textContent = '0'; requestAnimationFrame(step);
  };
  const cio = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { setTimeout(() => count(e.target), 500); cio.unobserve(e.target); } }));
  $$('[data-count]').forEach(el => cio.observe(el));

  /* ---------- видео на первом экране: всегда играет ---------- */
  const v = $('.hero-media video');
  if (v) {
    const mq = matchMedia('(max-width: 860px) and (orientation: portrait)');
    let mode = null;
    const play = () => { if (document.hidden) return; v.muted = true; const p = v.play(); p && p.catch && p.catch(() => {}); };
    const load = () => {
      const m = mq.matches ? '-m' : ''; if (m === mode) return; mode = m;
      v.poster = `assets/video/hero-poster${m}.jpg`;
      v.innerHTML = `<source src="assets/video/hero${m}.webm" type="video/webm"><source src="assets/video/hero${m}.mp4" type="video/mp4">`;
      v.load(); play();
    };
    v.muted = true; v.defaultMuted = true; v.setAttribute('muted', '');
    load();
    mq.addEventListener ? mq.addEventListener('change', load) : mq.addListener(load);
    v.addEventListener('canplay', play);
    v.addEventListener('pause', () => { if (!document.hidden && v.dataset.off !== '1') setTimeout(play, 300); });
    new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { v.dataset.off = ''; play(); } else { v.dataset.off = '1'; v.pause(); }
    })).observe($('.hero'));
    document.addEventListener('visibilitychange', () => { if (!document.hidden) play(); });
    // если браузер запретил автозапуск — запускаем при первом касании или прокрутке
    const kick = () => { play(); ['pointerdown', 'touchstart', 'scroll', 'keydown'].forEach(t => removeEventListener(t, kick)); };
    ['pointerdown', 'touchstart', 'scroll', 'keydown'].forEach(t => addEventListener(t, kick, { passive: true, once: true }));
  }

  /* ---------- меняющиеся слова ---------- */
  const rot = $$('.rot b');
  if (rot.length > 1) {
    let r = 0;
    setInterval(() => {
      const cur = rot[r]; r = (r + 1) % rot.length; const nx = rot[r];
      cur.classList.remove('on'); cur.classList.add('out');
      nx.classList.remove('out'); nx.classList.add('on');
      setTimeout(() => cur.classList.remove('out'), 900);
    }, 2800);
  }

  /* ---------- картинки: заглушка, пока не загрузились ---------- */
  const markImg = img => {
    const done = () => { img.classList.add('ld'); const p = img.closest('.sk'); if (p) p.classList.add('ok'); };
    if (img.complete && img.naturalWidth) done();
    else { img.addEventListener('load', done, { once: true }); img.addEventListener('error', done, { once: true }); }
  };
  $$('.sk > img').forEach(markImg);

  /* ---------- фоновые картины секций (грузятся заранее, перед показом) ---------- */
  const bgIO = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return;
    const el = e.target; bgIO.unobserve(el);
    const src = new URL(`assets/bg/${el.dataset.bg}${W < 900 ? '-m' : ''}.webp`, document.baseURI).href;
    const im = new Image();
    im.onload = () => { el.style.setProperty('--img', `url("${src}")`); requestAnimationFrame(() => el.classList.add('on')); };
    im.src = src;
  }), { rootMargin: '900px 0px' });
  $$('[data-bg]').forEach(el => bgIO.observe(el));

  /* ---------- шапка, прогресс, параллакс ---------- */
  const hdr = $('.hdr'), bar = $('.progress'), hero = $('.hero');
  const navLinks = $$('.nav a');
  const pars = $$('[data-par]');
  const steps = $('.steps'), stepEls = $$('.step');
  let lastY = scrollY, ticking = false;
  const onScroll = () => {
    const y = scrollY;
    hdr.classList.toggle('solid', y > 30);
    if (!root.classList.contains('menu-open')) hdr.classList.toggle('hide', y > lastY + 2 && y > 500);
    lastY = y;
    const max = root.scrollHeight - H;
    bar.style.transform = `scaleX(${max > 0 ? y / max : 0})`;
    if (hero) hero.style.setProperty('--hp', clamp(y / (hero.offsetHeight || H), 0, 1).toFixed(3));
    pars.forEach(el => {
      const r = el.getBoundingClientRect(); if (r.bottom < 0 || r.top > H) return;
      const p = (r.top + r.height / 2 - H / 2) / H;
      el.style.setProperty('--py', (p * +el.dataset.par).toFixed(1) + 'px');
    });
    if (steps) {
      const r = steps.getBoundingClientRect();
      steps.style.setProperty('--sp', clamp((H * .6 - r.top) / r.height, 0, 1).toFixed(3));
      stepEls.forEach(s => s.classList.toggle('lit', s.getBoundingClientRect().top < H * .6));
    }
    ticking = false;
  };
  addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  onScroll();

  const secIO = new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) navLinks.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id));
  }), { rootMargin: '-45% 0px -50% 0px' });
  $$('main section[id]').forEach(s => secIO.observe(s));

  /* ---------- мобильное меню ---------- */
  const burger = $('.burger');
  const setMenu = open => {
    root.classList.toggle('menu-open', open); document.body.classList.toggle('menu-open', open);
    burger.setAttribute('aria-expanded', open); burger.setAttribute('aria-label', open ? 'Закрыть меню' : 'Открыть меню');
    if (open) hdr.classList.remove('hide');
  };
  burger && burger.addEventListener('click', () => setMenu(!root.classList.contains('menu-open')));
  $$('.mnav a').forEach(a => a.addEventListener('click', () => setMenu(false)));

  /* ---------- мышь: магнитные кнопки и наклон карточек (обычный курсор) ---------- */
  const mouse = { x: W / 2, y: H / 2, has: false };
  addEventListener('pointermove', e => { mouse.x = e.clientX; mouse.y = e.clientY; mouse.has = true; }, { passive: true });
  if (fine) {
    $$('.mag').forEach(el => {
      el.addEventListener('pointermove', e => {
        const r = el.getBoundingClientRect();
        el.style.transform = `translate(${(e.clientX - (r.left + r.width / 2)) * .18}px,${(e.clientY - (r.top + r.height / 2)) * .25}px)`;
      });
      el.addEventListener('pointerleave', () => { el.style.transform = ''; });
    });
    $$('.tilt').forEach(el => {
      const host = el.closest('.case-v') || el;
      const max = el.classList.contains('lcard') ? 5 : 7;
      host.addEventListener('pointermove', e => {
        const r = el.getBoundingClientRect();
        const px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
        el.style.setProperty('--ry', ((px - .5) * max).toFixed(2) + 'deg');
        el.style.setProperty('--rx', ((.5 - py) * max).toFixed(2) + 'deg');
        el.style.setProperty('--gx', (px * 100).toFixed(1) + '%');
        el.style.setProperty('--gy', (py * 100).toFixed(1) + '%');
      });
      host.addEventListener('pointerleave', () => { el.style.setProperty('--rx', '0deg'); el.style.setProperty('--ry', '0deg'); });
    });
    $$('.ct').forEach(el => el.addEventListener('pointermove', e => {
      const r = el.getBoundingClientRect();
      el.style.setProperty('--mx', (e.clientX - r.left) + 'px'); el.style.setProperty('--my', (e.clientY - r.top) + 'px');
    }));
  }

  /* ---------- длинные скриншоты: насколько прокручивать ---------- */
  const setTravel = img => {
    const frame = img.parentElement;
    if (!img.naturalHeight || !frame) return;
    const ih = frame.clientWidth * img.naturalHeight / img.naturalWidth;
    img.style.setProperty('--t', `-${(Math.max(0, 1 - frame.clientHeight / ih) * 100).toFixed(2)}%`);
  };
  const longs = $$('.scr > img.long, .phone .pscr img');
  longs.forEach(img => img.complete ? setTravel(img) : img.addEventListener('load', () => setTravel(img)));
  addEventListener('resize', () => longs.forEach(setTravel), { passive: true });
  if (!fine) {
    const pio = new IntersectionObserver(es => es.forEach(e => e.target.classList.toggle('play', e.isIntersecting)), { threshold: .5 });
    $$('.case-v').forEach(el => pio.observe(el));
  }

  /* ---------- слайдер Иристона ---------- */
  $$('[data-slides]').forEach(box => {
    const imgs = $$('img', box), dots = $$('.dots i', box.parentElement);
    const frame = box.closest('.sk');
    if (imgs[0]) { const ok = () => frame && frame.classList.add('ok'); imgs[0].complete ? ok() : imgs[0].addEventListener('load', ok, { once: true }); }
    let k = 0;
    if (imgs.length < 2) return;
    setInterval(() => {
      imgs[k].classList.remove('on'); dots[k] && dots[k].classList.remove('on');
      k = (k + 1) % imgs.length;
      imgs[k].classList.add('on'); dots[k] && dots[k].classList.add('on');
    }, 3600);
  });

  /* ---------- фильтр авторских работ ---------- */
  const fbtns = $$('.fbtn'), cards = $$('.lcard');
  /* на телефоне сначала показываем 4 работы, остальные по кнопке */
  const more = $('.lab-more'), moreBtn = $('[data-more]');
  let clip = matchMedia('(max-width: 640px)').matches;
  const applyClip = () => {
    let n = 0, hid = 0;
    cards.forEach(c => { const over = clip && !c.classList.contains('hide') && ++n > 4; c.classList.toggle('xh', over); if (over) hid++; });
    if (more) { more.hidden = !hid; if (moreBtn) { const m10 = hid % 10, m100 = hid % 100; const w = m10 === 1 && m100 !== 11 ? 'работу' : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? 'работы' : 'работ'; moreBtn.textContent = 'Показать ещё ' + hid + ' ' + w; } }
  };
  if (moreBtn) moreBtn.addEventListener('click', () => {
    clip = false;
    cards.forEach(c => { if (c.classList.contains('xh')) { c.classList.remove('xh', 'in'); requestAnimationFrame(() => requestAnimationFrame(() => c.classList.add('in'))); } });
    applyClip();
  });
  applyClip();
  fbtns.forEach(b => b.addEventListener('click', () => {
    const f = b.dataset.f;
    fbtns.forEach(x => x.setAttribute('aria-pressed', x === b));
    let n = 0;
    cards.forEach(c => {
      const show = f === 'all' || c.dataset.cat === f;
      c.classList.toggle('hide', !show);
      if (show) { c.classList.remove('in'); c.style.setProperty('--d', n++ % 3); requestAnimationFrame(() => requestAnimationFrame(() => c.classList.add('in'))); }
    });
    applyClip();
  }));

  /* ---------- окно проекта ---------- */
  let DATA = {};
  try { DATA = JSON.parse($('#lab-data').textContent); } catch (e) {}
  const modal = $('#modal'), mBody = $('#m-body');
  let lastFocus = null;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const openModal = id => {
    const p = DATA[id]; if (!p) return;
    const desk = p.shots.filter(s => !s.mob), mob = p.shots.find(s => s.mob);
    const tabs = desk.length > 1 ? `<div class="m-tabs">${desk.map((s, i) => `<button type="button" data-tab="${i}" class="${i ? '' : 'on'}">${esc(s.label)}</button>`).join('')}</div>` : '';
    const stats = p.stats && p.stats.length ? `<div class="m-stats">${p.stats.map(s => `<div><b>${esc(s[0])}</b><span>${esc(s[1])}</span></div>`).join('')}</div>` : '';
    const bullets = p.bullets && p.bullets.length ? `<ul class="case-list" style="--cc:${p.c}">${p.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : '';
    const note = p.note ? `<div class="m-note"><svg class="ic"><use href="#i-info"/></svg><span>${esc(p.note)}</span></div>` : '';
    const acts = [
      p.demo ? `<a class="btn btn-p" href="${p.demo}" target="_blank" rel="noopener">Открыть сайт <svg class="ic"><use href="#i-ext"/></svg></a>` : '',
      p.repo ? `<a class="btn btn-p" href="${p.repo}" target="_blank" rel="noopener">Код на GitHub <svg class="ic"><use href="#i-ext"/></svg></a>` : '',
      `<a class="btn btn-g" href="#contact" data-close>${p.kind === 'site' ? 'Хочу похожий сайт' : 'Хочу похожий проект'}</a>`
    ].join('');
    const url = p.demo ? p.demo.replace(/^https?:\/\//, '').replace(/\/$/, '') : (p.title || '');
    const kind = p.badge || (p.kind === 'site' ? 'Авторская работа · сайт' : 'Авторская работа');
    mBody.innerHTML = `
      <div class="m-head"><div class="case-kind" style="--cc:${p.c}">${esc(kind)}</div>
      <h3 id="m-title">${esc(p.title)}</h3><p>${esc(p.sub || p.desc)}</p></div>
      ${tabs}
      <div class="m-gal ${mob ? '' : 'one'}">
        <div class="m-desk"><div class="brw-bar"><i></i><i></i><i></i><span class="brw-url">${esc(url)}</span></div>
          <div class="m-scroll sk" id="m-desk">${desk.map((s, i) => `<img src="${s.src}" alt="${esc(p.title)}: ${esc(s.label)}" ${i ? 'hidden loading="lazy"' : ''} decoding="async">`).join('')}</div></div>
        ${mob ? `<div class="m-mob"><div class="m-scroll sk"><img src="${mob.src}" alt="${esc(p.title)}: на телефоне" decoding="async"></div></div>` : ''}
      </div>
      ${stats}${bullets}${note}<div class="m-acts">${acts}</div>`;
    $$('.sk > img', mBody).forEach(markImg);
    const imgs = $$('#m-desk img', mBody);
    const fitTo = i => { $('#m-desk', mBody).style.height = desk[i] && desk[i].fit ? 'auto' : ''; };
    fitTo(0);
    const mm = $('.m-mob .m-scroll', mBody); if (mm && mob && mob.fit) mm.style.height = 'auto';
    $$('[data-tab]', mBody).forEach(b => b.addEventListener('click', () => {
      $$('[data-tab]', mBody).forEach(x => x.classList.toggle('on', x === b));
      imgs.forEach((im, i) => { im.hidden = i !== +b.dataset.tab; });
      fitTo(+b.dataset.tab);
      $('#m-desk', mBody).scrollTop = 0;
    }));
    lastFocus = document.activeElement;
    modal.classList.add('open'); document.body.style.overflow = 'hidden';
    modal.scrollTop = 0;
    setTimeout(() => $('.modal-x', modal).focus({ preventScroll: true }), 60);
  };
  const closeModal = () => {
    modal.classList.remove('open'); document.body.style.overflow = '';
    lastFocus && lastFocus.focus && lastFocus.focus({ preventScroll: true });
  };
  document.addEventListener('click', e => {
    const o = e.target.closest('[data-open]');
    if (o) { e.preventDefault(); openModal(o.dataset.open); return; }
    if (e.target.closest('[data-close]') && modal.classList.contains('open')) closeModal();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { if (modal.classList.contains('open')) closeModal(); else if (root.classList.contains('menu-open')) setMenu(false); }
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.lthumb')) { e.preventDefault(); openModal(e.target.dataset.open); }
  });
  $$('.lthumb').forEach(t => { t.tabIndex = 0; t.setAttribute('role', 'button'); t.setAttribute('aria-label', 'Открыть экраны проекта'); });

  /* ---------- уведомление и копирование ---------- */
  const toast = $('#toast'); let tt;
  const say = msg => { $('span', toast).textContent = msg; toast.classList.add('show'); clearTimeout(tt); tt = setTimeout(() => toast.classList.remove('show'), 3200); };
  const copy = async txt => {
    try { await navigator.clipboard.writeText(txt); return true; }
    catch (e) {
      const ta = document.createElement('textarea'); ta.value = txt; ta.style.cssText = 'position:fixed;opacity:0'; document.body.appendChild(ta); ta.select();
      let ok = false; try { ok = document.execCommand('copy'); } catch (er) {} ta.remove(); return ok;
    }
  };
  $$('[data-copy]').forEach(b => b.addEventListener('click', async () => {
    if (b.dataset.tel && !fine) { location.href = 'tel:' + b.dataset.tel; return; }
    if (!fine && b.dataset.copy.includes('@')) { location.href = 'mailto:' + b.dataset.copy; return; }
    if (await copy(b.dataset.copy)) say('Скопировано: ' + b.dataset.copy); else say(b.dataset.copy);
  }));

  /* ---------- заявка ---------- */
  const form = $('#brief'), preview = $('#preview'), typing = $('#typing');
  const buildMsg = () => {
    const f = new FormData(form), g = k => (f.get(k) || '').toString().trim();
    const lines = [];
    lines.push(g('name') ? `Здравствуйте, Валерий! Меня зовут ${g('name')}.` : 'Здравствуйте, Валерий!');
    if (g('type')) lines.push(`Нужен: ${g('type').toLowerCase()}.`);
    if (g('budget')) lines.push(`Бюджет: ${g('budget')}.`);
    if (g('about')) lines.push(`О проекте: ${g('about')}`);
    if (g('contact')) lines.push(`Мой контакт: ${g('contact')}`);
    if (lines.length === 1) lines.push('Хочу обсудить проект.');
    return lines.join('\n');
  };
  const now = () => { const d = new Date(); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
  let tyT;
  const render = () => {
    preview.innerHTML = esc(buildMsg()) + `<time>${now()} ✓✓</time>`;
    if (typing) { typing.hidden = true; clearTimeout(tyT); tyT = setTimeout(() => { typing.hidden = false; setTimeout(() => { typing.hidden = true; }, 2600); }, 1200); }
  };
  if (form) {
    form.addEventListener('input', render); form.addEventListener('change', render);
    preview.innerHTML = esc(buildMsg()) + `<time>${now()} ✓✓</time>`;
    $$('[data-pick]').forEach(a => a.addEventListener('click', () => {
      const r = form.querySelector(`input[name="type"][value="${a.dataset.pick}"]`); if (r) { r.checked = true; render(); }
    }));
    $('[data-send="mail"]').addEventListener('click', () => {
      const f = new FormData(form);
      const subj = 'Заявка с сайта' + (f.get('type') ? ': ' + f.get('type') : '');
      location.href = `mailto:korepin.eil@yandex.ru?subject=${encodeURIComponent(subj)}&body=${encodeURIComponent(buildMsg())}`;
    });

    /* форма закрыта, пока не открыт приём заявок (LEADS_OPEN на сервере) */
    const closeForm = () => {
      $$('.fld, .agree, .btn-send, .brief-main > p:not(.form-closed)', form).forEach(el => { el.hidden = true; el.style.display = 'none'; });
      const fc = $('.form-closed', form); if (fc) fc.hidden = false;
    };
    fetch('api/health', { cache: 'no-store' }).then(r => r.json()).then(h => { if (h && h.form === false) closeForm(); }).catch(() => {});

    /* отправка заявки на сервер (хранится в России, в Telegram только уведомление без данных) */
    const t0 = Date.now();
    const cIn = form.elements.contact, agree = form.elements.agree, agL = agree.closest('.agree');
    const main = $('.brief-main', form), okBox = $('.brief-ok', form), fail = $('.brief-fail', form), chatSt = $('#chat-st');
    const cErr = $('#c-err');
    const checkC = raw => {
      const v = raw.trim();
      if (!v) return 'Напишите телефон или почту, чтобы я мог ответить';
      if (/^(@|(https?:\/\/)?t\.me\/)/i.test(v)) return 'Укажите, пожалуйста, телефон или почту';
      if (v.includes('@')) return /^[^\s@]+@[^\s@]+\.[A-Za-zА-Яа-я]{2,}$/.test(v) ? '' : 'Проверьте почту: похоже на опечатку';
      if (/^[\d\s()+\-.]+$/.test(v)) {
        const d = v.replace(/\D/g, '');
        const ru = (d.length === 11 && /^[78]9/.test(d)) || (d.length === 10 && d[0] === '9');
        const intl = v.trim().startsWith('+') && d.length >= 10 && d.length <= 15;
        if (!(ru || intl) || /^(\d)\1+$/.test(d.slice(1)) || /0123456789|1234567890/.test(d)) return 'Проверьте номер. Например, +7 900 123-45-67';
        return '';
      }
      return 'Напишите телефон или почту, чтобы я мог ответить';
    };
    const validC = v => !checkC(v);
    cIn.addEventListener('input', () => { if (validC(cIn.value)) cIn.classList.remove('bad'); else if (cIn.classList.contains('bad')) cErr.textContent = checkC(cIn.value); });
    cIn.addEventListener('blur', () => { const ce = cIn.value.trim() && checkC(cIn.value); if (ce) { cErr.textContent = ce; cIn.classList.add('bad'); } });
    agree.addEventListener('change', () => agL.classList.remove('bad'));
    const typingReply = (text, after) => {
      if (!typing) return;
      clearTimeout(tyT);
      setTimeout(() => {
        typing.hidden = false;
        setTimeout(() => {
          typing.hidden = true;
          const m = document.createElement('div');
          m.className = 'msg in sent'; m.innerHTML = esc(text) + `<time>${now()}</time>`;
          typing.parentNode.insertBefore(m, typing);
          after && after();
        }, 1600);
      }, 500);
    };
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (form.classList.contains('busy')) return;
      let bad = false;
      const ce = checkC(cIn.value); if (ce) { cErr.textContent = ce; cIn.classList.add('bad'); cIn.classList.remove('shake'); void cIn.offsetWidth; cIn.classList.add('shake'); cIn.focus(); bad = true; }
      if (!agree.checked) { agL.classList.remove('bad'); void agL.offsetWidth; agL.classList.add('bad'); bad = true; }
      if (bad) return;
      form.classList.add('busy'); fail.hidden = true;
      const f = new FormData(form), g = k => (f.get(k) || '').toString().trim();
      const body = { name: g('name'), contact: g('contact'), type: g('type'), budget: g('budget'), about: g('about'),
        website: g('website'), agree: agree.checked, t: (Date.now() - t0) / 1000, page: location.pathname };
      let ok = false;
      try {
        const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 12000);
        const r = await fetch('api/lead', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctl.signal });
        clearTimeout(to);
        const j = await r.json().catch(() => ({}));
        ok = r.ok && j.ok;
        if (r.status === 429) say('Слишком много заявок подряд. Попробуйте чуть позже');
        if (r.status === 503 && j.error === 'closed') { closeForm(); form.classList.remove('busy'); return; }
        if (r.status === 422) { cErr.textContent = 'Проверьте контакт: телефон или почта'; cIn.classList.add('bad'); cIn.focus(); form.classList.remove('busy'); return; }
      } catch (err) { ok = false; }
      form.classList.remove('busy');
      if (ok) {
        preview.classList.add('sent');
        preview.innerHTML = esc(buildMsg()) + `<time>${now()} <span class="st">✓✓</span></time>`;
        $('.ok-name', okBox).textContent = g('name') ? ', ' + g('name') : '';
        main.hidden = true; okBox.hidden = false;
        if (chatSt) { chatSt.textContent = 'Заявка доставлена ✓'; chatSt.parentNode.classList.add('ok'); }
        typingReply(`Получил вашу заявку${g('name') ? ', ' + g('name') : ''}! Посмотрю и свяжусь с вами в ближайшее время 🙌`);
        okBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
      } else {
        fail.hidden = false;
        fail.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    });
    $('[data-again]', form).addEventListener('click', () => {
      form.reset(); main.hidden = false; okBox.hidden = true; preview.classList.remove('sent');
      $$('.msg.in.sent', form.parentNode).forEach(m => m.remove());
      if (chatSt) { chatSt.textContent = 'Сообщение собирается слева…'; chatSt.parentNode.classList.remove('ok'); }
      render();
    });
  }

  /* ---------- логотип в контактах: зрачок следит за курсором и моргает ---------- */
  const eye = $('.eye-big');
  if (eye) {
    const iris = $('.iris', eye);
    const blink = () => { eye.classList.add('is-blink'); setTimeout(() => eye.classList.remove('is-blink'), 150); setTimeout(blink, 2600 + Math.random() * 4200); };
    setTimeout(blink, 2000);
    let vis = false;
    new IntersectionObserver(es => { vis = es[0].isIntersecting; }).observe(eye);
    const look = () => {
      if (vis && mouse.has) {
        const r = eye.getBoundingClientRect();
        const dx = mouse.x - (r.left + r.width / 2), dy = mouse.y - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 320);
        iris.style.transform = `translate(${(dx / d * 34 * k).toFixed(1)}px,${(dy / d * 16 * k).toFixed(1)}px)`;
      }
      requestAnimationFrame(look);
    };
    look();
    $$('[data-send]').forEach(b => b.addEventListener('pointerenter', () => { eye.classList.add('is-blink'); setTimeout(() => eye.classList.remove('is-blink'), 180); }));
  }

  /* ---------- звёздное небо ---------- */
  const cv = $('#sky');
  if (cv && cv.getContext) {
    const ctx = cv.getContext('2d');
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    let stars = [], shoot = null, run = true;
    const size = () => {
      cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.round(clamp(W * H / 9000, 60, 180));
      stars = Array.from({ length: n }, () => ({ x: Math.random() * W, y: Math.random() * H, r: Math.random() * 1.2 + .25, a: Math.random() * 6, s: Math.random() * .015 + .003, h: Math.random() < .15 ? (Math.random() < .5 ? '236,72,153' : '139,92,246') : '255,255,255', z: Math.random() * .5 + .1 }));
    };
    size(); addEventListener('resize', size, { passive: true });
    document.addEventListener('visibilitychange', () => { run = !document.hidden; if (run) requestAnimationFrame(draw); });
    let last = 0;
    function draw(t) {
      if (!run) return;
      if (t - last < 33) { requestAnimationFrame(draw); return; }
      last = t;
      ctx.clearRect(0, 0, W, H);
      const sy = scrollY;
      for (const s of stars) {
        s.a += s.s; const al = .35 + Math.abs(Math.sin(s.a)) * .65;
        const y = ((s.y - sy * s.z) % H + H) % H;
        ctx.beginPath(); ctx.arc(s.x, y, s.r, 0, 6.283); ctx.fillStyle = `rgba(${s.h},${al.toFixed(2)})`; ctx.fill();
      }
      if (!shoot && Math.random() < .004) shoot = { x: Math.random() * W * .8 + W * .1, y: Math.random() * H * .4, vx: -(6 + Math.random() * 4), vy: 2.5 + Math.random() * 2, l: 1 };
      if (shoot) {
        const g = ctx.createLinearGradient(shoot.x, shoot.y, shoot.x - shoot.vx * 14, shoot.y - shoot.vy * 14);
        g.addColorStop(0, `rgba(255,255,255,${shoot.l})`); g.addColorStop(1, 'rgba(236,72,153,0)');
        ctx.strokeStyle = g; ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(shoot.x, shoot.y); ctx.lineTo(shoot.x - shoot.vx * 14, shoot.y - shoot.vy * 14); ctx.stroke();
        shoot.x += shoot.vx; shoot.y += shoot.vy; shoot.l -= .018;
        if (shoot.l <= 0 || shoot.x < -50 || shoot.y > H + 50) shoot = null;
      }
      requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
  }
})();
