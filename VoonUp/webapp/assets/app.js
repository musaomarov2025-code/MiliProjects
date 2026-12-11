/* VoonUp — API-слой.
 * Работает в двух режимах:
 *   1) Telegram Mini App: данные с сервера (/api/...) с проверкой initData.
 *   2) Обычный браузер: локальный демо-режим (localStorage), чтобы можно было
 *      посмотреть интерфейс без бота.
 */
(function () {
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const initData = tg && tg.initData ? tg.initData : "";
  const API_BASE = window.VOONUP_API || "";
  const LIVE = Boolean(initData) || window.VOONUP_FORCE_API === true;

  const DEMO_KEY = "voonup.demo.v1";

  function demoState() {
    const raw = localStorage.getItem(DEMO_KEY);
    if (raw) {
      try { return JSON.parse(raw); } catch (e) { /* ignore */ }
    }
    const fresh = {
      balance: 120,
      done: 3,
      friends: 2,
      refPercent: 10,
      earnedTotal: 120,
      completed: [1, 2],
      tasks: [
        { id: 1, title: "Подписаться на канал", reward: 1, desc: "Подписка на новостной канал", kind: "channel", url: "https://t.me/telegram" },
        { id: 2, title: "Смотреть видео 30 сек", reward: 1, desc: "Короткое видео", kind: "video", url: "" },
        { id: 3, title: "Зайти в чат", reward: 2, desc: "Вступить в чат сообщества", kind: "chat", url: "https://t.me/telegram" },
        { id: 4, title: "Пригласить друга", reward: 5, desc: "Друг заходит по твоей ссылке", kind: "referral", url: "" }
      ],
      top: [
        { name: "Артур", balance: 4820 },
        { name: "Ника", balance: 3910 },
        { name: "Дамир", balance: 2740 },
        { name: "Ты", balance: 120, me: true },
        { name: "Лейла", balance: 95 }
      ],
      history: [
        { title: "Задание выполнено", amount: 1, at: Date.now() - 3600e3 },
        { title: "Задание выполнено", amount: 1, at: Date.now() - 7200e3 },
        { title: "Бонус за друга", amount: 12, at: Date.now() - 86400e3 }
      ],
      user: { id: 1, name: "Гость", username: "guest", photo: "" }
    };
    saveDemo(fresh);
    return fresh;
  }

  function saveDemo(s) { localStorage.setItem(DEMO_KEY, JSON.stringify(s)); }

  function demoDelay(ms) { return new Promise((r) => setTimeout(r, ms || 180)); }

  async function api(path, options) {
    const res = await fetch(API_BASE + path, {
      method: (options && options.method) || "GET",
      headers: Object.assign(
        { "Content-Type": "application/json", "X-Init-Data": initData },
        (options && options.headers) || {}
      ),
      body: options && options.body ? JSON.stringify(options.body) : undefined
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    return res.json();
  }

  const api_ = {
    live: LIVE,
    tg,

    async me() {
      if (LIVE) return api("/api/me");
      await demoDelay(120);
      const s = demoState();
      const u = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) || s.user;
      return {
        id: u.id || 1,
        name: [u.first_name, u.last_name].filter(Boolean).join(" ") || "Гость",
        username: u.username || "guest",
        photo: u.photo_url || "",
        balance: s.balance,
        done: s.completed.length,
        friends: s.friends,
        refPercent: s.refPercent,
        earnedTotal: s.earnedTotal,
        refLink: "https://t.me/voonupbot?start=ref_" + (u.id || 1)
      };
    },

    async tasks() {
      if (LIVE) return api("/api/tasks");
      await demoDelay();
      const s = demoState();
      return s.tasks.map((t) => ({ ...t, done: s.completed.includes(t.id) }));
    },

    async complete(id) {
      if (LIVE) return api("/api/tasks/" + id + "/complete", { method: "POST" });
      await demoDelay(260);
      const s = demoState();
      const t = s.tasks.find((x) => x.id === id);
      if (!t) throw new Error("Задание не найдено");
      if (s.completed.includes(id)) throw new Error("Уже выполнено");
      s.completed.push(id);
      s.balance += t.reward;
      s.earnedTotal += t.reward;
      s.history.unshift({ title: "Задание: " + t.title, amount: t.reward, at: Date.now() });
      saveDemo(s);
      return { balance: s.balance, reward: t.reward };
    },

    async top() {
      if (LIVE) return api("/api/top");
      await demoDelay();
      const s = demoState();
      return s.top.map((x, i) => ({ rank: i + 1, ...x }));
    },

    async friends() {
      if (LIVE) return api("/api/friends");
      await demoDelay();
      const s = demoState();
      return {
        invited: s.friends,
        earned: 12,
        refPercent: s.refPercent,
        list: [
          { name: "Артур", joined: "2 дня назад", earned: 12 },
          { name: "Лейла", joined: "5 дней назад", earned: 0 }
        ]
      };
    },

    async history() {
      if (LIVE) return api("/api/history");
      await demoDelay();
      const s = demoState();
      return s.history;
    },

    async withdraw(amount) {
      if (LIVE) return api("/api/withdraw", { method: "POST", body: { amount } });
      await demoDelay(300);
      const s = demoState();
      if (amount > s.balance) throw new Error("Недостаточно очков");
      if (amount < 50) throw new Error("Минимум 50 очков");
      s.balance -= amount;
      s.history.unshift({ title: "Заявка на вывод", amount: -amount, at: Date.now() });
      saveDemo(s);
      return { ok: true, balance: s.balance };
    }
  };

  window.VoonUpAPI = api_;
})();
