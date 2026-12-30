/* Snapgram web app — onboarding, chats, conversation */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const STORE = 'snapgram.profile';

  /* same deterministic algorithm as the landing page / Android client */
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
    return `${1000 + (a % 9000)} ${1000 + (((b ^ c) >>> 0) % 9000)}`;
  };
  const makeHandle = (name, email, number) => {
    const clean = (v) => String(v || '').toLowerCase().replace(/[^a-z0-9]+/g, '.').replace(/^\.|\.$/g, '');
    return `@${(clean(name) || clean(String(email).split('@')[0]) || 'you').slice(0, 14)}.${number.slice(-4)}`;
  };
  const validEmail = (v) => /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(String(v).trim());

  const store = {
    read() { try { return JSON.parse(localStorage.getItem(STORE) || 'null'); } catch { return null; } },
    write(p) { try { localStorage.setItem(STORE, JSON.stringify(p)); } catch { /* ignore */ } },
    clear() { try { localStorage.removeItem(STORE); } catch { /* ignore */ } },
  };

  const snack = $('#snack');
  let snackTimer;
  const toast = (msg) => {
    snack.textContent = msg;
    snack.classList.add('is-on');
    clearTimeout(snackTimer);
    snackTimer = setTimeout(() => snack.classList.remove('is-on'), 2200);
  };

  const PEOPLE = [
    { id: 'maya', name: 'Maya Chen', initial: 'M', hue: 'linear-gradient(140deg,#A9F5D6,#4ED8A9)', ink: '#0A2A20', last: 'sent a photo', time: '9:41', unread: 2, replies: ['haha yes!', 'sending you the shots now', 'ok but have you tried the new call quality?', 'haha'] },
    { id: 'ava', name: 'Ava Lindqvist', initial: 'A', hue: 'linear-gradient(140deg,#FFD98A,#FFA86B)', ink: '#2A1602', last: 'that story was unreal', time: '9:38', unread: 0, replies: ['thank you!!', 'shot it on the new camera mode', 'we should shoot together this weekend'] },
    { id: 'jonah', name: 'Jonah Park', initial: 'J', hue: 'linear-gradient(140deg,#C9B8FF,#8B6BFF)', ink: '#12082A', last: 'voice note · 0:12', time: '9:12', unread: 0, replies: ['listening now', 'ok that is a great idea', 'count me in'] },
    { id: 'sara', name: 'Sara Okafor', initial: 'S', hue: 'linear-gradient(140deg,#FFB6CE,#FF5C93)', ink: '#2A0716', last: 'your number works', time: '8:54', unread: 1, replies: ['adding you now', 'the number thing is so much better', 'no more asking for digits'] },
    { id: 'kai', name: 'Kai Mensah', initial: 'K', hue: 'linear-gradient(140deg,#9BE7FF,#3FB8F5)', ink: '#04212E', last: 'voice note · 0:34', time: '8:12', unread: 0, replies: ['sounds good', 'sending the file now', 'let us do 8pm'] },
    { id: 'noah', name: 'Noah Silva', initial: 'N', hue: 'linear-gradient(140deg,#FFE28A,#FFB020)', ink: '#2A1A00', last: 'see you at 8', time: '7:58', unread: 0, replies: ['perfect', 'bringing the camera', 'see you there'] },
    { id: 'lena', name: 'Lena Fischer', initial: 'L', hue: 'linear-gradient(140deg,#B9F5C9,#3FD98A)', ink: '#062A16', last: 'liked your story', time: '7:40', unread: 0, replies: ['that shot was gorgeous', 'teach me the filter', 'ok sending mine'] },
    { id: 'snapgram', name: 'Snapgram', initial: 'S', hue: 'linear-gradient(140deg,#8B6BFF,#FF4D8D)', ink: '#fff', last: 'Your Snapgram Number is ready', time: '8:30', unread: 0, replies: ['Welcome to Snapgram! Tap a chat to start messaging.'] },
  ];

  const screens = {
    onboard: $('#onboard'), home: $('#home'), chat: $('#conversation'), me: $('#me'),
  };
  const show = (name) => {
    Object.entries(screens).forEach(([k, el]) => { el.hidden = k !== name; });
  };

  let profile = store.read();
  let activePeer = null;

  /* ---------------- onboarding ---------------- */
  const onboardForm = $('#onboardForm');
  const obEmail = $('#obEmail');
  const obName = $('#obName');
  const obErr = $('#obErr');

  obEmail.addEventListener('input', () => { obErr.textContent = ''; });
  onboardForm.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const email = obEmail.value.trim();
    if (!validEmail(email)) {
      obErr.textContent = 'Enter a valid email, e.g. you@example.com';
      obEmail.focus();
      return;
    }
    const number = makeNumber(email);
    profile = {
      email, name: obName.value.trim(), number,
      handle: makeHandle(obName.value, email, number),
      createdAt: Date.now(),
    };
    store.write(profile);
    boot();
    toast(`Your Snapgram Number is ${number}`);
  });

  /* ---------------- render home ---------------- */
  const meBtn = $('#meBtn');
  const chatList = $('#chatList');

  const renderStories = () => {
    const wrap = $('#stories');
    wrap.innerHTML = '';
    const me = document.createElement('button');
    me.className = 'story story--me';
    me.innerHTML = `<span class="story__ring"><span class="story__face" style="background:linear-gradient(140deg,#C9B8FF,#8B6BFF);color:#12082A">${(profile.name || 'You')[0].toUpperCase()}</span></span><span>You</span>`;
    wrap.appendChild(me);
    PEOPLE.slice(0, 5).forEach((p) => {
      const el = document.createElement('button');
      el.className = 'story';
      el.innerHTML = `<span class="story__ring"><span class="story__face" style="background:${p.hue};color:${p.ink}">${p.initial}</span></span><span>${p.name.split(' ')[0]}</span>`;
      el.addEventListener('click', () => toast(`${p.name.split(' ')[0]}'s story — 3 snaps`));
      wrap.appendChild(el);
    });
  };

  const renderChats = () => {
    chatList.innerHTML = '';
    PEOPLE.forEach((p) => {
      const li = document.createElement('li');
      li.className = 'chat-row';
      li.innerHTML = `
        <span class="chat-row__face" style="background:${p.hue};color:${p.ink}">${p.initial}</span>
        <div class="chat-row__body"><b>${p.name}</b><small>${p.last}</small></div>
        <div class="chat-row__meta"><time>${p.time}</time>${p.unread ? `<span class="chat-row__badge">${p.unread}</span>` : ''}</div>`;
      li.addEventListener('click', () => openChat(p));
      chatList.appendChild(li);
    });
  };

  const renderMe = () => {
    $('#meName').textContent = profile.name || 'Snapgram user';
    $('#meHandle').textContent = profile.handle;
    $('#meNumber').textContent = profile.number;
    $('#meEmail').textContent = profile.email;
    const initial = (profile.name || profile.email)[0].toUpperCase();
    $('#meAvatar').textContent = initial;
    meBtn.textContent = initial;
  };

  /* ---------------- conversation ---------------- */
  const thread = $('#thread');
  const composer = $('#composer');
  const msgInput = $('#msgInput');

  const bubble = (text, kind) => {
    const el = document.createElement('div');
    el.className = `bubble bubble--${kind}`;
    el.textContent = text;
    thread.appendChild(el);
    thread.scrollTop = thread.scrollHeight;
    return el;
  };

  const openChat = (person) => {
    activePeer = person;
    $('#peerName').textContent = person.name;
    $('#peerAvatar').textContent = person.initial;
    $('#peerAvatar').style.background = person.hue;
    $('#peerAvatar').style.color = person.ink;
    thread.innerHTML = '';
    bubble('Today', 'time');
    if (person.id === 'snapgram') {
      bubble(`Welcome! Your Snapgram Number is ${profile.number}. Share it and friends can message you without a phone number.`, 'in');
    } else {
      bubble(`Hey! It's ${person.name.split(' ')[0]} — added you with your Snapgram Number.`, 'in');
      bubble('That worked instantly. No SMS code', 'out');
      bubble(person.replies[0], 'in');
    }
    show('chat');
    setTimeout(() => msgInput.focus(), 150);
  };

  composer.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const text = msgInput.value.trim();
    if (!text) return;
    bubble(text, 'out');
    msgInput.value = '';
    if (!activePeer) return;

    const typing = document.createElement('div');
    typing.className = 'typing';
    typing.innerHTML = '<i></i><i></i><i></i>';
    setTimeout(() => {
      thread.appendChild(typing);
      thread.scrollTop = thread.scrollHeight;
      setTimeout(() => {
        typing.remove();
        const pool = activePeer.replies;
        bubble(pool[Math.floor(Math.random() * pool.length)], 'in');
      }, 1100);
    }, 350);
  });

  $('#backBtn').addEventListener('click', () => { show('home'); });

  /* ---------------- navigation ---------------- */
  meBtn.addEventListener('click', () => { renderMe(); show('me'); });
  $('#meBack').addEventListener('click', () => show('home'));
  $('#searchBtn').addEventListener('click', () => toast('Search is coming to the demo soon'));

  document.querySelectorAll('.tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('is-active', t === tab));
      const name = tab.dataset.tab;
      if (name === 'me') { renderMe(); show('me'); }
      else if (name === 'chats') show('home');
      else toast(`${tab.textContent} — preview coming soon`);
    });
  });

  $('#copyMine').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(profile.number);
      toast('Snapgram Number copied');
    } catch { toast(profile.number); }
  });

  $('#signOut').addEventListener('click', () => {
    store.clear();
    profile = null;
    location.reload();
  });

  /* ---------------- boot ---------------- */
  const boot = () => {
    if (!profile) { show('onboard'); return; }
    renderStories();
    renderChats();
    renderMe();
    show('home');
  };

  if (location.hash === '#me' && profile) { renderMe(); show('me'); }
  else boot();

  /* register the service worker so the landing page can install us */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
  }
})();
