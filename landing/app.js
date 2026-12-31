/* Snapgram landing — interactions */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------------- nav ---------------- */
  const nav = $('#nav');
  const burger = $('#burger');
  const onScroll = () => nav.classList.toggle('is-stuck', window.scrollY > 12);
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });

  burger?.addEventListener('click', () => {
    const open = nav.classList.toggle('is-open');
    burger.setAttribute('aria-expanded', String(open));
  });
  $$('#navLinks a').forEach((a) => a.addEventListener('click', () => {
    nav.classList.remove('is-open');
    burger?.setAttribute('aria-expanded', 'false');
  }));

  /* ---------------- reveal on scroll ---------------- */
  const revealItems = $$('.reveal');
  if ('IntersectionObserver' in window && !reduceMotion) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e, i) => {
        if (!e.isIntersecting) return;
        const el = e.target;
        const delay = Math.min(i * 70, 280);
        setTimeout(() => el.classList.add('is-in'), delay);
        io.unobserve(el);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.12 });
    revealItems.forEach((el) => io.observe(el));
  } else {
    revealItems.forEach((el) => el.classList.add('is-in'));
  }

  /* ---------------- animated counters ---------------- */
  const counters = $$('[data-count]');
  const runCounter = (el) => {
    const target = parseFloat(el.dataset.count);
    const decimals = parseInt(el.dataset.decimals || '0', 10);
    const suffix = el.dataset.suffix || '';
    const duration = 1500;
    const start = performance.now();
    const tick = (now) => {
      const p = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - p, 3);
      const value = target * eased;
      el.textContent = value.toFixed(decimals).replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (p === 1 ? suffix : '');
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  if ('IntersectionObserver' in window && !reduceMotion) {
    const cio = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) { runCounter(e.target); cio.unobserve(e.target); }
      });
    }, { threshold: 0.6 });
    counters.forEach((el) => cio.observe(el));
  } else {
    counters.forEach((el) => { el.textContent = el.dataset.count + (el.dataset.suffix || ''); });
  }

  /* ---------------- card spotlight ---------------- */
  $$('.card').forEach((card) => {
    card.addEventListener('pointermove', (ev) => {
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${ev.clientX - r.left}px`);
      card.style.setProperty('--my', `${ev.clientY - r.top}px`);
    });
  });

  /* ---------------- toast ---------------- */
  const toastEl = $('#toast');
  let toastTimer;
  const toast = (msg) => {
    toastEl.textContent = msg;
    toastEl.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('is-on'), 2600);
  };

  /* ---------------- Snapgram Number generator ----------------
     Mirrors the in-app algorithm: the number is derived from the
     normalised email, so the same email always recovers the same
     number. The last block is salted with a device/app constant. */
  const fnv1a = (str, seed = 0x811c9dc5) => {
    let h = seed >>> 0;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h >>> 0;
  };

  const makeNumber = (email) => {
    const norm = String(email).trim().toLowerCase();
    const a = fnv1a(norm);
    const b = fnv1a(norm, 0x9e3779b9);
    const c = fnv1a(`sg:${norm}`);
    const block1 = String(1000 + (a % 9000));
    const block2 = String(1000 + (((b ^ c) >>> 0) % 9000));
    return `${block1} ${block2}`;
  };

  const makeHandle = (name, email, number) => {
    const base = (name || '').trim().toLowerCase().replace(/[^a-z0-9]+/g, '.').replace(/^\.|\.$/g, '');
    const fallback = String(email).split('@')[0].toLowerCase().replace(/[^a-z0-9]+/g, '.');
    const slug = (base || fallback || 'you').slice(0, 14);
    return `@${slug}.${number.slice(-4)}`;
  };

  const isValidEmail = (value) => /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(String(value).trim());

  /* ---------------- signup flow ---------------- */
  const form = $('#signupForm');
  const emailInput = $('#email');
  const nameInput = $('#displayName');
  const emailErr = $('#emailErr');
  const issued = $('#issued');
  const issuedNum = $('#issuedNum');
  const issuedHandle = $('#issuedHandle');
  const issuedMeta = $('#issuedMeta');
  const STORE = 'snapgram.profile';

  const readProfile = () => {
    try { return JSON.parse(localStorage.getItem(STORE) || 'null'); } catch { return null; }
  };
  const saveProfile = (p) => {
    try { localStorage.setItem(STORE, JSON.stringify(p)); } catch { /* private mode */ }
  };

  const scrambleTo = (el, final) => {
    if (reduceMotion) { el.textContent = final; return; }
    const chars = '0123456789';
    const started = performance.now();
    const duration = 900;
    const frame = (now) => {
      const p = Math.min((now - started) / duration, 1);
      const settled = Math.floor(p * final.length);
      let out = '';
      for (let i = 0; i < final.length; i++) {
        const ch = final[i];
        if (ch === ' ') { out += ' '; continue; }
        out += i < settled ? ch : chars[Math.floor(Math.random() * chars.length)];
      }
      el.textContent = out;
      if (p < 1) requestAnimationFrame(frame);
      else el.textContent = final;
    };
    requestAnimationFrame(frame);
  };

  const showIssued = (profile, animate = true) => {
    issuedNum.textContent = '•••• ••••';
    issuedHandle.textContent = profile.handle;
    issuedMeta.textContent = `Issued to ${profile.email}`;
    form.hidden = true;
    issued.hidden = false;
    if (animate) scrambleTo(issuedNum, profile.number);
    else issuedNum.textContent = profile.number;
  };

  const resetDemo = () => {
    issued.hidden = true;
    form.hidden = false;
    emailErr.textContent = '';
    emailInput.removeAttribute('aria-invalid');
    emailInput.focus({ preventScroll: true });
  };

  const existing = readProfile();
  if (existing?.email && existing?.number) {
    showIssued(existing, false);
    emailInput.value = existing.email;
    nameInput.value = existing.name || '';
  }

  emailInput?.addEventListener('input', () => {
    if (!emailInput.value) { emailErr.textContent = ''; emailInput.removeAttribute('aria-invalid'); }
  });

  form?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const email = emailInput.value.trim();
    if (!isValidEmail(email)) {
      emailErr.textContent = 'Enter a valid email address, e.g. you@example.com';
      emailInput.setAttribute('aria-invalid', 'true');
      emailInput.focus();
      return;
    }
    emailErr.textContent = '';
    emailInput.removeAttribute('aria-invalid');

    const number = makeNumber(email);
    const profile = {
      email,
      name: nameInput.value.trim(),
      number,
      handle: makeHandle(nameInput.value, email, number),
      createdAt: Date.now(),
    };
    saveProfile(profile);
    showIssued(profile, true);
  });

  const copyText = async (text, message) => {
    try {
      await navigator.clipboard.writeText(text);
      toast(message);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
      toast(message);
    }
  };

  $('#copyNum')?.addEventListener('click', () => {
    const p = readProfile();
    if (p) copyText(p.number, `Snapgram Number ${p.number} copied`);
  });
  issuedHandle?.addEventListener('click', () => {
    const p = readProfile();
    if (p) copyText(p.handle, `${p.handle} copied`);
  });
  $('#resetDemo')?.addEventListener('click', resetDemo);

  $$('[data-copy]').forEach((btn) => {
    btn.addEventListener('click', () => copyText(btn.dataset.copy, `${btn.dataset.copy} copied`));
  });

  /* ---------------- modal ---------------- */
  const modal = $('#modal');
  const modalTitle = $('#modalTitle');
  const modalBody = $('#modalBody');
  const modalCode = $('#modalCode');
  const openModal = (title, body, code = '') => {
    modalTitle.textContent = title;
    modalBody.textContent = body;
    modalCode.textContent = code;
    modalCode.hidden = !code;
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    $('.modal__x', modal)?.focus();
  };
  const closeModal = () => {
    modal.hidden = true;
    document.body.style.overflow = '';
  };
  modal?.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) closeModal(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modal.hidden) closeModal(); });

  /* ---------------- published APK ---------------- */
  const apkBtn = $('#apkBtn');
  if (apkBtn) {
    fetch(apkBtn.getAttribute('href'), { method: 'HEAD' })
      .then((res) => {
        if (!res.ok) return;
        const bytes = Number(res.headers.get('content-length') || 0);
        const meta = $('#apkMeta', apkBtn);
        if (meta && bytes > 0) {
          const size = bytes >= 1048576
            ? `${Math.round(bytes / 1048576)} MB`
            : `${Math.max(1, Math.round(bytes / 1024))} KB`;
          meta.textContent = `Android \u00b7 ${size}`;
        }
        apkBtn.hidden = false;
      })
      .catch(() => {});
  }

  /* ---------------- PWA install ---------------- */
  let installEvent = null;
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    installEvent = e;
  });
  $('#installBtn')?.addEventListener('click', async () => {
    if (installEvent) {
      installEvent.prompt();
      const { outcome } = await installEvent.userChoice;
      installEvent = null;
      toast(outcome === 'accepted' ? 'Installing Snapgram…' : 'You can install any time from the browser menu');
      return;
    }
    const ua = navigator.userAgent;
    const isIos = /iPad|iPhone|iPod/.test(ua);
    const isAndroid = /Android/.test(ua);
    toast(isIos
      ? 'Safari: Share → Add to Home Screen'
      : isAndroid
        ? 'Chrome: ⋮ menu → Install app'
        : 'Chrome or Edge: install icon in the address bar');
    setTimeout(() => { window.location.href = 'app.html'; }, 900);
  });

  /* ---------------- misc ---------------- */
  $('#year').textContent = new Date().getFullYear();

  /* subtle parallax on the hero phone */
  if (!reduceMotion && window.matchMedia('(pointer: fine)').matches) {
    const phone = $('#phone');
    const stage = phone?.parentElement;
    stage?.addEventListener('pointermove', (e) => {
      const r = stage.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5;
      const y = (e.clientY - r.top) / r.height - 0.5;
      phone.style.transform = `rotate(${-2.5 + x * 3}deg) translate3d(${x * 10}px, ${y * 8}px, 0)`;
    });
    stage?.addEventListener('pointerleave', () => { phone.style.transform = ''; });
  }
})();
