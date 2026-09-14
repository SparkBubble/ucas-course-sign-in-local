"use strict";

const SIGN_BASE_URL = "https://iclass.ucas.edu.cn:8181/app/course/stu_scan_sign.action";
const AUTO_QR_TTL_MS = 5000;
const DOWNLOAD_QR_TTL_MS = 10000;
const SIGN_TIMESTAMP_BUFFER_MS = 3000;

const state = {
  mode: "query",
  courses: [],
  selectedUuid: "",
  qrSource: null,
  signUrl: "",
  qrObjectUrl: "",
  expireAt: 0,
  qrRefreshing: false,
  timeOffset: null,
};

const byId = (id) => document.getElementById(id);

function setStatus(element, kind, message) {
  element.className = `status-banner ${kind}`;
  element.textContent = message;
}

function localDateValue() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("ucas-theme", theme);
  const button = byId("theme-toggle");
  button.setAttribute("aria-label", theme === "dark" ? "切换到浅色模式" : "切换到深色模式");
  button.setAttribute("title", button.getAttribute("aria-label"));
}

function initializeTheme() {
  const saved = localStorage.getItem("ucas-theme");
  const preferred = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  applyTheme(saved === "dark" || saved === "light" ? saved : preferred);
}

async function apiJson(path, options = {}) {
  const response = await fetch(path, options);
  let body = {};
  try {
    body = await response.json();
  } catch {
    body = { message: "本地服务返回了无法解析的数据" };
  }
  if (!response.ok) {
    const error = new Error(body.message || "请求失败");
    error.status = response.status;
    error.body = body;
    throw error;
  }
  return body;
}

async function getTimeOffset() {
  if (state.timeOffset && Date.now() - state.timeOffset.fetchedAt < 30000) {
    return state.timeOffset.value;
  }
  try {
    const start = Date.now();
    const data = await apiJson("/api/course-uuid/timestamp", { cache: "no-store" });
    const value = data.timestamp + Math.floor((Date.now() - start) / 2) - Date.now();
    state.timeOffset = { value, fetchedAt: Date.now() };
    return value;
  } catch {
    return state.timeOffset ? state.timeOffset.value : 0;
  }
}

function buildPayload(source, timestamp) {
  if (source.mode === "query") {
    return `${SIGN_BASE_URL}?courseSchedId=${encodeURIComponent(source.courseId)}&timestamp=${timestamp}`;
  }
  const raw = source.identifier.trim();
  if (/^\d+$/.test(raw)) {
    return `${SIGN_BASE_URL}?courseSchedId=${encodeURIComponent(raw)}&timestamp=${timestamp}`;
  }
  const uuid = raw.replaceAll("-", "");
  if (/^[0-9a-fA-F]{32}$/.test(uuid)) {
    return `${SIGN_BASE_URL}?timeTableId=${uuid.toUpperCase()}&timestamp=${timestamp}`;
  }
  return null;
}

async function qrBlob(payload) {
  const response = await fetch("/api/qrcode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: payload }),
  });
  if (!response.ok) {
    let message = "二维码生成失败";
    try { message = (await response.json()).message || message; } catch {}
    throw new Error(message);
  }
  return response.blob();
}

function currentPrefix() {
  return state.mode === "query" ? "query" : "manual";
}

function updateQrView(prefix, blob, payload) {
  if (state.qrObjectUrl) URL.revokeObjectURL(state.qrObjectUrl);
  state.qrObjectUrl = URL.createObjectURL(blob);
  state.signUrl = payload;
  byId(`${prefix}-qr-image`).src = state.qrObjectUrl;
  byId(`${prefix}-sign-url`).textContent = payload;
  byId(`${prefix}-qr-empty`).classList.add("hidden");
  byId(`${prefix}-qr-content`).classList.remove("hidden");
}

async function regenerateQr() {
  if (!state.qrSource || state.qrRefreshing) return false;
  state.qrRefreshing = true;
  try {
    const offset = await getTimeOffset();
    const calibratedNow = Date.now() + offset;
    const payload = buildPayload(state.qrSource, calibratedNow - SIGN_TIMESTAMP_BUFFER_MS);
    if (!payload) return false;
    const blob = await qrBlob(payload);
    updateQrView(currentPrefix(), blob, payload);
    state.expireAt = calibratedNow + AUTO_QR_TTL_MS;
    updateDirectSignAvailability();
    return true;
  } catch {
    return false;
  } finally {
    state.qrRefreshing = false;
  }
}

function resetQr() {
  if (state.qrObjectUrl) URL.revokeObjectURL(state.qrObjectUrl);
  state.selectedUuid = "";
  state.qrSource = null;
  state.signUrl = "";
  state.qrObjectUrl = "";
  state.expireAt = 0;
  for (const prefix of ["query", "manual"]) {
    byId(`${prefix}-qr-content`).classList.add("hidden");
    byId(`${prefix}-qr-empty`).classList.remove("hidden");
    byId(`${prefix}-countdown`).textContent = "--";
  }
  setStatus(byId("action-status"), "neutral", "等待生成签到码");
}

function setMode(mode) {
  state.mode = mode;
  resetQr();
  byId("query-view").classList.toggle("hidden", mode !== "query");
  byId("manual-view").classList.toggle("hidden", mode !== "manual");
  for (const candidate of ["query", "manual"]) {
    const button = byId(`mode-${candidate}`);
    const active = candidate === mode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  }
}

function formatRange(start, end) {
  const clock = (value) => (String(value || "").match(/(\d{2}:\d{2})(?::\d{2})?$/) || [])[1] || "--";
  return `${clock(start)} - ${clock(end)}`;
}

function emptyCourses(message = "暂无课程数据") {
  const wrap = document.createElement("div");
  wrap.className = "empty-state";
  const paragraph = document.createElement("p");
  paragraph.textContent = message;
  wrap.append(paragraph);
  return wrap;
}

function renderCourses() {
  const list = byId("course-list");
  const keyword = byId("course-filter").value.trim().toLowerCase();
  const courses = state.courses.filter((course) =>
    String(course.courseName || "").toLowerCase().includes(keyword)
      || String(course.teacherName || "").toLowerCase().includes(keyword)
  );
  list.replaceChildren();
  byId("course-count").textContent = String(state.courses.length);
  byId("filter-wrap").classList.toggle("hidden", state.courses.length === 0);
  if (courses.length === 0) {
    list.append(emptyCourses(keyword ? "没有匹配的课程" : "暂无课程数据"));
    return;
  }

  for (const course of courses) {
    const row = document.createElement("article");
    row.className = "course-row";
    if (course.uuid === state.selectedUuid) row.classList.add("selected");

    const main = document.createElement("div");
    main.className = "course-main";
    const name = document.createElement("div");
    name.className = "course-name";
    name.textContent = course.courseName || "--";
    const id = document.createElement("div");
    id.className = "course-meta";
    id.textContent = `ID ${course.id || "--"}`;
    main.append(name, id);

    const teacher = document.createElement("div");
    teacher.className = "course-teacher course-meta";
    teacher.textContent = course.teacherName || "--";
    const time = document.createElement("div");
    time.className = "course-time";
    time.textContent = formatRange(course.classBeginTime, course.classEndTime);
    const status = document.createElement("span");
    status.className = `sign-chip ${course.signStatus === "1" ? "signed" : "unsigned"}`;
    status.textContent = course.signStatus === "1" ? "已签到" : "未签到";
    const select = document.createElement("button");
    select.type = "button";
    select.className = "button secondary";
    select.textContent = course.uuid === state.selectedUuid ? "已选中" : "生成";
    select.addEventListener("click", () => selectCourse(course));
    row.append(main, teacher, time, status, select);
    list.append(row);
  }
}

async function queryCourses({ quiet = false } = {}) {
  const username = byId("username").value.trim();
  const password = byId("password").value;
  const date = byId("course-date").value.replaceAll("-", "");
  const submit = byId("query-submit");
  if (!quiet) {
    submit.disabled = true;
    submit.querySelector("span").textContent = "查询中...";
    setStatus(byId("query-status"), "loading", "正在登录并查询课程...");
  }
  try {
    const data = await apiJson("/api/course-uuid/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, date }),
    });
    state.courses = data.courses || [];
    renderCourses();
    if (!quiet) setStatus(byId("query-status"), "success", `已查询到 ${data.total} 门课程（${data.date}）`);
    return true;
  } catch (error) {
    if (!quiet) {
      state.courses = [];
      renderCourses();
      setStatus(byId("query-status"), "error", error.message || "查询失败");
    }
    return false;
  } finally {
    if (!quiet) {
      submit.disabled = false;
      submit.querySelector("span").textContent = "查询课程";
    }
  }
}

async function selectCourse(course) {
  state.selectedUuid = course.uuid;
  state.qrSource = { mode: "query", uuid: course.uuid, courseId: course.id };
  byId("query-course-name").textContent = course.courseName || "当前课程";
  renderCourses();
  setStatus(byId("action-status"), "loading", "正在生成签到码...");
  if (await regenerateQr()) {
    setStatus(byId("action-status"), "success", "签到码已生成，将每 5 秒自动刷新");
    byId("query-qr-panel").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    setStatus(byId("action-status"), "error", "签到码生成失败，请重试");
  }
}

async function generateManual() {
  const identifier = byId("manual-identifier").value.trim();
  const source = { mode: "manual", identifier };
  if (!buildPayload(source, Date.now())) {
    setStatus(byId("manual-status"), "error", "请输入数字课程 ID 或 32 位 UUID");
    return;
  }
  state.qrSource = source;
  setStatus(byId("manual-status"), "loading", "正在生成签到码...");
  if (await regenerateQr()) {
    setStatus(byId("manual-status"), "success", "签到码已生成，将每 5 秒自动刷新");
  } else {
    setStatus(byId("manual-status"), "error", "签到码生成失败，请重试");
  }
}

function selectedCourse() {
  return state.courses.find((course) => course.uuid === state.selectedUuid) || null;
}

function parseCourseClock(date, value) {
  const match = String(value || "").match(/(\d{2}:\d{2})(?::(\d{2}))?$/);
  if (!match) return null;
  const parsed = new Date(`${date}T${match[1]}:${match[2] || "00"}`);
  return Number.isNaN(parsed.getTime()) ? null : parsed.getTime();
}

function directSignBlocked() {
  const course = selectedCourse();
  if (!course) return true;
  const date = byId("course-date").value;
  const begin = parseCourseClock(date, course.classBeginTime);
  const end = parseCourseClock(date, course.classEndTime);
  if (!begin || !end) return true;
  const now = Date.now() + (state.timeOffset ? state.timeOffset.value : 0);
  return now < begin - 30 * 60 * 1000 || now > end;
}

function updateDirectSignAvailability() {
  const button = byId("direct-sign");
  const blocked = directSignBlocked();
  button.disabled = !state.signUrl || blocked;
  button.textContent = blocked && state.selectedUuid ? "不在签到时间" : "点击签到";
}

async function directSign() {
  if (directSignBlocked()) {
    setStatus(byId("action-status"), "error", "当前不在签到时间（开课前 30 分钟至下课前）");
    return;
  }
  const course = selectedCourse();
  if (!course) return;
  const button = byId("direct-sign");
  button.disabled = true;
  button.textContent = "签到中...";
  setStatus(byId("action-status"), "loading", "正在发起签到...");
  try {
    const timestamp = Number(new URL(state.signUrl).searchParams.get("timestamp")) || Date.now();
    const data = await apiJson("/api/course-uuid/sign", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: byId("username").value.trim(),
        password: byId("password").value,
        courseSchedId: course.id,
        timestamp,
      }),
    });
    const record = data.result && data.result.stuSignId ? `（记录 ${data.result.stuSignId}）` : "";
    const refreshed = await queryCourses({ quiet: true });
    setStatus(byId("action-status"), refreshed ? "success" : "info", `${data.message || "签到成功"}${record}${refreshed ? "，状态已刷新" : "，课程刷新失败"}`);
  } catch (error) {
    setStatus(byId("action-status"), "error", error.message || "签到失败");
  } finally {
    updateDirectSignAvailability();
  }
}

function filenameIdentifier(payload) {
  try {
    const url = new URL(payload);
    return url.searchParams.get("courseSchedId") || url.searchParams.get("timeTableId") || "unknown";
  } catch {
    return "unknown";
  }
}

async function downloadQr() {
  if (!state.qrSource) return;
  try {
    const timestamp = Date.now() + await getTimeOffset() + DOWNLOAD_QR_TTL_MS;
    const payload = buildPayload(state.qrSource, timestamp);
    const blob = await qrBlob(payload);
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = `ucas-signin-${filenameIdentifier(payload)}-${timestamp}.svg`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    const status = state.mode === "query" ? byId("action-status") : byId("manual-status");
    setStatus(status, "success", "二维码已开始下载（10 秒有效）");
  } catch (error) {
    const status = state.mode === "query" ? byId("action-status") : byId("manual-status");
    setStatus(status, "error", error.message || "下载失败");
  }
}

async function copyUrl() {
  if (!state.signUrl) return;
  const status = state.mode === "query" ? byId("action-status") : byId("manual-status");
  try {
    await navigator.clipboard.writeText(state.signUrl);
    setStatus(status, "info", "签到链接已复制");
  } catch {
    setStatus(status, "error", "复制失败，请从页面手动选择链接");
  }
}

async function shutdownApp() {
  if (!window.confirm("确定要退出程序并关闭本地服务吗？")) return;
  const button = byId("shutdown-button");
  button.disabled = true;
  try {
    await apiJson("/api/shutdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    resetQr();
    document.title = "本地服务已关闭";
    byId("shutdown-overlay").classList.remove("hidden");
  } catch {
    button.disabled = false;
    window.alert("无法关闭本地服务，请重试或结束程序进程。");
  }
}

async function tick() {
  if (!state.qrSource || !state.expireAt) {
    updateDirectSignAvailability();
    return;
  }
  const now = Date.now() + (state.timeOffset ? state.timeOffset.value : 0);
  const remaining = Math.max(0, Math.ceil((state.expireAt - now) / 1000));
  byId(`${currentPrefix()}-countdown`).textContent = `${remaining}s`;
  updateDirectSignAvailability();
  if (remaining === 0 && !state.qrRefreshing) {
    const ok = await regenerateQr();
    if (!ok) {
      const status = state.mode === "query" ? byId("action-status") : byId("manual-status");
      setStatus(status, "error", "签到码自动刷新失败，请重新生成");
    }
  }
}

function bindEvents() {
  byId("theme-toggle").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  byId("shutdown-button").addEventListener("click", () => void shutdownApp());
  byId("mode-query").addEventListener("click", () => setMode("query"));
  byId("mode-manual").addEventListener("click", () => setMode("manual"));
  byId("course-filter").addEventListener("input", renderCourses);
  byId("query-form").addEventListener("submit", (event) => { event.preventDefault(); resetQr(); void queryCourses(); });
  byId("manual-form").addEventListener("submit", (event) => { event.preventDefault(); resetQr(); void generateManual(); });
  byId("direct-sign").addEventListener("click", () => void directSign());
  byId("query-download").addEventListener("click", () => void downloadQr());
  byId("manual-download").addEventListener("click", () => void downloadQr());
  byId("query-copy").addEventListener("click", () => void copyUrl());
  byId("manual-copy").addEventListener("click", () => void copyUrl());
}

initializeTheme();
byId("course-date").value = localDateValue();
bindEvents();
updateDirectSignAvailability();
setInterval(() => void tick(), 250);
void getTimeOffset();
