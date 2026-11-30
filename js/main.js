/* SetchatkaGlaza Web Studio — interactions. Vanilla JS, one animation loop. */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement, calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  root.classList.add('js');

  /* Language (RU / EN), remembered between visits */
  let lang = null; try { lang = localStorage.getItem('lang'); } catch (e) {}
  if (!lang) lang = (navigator.language || 'ru').slice(0, 2) === 'ru' ? 'ru' : 'en';
  const setLang = l => { root.lang = l; try { localStorage.setItem('lang', l); } catch (e) {} };
  setLang(lang); $('#lg').onclick = () => setLang(root.lang === 'ru' ? 'en' : 'ru');

  /* Elements and state */
  const cv = $('#bg'), cx = cv.getContext('2d'), glow = $('.cur'), logo = $('.lg img'), nav = $('nav'), bar = $('.pg');
  const ptr = { x: -999, y: -999, nx: .5, ny: .5 }, ease = { x: -999, y: -999, nx: .5, ny: .5 };
  let W, H, P = [], dpr = Math.min(devicePixelRatio || 1, 2), fine = false;

  const resize = () => {
    W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    P = Array.from({ length: Math.min(110, Math.floor(W * H / 14000)) }, () => ({ x: Math.random() * W, y: Math.random() * H, vx: (Math.random() - .5) * .28, vy: (Math.random() - .5) * .28, r: Math.random() * 1.4 + .4, t: Math.random() * 6 }));
  };
  resize(); addEventListener('resize', resize);

  addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    fine = true; ptr.x = e.clientX; ptr.y = e.clientY; ptr.nx = e.clientX / W; ptr.ny = e.clientY / H;
  }, { passive: true });
  addEventListener('pointerleave', () => { ptr.x = ptr.y = -999; });

  /* Particles ("constellation") */
  const stars = () => {
    cx.clearRect(0, 0, W, H);
    for (const p of P) {
      p.x += p.vx; p.y += p.vy; p.t += .02;
      if (p.x < 0) p.x = W; else if (p.x > W) p.x = 0; if (p.y < 0) p.y = H; else if (p.y > H) p.y = 0;
      const dx = ease.x - p.x, dy = ease.y - p.y, d = Math.hypot(dx, dy);
      if (d < 190) { p.x += dx * .006; p.y += dy * .006; cx.strokeStyle = `rgba(255,212,121,${(1 - d / 190) * .5})`; cx.beginPath(); cx.moveTo(p.x, p.y); cx.lineTo(ease.x, ease.y); cx.stroke(); }
      cx.fillStyle = `rgba(220,225,255,${.45 + Math.sin(p.t) * .35})`; cx.beginPath(); cx.arc(p.x, p.y, p.r, 0, 6.3); cx.fill();
    }
    for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) {
      const d = Math.hypot(P[i].x - P[j].x, P[i].y - P[j].y);
      if (d < 120) { cx.strokeStyle = `rgba(139,107,255,${(1 - d / 120) * .3})`; cx.beginPath(); cx.moveTo(P[i].x, P[i].y); cx.lineTo(P[j].x, P[j].y); cx.stroke(); }
    }
  };

  /* One loop: eased pointer, logo tilt, scroll progress — all DOM writes happen here */
  let lastNav = null;
  const tick = () => {
    for (const k of ['x', 'y', 'nx', 'ny']) ease[k] += (ptr[k] - ease[k]) * .09;
    if (fine) {
      glow.style.opacity = 1; glow.style.transform = `translate3d(${ease.x}px,${ease.y}px,0)`;
      logo.style.transform = `rotateY(${((ease.nx - .5) * 14).toFixed(2)}deg) rotateX(${((.5 - ease.ny) * 10).toFixed(2)}deg)`;
    }
    const y = scrollY;
    bar.style.transform = `scaleX(${(y / Math.max(1, root.scrollHeight - H)).toFixed(4)})`;
    const sc = y > 20; if (sc !== lastNav) { nav.classList.toggle('sc', sc); lastNav = sc; }
    stars();
    requestAnimationFrame(tick);
  };
  if (calm) { stars(); } else requestAnimationFrame(tick);


  /* Hero video: right file for the screen, pauses off-screen, calm fallbacks */
  (() => {
    const v = $('.hv-v'); if (!v) return;
    const mq = matchMedia('(max-width: 860px) and (orientation: portrait)'); let mode = null;
    const load = () => {
      const m = mq.matches ? 'm' : 'd'; if (m === mode) return; mode = m;
      const sfx = m === 'm' ? '-m' : '', base = 'assets/video/hero' + sfx;
      v.poster = base.replace('hero', 'hero-poster') + '.jpg';
      v.innerHTML = `<source src="${base}.webm" type="video/webm"><source src="${base}.mp4" type="video/mp4">`;
      v.load(); play();
    };
    const play = () => { if (calm || document.hidden) return; const p = v.play(); if (p && p.catch) p.catch(() => {}); };
    v.muted = true; v.setAttribute('muted', '');
    load(); (mq.addEventListener ? mq.addEventListener('change', load) : mq.addListener(load));
    if (calm) { v.removeAttribute('autoplay'); v.pause(); return; }
    /* run only while the hero is on screen (saves battery) */
    new IntersectionObserver(es => es.forEach(e => e.isIntersecting ? play() : v.pause()), { threshold: 0 }).observe($('.hero'));
    document.addEventListener('visibilitychange', () => document.hidden ? v.pause() : play());
    /* iOS Low Power Mode blocks autoplay: start on the first touch instead */
    addEventListener('touchstart', () => { if (v.paused) play(); }, { once: true, passive: true });
    v.addEventListener('canplay', () => v.classList.add('ok'), { once: true });
  })();

  /* Reveal on scroll */
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .12 });
  $$('.rv').forEach(el => io.observe(el));

  /* Spotlight + tilt on cards */
  $$('.card').forEach(el => {
    el.addEventListener('pointermove', e => {
      const r = el.getBoundingClientRect();
      el.style.setProperty('--x', e.clientX - r.left + 'px'); el.style.setProperty('--y', e.clientY - r.top + 'px');
    });
  });

  /* Portfolio: auto-scroll screenshots when a project is centred in view */
  const cs = new IntersectionObserver(es => es.forEach(e => e.target.classList.toggle('on', e.isIntersecting)), { threshold: .6 });
  $$('.cs').forEach(el => cs.observe(el));

  /* Services tabs */
  const tabs = $$('.tab'), sps = $$('.sp');
  const sel = i => tabs.forEach((t, j) => { t.setAttribute('aria-selected', j === i); sps[j].classList.toggle('on', j === i); });
  tabs.forEach((t, i) => {
    t.onclick = () => sel(i);
    t.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') sel(i); });
    t.onkeydown = e => { const k = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key]; if (k) { e.preventDefault(); const n = (i + k + tabs.length) % tabs.length; sel(n); tabs[n].focus(); } };
  });

  /* Portfolio category filter */
  const wfBtns = $$('.wf-btn'), cards = $$('.cs[data-cat]');
  wfBtns.forEach(btn => {
    btn.onclick = () => {
      const cat = btn.dataset.wf;
      wfBtns.forEach(b => b.setAttribute('aria-pressed', b === btn));
      cards.forEach(c => {
        const show = cat === 'all' || c.dataset.cat === cat;
        c.hidden = !show;
        if (show) c.classList.add('in');
      });
    };
  });

  /* Flagship Case Study & Architecture Modal */
  const CASES = {
    'val-league': {
      color: '#e11d48',
      badge: ['Fullstack Production · Киберспорт · Вологда', 'Fullstack Production · Esports · Vologda'],
      title: ['VAL · Vologda Amateur League', 'VAL · Vologda Amateur League'],
      sub: [
        'Полноценная турнирная платформа Counter-Strike 2 для команд и соло-игроков Вологды: клиентское SPA-приложение (115+ модулей), REST API на Node.js / Express, база PostgreSQL 16 из 47 таблиц и Telegram-бот уведомлений.',
        'Full-featured Counter-Strike 2 tournament platform for Vologda teams and solo players: modular Vite SPA (115+ modules), Node.js / Express REST API, 47-table PostgreSQL 16 database, and Telegram notification bot.'
      ],
      shots: [
        { src: 'assets/shots/val-league.jpg', label: ['Главная страница (скролл)', 'Home page (full scroll)'], mob: false },
        { src: 'assets/shots/val-league-2.jpg', label: ['Турнирный хаб и живые матчи', 'Tournament hub & live matches'], mob: false },
        { src: 'assets/shots/val-league-m.jpg', label: ['Мобильная версия', 'Mobile view'], mob: true }
      ],
      stats: [
        ['47 таблиц', '47 tables', 'Схема PostgreSQL 16 и миграции', 'PostgreSQL 16 schema & migrations'],
        ['2 470+', '2,470+', 'Автотестов и проверок (node:test)', 'Automated assertions (node:test)'],
        ['115+ модулей', '115+ modules', 'Клиентская SPA-архитектура и админка', 'Modular SPA views & admin panel'],
        ['Steam + ЮKassa', 'Steam + YooKassa', 'OAuth-привязка, оплата взносов и сверка', 'Steam OAuth, payments & reconciliation']
      ],
      bullets: [
        ['Авторизация по JWT + подтверждение почты, привязка профиля через Passport-Steam (SteamID64) и подключение Telegram-аккаунта.', 'JWT + email verification auth, Passport-Steam (SteamID64) account linking, and Telegram bot binding.'],
        ['Турнирные сетки Single и Double Elimination (BO1 / BO3), командные заявки 5×5 и 2×2, лист ожидания и соло-миксы с автосборкой составов.', 'Single & Double Elimination brackets (BO1 / BO3), 5v5 & 2v2 team rosters, waitlists, and automated solo-mix team balancing.'],
        ['Приём организационных взносов через ЮKassa с удержанием слота, вебхуками, фоновой сверкой платежей и оформлением возвратов.', 'Entry-fee checkout via YooKassa with slot reservation, webhooks, background payment reconciliation, and refunds.'],
        ['Защита API (Zod-валидация, Helmet, Rate-limit), система тикетов и протестов, Docker Compose и конфигурация под облачный деплой.', 'Hardened API (Zod validation, Helmet, rate limiting), referee ticket/protest desk, and Docker Compose deployment.']
      ],
      note: [
        'Исходный код закрыт (production-проект лиги). С удовольствием проведу живое демо и покажу архитектуру репозитория на созвоне или встрече.',
        'Private repository (production league platform). Happy to run a live demo and code walkthrough on a call or interview.'
      ]
    },
    'knigomany': {
      color: '#eab308',
      badge: ['Fullstack Web App · Социальная платформа', 'Fullstack Web App · Social Platform'],
      title: ['Книгоманы — читательский дневник и клубы', 'Knigomany — Reading Tracker & Book Clubs'],
      sub: [
        'Многопользовательский веб-сервис учёта чтения, рецензий и обсуждения книг по главам: Express 5, PostgreSQL + Sequelize ORM (23 модели) с автоматическим WASM-фоллбэком на PGlite для запуска в один клик.',
        'Multi-user reading diary, analytics, and chapter-based book club web app powered by Express 5, PostgreSQL + Sequelize ORM (23 models) with automatic zero-setup PGlite WASM fallback.'
      ],
      shots: [
        { src: 'assets/shots/knigomany.jpg', label: ['Главная страница', 'Landing & overview'], mob: false },
        { src: 'assets/shots/knigomany-2.jpg', label: ['Каталог (345 книг и 20 жанров)', 'Catalog (345 books & 20 genres)'], mob: false },
        { src: 'assets/shots/knigomany-m.jpg', label: ['Мобильная версия', 'Mobile view'], mob: true }
      ],
      stats: [
        ['23 модели', '23 models', 'PostgreSQL + Sequelize ORM и CLI-миграции', 'PostgreSQL + Sequelize ORM & CLI migrations'],
        ['324 теста', '324 tests', 'Unit + Supertest интеграции (92% coverage)', 'Unit + Supertest suite (92% line coverage)'],
        ['345 книг', '345 books', 'Предзаполненный каталог и 20 подборок', 'Seeded catalog & 20 curated collections'],
        ['Sharp PNG', 'Sharp PNG', 'Серверная генерация карточки «Книжный год»', 'Server-side "Reading Year" shareable PNG']
      ],
      bullets: [
        ['Личные полки («Хочу», «Читаю», «Прочитал», «Бросил»), трекинг страниц, годовая цель, серии дней и импорт/экспорт данных в CSV и JSON.', 'Personal shelves, page progress tracking, annual reading goals, streaks, and full CSV/JSON data import & export.'],
        ['Книжные клубы с обсуждением строго по главам (защита от спойлеров), лента активности друзей, подписки и личные сообщения.', 'Chapter-gated book club threads (spoiler-safe), social activity feed, user follows, and direct messaging.'],
        ['Строгая безопасность: сессии в БД (connect-pg-simple), bcrypt (12 раундов), строгий Helmet CSP с криптографическим nonce и CSRF-токенами.', 'Production security: DB-backed sessions, bcrypt (12 rounds), strict per-request Helmet CSP nonces, and CSRF protection.'],
        ['4-уровневая ролевая модель (читатель, модератор, библиотекарь, администратор), панель жалоб и CLI-рассылка дайджестов.', '4-role RBAC (reader, moderator, librarian, admin), moderation queue, and automated digest CLI.']
      ],
      note: [
        'Дипломный fullstack-проект (выпуск 2026). Полный архив с автотестами и документацией готов показать по запросу.',
        'Fullstack capstone project (2026). Full codebase, test suite, and live walkthrough available upon request.'
      ]
    },
    'misprint-store': {
      color: '#dc2626',
      badge: ['E-Commerce Web App · Next.js 15 + TypeScript', 'E-Commerce Web App · Next.js 15 + TypeScript'],
      title: ['MISPRINT® — интернет-магазин бренда одежды', 'MISPRINT® — Independent Streetwear Store'],
      sub: [
        'Современное e-commerce веб-приложение в швейцарской типографической эстетике на базе Next.js 15 (App Router), React 19 и строгого TypeScript с полным циклом выбора товара и оформления заказа.',
        'Editorial streetwear e-commerce web application built with Next.js 15 (App Router), React 19, and strict TypeScript, featuring a complete browsing-to-checkout customer flow.'
      ],
      shots: [
        { src: 'assets/shots/misprint-store.jpg', label: ['Главная витрина бренда', 'Editorial storefront'], mob: false },
        { src: 'assets/shots/misprint-store-2.jpg', label: ['Каталог и фильтры (/shop)', 'Catalog & filters (/shop)'], mob: false },
        { src: 'assets/shots/misprint-store-m.jpg', label: ['Мобильная версия', 'Mobile view'], mob: true }
      ],
      stats: [
        ['Next.js 15', 'Next.js 15', 'App Router + React 19 (26 SSG/SSR путей)', 'App Router + React 19 (26 SSG/SSR routes)'],
        ['TypeScript', 'TypeScript', 'Строгая типизация каталога, корзины и форм', 'Strict typing across catalog, cart & forms'],
        ['3 темы UI', '3 UI themes', 'Мгновенное переключение Бумага / Чёрный / Красный', 'Instant Paper / Black / Red theme switcher'],
        ['9 QA-сьютов', '9 QA suites', 'Автопроверки Playwright (контраст, ссылки, перф)', 'Playwright audits (contrast, links, perf)']
      ],
      bullets: [
        ['Каталог на 15 позиций и 8 категорий с мгновенной фильтрацией, сортировкой, выбором цвета/размера и лайтбоксом студийной съёмки.', '15-item catalog across 8 categories with instant filtering, sorting, color/size selectors, and studio zoom lightbox.'],
        ['Персистентная корзина (drawer + расчёт доставки), пошаговый чекаут с клиентской валидацией и динамическая страница статуса заказа (/order/[id]).', 'Persistent slide-over cart, validated checkout flow, and dynamic order confirmation route (/order/[id]).'],
        ['Плавные переходы и микроанимации на Framer Motion 12 и GSAP с бережной поддержкой prefers-reduced-motion.', 'Editorial motion design powered by Framer Motion 12 and GSAP with full prefers-reduced-motion support.'],
        ['Набор из 9 автоматизированных e2e-скриптов на Playwright: проверка контрастности всех 3 тем, целостности ссылок, галерей и скорости загрузки.', '9 automated Playwright verification scripts auditing WCAG contrast across all 3 themes, links, galleries, and Web Vitals.']
      ],
      note: [
        'Закрытый репозиторий концепт-магазина. Готов продемонстрировать работу витрины, тем и автотестов Playwright.',
        'Private concept repository. Live Next.js storefront and Playwright QA suite available for demonstration.'
      ]
    },
    'autoteamvologda': {
      color: '#2563eb',
      badge: ['Коммерческий проект + Своя CMS · Вологда', 'Commercial Site + Custom CMS · Vologda'],
      title: ['AutoTeamVologda (ATV) — кузовное ателье + CMS', 'AutoTeamVologda (ATV) — Auto Body Shop + CMS'],
      sub: [
        'Многостраничный коммерческий сайт реального автосервиса в Вологде с собственной лёгкой админ-панелью владельца и архитектурой, полностью избавляющей малый бизнес от рисков по 152-ФЗ.',
        'Multi-page commercial website for a Vologda auto body workshop featuring a custom zero-bloat owner CMS and privacy-first 152-FZ compliant lead routing.'
      ],
      shots: [
        { src: 'assets/shots/autoteamvologda.jpg', label: ['Главная страница (скролл)', 'Home page (full scroll)'], mob: false },
        { src: 'assets/shots/autoteamvologda-2.jpg', label: ['Портфолио работ с фильтрами (/raboty)', 'Filterable work portfolio (/raboty)'], mob: false },
        { src: 'assets/shots/autoteamvologda-m.jpg', label: ['Мобильная версия', 'Mobile view'], mob: true }
      ],
      stats: [
        ['Своя CMS', 'Custom CMS', 'Панель владельца (/vhod) и 30 автобэкапов', 'Owner admin (/vhod) + 30 rollback backups'],
        ['~7 КБ JS', '~7 KB JS', 'Сборка Vite 8 + нативные CSS scroll-timeline', '7 KB Vite 8 bundle + CSS scroll-timeline'],
        ['Sharp WebP', 'Sharp WebP', 'Автоповорот EXIF и сжатие фото с телефона', 'EXIF auto-orient & WebP mobile compression'],
        ['152-ФЗ Ready', '152-FZ Ready', 'Прямые заявки в мессенджеры без сбора ПДн', 'Direct messenger leads with zero PII forms']
      ],
      bullets: [
        ['Владелец автосервиса фотографирует готовую машину на смартфон и за 30 секунд публикует кейс через /vhod — сервер сам выравнивает EXIF-ориентацию и нарезает WebP.', 'Workshop owner snaps a finished car on a phone and publishes the case via /vhod in 30 seconds — Sharp auto-orients EXIF and compresses to WebP.'],
        ['Перед каждым сохранением контента CMS автоматически создаёт резервный снимок (хранится до 30 версий с откатом в один клик).', 'Every content save creates an automatic JSON snapshot (up to 30 versions) with 1-click rollback safety.'],
        ['Архитектура соответствия 152-ФЗ: отказ от хранения персональных данных на сервере в пользу deep-link оценки по фото в WhatsApp / Telegram / VK и загрузки Метрики строго после согласия.', '152-FZ compliance by design: zero server-side customer PII storage, photo-estimate deep links to WhatsApp/Telegram/VK, and consent-gated analytics.'],
        ['Локальное SEO под Вологду: SSR на Express 5 + EJS, микроразметка Schema.org AutoBodyShop, живой индикатор «Открыто / Закрыто» по часовому поясу и Docker-деплой.', 'Local Vologda SEO: fast Express 5 + EJS SSR, Schema.org AutoBodyShop structured data, live timezone open/closed badge, and Docker deployment.']
      ],
      note: [
        'Коммерческий проект (приватный репозиторий). Могу показать устройство админ-панели и пайплайна сжатия фото на встрече.',
        'Commercial client codebase (private repo). Happy to walk through the custom CMS and image pipeline live.'
      ]
    }
  };

  const cmOv = $('#caseModal');
  if (cmOv) {
    const cmBadge = $('#cmBadge'), cmTitle = $('#cmTitle'), cmSub = $('#cmSub'), cmVbar = $('#cmVbar'),
          cmStage = $('#cmStage'), cmImg = $('#cmImg'), cmStats = $('#cmStats'), cmList = $('#cmList'),
          cmNote = $('#cmNote'), cmClose = $('#cmClose'), cmOrder = $('#cmOrder');
    let lastFocus = null, curSlug = null, curShot = 0;

    const bi = (ru, en) => `<span class="ru">${ru}</span><span class="en">${en}</span>`;

    const renderShot = (c, idx) => {
      curShot = idx;
      const sh = c.shots[idx];
      cmStage.classList.toggle('mob', !!sh.mob);
      cmStage.scrollTop = 0;
      cmImg.src = sh.src;
      cmImg.alt = c.title[0] + ' — ' + sh.label[0];
      $$('.cm-vbtn', cmVbar).forEach((b, j) => b.classList.toggle('on', j === idx));
    };

    const openCase = slug => {
      const c = CASES[slug]; if (!c) return;
      curSlug = slug;
      lastFocus = document.activeElement;
      cmOv.style.setProperty('--c', c.color);
      cmBadge.innerHTML = bi(c.badge[0], c.badge[1]);
      cmTitle.innerHTML = bi(c.title[0], c.title[1]);
      cmSub.innerHTML = bi(c.sub[0], c.sub[1]);
      cmVbar.innerHTML = c.shots.map((sh, i) => `<button type="button" class="cm-vbtn${i === 0 ? ' on' : ''}" data-si="${i}">${bi(sh.label[0], sh.label[1])}</button>`).join('');
      $$('.cm-vbtn', cmVbar).forEach(b => { b.onclick = () => renderShot(c, +b.dataset.si); });
      renderShot(c, 0);
      cmStats.innerHTML = c.stats.map(s => `<div class="cm-st"><strong>${bi(s[0], s[1])}</strong><span>${bi(s[2], s[3])}</span></div>`).join('');
      cmList.innerHTML = c.bullets.map(b => `<li>${bi(b[0], b[1])}</li>`).join('');
      cmNote.innerHTML = bi(c.note[0], c.note[1]);
      cmOv.hidden = false;
      requestAnimationFrame(() => cmOv.classList.add('on'));
      document.body.classList.add('cm-lock');
      cmClose.focus();
    };

    const closeCase = () => {
      if (!cmOv.classList.contains('on')) return;
      cmOv.classList.remove('on');
      document.body.classList.remove('cm-lock');
      setTimeout(() => { if (!cmOv.classList.contains('on')) cmOv.hidden = true; }, 280);
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    };

    $$('[data-case]').forEach(el => {
      el.addEventListener('click', e => { e.preventDefault(); openCase(el.dataset.case); });
      if (el.tagName !== 'BUTTON' && el.tagName !== 'A') {
        el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openCase(el.dataset.case); } });
      }
    });
    cmClose.onclick = closeCase;
    if (cmOrder) cmOrder.onclick = () => closeCase();
    cmOv.addEventListener('click', e => { if (e.target === cmOv) closeCase(); });
    addEventListener('keydown', e => { if (e.key === 'Escape' && cmOv.classList.contains('on')) closeCase(); });
  }
})();
