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
modal.onclose = () => {clearInterval(timer);$("article video")?.pause()};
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
let selection = [],
  current = 0,
  signature = null;
const opening="Открытие выставки · 1 января 2027 в 00:00 МСК";
let openingTimer;
let countdownTimer;
function countdown(seconds) {
  clearInterval(countdownTimer);
  const clock = $("#countdown");
  clock.textContent = "";
  if (!seconds) return;
  const end = Date.now() + seconds * 1000;
  function tick() {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    clock.textContent = [Math.floor(left / 3600), Math.floor(left / 60) % 60, left % 60]
      .map(n => String(n).padStart(2, "0")).join(":");
    if (!left) clearInterval(countdownTimer);
  }
  countdownTimer = setInterval(tick, 1000);
  tick();
}
function showcase() {
  $("#openingDate").hidden=!state.opensIn;
  $("#register").hidden=state.phase!=="open";
  $("#register").onclick=()=>$("#join").click();
  $("#showcase").hidden=!posts.length;
  $('a[href="#showcase"]').hidden=!posts.length;
  if(!posts.length){selection=[];signature=null;return;}
  const key = posts.map((p) => p.id).join(",");
  if (key !== signature) {
    const pool = [...posts];
    for (let i = pool.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [pool[i], pool[j]] = [pool[j], pool[i]];
    }
    selection = pool.slice(0, 6);
    current = 0;
    signature = key;
  } else if (posts.length)
    selection = selection.map((old) => posts.find((p) => p.id === old.id));
  $("#caption").textContent = posts.length
    ? "Случайная подборка · 2026"
    : state.opensIn ? opening : "Примеры оформления · ждём первые работы";
  slide(0);
}
function slide(step) {
  const n = selection.length;
  current = (current + step + n) % n;
  const p = selection[current];
  $("#cover").src = p.types?.[0]==="video/mp4"?p.thumb:p.url;
  $("#cover").alt = p.title;
  $("#cover").classList.toggle("real", !!p.images);
  $("#by").textContent =
    (p.types?.[0]==="video/mp4"?"Видео":p.types?.[0]==="image/gif"?"GIF":"Иллюстрация") + " · @" + p.author;
  $("#title").textContent = p.title;
  $("#for").textContent = p.target
    ? "Подарок для @" + p.target
    : p.images
      ? "Открыть работу ↗"
      : p.note;
  $("#position").textContent = [current + 1, n]
    .map((x) => String(x).padStart(2, "0"))
    .join(" / ");
  $("#featured").onclick = () => detail(p);
  $("#back").disabled = $("#forward").disabled = n === 1;
  $("#dots").replaceChildren(
    ...selection.map((_, i) => {
      const btn = document.createElement("button");
      btn.ariaLabel = "Работа " + (i + 1);
      btn.className = i === current ? "here" : "";
      btn.onclick = () => slide(i - current);
      return btn;
    }),
  );
}
$("#back").onclick = () => slide(-1);
$("#forward").onclick = () => slide(1);
let touchX;
$("#stageArt").ontouchstart = (ev) => (touchX = ev.touches[0].clientX);
$("#stageArt").ontouchend = (ev) => {
  const dx = ev.changedTouches[0].clientX - touchX;
  if (Math.abs(dx) > 55) slide(dx > 0 ? -1 : 1);
};
const artistKey = (p) =>
  p.uid ? "id" + p.uid : "author:" + p.author.toLowerCase();
async function artist(p) {
  const person = p.uid ? await api("/person/" + p.uid) : {};
  const works = posts.filter(
    (w) => artistKey(w) === artistKey(p),
  );
  show(
    `${person.pic ? avatar(p.uid) : ""}<h2>@${e(p.author)}</h2><p>${e(person.bio || "")}</p><b>Работы автора · 2026</b><div class="album">${works.map((w) => `<button><img src="${w.thumb || w.url}" alt="Открыть работу"></button>`).join("")}</div>`,
  );
  document
    .querySelectorAll("article .album button")
    .forEach((el, i) => (el.onclick = () => detail(works[i])));
}
function render() {
  const q = $("#search").value.trim().replace(/^@/, "").toLowerCase();
  const groups = new Map();
  filtered = posts.filter(
    (p) =>
      (!favoritesOnly || favorites.has(p.id)) &&
      [p.title, p.author, p.target, p.note].join(" ").toLowerCase().includes(q),
  );
  filtered.forEach((p) => {
    const k = artistKey(p);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(p);
  });
  $("#count").textContent = groups.size;
  $("#spin").disabled = !filtered.length;
  $("#grid").innerHTML = filtered.length
    ? ""
    : `<p class="empty">${!posts.length ? "Здесь появятся первые опубликованные работы 2026 года." : q ? "Ничего не найдено. Попробуй другой запрос." : "Нажми на сердечко, чтобы сохранить арт."}</p>`;
  groups.forEach((works) => {
    const first = works[0];
    const section = document.createElement("section");
    section.className = "group";
    section.innerHTML = `<button class="author"><small>${e(first.author[0].toUpperCase())}</small>@${e(first.author)}<span>Об авторе ↗</span></button><div class="tiles"></div>`;
    section.firstChild.onclick = () =>
      artist(first).catch((err) => message(err.message));
    works.forEach((p) => {
      const el = document.createElement("div");
      el.className = "card";
      el.innerHTML = `<button class="open"><img loading="lazy" src="${p.thumb || p.url}" alt=""><b>${e(p.title)}</b><span>${p.target ? "Для @" + e(p.target) : "@" + e(p.author)}${p.images?.length > 1 ? " · " + p.images.length + " арта" : ""}</span></button>${fav(p, true)}`;
      el.firstChild.onclick = () => detail(p);
      el.lastChild.onclick = () => toggle(p);
      section.lastChild.append(el);
    });
    $("#grid").append(section);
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
  clearTimeout(openingTimer);
  countdown(state.opensIn);
  if(state.opensIn) openingTimer=setTimeout(()=>refresh().catch(console.error), Math.min(2147483647, state.opensIn*1000+300));
  posts = state.posts
    .filter((p) => p.year === 2026)
    .map((p) => ({
      ...p,
      url: "/image/" + p.images[0],
      thumb: "/image/" + p.images[0] + "?small",
      title:
        p.note.split("\n")[0].slice(0, 70) ||
        (p.target ? "Для @" + p.target : "Арт от @" + p.author),
    }));

  showcase();
  $("#profile span").textContent = state.user?.name || "Войти";
  $("#join").firstChild.textContent = state.user
    ? "Мой кабинет "
    : state.phase === "open"
      ? "Участвовать "
      : "Предложить арт ";
  $("#stats").textContent =
    stages[state.phase] +
    " · Авторов на выставке — " +
    new Set(state.posts.filter((p) => p.year === 2026).map(artistKey)).size +
    " · Работ — " +
    state.posts
      .filter((p) => p.year === 2026)
      .reduce((n, p) => n + p.images.length, 0) +
    "";
  render();
  if (!posts.length)
    $("#grid").textContent = state.opensIn ? opening : "Здесь появятся первые одобренные работы.";
  if (state.bot)
    $("#stats").innerHTML +=
      `<br><a href="https://t.me/${state.bot}" rel="noopener" target="_blank">Отправить арт через Telegram ↗</a>`;
  if (location.pathname === "/admin" && state.admin) await panel();
}
function detail(p, random = false, index = 0) {
  const urls = p.images?.map((i) => "/image/" + i) || [p.url];
  const media=p.types?.[index]==="video/mp4" ? `<video controls playsinline preload="metadata" src="${urls[index]}"></video><a target="_blank" rel="noopener" href="${urls[index]}">Открыть видео ↗</a>` : `<a href="${urls[index]}" target="_blank" rel="noopener"><img src="${urls[index]}" alt="Открыть арт"></a>`;
  show(`${media}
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
  on("#artist", () => artist(p));
}
const spinKey = "artsanta.spins.2026";
let spins = 0;
function readSpins() {
  try {
    const saved = Number(localStorage.getItem(spinKey));
    if (Number.isSafeInteger(saved)) spins = Math.max(saved, spins);
  } catch {}
  return spins;
}
function chance() {
  const n = readSpins();
  if (boost.checked) return 70;
  return 20 + 20 * n / (20 + n);
}
const odds = () => "Шанс мема · " + chance().toLocaleString("ru", {maximumFractionDigits:2}) + "%";
const bonusNames = ["Лев на заправке","Всем привет","Тайлер","Входящий с небес","Мы?","Внезапная проблема","Экспресс в Тоблеронистан","Кусь за бочок","Взгляд в пустоту","Чайная пауза","Ну почему?!","Пляжный сезон","Кого-то уволят","Аниме-критик","Саня, это точно Пермь?","Михалыч","Красная куртка","Языки в желе","Вход через MAX","Отряд Дятлов","Сисёнок","Улыбка на миллион","Рофлы для начинающих","Спокойно","Техника плавания","Прекрасный день","Дресс-код","Рыба и ручка","Остынь","Новая причёска","Лисы в играх","Инь и ян","Диагноз","Наказан","Холодный стетоскоп","Выкур собак","Я у мамы инженер","Как завести лиса","Кибербезопасность","Зимний лес","Э.","HornPub","Фу, покажи","Доктор Хаус"];
const memeToggle = $("#memes");
const memeKey = "artsanta.memes";
try { memeToggle.checked = localStorage.getItem(memeKey) !== "off"; } catch {}
const boost = $("#boost");
try { boost.checked = localStorage.getItem("artsanta.boost") === "on"; } catch {}
boost.disabled = !memeToggle.checked;
boost.onchange = () => {
  try { localStorage.setItem("artsanta.boost", boost.checked ? "on" : "off"); } catch {}
};
memeToggle.onchange = () => {
  boost.disabled = !memeToggle.checked;
  try { localStorage.setItem(memeKey, memeToggle.checked ? "on" : "off"); } catch {}
};
const historyKey = "artsanta.drops.2026";
const drops = Object.create(null);
try {
  Object.assign(drops, JSON.parse(localStorage.getItem(historyKey) || "{}"));
} catch {}
function dropKey(item) {
  return (item.special ? "m:" : "a:") + item.id;
}
function weightedPick(items) {
  const weights = items.map(item => {
    const n = drops[dropKey(item)];
    return Number.isSafeInteger(n) && n > 0 ? 1 / (1 + 3*n) : 1;
  });
  let target = Math.random() * weights.reduce((sum,w) => sum + w,0);
  return items.find((item,i) => (target -= weights[i]) < 0) || items.at(-1);
}
const cycleKey = "artsanta.cycle.2026";
let cycle = {seen:bonusNames.map((_,i)=>i).filter(i=>drops["m:"+i]), recent:[]};
try {
  const saved = JSON.parse(localStorage.getItem(cycleKey));
  if (Array.isArray(saved?.seen) && Array.isArray(saved.recent)) cycle = saved;
} catch {}
function nextMeme(memes) {
  const unseen = memes.filter(m=>!cycle.seen.includes(m.id));
  const pool = unseen.length ? unseen : memes;
  const fresh = pool.filter(m=>!cycle.recent.includes(m.id));
  return weightedPick(fresh.length ? fresh : pool);
}
function spin() {
  if (!filtered.length) return;
  const roll = chance();
  const enabled = memeToggle.checked;
  const bonus = enabled && Math.random() * 100 < roll;

  const memes = bonusNames.map((name,id) => {
    return {id, thumb: "/static/bonus"+id+".webp", special:true};
  });
  const winner = bonus ? nextMeme(memes) : weightedPick(filtered);
  const reveal = () => {
    const key = dropKey(winner);
    drops[key] = (Number(drops[key]) || 0) + 1;
    try { localStorage.setItem(historyKey,JSON.stringify(drops)); } catch {}
    if (!bonus) return detail(winner,true);
    if (cycle.seen.length >= memes.length) cycle.seen = [];
    cycle.seen.push(winner.id);
    cycle.recent = [...cycle.recent.slice(-7), winner.id];
    try { localStorage.setItem(cycleKey, JSON.stringify(cycle)); } catch {}
    const media = winner.id === 9
      ? '<video loop playsinline controls src="/static/bonus9.mp4?v=29"></video>'
      : '<img src="'+winner.thumb+'" alt="'+bonusNames[winner.id]+'">';
    show('<h2>✦ Редкий мем</h2><div class="jackpot">'+media+'</div><p>Бонус вне конкурса · '+bonusNames[winner.id]+'</p><button id="again" class="red">Крутить ещё</button><small>'+odds()+' на следующей прокрутке</small>');
    const clip = $("article .jackpot video");
    if (clip) {
      clip.play().catch(() => {
        if (!clip.isConnected || !modal.open || !clip.paused) return;
        const play = document.createElement("button");
        play.id = "playSound";
        play.textContent = "▶ Смотреть со звуком";
        play.onclick = () => clip.play().catch(() => clip.focus());
        clip.onplaying = () => play.remove();
        clip.parentElement.after(play);
      });
    }
    on("#again",spin);
  };
  spins++;
  try {localStorage.setItem(spinKey,String(spins))} catch {}
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return reveal();
  const previews = memes.filter(m=>m!==winner && !cycle.recent.includes(m.id));
  let works = filtered.filter(m=>m!==winner);
  const cards = Array.from({length:25},(_,i) => {
    if (!works.length) works = filtered.slice();
    const pool = enabled && (boost.checked ? i*7%10<7 : i%5===2) ? previews : works;
    const item = i===21 ? winner : pool.splice(Math.floor(Math.random()*pool.length),1)[0];
    return '<img alt="" class="'+(item.special?'rare':'')+'" src="'+(item.thumb||item.url)+'">';
  });
  show('<h2>Рулетка подарков</h2><div class="caseWindow" aria-hidden="true"><div class="strip">'+cards.join("")+'</div></div><small>'+(enabled ? 'Шанс мема · '+roll.toLocaleString("ru",{maximumFractionDigits:2})+'%' : 'Только работы участников')+'</small>');
  timer = setTimeout(reveal, 2450);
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
<p>Уже есть номер из лички? Напиши боту в Telegram. Он подставит номер по твоему @username или попросит ввести его вручную. Анкета в боте отправляет обычный пост на модерацию. Для тайного подарка используй кабинет.</p>
<p>Хочешь просто показать работу? Выбери «Предложить пост». Одобренные работы публикуются с 1 января 2027 года, 00:00 МСК. Участие в обмене для этого не нужно.</p>
<p class="muted">Рулетка выбирает работу из подборки или бонусный мем. Шанс мема растёт с 20% или фиксируется на 70% по галочке. Мемы выпадают без повторов до конца подборки. Настройки и история сохраняются в браузере. Избранное хранится в браузере.</p>`)),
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
  '<input name="name" required maxlength="24" placeholder="Ваш ник" autocomplete="nickname">';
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
 ${direct ? ' <details><summary>Опубликовать от имени другого художника</summary><input name="name" maxlength="24" placeholder="Подпись художника"></details>' : "<b>Ваш ник — @" + e(state.user.name) + "</b>"}
 <input type="hidden" name="${mode}" value="1">
 ${mode === "gift" ? "" : '<b>Кому вы сделали подарок?</b><input required name="dedication" maxlength="33" placeholder="Ник получателя">'}
 <textarea name="note" maxlength="250" placeholder="Описание, пожелания · до 250 символов"></textarea>
 <input required type="file" name="art" multiple accept="image/jpeg,image/png,image/webp,image/gif,video/mp4,.gif,.mp4">
 <p class="muted">До 6 работ в JPG, PNG, WebP, GIF или MP4 (H.264). До 8 МиБ и 12 Мп на файл. Всего до 24 МиБ. Загружай работы с разрешения автора.</p>
 <p>${mode === "gift" ? "Скрыто до раскрытия подарков." : state.opensIn ? opening : direct ? "Пост появится в галерее сразу." : "После одобрения пост сразу увидят все."}</p>`,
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
 ${u.ticket ? `<b>Номер участника — №${u.ticket.number}${u.ticket.status === "pending" ? " · на проверке" : ""}</b>` : '<button id="number">Указать номер из лички</button>'}
 <button id="edit">Изменить профиль</button>
 ${state.admin ? '<a class="blue" href="/admin">Управление выставкой</a>' : ""}
 <h3>Обмен · ${stages[state.phase]}</h3>
 ${target ? `<p>Ты рисуешь для @${e(target.name)}\n${e(target.wish)}</p>` : "Участие — " + statusText[u.status]}
 ${state.phase === "open" && ["none", "rejected"].includes(u.status) ? '<button class="red" id="apply">Подать заявку на участие</button>' : ""}
 ${state.phase === "drawn" && target && !state.mine.some((p) => p.gift && p.status !== "rejected") ? '<button class="red" id="gift">Отправить подарок</button>' : ""}
 ${state.posts.some((p) => p.gift && p.target === u.name) ? '<button id="received">Открыть мой подарок</button>' : ""}
 <h3>Публикации</h3><button class="blue" id="submit">Предложить пост</button>
 ${state.mine.map((p) => `<p>${p.gift ? "Подарок" : "Пост"} №${p.id} · ${statusText[p.status]}<br>${e(p.note)}</p>${album(p)}`).join("")}
 <button id="exit">Выйти</button>`);
  on("#number", () =>
    form(
      "Номер участника",
      '<input name="number" inputmode="numeric" pattern="[1-9][0-9]{0,3}" required placeholder="Номер из лички">',
      "/number",
      "На проверку",
      account,
    ),
  );
  on("#edit", () => edit(u));
  on("#received", () =>
    detail(posts.find((p) => p.gift && p.target === u.name)),
  );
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
  const personNumber = (x) =>
    people.find((u) => u.id === (x.uid || (!x.images && x.id)));
  $("#panel").insertAdjacentHTML(
    "afterbegin",
    `<div class="tools"><button id="roster">Таблица · ${data.roster} ников</button><button id="botSetup">Telegram · ${data.media ? "подключён" : "подключить фото"}</button><button id="tickets">Номера · на проверке ${data.tickets.filter((t) => t.status === "pending").length}</button></div>`,
  );
  on("#botSetup", () => {
    form(
      "Бот выставки",
      `<p>Для приёма фото и анкеты подключи @${e(data.bot)}. Если прежний токен попал в чат, отзови его через /revoke в @BotFather. Новый токен хранится на сервере в закрытом каталоге данных.</p><input type="password" required autocomplete="off" name="token" placeholder="Новый токен бота"><input name="site" readonly>`,
      "/staff/bot",
      "Подключить",
      () => message("Бот подключён. Отправь ему /start в личном чате."),
    );
    $("article [name=site]").value = location.origin;
  });
  on("#roster", () =>
    form(
      "Обновить список",
      `<p>Загрузи CSV из Google Таблиц с заголовками «Никнейм участника», «Ссылка на него», «Номер участника». Список для будущих совпадений заменится. Выданные номера сохранятся.</p><input type="file" required name="csv" accept=".csv">`,
      "/staff/roster",
      "Обновить",
      (r) => message("Загружено ников — " + r.count),
    ),
  );
  function manageTickets(uid) {
    const tickets=data.tickets.filter(t=>!uid||t.uid===uid);
    show(
      "<h2>Номера участников</h2><p>Перед одобрением сверь Telegram ID с организатором.</p>" +
        (tickets
          .map(
            (t, i) =>
              `<div class="item"><b>№${t.number} · ${e(t.name || "Без профиля")}</b> Telegram ID ${t.tg} ${t.status === "pending" ? `<button id="approve${i}">Подтвердить</button>` : "Подтверждён"}<button id="reset${i}">${t.status === "pending" ? "Отклонить" : "Отвязать"}</button></div>`,
          )
          .join("") || "Здесь пока пусто"),
    );
    tickets.forEach((t, i) =>
      ["approve", "reset"].forEach((action) =>
        on("#" + action + i, () =>
          form(
            (action === "approve" ? "Подтвердить" : t.status==="pending"?"Отклонить":"Отвязать") +
              " №" +
              t.number +
              "?",
            `Telegram ID ${t.tg}<input type="hidden" name="number" value="${t.number}">`,
            "/staff/number/" + t.tg + "/" + action,
            "Подтвердить",
            () => modal.close(),
          ),
        ),
      ),
    );
  }
  on("#tickets",()=>manageTickets());
  list.forEach((x, i) => {
    const u = personNumber(x);
    if (u?.number)
      $("#review" + i).insertAdjacentHTML(
        "beforebegin",
        `<button id="manage${i}">Участник №${u.number}${u.ticket_status === "pending" ? " · проверить" : " · управление"} →</button>`,
      );
    if(u?.number) on("#manage"+i,()=>manageTickets(u.id));
  });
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
        : 'Подарки станут публичными не раньше 1 января 2027, 00:00 МСК. Приём подарков завершится.<label><input type="checkbox" name="partial">Открыть даже без всех подарков</label>',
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
          `<h2>@${e(x.name)}</h2>${x.pic ? avatar(x.id) : ""}${x.number?`<button class="blue" id="manageNumber">Номер №${x.number} · управление</button>`:""}<button id="edit">Изменить профиль</button><button id="reset">Завершить все сеансы</button>`,
        );
        on("#manageNumber",()=>manageTickets(x.id));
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
          ? `${x.gift ? "" : '<input name="dedication" maxlength="33" placeholder="Кому вы сделали подарок?">'}<textarea maxlength="250" name="note">${e(x.note)}</textarea>
 ${x.images.map((j) => `<a href="/image/${j}" target="_blank" rel="noopener"><img src="/image/${j}?small" alt="Посмотреть"><span>Открыть ↗</span></a><label><input type="checkbox" name="remove" value="${j}">Удалить этот арт</label>`).join("")}`
          : "<p>" + e(x.wish) + "</p>",
        route + "approved",
        tab === "works" ? "Сохранить" : "Одобрить",
        () => modal.close(),
      );
      if ($("article [name=dedication]"))
        $("article [name=dedication]").value = x.target || "";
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


