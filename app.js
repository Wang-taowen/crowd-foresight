const $ = (id) => document.getElementById(id);
const state = { runId: null, status: null, page: "dashboard", chart: null, members: [], tick: 0 };
let SITE_MODE = "api";

function staticUrl(path) {
  const clean = path.split("?")[0];
  let mapped;
  if (clean === "/api/runs/current") mapped = "data/current.json";
  else if (clean === "/api/runs") mapped = "data/runs.json";
  else if (clean === "/api/config") mapped = "data/config.json";
  else {
    const m = clean.match(/^\/api\/runs\/([\w-]+)\/(\w+)$/);
    mapped = m ? `data/run-${m[1]}/${m[2]}.json` : clean;
  }
  return `${mapped}?t=${Date.now()}`;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}
async function api(path, options) {
  if (SITE_MODE === "static" && options && options.method && options.method !== "GET") {
    throw new Error("公开网站为结果展示页，请在运行控制卡启动在线推演");
  }
  const resp = await fetch(SITE_MODE === "static" ? staticUrl(path) : path, options);
  if (!resp.ok) {
    let msg = "请求失败";
    try { msg = (await resp.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return resp.json();
}
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 3600);
}
const STATUS_TEXT = { running: "推演进行中", paused: "已暂停", done: "已完成", error: "出错中断", pending: "等待启动" };

async function refreshCurrent() {
  const url = (SITE_MODE === "static" && state.runId) ? `/api/runs/${state.runId}/current` : "/api/runs/current";
  const data = await api(url);
  const run = data.run;
  if (!run) return;
  state.runId = run.id;
  state.status = run.status;
  if (SITE_MODE === "static") {
    const sel = $("runSelect");
    if (sel && document.activeElement !== sel && [...sel.options].some(o => String(o.value) === String(run.id))) {
      sel.value = run.id;
    }
  }
  const chip = $("chipStatus");
  chip.textContent = STATUS_TEXT[run.status] || run.status;
  chip.className = "chip-value " + run.status;
  $("chipDay").textContent = `第 ${run.current_day} / ${run.total_days} 天 · ${run.mode === "full" ? "完整复现" : "快速演示"}`;
  $("progressBar").style.width = `${(run.current_day / run.total_days) * 100}%`;
  $("statCalls").textContent = `${run.calls} 次`;
  $("statCost").textContent = `${run.cost_yuan.toFixed(3)} 元`;
  $("statTokens").textContent = `${((run.prompt_tokens + run.completion_tokens) / 10000).toFixed(1)} 万`;
  let totalSubs = 0;
  for (const item of data.items) {
    totalSubs += item.submissions;
    const probEl = $(item.qkey === "Q1" ? "probQ1" : "probQ2");
    const cmpEl = $(item.qkey === "Q1" ? "cmpQ1" : "cmpQ2");
    probEl.textContent = item.crowd === null ? "—" : `${item.crowd}%`;
    cmpEl.innerHTML = item.crowd === null
      ? `专家组终值 <span class="num">${item.expert}%</span> · 等待首次提交`
      : `${item.n} 人在场 · ${item.submissions} 次提交 · 专家组 <span class="num">${item.expert}%</span> · 差值 <span class="num">${item.diff > 0 ? "+" : ""}${item.diff}</span> 个百分点`;
  }
  $("statSubs").textContent = `${totalSubs} 次`;
  if (SITE_MODE === "api") {
    $("btnStart").disabled = run.status === "running";
    $("btnPause").disabled = run.status !== "running";
    $("btnResume").disabled = !(run.status === "paused" || run.status === "error");
    if (run.status === "error" && run.error) $("controlNote").textContent = `中断原因，${run.error}。点击继续可从最近一天恢复。`;
  }
}

async function loadSeries() {
  if (!state.runId) return;
  const series = await api(`/api/runs/${state.runId}/series`);
  const mk = (key, name, color, expert, rand) => ({
    name, type: "line", showSymbol: false, data: (series[key] || []).map(p => [p.seq, p.mean_prob]),
    lineStyle: { width: 2.5, color }, itemStyle: { color },
    markLine: {
      symbol: "none", silent: true,
      data: [
        { yAxis: expert, lineStyle: { type: "dashed", color: "#3D5560", width: 1.5 }, label: { formatter: `专家组 ${expert}%`, fontSize: 13, color: "#3D5560", position: "insideEndTop" } },
        { yAxis: rand, lineStyle: { type: "dotted", color, width: 1.5 }, label: { formatter: `原众包 ${rand}%`, fontSize: 13, color, position: "insideEndTop" } }
      ]
    }
  });
  const option = {
    backgroundColor: "#FFFDF8",
    textStyle: { fontFamily: "SourceHanSans, sans-serif" },
    grid: { left: 60, right: 150, top: 50, bottom: 50 },
    legend: { data: ["问题一 DUV", "问题二 EUV"], textStyle: { fontSize: 15, color: "#1C2A33" } },
    tooltip: {
      trigger: "axis",
      textStyle: { fontSize: 14 },
      formatter: (ps) => ps.map(p => `${p.seriesName}，第 ${p.data[0]} 次提交后 <b>${p.data[1]}%</b>`).join("<br>")
    },
    xAxis: { type: "value", name: "提交次序", nameTextStyle: { fontSize: 14, color: "#1C2A33" },
      axisLabel: { fontSize: 14, color: "#1C2A33" }, splitLine: { lineStyle: { color: "#E3DCC9" } } },
    yAxis: { type: "value", min: 0, max: 100, name: "群体概率 %", nameTextStyle: { fontSize: 14, color: "#1C2A33" },
      axisLabel: { fontSize: 14, color: "#1C2A33" }, splitLine: { lineStyle: { color: "#E3DCC9" } } },
    series: [mk("Q1", "问题一 DUV", "#B23A25", 25, 37), mk("Q2", "问题二 EUV", "#2456A6", 10, 45)]
  };
  if (!state.chart) state.chart = echarts.init($("chart"));
  state.chart.setOption(option, true);
}

async function loadEvents() {
  if (!state.runId) return;
  const events = await api(`/api/runs/${state.runId}/events?limit=120`);
  $("eventFeed").innerHTML = events.map(e => {
    const p = e.payload ? JSON.parse(e.payload) : {};
    let body = "";
    if (e.etype === "首报" || e.etype === "改报") {
      body = `<span class="feed-prob">${p.prob}%</span> <span>群体均值 ${p.mean ?? "—"}%</span><div>${esc(p.rationale)}</div>`;
    } else if (e.etype === "评论") {
      body = `回应 ${esc(p.target)}，${esc(p.text)}`;
    } else if (e.etype === "组队") {
      body = `队伍成员 ${esc((p.members || []).join("、"))}<div>${esc(p.memo)}</div>`;
    } else if (e.etype === "背景介绍会") {
      body = esc(p.text);
    } else if (e.etype === "调用失败") {
      body = esc(p.error);
    } else if (e.etype === "入场") {
      body = p.is_pro ? "资深预测者加入平台" : "预测者加入平台";
    } else if (e.etype === "创建运行") {
      body = p.mode === "full" ? "创建完整复现实验" : "创建快速演示实验";
    }
    return `<div class="feed-item t-${e.etype}">
      <div class="feed-head"><span class="feed-tag">${e.etype}</span>
      <span class="feed-alias">${esc(e.alias || "平台")}${e.qkey ? " · " + e.qkey : ""}</span>
      <span class="feed-day">第 ${e.day} 天 · ${esc(e.created_at)}</span></div>
      <div class="feed-body">${body}</div></div>`;
  }).join("") || `<div class="empty-note">还没有事件，点击推演总览页的开始按钮启动实验。</div>`;
}

async function loadMembers() {
  if (!state.runId) return;
  state.members = await api(`/api/runs/${state.runId}/members`);
  renderMembers();
}
function renderMembers() {
  const kw = $("memberSearch").value.trim();
  const list = state.members.filter(m => !kw || m.alias.includes(kw) || (m.region || "").includes(kw));
  $("memberGrid").innerHTML = list.map(m => {
    const cell = (q, label) => `<div class="member-prob"><div class="mp-label">${label}</div>
      <div class="mp-value">${m[q] ? m[q].prob + "%" : "—"}</div>
      <div class="mp-ver">${m[q] ? "第" + m[q].version + "版" : "未作答"}</div></div>`;
    return `<div class="member-card">
      <div class="member-name">${esc(m.alias)}${m.is_pro ? '<span class="pro-badge">PRO</span>' : ""}</div>
      <div class="member-attrs">${esc(m.region)} · ${esc(m.age_band)} · ${esc(m.edu)} · 第 ${m.join_day} 天入场</div>
      <div class="member-probs">${cell("Q1", "深紫外")}${cell("Q2", "极紫外")}</div></div>`;
  }).join("") || `<div class="empty-note">没有匹配的预测者。</div>`;
}

async function loadComments() {
  if (!state.runId) return;
  const comments = await api(`/api/runs/${state.runId}/comments`);
  $("commentFeed").innerHTML = comments.map(c => `<div class="feed-item t-评论">
    <div class="feed-head"><span class="feed-tag">${c.qkey}</span>
    <span class="feed-alias">${esc(c.alias)} → ${esc(c.target_alias || "")}</span>
    <span class="feed-day">第 ${c.day} 天 · 赞同 ${c.likes}</span></div>
    <div class="feed-body">${esc(c.text)}</div></div>`).join("")
    || `<div class="empty-note">讨论区暂无内容，推演运行后评论会出现在这里。</div>`;
}

async function loadReport() {
  if (!state.runId) { $("reportBody").innerHTML = `<div class="empty-note">尚未创建实验。</div>`; return; }
  const data = await api(`/api/runs/${state.runId}/report`);
  const summaries = data.summaries;
  const reasons = {};
  let policies = null;
  const briers = {};
  for (const s of summaries) {
    const content = JSON.parse(s.content);
    if (s.kind === "reasons") reasons[s.qkey] = content;
    if (s.kind === "policy") policies = content;
    if (s.kind === "brier") briers[s.qkey] = content;
  }
  let html = "";
  for (const item of data.items) {
    const r = reasons[item.qkey];
    const b = briers[item.qkey];
    html += `<div class="panel report-section">
      <h2 class="panel-title">${item.qkey} · ${esc(item.title)}</h2>
      <table class="report-table"><tr><th>群体终值</th><th>专家组终值</th><th>差值</th><th>作答人数</th><th>提交次数</th><th>资深占比</th></tr>
      <tr><td class="num">${item.crowd ?? "—"}%</td><td class="num">${item.expert}%</td>
      <td class="num">${item.diff ?? "—"}</td><td class="num">${data.stats[item.qkey].people}</td>
      <td class="num">${data.stats[item.qkey].submissions}</td>
      <td class="num">${data.stats[item.qkey].submissions ? Math.round(100 * data.stats[item.qkey].pro_submissions / data.stats[item.qkey].submissions) : 0}%</td></tr></table>`;
    if (r) {
      html += `<p class="panel-note" style="margin-top:16px">${esc(r.overview)}</p>
      <div class="arg-cols">
        <div class="arg-col pro"><h3>支持成功的理由</h3><ul>${(r.pro || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
        <div class="arg-col con"><h3>支持失败的理由</h3><ul>${(r.con || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
      </div>`;
    } else {
      html += `<p class="panel-note" style="margin-top:14px">理由摘要将在推演截止后自动生成。</p>`;
    }
    html += `<div class="judge-row"><span>事件期限为 ${item.event_deadline}，到期裁决后录入结果</span>
      ${SITE_MODE === "api" ? `<select id="judge-${item.qkey}"><option value="1">达标</option><option value="0">未达标</option></select>
      <button class="btn" onclick="adjudicate('${item.qkey}')">录入裁决并计算分数</button>` : ""}
      ${b ? `<span>布里尔分数，众包 <span class="num">${b.crowd_brier}</span> · 专家组 <span class="num">${b.expert_brier}</span>，越低越好</span>` : ""}
      </div></div>`;
  }
  if (policies) {
    html += `<div class="panel report-section"><h2 class="panel-title">资深预测者政策问卷</h2>
      <p class="panel-note">问题为美国政府可以采取哪些政策行动保持竞争优势，由哪些主体实施。</p>
      <table class="report-table"><tr><th>预测者</th><th>政策选项</th><th>实施主体</th><th>具体措施</th></tr>
      ${policies.map(p => `<tr><td>${esc(p.alias)}</td><td>${esc(p.option)}</td><td>${esc(p.actor)}</td><td>${esc(p.detail)}</td></tr>`).join("")}
      </table></div>`;
  }
  html += `<div class="panel"><h2 class="panel-title">结果使用边界</h2><div class="prose">
    <p>以上数值由虚拟智能体在历史回放条件下生成，用于观察方法流程与群体动力学形态，不构成对真实技术前景的判断，也不能据此宣称哪一种预测方法更准确。</p></div></div>`;
  $("reportBody").innerHTML = html;
}

window.adjudicate = async (qkey) => {
  try {
    const outcome = parseInt($(`judge-${qkey}`).value, 10);
    const res = await api(`/api/runs/${state.runId}/adjudicate`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ qkey, outcome })
    });
    toast(`已录入，众包得分 ${res.crowd_brier}，专家组得分 ${res.expert_brier}`);
    loadReport();
  } catch (e) { toast(e.message); }
};

async function loadConfig() {
  const cfg = await api("/api/config");
  if (SITE_MODE === "static") {
    window.renderOnlineConfig($("configBody"), cfg);
    return;
  }
  $("configBody").innerHTML = `<table class="config-table">
    <tr><th>配置项</th><th>当前值</th></tr>
    <tr><td>模型</td><td>${esc(cfg.model)}</td></tr>
    <tr><td>密钥状态</td><td>${cfg.key_configured ? "已配置，保存在本机 .env 文件" : "未配置，请编辑 .env 文件"}</td></tr>
    <tr><td>输入单价</td><td>${cfg.price_in} 元 / 百万 tokens</td></tr>
    <tr><td>输出单价</td><td>${cfg.price_out} 元 / 百万 tokens</td></tr>
    <tr><td>费用熔断线</td><td>${cfg.cost_limit} 元，触线自动暂停</td></tr>
    <tr><td>修改方式</td><td>编辑项目根目录的 .env 文件后重启服务</td></tr></table>`;
}

async function loadRunList() {
  if (SITE_MODE !== "static") return;
  try {
    const runs = await api("/api/runs");
    const sel = $("runSelect");
    const prev = state.runId;
    sel.innerHTML = runs.map(r => `<option value="${r.id}">${esc(r.created_at)} · ${r.mode === "full" ? "完整复现" : "快速演示"} · ${STATUS_TEXT[r.status] || r.status}</option>`).join("");
    if (prev && runs.some(r => String(r.id) === String(prev))) sel.value = prev;
    $("runSelectWrap").style.display = runs.length ? "" : "none";
  } catch (e) {}
}

async function tick() {
  try {
    await refreshCurrent();
    if (SITE_MODE === "static" && state.tick % 4 === 0 && window.updateWorkflowStatus) {
      window.updateWorkflowStatus().catch(() => {});
    }
    if (SITE_MODE === "static" && state.tick % 8 === 0) await loadRunList();
    if (state.page === "dashboard") await loadSeries();
    else if (state.page === "live") await loadEvents();
    else if (state.page === "members") { if (state.tick % 3 === 0) await loadMembers(); }
    else if (state.page === "discussion") await loadComments();
    else if (state.page === "report") { if (state.tick % 3 === 0) await loadReport(); }
    state.tick++;
  } catch (e) { /* 服务未就绪时静默重试 */ }
}

$("tabs").addEventListener("click", (e) => {
  const btn = e.target.closest(".tab");
  if (!btn) return;
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  btn.classList.add("active");
  state.page = btn.dataset.page;
  $(`page-${state.page}`).classList.add("active");
  if (state.page === "report") loadReport();
  if (state.page === "settings") loadConfig();
  if (state.page === "members") loadMembers();
  if (state.page === "dashboard" && state.chart) state.chart.resize();
  tick();
});

$("btnStart").onclick = async () => {
  try {
    const mode = $("modeSelect").value;
    if (SITE_MODE === "static") {
      await window.startOnlineRun(mode);
      return;
    }
    const label = mode === "full" ? "完整复现" : "快速演示";
    if (!confirm(`即将启动${label}，模型调用会产生真实费用，完整复现预计 2 至 6 元。确认开始？`)) return;
    const res = await api("/api/runs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) });
    state.runId = res.id;
    toast("推演已启动，事件流与轨迹会自动更新");
    tick();
  } catch (e) { toast(e.message); }
};
$("btnPause").onclick = async () => { await api(`/api/runs/${state.runId}/pause`, { method: "POST" }); toast("已暂停，进度保留"); tick(); };
$("btnResume").onclick = async () => { await api(`/api/runs/${state.runId}/resume`, { method: "POST" }); toast("已从断点继续"); tick(); };
$("memberSearch").addEventListener("input", renderMembers);
window.addEventListener("resize", () => state.chart && state.chart.resize());

async function boot() {
  try {
    const r = await fetch("api/health", { cache: "no-store" });
    if (!r.ok) throw new Error("no api");
    const d = await r.json();
    if (!d.ok) throw new Error("no api");
  } catch (e) {
    SITE_MODE = "static";
    await window.requireGate();
    $("btnPause").style.display = "none";
    $("btnResume").style.display = "none";
    $("btnStart").textContent = "在线启动推演";
    $("controlNote").textContent = "输入口令后即可查看全部历史结果。点击在线启动推演会在 GitHub Actions 中运行新实验，费用由站长承担，结果自动发布到本网站。";
    await loadRunList();
    $("runSelect").addEventListener("change", async (e) => {
      state.runId = e.target.value;
      await refreshCurrent();
      if (state.page === "dashboard") loadSeries();
      if (state.page === "live") loadEvents();
      if (state.page === "members") loadMembers();
      if (state.page === "discussion") loadComments();
      if (state.page === "report") loadReport();
    });
  }
  await tick();
  setInterval(tick, SITE_MODE === "static" ? 15000 : 3000);
}
boot();
