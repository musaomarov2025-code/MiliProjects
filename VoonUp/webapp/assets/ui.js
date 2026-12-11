/* VoonUp — интерфейс мини-приложения (SPA без сборки). */
(function () {
  const API = window.VoonUpAPI;
  const tg = API.tg;
  const root = document.getElementById("app");

  const state = {
    screen: "home",
    me: null,
    tasks: [],
    top: [],
    friends: null,
    history: []
  };

  /* ───────── helpers ───────── */
  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );

  const fmt = (n) => Number(n || 0).toLocaleString("ru-RU");

  function toast(msg) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    requestAnimationFrame(() => el.classList.add("is-show"));
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("is-show"), 2100);
  }

  function haptic(type) {
    try {
      if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred(type || "light");
    } catch (e) { /* noop */ }
  }

  function logo(size) {
    const s = size || 30;
    return `<svg class="brand__mark" width="${s}" height="${s}" viewBox="0 0 32 32" aria-hidden="true">
      <defs><linearGradient id="vg" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#b6ff3c"/><stop offset="1" stop-color="#12a150"/>
      </linearGradient></defs>
      <path d="M22.5 4.5a12 12 0 1 0 5 15.6A9.6 9.6 0 0 1 22.5 4.5Z" fill="url(#vg)"/>
      <circle cx="25.5" cy="7" r="2.4" fill="#e6ffb0"/>
    </svg>`;
  }

  const topbar = () => `
    <header class="topbar">
      <div class="brand">
        ${logo(30)}
        <span class="brand__word"><span class="brand__v">Voon</span><span class="brand__up">Up</span></span>
      </div>
      <div class="chip chip--bal">🌙 <b id="topBal">${fmt(state.me ? state.me.balance : 0)}</b></div>
    </header>`;

  const tabbar = () => {
    const tabs = [
      { id: "home", ico: "🏠", label: "Главная" },
      { id: "tasks", ico: "💼", label: "Задания" },
      { id: "top", ico: "🏆", label: "Топ" },
      { id: "friends", ico: "👥", label: "Друзья" },
      { id: "profile", ico: "👤", label: "Профиль" }
    ];
    return `<nav class="tabbar">${tabs
      .map(
        (t) => `<button class="tab ${state.screen === t.id ? "is-active" : ""}" data-go="${t.id}">
          <span class="tab__ico">${t.ico}</span><span>${t.label}</span>
        </button>`
      )
      .join("")}</nav>`;
  };

  /* ───────── screens ───────── */
  function screenHome() {
    const me = state.me || { balance: 0, done: 0, friends: 0 };
    const doneIds = state.tasks.filter((t) => t.done).length;
    return `<main class="screen">
      <section class="hero">
        <div class="hero__label">Твой баланс</div>
        <div class="hero__value">${fmt(me.balance)} <span style="font-size:22px">очков</span></div>
        <div class="hero__row">
          <div class="hero__stat"><b>${doneIds}</b>заданий</div>
          <div class="hero__stat"><b>${me.friends || 0}</b>друзей</div>
          <div class="hero__stat"><b>${me.refPercent || 10}%</b>с друга</div>
        </div>
      </section>

      <h2 class="section-title">Быстрый старт</h2>
      <div class="tiles">
        <button class="tile" data-go="tasks">
          <span class="tile__ico">💼</span>
          <span class="tile__name">Задания</span>
          <span class="tile__desc">Выполняй и получай очки</span>
        </button>
        <button class="tile" data-go="friends">
          <span class="tile__ico">👥</span>
          <span class="tile__name">Рефералы</span>
          <span class="tile__desc">${me.refPercent || 10}% с заработка друга</span>
        </button>
        <button class="tile" data-go="top">
          <span class="tile__ico">🏆</span>
          <span class="tile__name">Топ</span>
          <span class="tile__desc">Лучшие игроки</span>
        </button>
        <button class="tile" data-go="profile">
          <span class="tile__ico">👤</span>
          <span class="tile__name">Профиль</span>
          <span class="tile__desc">Вывод и история</span>
        </button>
      </div>

      <h2 class="section-title">Доступные задания</h2>
      ${state.tasks
        .filter((t) => !t.done)
        .slice(0, 3)
        .map(taskItem)
        .join("") || `<div class="empty"><div class="empty__ico">✅</div>Все задания выполнены</div>`}
    </main>`;
  }

  function taskItem(t) {
    return `<div class="item">
      <div class="item__ico">${t.kind === "referral" ? "👥" : t.kind === "video" ? "🎬" : "⭐"}</div>
      <div class="item__body">
        <div class="item__title">${esc(t.title)}</div>
        <div class="item__sub">${esc(t.desc || "Выполнить задание")}</div>
      </div>
      <div class="item__right">
        ${
          t.done
            ? `<span class="badge">готово</span>`
            : `<button class="btn btn--sm" data-task="${t.id}">+${t.reward}</button>`
        }
      </div>
    </div>`;
  }

  function screenTasks() {
    return `<main class="screen">
      <h1 class="h1">Задания</h1>
      <p class="sub">Очки начисляются один раз за задание</p>
      ${state.tasks.map(taskItem).join("") || `<div class="empty"><div class="empty__ico">📭</div>Заданий пока нет</div>`}
    </main>`;
  }

  function screenTop() {
    return `<main class="screen">
      <h1 class="h1">Топ игроков</h1>
      <p class="sub">Кто заработал больше всех</p>
      ${state.top
        .map(
          (u, i) => `<div class="item" ${u.me ? 'style="border-color:var(--action-text)"' : ""}>
            <div class="rank ${i < 3 ? "rank--" + (i + 1) : ""}">${u.rank || i + 1}</div>
            <div class="avatar avatar--sm">${esc((u.name || "?").slice(0, 1).toUpperCase())}</div>
            <div class="item__body">
              <div class="item__title">${esc(u.name)}${u.me ? ' <span class="badge">ты</span>' : ""}</div>
              <div class="item__sub">${i === 0 ? "🥇 лидер" : i === 1 ? "🥈" : i === 2 ? "🥉" : "участник"}</div>
            </div>
            <div class="item__right"><span class="reward">${fmt(u.balance)}</span></div>
          </div>`
        )
        .join("")}
    </main>`;
  }

  function screenFriends() {
    const f = state.friends || { invited: 0, earned: 0, refPercent: 10, list: [] };
    return `<main class="screen">
      <h1 class="h1">Друзья</h1>
      <p class="sub">Получай ${f.refPercent}% с заработка приглашённых</p>

      <div class="card stack">
        <div class="row">
          <div class="grow">
            <div class="muted">Приглашено</div>
            <div style="font-size:24px;font-weight:900">${f.invited}</div>
          </div>
          <div style="text-align:right">
            <div class="muted">Заработано</div>
            <div style="font-size:24px;font-weight:900;color:var(--cta)">${fmt(f.earned)}</div>
          </div>
        </div>
        <div class="copybox"><span id="refLink">${esc(state.me ? state.me.refLink : "")}</span></div>
        <button class="btn" data-share="ref">Поделиться ссылкой</button>
      </div>

      <h2 class="section-title">Мои рефералы</h2>
      ${(f.list || [])
        .map(
          (r) => `<div class="item">
            <div class="avatar avatar--sm">${esc((r.name || "?").slice(0, 1).toUpperCase())}</div>
            <div class="item__body">
              <div class="item__title">${esc(r.name)}</div>
              <div class="item__sub">${esc(r.joined || "")}</div>
            </div>
            <div class="item__right"><span class="reward">${fmt(r.earned)}</span></div>
          </div>`
        )
        .join("") || `<div class="empty"><div class="empty__ico">👤</div>Пока никого — пригласи друга</div>`}
    </main>`;
  }

  function screenProfile() {
    const me = state.me || {};
    return `<main class="screen">
      <div class="card stack">
        <div class="row">
          <div class="avatar">${esc((me.name || "?").slice(0, 1).toUpperCase())}</div>
          <div class="grow">
            <div style="font-weight:900;font-size:17px">${esc(me.name || "Гость")}</div>
            <div class="muted">@${esc(me.username || "guest")}</div>
          </div>
          <div style="text-align:right">
            <div class="muted">Баланс</div>
            <div style="font-weight:900;color:var(--cta);font-size:18px">${fmt(me.balance)}</div>
          </div>
        </div>
      </div>

      <h2 class="section-title">Вывод очков</h2>
      <div class="card stack">
        <div class="muted">Минимум 50 очков. Выплаты подключаются отдельно.</div>
        <input class="input" id="wdAmount" type="number" min="50" placeholder="Сколько очков вывести" />
        <button class="btn btn--cta" data-withdraw>Отправить заявку</button>
      </div>

      <h2 class="section-title">История</h2>
      ${state.history
        .slice(0, 12)
        .map(
          (h) => `<div class="item">
            <div class="item__ico">${h.amount > 0 ? "➕" : "➖"}</div>
            <div class="item__body">
              <div class="item__title">${esc(h.title)}</div>
              <div class="item__sub">${new Date(h.at).toLocaleString("ru-RU")}</div>
            </div>
            <div class="item__right"><span class="reward">${h.amount > 0 ? "+" : ""}${fmt(h.amount)}</span></div>
          </div>`
        )
        .join("") || `<div class="empty"><div class="empty__ico">🕓</div>История пуста</div>`}
    </main>`;
  }

  const screens = {
    home: screenHome,
    tasks: screenTasks,
    top: screenTop,
    friends: screenFriends,
    profile: screenProfile
  };

  /* ───────── render ───────── */
  function render() {
    root.innerHTML = topbar() + (screens[state.screen] || screenHome)() + tabbar();
  }

  function updateBalance() {
    const el = document.getElementById("topBal");
    if (el && state.me) el.textContent = fmt(state.me.balance);
  }

  async function loadAll() {
    const [me, tasks, top, friends, history] = await Promise.all([
      API.me(), API.tasks(), API.top(), API.friends(), API.history()
    ]);
    state.me = me;
    state.tasks = tasks;
    state.top = top;
    state.friends = friends;
    state.history = history;
  }

  /* ───────── events ───────── */
  document.addEventListener("click", async (e) => {
    const go = e.target.closest("[data-go]");
    if (go) {
      state.screen = go.dataset.go;
      haptic("light");
      render();
      window.scrollTo({ top: 0 });
      return;
    }

    const taskBtn = e.target.closest("[data-task]");
    if (taskBtn) {
      const id = Number(taskBtn.dataset.task);
      taskBtn.disabled = true;
      try {
        const res = await API.complete(id);
        state.me.balance = res.balance;
        const t = state.tasks.find((x) => x.id === id);
        if (t) t.done = true;
        state.history = await API.history();
        render();
        toast(`+${res.reward} очков`);
        haptic("medium");
      } catch (err) {
        taskBtn.disabled = false;
        toast(err.message || "Не получилось");
      }
      return;
    }

    const share = e.target.closest("[data-share]");
    if (share) {
      const url = state.me ? state.me.refLink : "";
      const text = "Зарабатывай очки в VoonUp 👇";
      const shareUrl = "https://t.me/share/url?url=" + encodeURIComponent(url) + "&text=" + encodeURIComponent(text);
      if (tg && tg.openTelegramLink) tg.openTelegramLink(shareUrl);
      else if (navigator.share) navigator.share({ title: "VoonUp", text, url });
      else toast("Ссылка: " + url);
      return;
    }

    const wd = e.target.closest("[data-withdraw]");
    if (wd) {
      const input = document.getElementById("wdAmount");
      const amount = Number(input && input.value);
      if (!amount || amount < 50) return toast("Минимум 50 очков");
      try {
        const res = await API.withdraw(amount);
        state.me.balance = res.balance;
        state.history = await API.history();
        render();
        toast("Заявка отправлена");
      } catch (err) {
        toast(err.message || "Ошибка");
      }
    }
  });

  /* ───────── boot ───────── */
  async function boot() {
    if (tg) {
      try {
        tg.ready();
        tg.expand();
        if (tg.setHeaderColor) tg.setHeaderColor("#080d0b");
        if (tg.setBackgroundColor) tg.setBackgroundColor("#050807");
        if (tg.disableVerticalSwipes) tg.disableVerticalSwipes();
      } catch (e) { /* noop */ }
    }
    root.innerHTML = `<main class="screen"><div class="empty"><div class="empty__ico">🌙</div>Загрузка…</div></main>`;
    try {
      await loadAll();
      render();
    } catch (err) {
      root.innerHTML = `<main class="screen"><div class="empty">
        <div class="empty__ico">⚠️</div>
        Не удалось загрузить данные<br><span class="muted">${esc(err.message)}</span>
      </div></main>`;
    }
  }

  boot();
})();
