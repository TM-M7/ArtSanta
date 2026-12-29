"use strict";
const $ = (selector) => document.querySelector(selector);
const paths = {
  gift: "M3 9h18V5H3z M5 9v12h14V9M12 5v16M12 5C10 -2 1 1 7 5M12 5C14 -2 23 1 17 5",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0",
  snow: "M12 1v22M9 3l3 3 3-3M9 21l3-3 3 3M2 6l20 12M2 18L22 6M3 10l3-2V4M18 20v-4l3-2M3 14l3 2v4M18 4v4l3 2",
  arrow: "M3 12h17m-7-7 7 7-7 7",
  dice: "M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3M7 7h.3M17 7h-.3M12 12h.3M7 17h.3M17 17h-.3",
  heart: "M12 21S2 15 2 8.5C2 3 8 1 12 6c4-5 10-3 10 2.5C22 15 12 21 12 21Z",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5",
};
const icon = (key) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
document
  .querySelectorAll("i")
  .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
const demo = [
  ["Лунный фамильяр", "mori", "Кот, который зажигает звёзды."],
  ["Зимнее солнце", "Lissa", "Первый снег и тёплый шарф."],
  ["За полярным кругом", "nord", "Небо, ради которого стоит ехать на север."],
  ["Лисий секрет", "Akira", "Одно желание на падающую звезду."],
  ["Снежная эльфийка", "Sora", "Хранительница зимнего неба."],
  ["Тихая улица", "Yuki", "Ночь, фонари и хруст снега."],
  ["Дом у гор", "miro", "Там всегда горит свет."],
  ["Выше облаков", "Aster", "Белый дракон встречает рассвет."],
  ["Маленькая сова", "Kiri", "Для самых уютных зимних вечеров."],
].map(([title, author, note], i) => ({
  title,
  author,
  note,
  id: "demo" + i,
  url: "/static/" + [3, 5, 4, 0, 1, 7, 2, 6, 8][i] + ".webp",
}));
const escapeText = (text) =>
  String(text).replace(
    /[&<>]/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c],
  );
let state,
  posts = [],
  filtered = [],
  favoritesOnly = false,
  timer;
const favorites = new Set(JSON.parse(localStorage.getItem("hearts") || "[]"));
const modal = $("dialog");
function show(html) {
  clearInterval(timer);
  $("article").innerHTML = html;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
$("#close").onclick = () => modal.close();
modal.onclose = () => clearInterval(timer);
modal.onclick = (e) => {
  if (e.target === modal) modal.close();
};
function fav(p, card = false) {
  const liked = favorites.has(p.id);
  return `<button class="${card ? "fav" : ""} ${liked ? "liked" : ""}" aria-label="Избранное" aria-pressed="${liked}">${icon("heart")}${card ? "" : liked ? "В избранном" : "В избранное"}</button>`;
}
function toggle(p) {
  if (favorites.has(p.id)) favorites.delete(p.id);
  else favorites.add(p.id);
  localStorage.setItem("hearts", JSON.stringify([...favorites]));
  render();
}
function render() {
  const q = $("#search").value.toLowerCase().trim();
  filtered = posts.filter(
    (p) =>
      (!favoritesOnly || favorites.has(p.id)) &&
      [p.title, p.author, p.target, p.note].join(" ").toLowerCase().includes(q),
  );
  $("#count").textContent = filtered.length;
  $("#spin").disabled = !filtered.length;
  $("#grid").innerHTML = filtered.length
    ? ""
    : `<p class="empty">${!posts.length ? "Здесь появятся подарки после раскрытия." : q ? "Ничего не найдено. Попробуй другой запрос." : "Нажми на сердечко, чтобы сохранить арт."}</p>`;
  filtered.forEach((p, i) => {
    const el = document.createElement("div");
    el.className = "card";
    el.innerHTML = `<button class="open"><img loading="${i < 4 ? "eager" : "lazy"}" src="${p.thumb || p.url}" alt=""><b>${escapeText(p.title)}</b><span>@${escapeText(p.author)}</span></button>${fav(p, true)}`;
    el.firstChild.onclick = () => detail(p);
    el.lastChild.onclick = () => toggle(p);
    $("#grid").append(el);
  });
}
const e = escapeText;
const statusText = {
  pending: "На проверке",
  approved: "Одобрено",
  rejected: "Отклонено",
  none: "Нет заявки",
};
const stages = {
  open: "Приём заявок",
  drawn: "Рисуем подарки",
  shown: "Подарки открыты",
};
const on = (selector, fn) => {
  const el = $(selector);
  if (el)
    el.onclick = async () => {
      try {
        await fn();
      } catch (err) {
        message(err.message);
      }
    };
};
function message(text) {
  show("<h2>АртСанта</h2><p>" + e(text) + "</p>");
}
async function api(url, data) {
  const res = await fetch(
    url,
    data ? { method: "POST", headers: { "X-Santa": "1" }, body: data } : {},
  );
  const json = await res
    .json()
    .catch(() => ({ error: "Сервер временно недоступен" }));
  if (!res.ok || json.error) throw Error(json.error || "Обнови страницу");
  return json;
}
async function refresh() {
  state = await api("/api");
  posts = state.posts.map((p) => ({
    ...p,
    url: "/image/" + p.images[0],
    thumb: "/image/" + p.images[0] + "?small",
    title: p.target
      ? "Для @" + p.target
      : p.note.split("\n")[0] || "Арт от @" + p.author,
  }));
  if (state.demo) posts.push(...demo);
  $("#profile span").textContent = state.user?.name || "Войти";
  $("#join").firstChild.textContent = state.user
    ? "Мой кабинет "
    : state.phase === "open"
      ? "Участвовать "
      : "Предложить арт ";
  $("footer").textContent =
    stages[state.phase] +
    " · Участников — " +
    state.count +
    (state.demo ? " · Включены демо-работы" : "");
  render();
  if (!posts.length)
    $("#grid").textContent = "Здесь появятся первые одобренные работы.";
  if (location.pathname === "/admin" && state.admin) await panel();
}
function detail(p, random = false, index = 0) {
  const urls = p.images?.map((i) => "/image/" + i) || [p.url];
  show(`<a href="${urls[index]}" target="_blank" rel="noopener"><img src="${urls[index]}" alt="Открыть арт"></a>
 ${urls.length > 1 ? `<div class="row"><button id="prev">←</button>${index + 1} / ${urls.length}<button id="next">→</button></div>` : ""}
 <h2><button id="artist">@${e(p.author)}</button></h2>
 ${p.target ? "Подарок для @" + e(p.target) : p.images ? "" : "Демо-арт"}<p>${e(p.note)}</p>
 ${fav(p)}${random ? '<button class="red" id="again">Крутить ещё</button>' : ""}`);
  on("#prev", () => detail(p, random, (index + urls.length - 1) % urls.length));
  on("#next", () => detail(p, random, (index + 1) % urls.length));
  on("article [aria-pressed]", () => {
    toggle(p);
    detail(p, random, index);
  });
  on("#again", () => (filtered.length ? spin() : modal.close()));
  on("#artist", async () => {
    const person = p.uid ? await api("/person/" + p.uid) : {};
    show(
      `${person.pic ? avatar(p.uid) : ""}<h2>@${e(p.author)}</h2><p>${e(person.bio || "")}</p><button id="all">Все работы автора</button>`,
    );
    on("#all", () => {
      modal.close();
      $("#tabs button").click();
      $("#search").value = p.author;
      render();
    });
  });
}
function spin() {
  const pick = () => filtered[Math.floor(Math.random() * filtered.length)];
  const winner = pick();
  if (
    matchMedia("(prefers-reduced-motion: reduce)").matches ||
    filtered.length === 1
  )
    return detail(winner, true);
  show('<h2>Рулетка артов</h2><img class="rolling" alt="Выбираем работу…">');
  let step = 0;
  const frame = () => {
    const p = pick();
    $("article img").src = p.thumb || p.url;
  };
  frame();
  timer = setInterval(() => {
    if (++step === 12) return detail(winner, true);
    frame();
  }, 125);
}
on("#spin", spin);
$("#search").oninput = render;
document.querySelectorAll("#tabs button").forEach(
  (el, i) =>
    (el.onclick = () => {
      $("#tabs .active").classList.remove("active");
      el.classList.add("active");
      favoritesOnly = !!i;
      render();
    }),
);
on("#contact", () =>
  show(
    '<h2>Связаться с организатором</h2><a class="red" target="_blank" rel="noopener" href="https://t.me/Ti_Amo_V3">@Ti_Amo_V3 ↗</a>',
  ),
);
document.querySelectorAll(".rules").forEach(
  (el) =>
    (el.onclick = () =>
      show(`<h2>Как участвовать</h2>
<b>${stages[state.phase]}</b><p>Войди через Telegram и выбери ник. Для обмена отправь пожелание и дождись одобрения. После жеребьёвки в кабинете появится получатель.</p>
<p>Загрузи подарок через «Отправить подарок». Его увидят все после раскрытия.</p>
<p>Хочешь просто показать работу? Выбери «Предложить пост». Такие работы публикуются сразу после проверки. Участие в обмене для этого не нужно.</p>
<p class="muted">Рулетка открывает случайный пост из текущей подборки. Избранное хранится в браузере.</p>`)),
);
function form(title, fields, url, label, done = () => message("Готово!")) {
  show(
    `<h2>${title}</h2><form>${fields}<button class="red">${label}</button><output role="alert"></output></form>`,
  );
  $("article form").onsubmit = async (ev) => {
    ev.preventDefault();
    const f = ev.target,
      btn = f.querySelector(".red"),
      out = f.querySelector("output");
    btn.disabled = true;
    out.textContent = "";
    try {
      const response = await api(url, new FormData(f));
      await refresh();
      await done(response, f);
    } catch (err) {
      out.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  };
}
const nick =
  '<input name="name" required maxlength="24" placeholder="Твой ник" autocomplete="nickname">';
async function login() {
  const { link } = await api("/auth/start", new FormData());
  form(
    "Вход через Telegram",
    `<p>Открой бота, нажми «Запустить» и вернись в эту вкладку. На ввод кода есть 5 минут.</p>
 <a href="${link}" target="_blank" rel="noopener" class="blue">Открыть Telegram ↗</a>
 <input name="code" required autocomplete="one-time-code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" placeholder="Код из 6 цифр">
 <div id="nickname"></div><p class="muted">Для входа сохраняем Telegram ID и cookie на 30 дней. Ник, описание и аватар публичные.</p>`,
    "/auth/verify",
    "Продолжить",
    (data, f) => {
      if (data.needName) {
        $("#nickname").innerHTML = "Выбери один ник для своих работ" + nick;
        f.elements.name.focus();
        return;
      }
      account();
    },
  );
}
const avatar = (id) => `<img class="avatar" alt="Аватар" src="/avatar/${id}">`;
function edit(u, staff = false) {
  form(
    "Профиль",
    `${staff ? nick : ""}<textarea name="bio" maxlength="500" placeholder="О себе">${e(u.bio)}</textarea>
 <span>Аватар</span><input type="file" name="avatar" accept="image/png,image/jpeg,image/webp">
 ${u.pic ? '<label><input type="checkbox" name="clear">Убрать аватар</label>' : ""}`,
    "/profile/" + u.id,
    "Сохранить",
    () => (staff ? modal.close() : account()),
  );
  if (staff) $("article form").elements.name.value = u.name;
}
function upload(mode) {
  const direct = mode === "direct";
  form(
    direct ? "Создать пост" : mode === "gift" ? "Подарок" : "Предложить пост",
    `
 ${direct ? nick.replace("Твой ник", "Ник автора") : "<b>@" + e(state.user.name) + "</b>"}
 <input type="hidden" name="${mode}" value="1">
 <textarea name="note" maxlength="250" placeholder="Описание, пожелания · до 250 символов"></textarea>
 <input required type="file" name="art" multiple accept="image/jpeg,image/png,image/webp">
 <p class="muted">До 6 изображений, 8 МиБ и 12 Мп каждое. Всего до 24 МиБ. Загружай работы с разрешения автора.</p>
 <p>${mode === "gift" ? "Скрыто до раскрытия подарков." : direct ? "Пост появится в галерее сразу." : "После одобрения пост сразу увидят все."}</p>`,
    "/submit",
    direct ? "Опубликовать" : "На проверку",
    () => message(direct ? "Опубликовано" : "Отправлено на проверку"),
  );
}
function account() {
  const u = state.user;
  if (!u) return login();
  const target = u.target;
  show(`${u.pic ? avatar(u.id) : ""}<h2>@${e(u.name)}</h2><p>${e(u.bio)}</p>
 <button id="edit">Изменить профиль</button>
 ${state.admin ? '<a class="blue" href="/admin">Управление выставкой</a>' : ""}
 <h3>Обмен · ${stages[state.phase]}</h3>
 ${target ? `<p>Ты рисуешь для @${e(target.name)}\n${e(target.wish)}</p>` : "Участие — " + statusText[u.status]}
 ${state.phase === "open" && ["none", "rejected"].includes(u.status) ? '<button class="red" id="apply">Подать заявку на участие</button>' : ""}
 ${state.phase === "drawn" && target && !state.mine.some((p) => p.gift && p.status !== "rejected") ? '<button class="red" id="gift">Отправить подарок</button>' : ""}
 ${state.posts.some((p) => p.target === u.name) ? '<button id="received">Открыть мой подарок</button>' : ""}
 <h3>Публикации</h3><button class="blue" id="submit">Предложить пост</button>
 ${state.mine.map((p) => `<p>${p.gift ? "Подарок" : "Пост"} №${p.id} · ${statusText[p.status]}<br>${e(p.note)}</p>${album(p)}`).join("")}
 <button id="exit">Выйти</button>`);
  on("#edit", () => edit(u));
  on("#received", () => detail(posts.find((p) => p.target === u.name)));
  on("#apply", () =>
    form(
      "Заявка на участие",
      '<textarea name="wish" required maxlength="600" placeholder="Что тебе нарисовать?"></textarea>',
      "/join",
      "Отправить",
      account,
    ),
  );
  on("#submit", () => upload("normal"));
  on("#gift", () => upload("gift"));
  on("#exit", async () => {
    await api("/logout", new FormData());
    location.assign("/");
  });
}
const album = (p) =>
  '<div class="album">' +
  p.images
    .map(
      (i) =>
        `<a href="/image/${i}" target="_blank" rel="noopener"><img src="/image/${i}?small" loading="lazy" alt="Открыть арт"></a>`,
    )
    .join("") +
  "</div>";
let tab = "join";
async function panel() {
  const data = await api("/staff");
  const people = data.people,
    works = data.posts,
    queue = people.filter((u) => u.status === "pending");
  const list =
    tab === "join"
      ? queue
      : tab === "people"
        ? people
        : works.filter(
            (p) => p.status === (tab === "check" ? "pending" : "approved"),
          );
  const tabs = {
    join: "Участие · " + queue.length,
    check: "Проверка · " + works.filter((p) => p.status === "pending").length,
    people: "Профили",
    works: "Одобрено",
  };
  $("#panel").hidden = false;
  $("#panel").innerHTML =
    `<h2>Управление выставкой</h2><div class="tools"><button class="red" id="create">Создать пост</button>
 ${data.phase !== "shown" ? '<button id="stage">' + (data.phase === "open" ? "Провести жеребьёвку" : "Раскрыть подарки") + "</button>" : "Подарки открыты"}</div>
 <div class="tools">${Object.entries(tabs)
   .map(
     ([k, v]) =>
       `<button id="t${k}" class="${tab === k ? "blue" : ""}">${v}</button>`,
   )
   .join("")}</div>
 <div class="queue">${
   list
     .map(
       (x, i) => `<div class="item"><b>@${e(x.name || x.author)}</b>
 <p>${e(tab === "join" ? x.wish : tab === "people" ? x.bio : x.note)}</p>
 ${x.images ? (x.gift ? "Подарок" : "Пост") + album(x) : statusText[x.status]}
 <button id="review${i}">${tab === "people" ? "Настроить" : "Рассмотреть"} →</button></div>`,
     )
     .join("") || "Здесь пока пусто"
 }</div>`;
  for (const k in tabs)
    on("#t" + k, () => {
      tab = k;
      return panel();
    });
  on("#create", () => upload("direct"));
  on("#stage", () =>
    form(
      "Подтверждение",
      data.phase === "open"
        ? "Набор закроется. Повторить жеребьёвку нельзя."
        : 'Подарки станут публичными. Приём подарков завершится.<label><input type="checkbox" name="partial">Открыть даже без всех подарков</label>',
      "/staff/" + (data.phase === "open" ? "draw" : "reveal"),
      "Подтвердить",
      () => modal.close(),
    ),
  );
  list.forEach((x, i) =>
    on("#review" + i, () => {
      const route = "/staff/" + (x.images ? "post" : "user") + "/" + x.id + "/";
      if (tab === "people") {
        show(
          `<h2>@${e(x.name)}</h2>${x.pic ? avatar(x.id) : ""}<button id="edit">Изменить профиль</button><button id="reset">Завершить все сеансы</button>`,
        );
        on("#edit", () => edit(x, true));
        on("#reset", () =>
          form(
            "Сброс входа",
            "Придётся снова войти через Telegram.",
            route + "reset",
            "Завершить сеансы",
          ),
        );
        return;
      }
      form(
        "@" + e(x.name || x.author),
        x.images
          ? `<textarea maxlength="250" name="note">${e(x.note)}</textarea>
 ${x.images.map((j) => `<a href="/image/${j}" target="_blank" rel="noopener"><img src="/image/${j}?small" alt="Посмотреть"></a><label><input type="checkbox" name="remove" value="${j}">Удалить этот арт</label>`).join("")}`
          : "<p>" + e(x.wish) + "</p>",
        route + "approved",
        tab === "works" ? "Сохранить" : "Одобрить",
        () => modal.close(),
      );
      $("article").insertAdjacentHTML(
        "beforeend",
        '<button id="reject">Отклонить и убрать</button>',
      );
      on("#reject", () =>
        form(
          "Отклонить заявку?",
          x.images
            ? "Изображения будут удалены без восстановления."
            : "Автор сможет подать заявку снова.",
          route + "rejected",
          "Подтвердить",
          () => modal.close(),
        ),
      );
    }),
  );
}
for (const btn of ["#profile", "#join"])
  on(btn, async () => {
    await refresh();
    return account();
  });
refresh().catch((err) => message(err.message));
