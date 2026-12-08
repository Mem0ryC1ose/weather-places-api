// Фронтенд для Weather Places API. Звичайний JavaScript без фреймворків.

// Адреса API — єдине місце, яке треба змінити при іншому домені.
const API_BASE = "https://api.ostap-hnativ.politechlinux.webuniverseua.com";

const KEY_STORAGE = "weatherApiKey";

// ---------- Коди погоди WMO -> український опис ----------
const WMO = {
  0: "Ясно",
  1: "Переважно ясно",
  2: "Мінлива хмарність",
  3: "Хмарно",
  45: "Туман",
  48: "Туман з інеєм",
  51: "Легка мряка",
  53: "Мряка",
  55: "Сильна мряка",
  56: "Легка крижана мряка",
  57: "Крижана мряка",
  61: "Невеликий дощ",
  63: "Дощ",
  65: "Сильний дощ",
  66: "Легкий крижаний дощ",
  67: "Крижаний дощ",
  71: "Невеликий сніг",
  73: "Сніг",
  75: "Сильний сніг",
  77: "Снігова крупа",
  80: "Невеликі зливи",
  81: "Зливи",
  82: "Сильні зливи",
  85: "Невеликий снігопад",
  86: "Сильний снігопад",
  95: "Гроза",
  96: "Гроза з невеликим градом",
  99: "Гроза з сильним градом",
};

function weatherText(code) {
  if (code === null || code === undefined) return "—";
  return WMO[code] || "Код " + code;
}

// ---------- Стан сторінки ----------
let selectedId = null;          // id вибраного місця
let places = [];                // кеш списку місць

// ---------- Допоміжні функції ----------
const $ = (id) => document.getElementById(id);

function getKey() {
  return localStorage.getItem(KEY_STORAGE) || "";
}

function showMessage(text, type = "error") {
  const box = $("message");
  box.textContent = text;
  box.className = "message " + type;
}

function clearMessage() {
  $("message").className = "message hidden";
}

// Створює елемент із текстом (textContent — захист від XSS).
function el(tag, text, className) {
  const e = document.createElement(tag);
  if (text !== undefined && text !== null) e.textContent = text;
  if (className) e.className = className;
  return e;
}

function fmt(value, unit = "") {
  if (value === null || value === undefined || value === "") return "—";
  return value + unit;
}

// Відповідь може бути масивом або об'єктом з масивом усередині.
function asList(data, ...keys) {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object") {
    for (const k of [...keys, "items", "results", "data"]) {
      if (Array.isArray(data[k])) return data[k];
    }
  }
  return [];
}

// Помилка API з HTTP-статусом.
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Головна функція запитів до API: додає ключ, обробляє помилки.
async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.auth !== false) headers["X-API-Key"] = getKey();
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let res;
  try {
    res = await fetch(API_BASE + path, {
      method: options.method || "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  } catch (e) {
    throw new ApiError("Немає з'єднання з сервером API. Перевірте інтернет або спробуйте пізніше.", 0);
  }

  if (res.status === 204) return null;

  let data = null;
  try { data = await res.json(); } catch (e) { /* тіло не JSON */ }

  if (res.ok) return data;

  const detail = data && data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : "";
  if (res.status === 401) {
    throw new ApiError("401: ключ API відсутній або неправильний. Введіть правильний ключ угорі сторінки.", 401);
  }
  if (res.status === 429) {
    const wait = res.headers.get("Retry-After");
    throw new ApiError("429: забагато запитів. Спробуйте знову через " + (wait || "кілька") + " с.", 429);
  }
  if (res.status === 503) {
    throw new ApiError("503: сервіс погоди (Open-Meteo) тимчасово недоступний. Спробуйте пізніше.", 503);
  }
  if (res.status === 404) {
    throw new ApiError("404: не знайдено. " + detail, 404);
  }
  throw new ApiError("Помилка " + res.status + (detail ? ": " + detail : ""), res.status);
}

// Обгортка: виконати дію і показати помилку, якщо вона сталася.
async function run(action) {
  try {
    await action();
  } catch (e) {
    showMessage(e.message || String(e), e.status === 429 || e.status === 503 ? "warn" : "error");
  }
}

// ---------- Версія (публічний ендпоінт) ----------
async function loadVersion() {
  $("docs-link").href = API_BASE + "/docs";
  try {
    const v = await api("/version", { auth: false });
    $("version").textContent = "Версія: " + fmt(v.version) + " (коміт " + fmt(v.git_commit) + ")";
  } catch (e) {
    $("version").textContent = "Версія: недоступна";
  }
}

// ---------- Місця ----------
async function loadPlaces() {
  const list = $("places");
  list.innerHTML = "";
  if (!getKey()) {
    list.appendChild(el("li", "Спочатку введіть API-ключ.", "muted"));
    return;
  }
  places = asList(await api("/api/v1/locations"), "locations");
  if (places.length === 0) {
    list.appendChild(el("li", "Ще немає місць. Знайдіть місто вище.", "muted"));
    return;
  }
  for (const p of places) list.appendChild(placeItem(p));
}

function placeLabel(p) {
  return p.name + (p.country ? ", " + p.country : "");
}

function placeItem(p) {
  const li = el("li");
  li.dataset.id = p.id;
  if (p.id === selectedId) li.classList.add("active");

  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.value = p.id;
  cb.title = "Вибрати для порівняння";
  cb.addEventListener("click", (e) => e.stopPropagation());

  const name = el("span", placeLabel(p), "grow");

  const rename = el("button", "✎", "small secondary");
  rename.title = "Перейменувати";
  rename.addEventListener("click", (e) => {
    e.stopPropagation();
    run(() => renamePlace(p));
  });

  const del = el("button", "✕", "small danger");
  del.title = "Видалити";
  del.addEventListener("click", (e) => {
    e.stopPropagation();
    run(() => deletePlace(p));
  });

  li.append(cb, name, rename, del);
  li.addEventListener("click", () => run(() => selectPlace(p.id)));
  return li;
}

async function searchCity(q) {
  const box = $("search-results");
  box.innerHTML = "";
  const results = asList(await api("/api/v1/geocode?q=" + encodeURIComponent(q)), "results");
  if (results.length === 0) {
    box.appendChild(el("li", "Нічого не знайдено.", "muted"));
    return;
  }
  for (const r of results) {
    const li = el("li");
    const parts = [r.name, r.admin1, r.country].filter(Boolean).join(", ");
    li.appendChild(el("span", parts + " (" + Number(r.latitude).toFixed(2) + ", " + Number(r.longitude).toFixed(2) + ")", "grow"));
    const add = el("button", "Додати", "small");
    add.addEventListener("click", () => run(() => addPlace(r)));
    li.appendChild(add);
    box.appendChild(li);
  }
}

async function addPlace(r) {
  const created = await api("/api/v1/locations", {
    method: "POST",
    body: { name: r.name, country: r.country || null, latitude: r.latitude, longitude: r.longitude },
  });
  $("search-results").innerHTML = "";
  $("search-q").value = "";
  showMessage("Місце «" + r.name + "» додано.", "ok");
  await loadPlaces();
  if (created && created.id) await selectPlace(created.id);
}

async function renamePlace(p) {
  const name = prompt("Нова назва місця:", p.name);
  if (!name || name.trim() === "" || name === p.name) return;
  await api("/api/v1/locations/" + p.id, { method: "PUT", body: { name: name.trim() } });
  showMessage("Назву змінено.", "ok");
  await loadPlaces();
  if (selectedId === p.id) $("details-title").textContent = name.trim();
}

async function deletePlace(p) {
  if (!confirm("Видалити місце «" + p.name + "» разом з нотатками?")) return;
  await api("/api/v1/locations/" + p.id, { method: "DELETE" });
  if (selectedId === p.id) {
    selectedId = null;
    $("details").classList.add("hidden");
    $("details-empty").classList.remove("hidden");
  }
  showMessage("Місце видалено.", "ok");
  await loadPlaces();
}

// ---------- Деталі вибраного місця ----------
async function selectPlace(id) {
  clearMessage();
  selectedId = id;
  const p = places.find((x) => x.id === id);
  $("details-title").textContent = p ? placeLabel(p) : "Місце #" + id;
  $("details-empty").classList.add("hidden");
  $("details").classList.remove("hidden");
  // Підсвічуємо вибране місце, не перемальовуючи список (щоб не скинути галочки).
  document.querySelectorAll("#places li").forEach((li) => {
    li.classList.toggle("active", li.dataset.id === String(id));
  });

  $("forecast").innerHTML = "";
  $("history").innerHTML = "";
  // Ці запити незалежні, тому запускаємо їх паралельно.
  await Promise.all([loadCurrent(), loadForecast(), loadNotes()]);
}

// Поточна погода може бути у полі "current" або на верхньому рівні.
function pickCurrent(data) {
  const c = (data && data.current) || data || {};
  return {
    temp: c.temperature_2m ?? c.temperature,
    humidity: c.relative_humidity_2m ?? c.humidity,
    wind: c.wind_speed_10m ?? c.wind_speed,
    code: c.weather_code,
    time: c.time,
  };
}

function cacheBadges(data) {
  const span = el("span");
  if (data && data.stale) span.appendChild(el("span", "застарілі дані (джерело недоступне)", "badge"));
  else if (data && data.cached) span.appendChild(el("span", "з кешу", "muted"));
  return span;
}

async function loadCurrent() {
  const box = $("current");
  box.innerHTML = "";
  try {
    const data = await api("/api/v1/locations/" + selectedId + "/current");
    const c = pickCurrent(data);
    box.append(
      el("span", fmt(c.temp, " °C"), "temp"),
      el("span", weatherText(c.code)),
      el("span", "Вологість: " + fmt(c.humidity, " %")),
      el("span", "Вітер: " + fmt(c.wind, " км/год")),
      cacheBadges(data),
    );
  } catch (e) {
    box.appendChild(el("span", e.message, "muted"));
    if (e.status === 401 || e.status === 429 || e.status === 0) throw e;
  }
}

// Денні дані бувають у двох формах:
//  1) масив об'єктів [{date, temperature_max, ...}]
//  2) як у Open-Meteo: {time:[...], temperature_2m_max:[...], ...}
function normalizeDaily(data) {
  const d = (data && data.daily) || (data && data.days) || data;
  if (Array.isArray(d)) {
    return d.map((x) => ({
      date: x.date ?? x.time,
      max: x.temperature_max ?? x.temperature_2m_max ?? x.tmax,
      min: x.temperature_min ?? x.temperature_2m_min ?? x.tmin,
      precip: x.precipitation_sum ?? x.precipitation,
      code: x.weather_code,
    }));
  }
  if (d && Array.isArray(d.time)) {
    return d.time.map((t, i) => ({
      date: t,
      max: d.temperature_2m_max ? d.temperature_2m_max[i] : null,
      min: d.temperature_2m_min ? d.temperature_2m_min[i] : null,
      precip: d.precipitation_sum ? d.precipitation_sum[i] : null,
      code: d.weather_code ? d.weather_code[i] : null,
    }));
  }
  return [];
}

function dailyTable(rows, withCode) {
  const wrap = el("div", null, "table-wrap");
  const table = el("table");
  const head = el("tr");
  const cols = ["Дата", "Макс, °C", "Мін, °C", "Опади, мм"];
  if (withCode) cols.push("Погода");
  for (const c of cols) head.appendChild(el("th", c));
  table.appendChild(head);
  for (const r of rows) {
    const tr = el("tr");
    tr.append(el("td", fmt(r.date)), el("td", fmt(r.max)), el("td", fmt(r.min)), el("td", fmt(r.precip)));
    if (withCode) tr.appendChild(el("td", weatherText(r.code)));
    table.appendChild(tr);
  }
  wrap.appendChild(table);
  return wrap;
}

async function loadForecast() {
  const box = $("forecast");
  box.innerHTML = "";
  const days = Math.min(16, Math.max(1, parseInt($("forecast-days").value, 10) || 3));
  try {
    const data = await api("/api/v1/locations/" + selectedId + "/forecast?days=" + days);
    const rows = normalizeDaily(data);
    if (rows.length === 0) box.appendChild(el("p", "Немає даних прогнозу.", "muted"));
    else box.append(dailyTable(rows, true), cacheBadges(data));
  } catch (e) {
    box.appendChild(el("p", e.message, "muted"));
    if (e.status === 401 || e.status === 429 || e.status === 0) throw e;
  }
}

async function loadHistory() {
  const box = $("history");
  box.innerHTML = "";
  const start = $("history-start").value;
  const end = $("history-end").value;
  const data = await api("/api/v1/locations/" + selectedId + "/history?start=" + start + "&end=" + end);
  const rows = normalizeDaily(data);
  if (rows.length === 0) box.appendChild(el("p", "Немає даних за цей період.", "muted"));
  else box.append(dailyTable(rows, false), cacheBadges(data));
}

// ---------- Нотатки ----------
async function loadNotes() {
  const list = $("notes");
  list.innerHTML = "";
  const notes = asList(await api("/api/v1/locations/" + selectedId + "/notes"), "notes");
  if (notes.length === 0) {
    list.appendChild(el("li", "Нотаток ще немає.", "muted"));
    return;
  }
  for (const n of notes) {
    const li = el("li");
    const when = (n.updated_at || n.created_at || "").replace("T", " ").slice(0, 16);
    const text = el("span", n.text, "grow");
    const date = el("span", when, "muted");
    const edit = el("button", "✎", "small secondary");
    edit.title = "Редагувати";
    edit.addEventListener("click", () => run(async () => {
      const t = prompt("Текст нотатки:", n.text);
      if (!t || t.trim() === "" || t === n.text) return;
      await api("/api/v1/notes/" + n.id, { method: "PUT", body: { text: t.trim() } });
      await loadNotes();
    }));
    const del = el("button", "✕", "small danger");
    del.title = "Видалити";
    del.addEventListener("click", () => run(async () => {
      if (!confirm("Видалити нотатку?")) return;
      await api("/api/v1/notes/" + n.id, { method: "DELETE" });
      await loadNotes();
    }));
    li.append(text, date, edit, del);
    list.appendChild(li);
  }
}

async function addNote(text) {
  await api("/api/v1/locations/" + selectedId + "/notes", { method: "POST", body: { text } });
  $("note-text").value = "";
  await loadNotes();
}

// ---------- Порівняння ----------
async function compareSelected() {
  const ids = [...document.querySelectorAll("#places input[type=checkbox]:checked")].map((c) => c.value);
  if (ids.length < 2) {
    showMessage("Позначте щонайменше два місця для порівняння.", "warn");
    return;
  }
  const data = await api("/api/v1/compare?ids=" + ids.join(","));
  const items = asList(data, "locations");
  const card = $("compare-card");
  const box = $("compare");
  box.innerHTML = "";

  const wrap = el("div", null, "table-wrap");
  const table = el("table");
  const head = el("tr");
  for (const c of ["Місце", "Температура", "Погода", "Вологість", "Вітер"]) head.appendChild(el("th", c));
  table.appendChild(head);
  for (const item of items) {
    const loc = item.location || item;
    const name = loc.name || (places.find((p) => p.id === (item.id ?? loc.id)) || {}).name || "#" + (item.id ?? loc.id);
    const c = pickCurrent(item);
    const tr = el("tr");
    tr.append(
      el("td", name),
      el("td", fmt(c.temp, " °C")),
      el("td", weatherText(c.code)),
      el("td", fmt(c.humidity, " %")),
      el("td", fmt(c.wind, " км/год")),
    );
    table.appendChild(tr);
  }
  wrap.appendChild(table);
  box.appendChild(wrap);
  card.classList.remove("hidden");
  card.scrollIntoView({ behavior: "smooth" });
}

// ---------- Обробники подій ----------
function isoDate(d) {
  return d.toISOString().slice(0, 10);
}

function init() {
  $("api-key").value = getKey();

  // Історія за замовчуванням: останні 7 днів до вчора.
  const yesterday = new Date(Date.now() - 86400000);
  $("history-end").value = isoDate(yesterday);
  $("history-start").value = isoDate(new Date(yesterday.getTime() - 6 * 86400000));

  $("key-form").addEventListener("submit", (e) => {
    e.preventDefault();
    localStorage.setItem(KEY_STORAGE, $("api-key").value.trim());
    showMessage("Ключ збережено в браузері.", "ok");
    run(loadPlaces);
  });

  $("key-clear").addEventListener("click", () => {
    localStorage.removeItem(KEY_STORAGE);
    $("api-key").value = "";
    selectedId = null;
    $("details").classList.add("hidden");
    $("details-empty").classList.remove("hidden");
    $("compare-card").classList.add("hidden");
    showMessage("Ключ видалено.", "ok");
    run(loadPlaces);
  });

  $("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    clearMessage();
    run(() => searchCity($("search-q").value.trim()));
  });

  $("forecast-form").addEventListener("submit", (e) => {
    e.preventDefault();
    run(loadForecast);
  });

  $("history-form").addEventListener("submit", (e) => {
    e.preventDefault();
    run(loadHistory);
  });

  $("note-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("note-text").value.trim();
    if (text) run(() => addNote(text));
  });

  $("compare-btn").addEventListener("click", () => run(compareSelected));

  loadVersion();
  run(loadPlaces);
}

document.addEventListener("DOMContentLoaded", init);
