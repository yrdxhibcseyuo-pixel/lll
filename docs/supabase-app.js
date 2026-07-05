const state = {
  exams: [],
  exam: null,
  scores: {},
  client: null,
};

const config = window.APP_CONFIG || {};

function requireConfig() {
  if (!config.SUPABASE_URL || config.SUPABASE_URL.includes("你的项目编号")) {
    throw new Error("还没有配置 Supabase 地址，请先填写 docs/config.js");
  }
  if (!config.SUPABASE_ANON_KEY || config.SUPABASE_ANON_KEY.includes("你的")) {
    throw new Error("还没有配置 Supabase anon key，请先填写 docs/config.js");
  }
  state.client = window.supabase.createClient(config.SUPABASE_URL, config.SUPABASE_ANON_KEY);
}

async function loadExams(selectId) {
  state.exams = await fetch("data/exams.json").then((res) => res.json());
  const select = document.getElementById(selectId);
  select.innerHTML = state.exams.map((exam) => `<option value="${exam.id}">${exam.name}</option>`).join("");
  await loadExam(select.value);
}

async function loadExam(examId) {
  state.exam = state.exams.find((exam) => exam.id === examId);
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

function renderBar(rate) {
  return `<div class="bar"><span class="${rateClass(rate)}" style="width:${Math.max(0, Math.min(100, rate))}%"></span></div>`;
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

function submissionId(classId, studentId, examId) {
  return `${classId}-${studentId}-${examId}`;
}

async function submitStudentScores(payload) {
  const now = new Date().toISOString();
  const summary = calcSummary(payload.scores);
  const id = submissionId(payload.class_id, payload.student_id, payload.exam_id);

  const { error: studentError } = await state.client.from("students").upsert({
    class_id: payload.class_id,
    student_id: payload.student_id,
    name: payload.name,
    updated_at: now,
  });
  if (studentError) throw studentError;

  const { error: submissionError } = await state.client.from("submissions").upsert({
    id,
    class_id: payload.class_id,
    student_id: payload.student_id,
    exam_id: payload.exam_id,
    total_score: summary.total,
    total_max: state.exam.total,
    submitted_at: now,
  });
  if (submissionError) throw submissionError;

  const rows = state.exam.items.map((item) => ({
    submission_id: id,
    question_id: item.id,
    score: Number(payload.scores[item.id] || 0),
  }));
  const { error: scoreError } = await state.client.from("scores").upsert(rows);
  if (scoreError) throw scoreError;

  return {
    summary: {
      total_score: summary.total,
      total_max: state.exam.total,
      rate: summary.rate,
    },
    analysis: {
      knowledge: aggregate(state.exam.items, payload.scores, "knowledge"),
      competency: aggregate(state.exam.items, payload.scores, "competency"),
      level: aggregate(state.exam.items, payload.scores, "level"),
    },
  };
}

async function ensureTeacherSession() {
  const { data } = await state.client.auth.getSession();
  return data.session;
}

async function sendTeacherLogin(email) {
  const { error } = await state.client.auth.signInWithOtp({
    email,
    options: { emailRedirectTo: location.href },
  });
  if (error) throw error;
}

async function loadTeacherOverview(classId, examId) {
  const exam = state.exams.find((item) => item.id === examId);
  const { data: submissions, error: subError } = await state.client
    .from("submissions")
    .select("id,class_id,student_id,exam_id,total_score,total_max,submitted_at,students(name)")
    .eq("class_id", classId)
    .eq("exam_id", examId)
    .order("student_id", { ascending: true });
  if (subError) throw subError;

  const ids = submissions.map((item) => item.id);
  let scoreRows = [];
  if (ids.length) {
    const { data, error } = await state.client.from("scores").select("submission_id,question_id,score").in("submission_id", ids);
    if (error) throw error;
    scoreRows = data;
  }

  const scoreMaps = {};
  scoreRows.forEach((row) => {
    if (!scoreMaps[row.submission_id]) scoreMaps[row.submission_id] = {};
    scoreMaps[row.submission_id][row.question_id] = Number(row.score || 0);
  });

  const students = submissions.map((row) => ({
    class_id: row.class_id,
    student_id: row.student_id,
    name: row.students?.name || "",
    total_score: Number(row.total_score || 0),
    rate: row.total_max ? Number((row.total_score / row.total_max * 100).toFixed(1)) : 0,
    submitted_at: new Date(row.submitted_at).toLocaleString("zh-CN"),
  }));

  const count = students.length;
  const totals = students.map((item) => item.total_score);
  const overview = {
    count,
    average: count ? Number((totals.reduce((a, b) => a + b, 0) / count).toFixed(1)) : 0,
    highest: count ? Math.max(...totals).toFixed(1) : 0,
    lowest: count ? Math.min(...totals).toFixed(1) : 0,
    pass_rate: count ? Number((totals.filter((item) => item >= 60).length / count * 100).toFixed(1)) : 0,
    excellent_rate: count ? Number((totals.filter((item) => item >= 85).length / count * 100).toFixed(1)) : 0,
  };

  const itemRows = exam.items.map((item) => {
    const got = submissions.reduce((sum, sub) => sum + Number(scoreMaps[sub.id]?.[item.id] || 0), 0);
    const max = Number(item.max_score) * count;
    return {
      ...item,
      average: count ? Number((got / count).toFixed(1)) : 0,
      rate: max ? Number((got / max * 100).toFixed(1)) : 0,
    };
  }).sort((a, b) => a.rate - b.rate);

  function aggregateClass(field) {
    const buckets = {};
    exam.items.forEach((item) => {
      const key = item[field] || "未分类";
      if (!buckets[key]) buckets[key] = { name: key, count: 0, score: 0, max: 0 };
      buckets[key].count += 1;
      buckets[key].score += submissions.reduce((sum, sub) => sum + Number(scoreMaps[sub.id]?.[item.id] || 0), 0);
      buckets[key].max += Number(item.max_score) * count;
    });
    return Object.values(buckets).map((row) => ({
      ...row,
      score: Number(row.score.toFixed(1)),
      max: Number(row.max.toFixed(1)),
      rate: row.max ? Number((row.score / row.max * 100).toFixed(1)) : 0,
    })).sort((a, b) => a.rate - b.rate);
  }

  return {
    exam: { id: exam.id, name: exam.name, total: exam.total },
    class_id: classId,
    overview,
    students,
    items: itemRows,
    knowledge: aggregateClass("knowledge"),
    competency: aggregateClass("competency"),
    level: aggregateClass("level"),
  };
}
