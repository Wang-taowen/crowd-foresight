const GH_REPO = "Wang-taowen/crowd-foresight";
const ACTIONS_URL = `https://github.com/${GH_REPO}/actions/workflows/simulate.yml`;

function ghToken() {
  return window.GH_DISPATCH_TOKEN || "";
}

async function gh(path, options = {}) {
  const resp = await fetch(`https://api.github.com${path}`, {
    ...options,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${ghToken()}`,
      "X-GitHub-Api-Version": "2022-11-28",
      ...(options.headers || {}),
    },
  });
  if (!resp.ok) {
    const d = await resp.json().catch(() => ({}));
    throw new Error(d.message || `GitHub 请求失败 ${resp.status}`);
  }
  return resp.status === 204 ? null : resp.json();
}

async function latestWorkflow() {
  if (!ghToken()) return null;
  const d = await gh(`/repos/${GH_REPO}/actions/workflows/simulate.yml/runs?per_page=1`);
  return (d.workflow_runs || [])[0] || null;
}

window.updateWorkflowStatus = async function () {
  if (!ghToken()) return;
  const run = await latestWorkflow();
  if (!run) return;
  let text;
  if (run.status === "in_progress" || run.status === "queued") {
    text = `GitHub Actions 正在${run.status === "queued" ? "排队" : "运行"}，结果数据会随进度自动发布，本页约每分钟更新一次。`;
  } else if (run.conclusion === "success") {
    text = "最近一次在线推演已完成，全站展示的就是最新结果。";
  } else {
    text = `最近一次在线推演${run.conclusion === "cancelled" ? "被取消" : "未完成"}，可到 GitHub Actions 查看日志。`;
  }
  const note = document.getElementById("controlNote");
  if (note) note.textContent = text;
  const box = document.getElementById("wfStatus");
  if (box) box.innerHTML = `最近一次运行，${run.status}${run.conclusion ? " / " + run.conclusion : ""}，<a href="${ACTIONS_URL}" target="_blank" rel="noopener">查看运行日志</a>`;
};

window.startOnlineRun = async function (mode) {
  if (!ghToken()) {
    toast("站长尚未配置调度令牌，目前只能查看已有结果");
    return;
  }
  const label = mode === "full" ? "完整复现" : "快速演示";
  if (!confirm(`即将在 GitHub Actions 启动${label}，使用站长提供的 DeepSeek 密钥计费，完整复现预计 2 至 6 元，快速演示约 0.1 至 0.2 元。确认开始？`)) return;
  await gh(`/repos/${GH_REPO}/actions/workflows/simulate.yml/dispatches`, {
    method: "POST",
    body: JSON.stringify({ ref: "main", inputs: { mode, seed: "42" } }),
  });
  toast("已启动，GitHub Actions 正在运行，结果会自动发布到本网站");
  setTimeout(() => window.updateWorkflowStatus().catch(() => {}), 8000);
};

window.renderOnlineConfig = function (container, cfg) {
  container.innerHTML = `
    <table class="config-table">
      <tr><th>配置项</th><th>当前值</th></tr>
      <tr><td>模型</td><td>${cfg.model}</td></tr>
      <tr><td>输入单价</td><td>${cfg.price_in} 元 / 百万 tokens</td></tr>
      <tr><td>输出单价</td><td>${cfg.price_out} 元 / 百万 tokens</td></tr>
      <tr><td>费用熔断线</td><td>${cfg.cost_limit} 元，触线自动暂停</td></tr>
      <tr><td>托管方式</td><td>GitHub Pages 展示结果，GitHub Actions 运行推演</td></tr>
      <tr><td>访客使用</td><td>输入网站口令后即可查看结果并启动推演，无需任何密钥，调用费用由站长承担</td></tr>
    </table>
    <p class="panel-note" style="margin-top:16px">全站同一时间只进行一场推演，新启动的任务会自动排队。完整复现预计 2 至 6 元，快速演示约 0.1 至 0.2 元，请按需启动。</p>
    <div id="wfStatus" class="panel-note"></div>`;
  window.updateWorkflowStatus().catch(() => {});
};
