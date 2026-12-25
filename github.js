const GH_REPO = "Wang-taowen/crowd-foresight";
const GH_TOKEN_KEY = "cf_gh_token";
const ACTIONS_URL = `https://github.com/${GH_REPO}/actions/workflows/simulate.yml`;
const NEW_TOKEN_URL = "https://github.com/settings/tokens/new?scopes=repo,workflow&description=crowd-foresight-online";

function ghToken() {
  return localStorage.getItem(GH_TOKEN_KEY) || "";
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

async function hasDeepseekSecret() {
  const d = await gh(`/repos/${GH_REPO}/actions/secrets`);
  return (d.secrets || []).some(s => s.name === "DEEPSEEK_API_KEY");
}

async function saveDeepseekKey(key) {
  const pk = await gh(`/repos/${GH_REPO}/actions/secrets/public-key`);
  await sodium.ready;
  const encrypted = sodium.crypto_box_seal(new TextEncoder().encode(key), sodium.from_base64(pk.key));
  await gh(`/repos/${GH_REPO}/actions/secrets/DEEPSEEK_API_KEY`, {
    method: "PUT",
    body: JSON.stringify({ encrypted_value: sodium.to_base64(encrypted), key_id: pk.key_id }),
  });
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
    toast("请先到实验设置页填入 GitHub 令牌");
    document.querySelector('[data-page="settings"]').click();
    return;
  }
  await gh(`/repos/${GH_REPO}`);
  if (!(await hasDeepseekSecret())) {
    toast("请先到实验设置页保存 DeepSeek 密钥");
    document.querySelector('[data-page="settings"]').click();
    return;
  }
  const label = mode === "full" ? "完整复现" : "快速演示";
  if (!confirm(`即将在 GitHub Actions 启动${label}，使用你保存的 DeepSeek 密钥计费，完整复现预计 2 至 6 元。确认开始？`)) return;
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
    </table>
    <div class="panel" style="margin-top:22px"><h2 class="panel-title">在线推演配置</h2>
      <p class="panel-note">查看结果无需任何配置。要在这台网站上启动新推演，完成下面两项即可，只需配置一次。</p>
      <div class="judge-row"><span style="min-width:110px">GitHub 令牌</span>
        <input id="ghTokenInput" class="search" type="password" placeholder="粘贴 personal access token" value="">
        <button id="saveTokenBtn" class="btn">保存令牌</button>
        <a href="${NEW_TOKEN_URL}" target="_blank" rel="noopener">点这里创建令牌</a>
      </div>
      <p class="panel-note">打开创建链接后直接点页面底部的 Generate token，把生成的令牌粘贴到上面的输入框。令牌只保存在你自己浏览器的 localStorage，用于调用 GitHub 接口。</p>
      <div class="judge-row"><span style="min-width:110px">DeepSeek 密钥</span>
        <input id="dsKeyInput" class="search" type="password" placeholder="sk-...">
        <button id="saveKeyBtn" class="btn">加密保存到仓库</button>
        <span id="dsKeyState"></span>
      </div>
      <p class="panel-note">密钥经 libsodium 加密后写入仓库 Actions 密钥，不会出现在网页源码、git 历史或运行日志里。保存成功后输入框自动清空。</p>
      <div id="wfStatus" class="panel-note"></div>
    </div>`;
  document.getElementById("saveTokenBtn").onclick = () => {
    const v = document.getElementById("ghTokenInput").value.trim();
    if (!v) { toast("请先粘贴令牌"); return; }
    localStorage.setItem(GH_TOKEN_KEY, v);
    toast("令牌已保存在本浏览器");
    window.updateWorkflowStatus().catch(() => {});
    refreshSecretState();
  };
  document.getElementById("saveKeyBtn").onclick = async () => {
    const key = document.getElementById("dsKeyInput").value.trim();
    if (!ghToken()) { toast("请先保存 GitHub 令牌"); return; }
    if (!key) { toast("请填入 DeepSeek 密钥"); return; }
    const btn = document.getElementById("saveKeyBtn");
    btn.disabled = true;
    try {
      await saveDeepseekKey(key);
      document.getElementById("dsKeyInput").value = "";
      toast("密钥已加密保存到仓库");
      refreshSecretState();
    } catch (e) { toast(e.message); }
    btn.disabled = false;
  };
  async function refreshSecretState() {
    const el = document.getElementById("dsKeyState");
    if (!ghToken()) { el.textContent = "保存令牌后可检测密钥状态"; return; }
    try {
      el.textContent = (await hasDeepseekSecret()) ? "仓库已保存密钥" : "仓库还没有密钥";
    } catch (e) { el.textContent = e.message; }
  }
  refreshSecretState();
  window.updateWorkflowStatus().catch(() => {});
};
