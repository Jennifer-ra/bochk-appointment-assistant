"use strict";
const $ = (id) => document.getElementById(id);
const fieldNames = ["start", "end", "after", "before", "interval"];
const week = [..."一二三四五六日"];
const labels = {
  partial: "部分结果",
  idle: "待启动",
  checking: "检查中",
  matched: "有匹配",
  empty: "暂无匹配",
  manual: "需本人操作",
  preparing: "正在选位",
  sending: "正在递交",
  unknown: "待核对",
  confirmed: "预约成功",
  error: "查询异常",
};
let setup,
  state,
  refreshing = false,
  sending = false,
  mode = "date",
  signal = null,
  lastView;
let days = new Set(),
  areas = new Set(),
  branches = new Set();
const key = location.hash.slice(1) || sessionStorage.getItem("key") || "";
history.replaceState(null, "", "/");
sessionStorage.setItem("key", key);

function fail(message = "") {
  $("error").textContent = message;
  $("error").hidden = !message;
}
async function api(path, data) {
  const options = { headers: { "X-Assistant-Key": key }, signal: AbortSignal.timeout(10000) };
  if (data)
    Object.assign(options, {
      method: "POST",
      body: JSON.stringify(data),
      headers: { ...options.headers, "Content-Type": "application/json" },
    });
  const response = await fetch("/api/v1/" + path, options);
  if (response.status === 403) throw Error("会话已失效，请从启动窗口重新打开助手。");
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "请求失败，请刷新页面。");
  return result;
}
function textNode(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}
function ask(title, detail, action) {
  $("question").textContent = title;
  $("detail").textContent = detail;
  $("yes").textContent = action;
  const box = $("confirm");
  box.returnValue = "";
  box.showModal();
  $("cancel").focus();
  return new Promise((resolve) =>
    box.addEventListener("close", () => resolve(box.returnValue === "yes"), { once: true }),
  );
}
$("cancel").onclick = () => $("confirm").close();
$("yes").onclick = () => $("confirm").close("yes");

function choices(container, entries, selected, changed) {
  $(container).replaceChildren(
    ...entries.map(([id, label]) => {
      const button = textNode("button", label);
      button.type = "button";
      const sync = () => button.setAttribute("aria-pressed", String(selected.has(id)));
      sync();
      button.onclick = () => {
        selected.has(id) ? selected.delete(id) : selected.add(id);
        sync();
        changed?.();
      };
      return button;
    }),
  );
}
function selectedNames() {
  const chosen = setup.branches.filter((b) => branches.has(b.code)).map((b) => b.name);
  $("picked").textContent = chosen.length ? "只查 " + chosen.join("、") : "";
}
function listBranches() {
  const list = setup.branches.filter((b) => areas.has(b.district));
  for (const id of branches) if (!list.some((b) => b.code === id)) branches.delete(id);
  const keyword = $("branchSearch").value.trim();
  choices(
    "branches",
    list.filter((b) => b.name.includes(keyword)).map((b) => [b.code, b.name]),
    branches,
    selectedNames,
  );
  selectedNames();
}
function setMode(next) {
  mode = next;
  for (const b of $("modes").children)
    b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
  $("areas").hidden = mode === "date";
  $("modeNote").textContent =
    mode === "date"
      ? "查全港分行，包含离岛区。若不方便乘船，建议按行政区选。"
      : "只查选定区域，同样可以限制日期、星期和时间。";
}
function autoNote() {
  $("autoNote").textContent = $("auto").checked
    ? "先连接官网。命中后按最早日期、最早时刻、区及分行代码排序，只尝试第一个名额。"
    : "默认只提醒。名额不会被锁定，需要在官网递交。";
}
function init() {
  const rule = setup.rule;
  for (const b of $("modes").children) b.onclick = () => setMode(b.dataset.mode);
  setMode(rule?.mode || "date");
  const end = new Date(setup.today + "T12:00:00Z");
  end.setUTCDate(end.getUTCDate() + 13);
  $("start").min = $("end").min = setup.today;
  $("start").value = setup.today;
  $("end").value = end.toISOString().slice(0, 10);
  if (rule) {
    for (const k of fieldNames) $(k).value = rule[k];
    $("email").checked = false;
    if (rule.start < setup.today) fail("上次规则包含过去的日期，请先调整。");
  }
  $("email").disabled = !setup.mail;
  $("mailTip").textContent = setup.mail ? "已配置" : "未配置 · 见使用说明";
  days = new Set(rule?.days || ["0", "1", "2", "3", "4"]);
  areas = new Set(rule?.districts || []);
  branches = new Set(rule?.branches || []);
  choices(
    "days",
    week.map((s, i) => [String(i), "周" + s]),
    days,
  );
  choices("districts", Object.entries(setup.districts), areas, listBranches);
  $("branchSearch").oninput = listBranches;
  listBranches();
  $("auto").onchange = autoNote;
  autoNote();
}
function ruleData() {
  const rule = Object.fromEntries(fieldNames.map((k) => [k, $(k).value]));
  return {
    ...rule,
    mode,
    days: [...days],
    districts: mode === "date" ? [] : [...areas],
    branches: mode === "date" ? [] : [...branches],
    interval: Number(rule.interval),
    email: $("email").checked,
  };
}
function describe(rule) {
  const where = rule.branches.length
    ? setup.branches
        .filter((b) => rule.branches.includes(b.code))
        .map((b) => b.name)
        .join("、")
    : rule.districts.map((d) => setup.districts[d]).join("、") || "全港（包含离岛区）";
  return [
    rule.start + " 至 " + rule.end,
    "周" +
      rule.days
        .sort()
        .map((d) => week[d])
        .join("、"),
    rule.after + " 至 " + rule.before,
    where,
  ].join("\n");
}
const label = (s) => [s.day, s.time, s.area, s.name].join(" · ");
// Keep previous search results visible, but never offer an old slot under new filters.
function syncSelection(s) {
  if (!s) return;
  const current = ruleData();
  const different = s.rule && (
    ["mode", "start", "end", "after", "before"].some((k) => current[k] !== s.rule[k]) ||
    ["days", "districts", "branches"].some((k) =>
      current[k].length !== s.rule[k].length || current[k].some((v) => !s.rule[k].includes(v))
    )
  );
  $("stale").hidden = !different || !s.slots.length;
  const blocked = s.busy || s.running || !!s.booking || !s.connected || !!different;
  for (const button of $("matches").querySelectorAll("button"))
    button.disabled = blocked || s.phase === "error";
  $("resume").disabled = blocked;
}
$("controls").addEventListener("input", () => syncSelection(state));
$("controls").addEventListener("click", () => syncSelection(state));

function display(s) {
  const blocked = s.busy || s.running || !!s.booking;
  $("controls").disabled = $("check").disabled = $("startWatch").disabled = blocked;
  if (s.running || $("auto").dataset.active === "true") {
    $("auto").checked = s.auto;
    autoNote();
  }
  $("auto").dataset.active = String(s.auto);
  $("check").hidden = $("startWatch").hidden = blocked;
  $("stop").hidden = !(s.running || s.busy) || !!s.booking;
  $("stop").textContent = s.running ? "停止监控" : "暂停操作";
  $("connect").disabled = $("disconnect").disabled = blocked;
  $("connect").textContent = s.connected ? "显示官网窗口" : "连接官网";
  $("disconnect").hidden = !s.connected;
  $("connection").textContent = s.connected ? "独立窗口已打开" : "未连接";
  $("saved").textContent = s.running ? (s.auto ? "监控中 · 自动提交" : "监控中 · 只提醒") : "";
  $("phase").textContent = labels[s.phase] + (s.running ? " · 运行中" : "");
  $("phase").className =
    "badge " +
    (["matched", "confirmed"].includes(s.phase)
      ? "good"
      : ["unknown", "manual", "preparing", "partial"].includes(s.phase)
        ? "warn"
        : s.phase === "error"
          ? "bad"
          : "");
  $("message").textContent = s.message;
  if (s.phase === "error" && s.running) $("message").textContent += " 系统稍后会重新检查。";
  $("last").textContent = s.last || "—";
  $("next").textContent = s.next_in === null ? "—" : s.next_in + " 秒";
  $("count").textContent = s.phase === "error" || !s.last ? "—" : s.slots.length;
  if (
    signal !== null &&
    s.signal > signal &&
    s.notification &&
    window.Notification &&
    Notification.permission === "granted"
  ) {
    try {
      new Notification("中银香港 · 发现匹配名额", { body: label(s.notification) });
    } catch {
      fail("浏览器通知不可用。请在本页查看匹配结果。");
    }
  }
  signal = s.signal;
  const view = JSON.stringify([
    s.ticket,
    s.phase,
    s.busy,
    s.running,
    s.history,
    s.slots,
    s.booking,
    s.connected,
    s.pending,
    s.calendar,
  ]);
  if (lastView === view) return;
  lastView = view;
  $("calendar").replaceChildren(
    ...Object.entries(s.calendar).map(([day, free]) => {
      const tag = textNode("span", day.slice(5) + (free ? " 全港有号" : " 已满"));
      if (free) tag.className = "open";
      return tag;
    }),
  );
  $("matches").replaceChildren(
    ...s.slots.map((slot, index) => {
      const li = textNode("div", "");
      li.className = "hit";
      const pick = textNode("button", s.running ? "先暂停再选" : "带入官网");
      pick.onclick = () => command("prepare", { ticket: s.ticket, index });
      li.append(textNode("span", label(slot)), pick);
      return li;
    }),
  );
  $("pending").hidden = !s.pending || !!s.booking;
  if (s.pending) $("selected").textContent = label(s.pending);
  $("receipt").disabled = blocked;
  syncSelection(s);
  $("booking").hidden = !s.booking;
  if (s.booking) {
    const b = s.booking;
    $("result").textContent = "本次目标 · " + label(b.slot);
    $("reference").textContent = b.reference
      ? "预约编号  " + b.reference
      : b.status === "confirmed"
        ? "已确认，请查看官方回执"
        : "尚未取得官方编号";
    $("reread").hidden = b.status === "confirmed" || !s.connected || !s.pending;
    $("storage").textContent =
      b.status === "confirmed"
        ? !b.reference
          ? "本机无法读取编号。请核对银行确认页或通知。"
          : b.saved
            ? "编号已由当前 Windows 用户加密保存。"
            : "编号仅在本次进程可用，请立即另存。"
        : "请勿重复提交。若官网尚需验证码或确认，请在官网完成，再读取回执。";
    if (b.status === "unknown" && (!s.connected || !s.pending))
      $("storage").textContent = "原官网窗口已断开。请核对银行邮件或官网，确认结果前请勿再次递交。";
    $("clear").disabled = $("reread").disabled = s.busy;
  }
  if (s.history.length)
    $("history").replaceChildren(
      ...s.history.map(([time, line]) => {
        const li = textNode("div", "");
        li.className = "event";
        li.append(textNode("time", time), textNode("span", line));
        return li;
      }),
    );
}
async function refresh() {
  if (refreshing || sending) return;
  refreshing = true;
  try {
    const next = await api("state");
    if (!sending) {
      state = next;
      display(state);
    }
  } catch (e) {
    fail(e.message);
  } finally {
    refreshing = false;
  }
}
async function command(action, data = {}) {
  if (sending) return;
  sending = true;
  fail();
  try {
    await api(action, data);
    if (["start", "stop", "check"].includes(action)) {
      $("auto").checked = false;
      autoNote();
    }
  } catch (e) {
    fail(e.message);
  } finally {
    sending = false;
    await refresh();
  }
}
$("startWatch").onclick = async () => {
  const auto = $("auto").checked,
    rule = ruleData();
  if (auto && !state.connected) return fail("请先连接银行官网并完成个人资料，再开启自动提交。");
  if (
    auto &&
    !(await ask(
      "授权本次自动递交？",
      describe(rule) +
        "\n\n仅限本人的中国居民身份证及一般账户。请确认已填写本人资料及验证。命中即可能产生真实预约，仅尝试一次。",
      "授权本次",
    ))
  )
    return;
  if (window.Notification && Notification.permission === "default")
    Notification.requestPermission().catch(() => {});
  await command("start", { rule, auto, consent: auto });
};
$("check").onclick = () => command("check", { rule: ruleData() });
for (const id of ["stop", "connect", "disconnect"]) $(id).onclick = () => command(id);
$("receipt").onclick = $("reread").onclick = () => command("receipt", { ticket: state.ticket });
$("resume").onclick = async () => {
  const { ticket, pending } = state;
  if (
    await ask(
      "递交这一笔真实预约？",
      label(pending) + "\n请在银行窗口核对本人资料并完成验证码。只点击一次递交。",
      "确认递交",
    )
  )
    await command("continue", { ticket, consent: true });
};
$("clear").onclick = async () => {
  const stamp = state.booking.stamp;
  if (
    await ask(
      "已核对银行预约状态？",
      "本操作仅移除本机回执及防重复锁定，不会取消官方预约。请先另存编号，确认不会重复预约。",
      "已核对并解除",
    )
  )
    await command("clear", { checked: true, stamp });
};
(async () => {
  try {
    setup = await api("setup");
    init();
    await refresh();
    setInterval(refresh, 2000);
  } catch (e) {
    fail(e.message);
  }
})();
