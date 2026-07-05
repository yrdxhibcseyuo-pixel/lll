const state = {
  exams: [],
  exam: null,
  scores: {},
};

const $ = (selector) => document.querySelector(selector);

function rateText(rate) {
  if (rate >= 90) return "优秀";
  if (rate >= 80) return "良好";
  if (rate >= 60) return "一般";
  return "薄弱";
}

function rateClass(rate) {
  if (rate >= 90) return "excellent";
  if (rate >= 80) return "good";
  if (rate >= 60) return "warning";
  return "danger";
}

async function api(url, options) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok || data.ok === false) throw new Error(data.message || "请求失败");
  return data;
}

function getTeacherPassword() {
  return sessionStorage.getItem("teacher_password") || "";
}

function setTeacherPassword(value) {
  sessionStorage.setItem("teacher_password", value);
}

async function loadExams(selectId) {
  state.exams = await api("/api/exams");
  const select = document.getElementById(selectId);
  select.innerHTML = state.exams.map((exam) => `<option value="${exam.id}">${exam.name}</option>`).join("");
  await loadExam(select.value);
}

async function loadExam(examId) {
  state.exam = await api(`/api/exams/${examId}`);
  state.scores = {};
  state.exam.items.forEach((item) => {
    state.scores[item.id] = 0;
  });
}

function fillNumberSelect(id, max) {
  const select = document.getElementById(id);
  select.innerHTML = `<option value="">请选择</option>`;
  for (let i = 1; i <= max; i += 1) {
    const value = String(i).padStart(2, "0");
    select.insertAdjacentHTML("beforeend", `<option value="${value}">${value}</option>`);
  }
}

function groupBy(items, field) {
  return items.reduce((acc, item) => {
    const key = item[field] || "未分类";
    if (!acc[key]) acc[key] = [];
    acc[key].push(item);
    return acc;
  }, {});
}

function scoreButtons(item) {
  const buttons = [];
  for (let value = 0; value <= item.max_score + 0.001; value += 0.5) {
    const fixed = value.toFixed(1);
    buttons.push(`<button class="score-btn" data-qid="${item.id}" data-value="${fixed}">${fixed}</button>`);
  }
  return buttons.join("");
}

function calcSummary(scores, exam = state.exam) {
  const total = exam.items.reduce((sum, item) => sum + Number(scores[item.id] || 0), 0);
  const rate = exam.total ? (total / exam.total) * 100 : 0;
  return { total: Number(total.toFixed(1)), rate: Number(rate.toFixed(1)) };
}

function aggregate(items, scores, field) {
  const rows = {};
  items.forEach((item) => {
    const key = item[field] || "未分类";
    if (!rows[key]) rows[key] = { name: key, count: 0, score: 0, max: 0 };
    rows[key].count += 1;
    rows[key].score += Number(scores[item.id] || 0);
    rows[key].max += Number(item.max_score);
  });
  return Object.values(rows).map((row) => ({
    ...row,
    score: Number(row.score.toFixed(1)),
    max: Number(row.max.toFixed(1)),
    rate: row.max ? Number(((row.score / row.max) * 100).toFixed(1)) : 0,
  })).sort((a, b) => a.rate - b.rate);
}

function renderMetricCards(container, cards) {
  container.innerHTML = cards.map((card) => `
    <div class="metric-card">
      <div class="metric-value">${card.value}</div>
      <div class="metric-label">${card.label}</div>
      <div class="metric-sub">${card.sub || ""}</div>
    </div>
  `).join("");
}

function renderRows(rows, columns) {
  return rows.map((row) => `
    <tr>${columns.map((col) => `<td>${typeof col.value === "function" ? col.value(row) : row[col.value]}</td>`).join("")}</tr>
  `).join("");
}

function renderBar(rate) {
  return `<div class="bar"><span class="${rateClass(rate)}" style="width:${Math.max(0, Math.min(100, rate))}%"></span></div>`;
}
