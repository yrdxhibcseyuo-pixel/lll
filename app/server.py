from __future__ import annotations

import json
import os
import socket
import sqlite3
import urllib.parse
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "scores.db"
EXAMS_PATH = APP_DIR / "data" / "exams.json"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
TEACHER_PASSWORD = os.environ.get("TEACHER_PASSWORD", "").strip()


def load_exams():
    with EXAMS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


EXAMS = load_exams()
EXAM_MAP = {exam["id"]: exam for exam in EXAMS}


def connect():
    if DATABASE_URL:
        from psycopg.rows import dict_row
        import psycopg

        return psycopg.connect(DATABASE_URL, row_factory=dict_row)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def q(sql):
    if DATABASE_URL:
        return sql.replace("?", "%s")
    return sql


def row_get(row, key):
    return row[key]


def init_db():
    with connect() as conn:
        if DATABASE_URL:
            conn.execute(
                """
                create table if not exists students (
                  class_id text not null,
                  student_id text not null,
                  name text not null,
                  updated_at text not null,
                  primary key (class_id, student_id)
                )
                """
            )
            conn.execute(
                """
                create table if not exists submissions (
                  id serial primary key,
                  class_id text not null,
                  student_id text not null,
                  exam_id text not null,
                  total_score double precision not null,
                  total_max double precision not null,
                  submitted_at text not null,
                  unique (class_id, student_id, exam_id)
                )
                """
            )
            conn.execute(
                """
                create table if not exists scores (
                  submission_id integer not null references submissions(id) on delete cascade,
                  question_id text not null,
                  score double precision not null,
                  primary key (submission_id, question_id)
                )
                """
            )
        else:
            conn.executescript(
                """
                create table if not exists students (
                  class_id text not null,
                  student_id text not null,
                  name text not null,
                  updated_at text not null,
                  primary key (class_id, student_id)
                );

                create table if not exists submissions (
                  id integer primary key autoincrement,
                  class_id text not null,
                  student_id text not null,
                  exam_id text not null,
                  total_score real not null,
                  total_max real not null,
                  submitted_at text not null,
                  unique (class_id, student_id, exam_id)
                );

                create table if not exists scores (
                  submission_id integer not null,
                  question_id text not null,
                  score real not null,
                  primary key (submission_id, question_id),
                  foreign key (submission_id) references submissions(id) on delete cascade
                );
                """
            )


def get_lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())
    finally:
        sock.close()


def json_response(handler, data, status=200):
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def error_response(handler, message, status=400):
    json_response(handler, {"ok": False, "message": message}, status)


def teacher_authorized(handler):
    if not TEACHER_PASSWORD:
        return True
    return handler.headers.get("X-Teacher-Password", "") == TEACHER_PASSWORD


def read_body(handler):
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length == 0:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def get_query(path):
    parsed = urllib.parse.urlparse(path)
    return parsed.path, {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}


def score_summary(exam, scores):
    total_max = exam["total"]
    total_score = sum(float(scores.get(item["id"], 0) or 0) for item in exam["items"])
    rate = (total_score / total_max * 100) if total_max else 0
    return {
        "total_score": round(total_score, 1),
        "total_max": round(total_max, 1),
        "rate": round(rate, 1),
    }


def summarize_by(exam, scores, field):
    buckets = {}
    for item in exam["items"]:
        key = item.get(field) or "未分类"
        if key not in buckets:
            buckets[key] = {"name": key, "count": 0, "score": 0.0, "max": 0.0}
        buckets[key]["count"] += 1
        buckets[key]["score"] += float(scores.get(item["id"], 0) or 0)
        buckets[key]["max"] += float(item["max_score"])
    rows = []
    for item in buckets.values():
        item["score"] = round(item["score"], 1)
        item["max"] = round(item["max"], 1)
        item["rate"] = round(item["score"] / item["max"] * 100, 1) if item["max"] else 0
        rows.append(item)
    return sorted(rows, key=lambda x: x["rate"])


def get_submission(conn, class_id, student_id, exam_id):
    row = conn.execute(
        q("""
        select s.*, st.name
        from submissions s
        join students st on st.class_id = s.class_id and st.student_id = s.student_id
        where s.class_id = ? and s.student_id = ? and s.exam_id = ?
        """),
        (class_id, student_id, exam_id),
    ).fetchone()
    if not row:
        return None
    score_rows = conn.execute(
        q("select question_id, score from scores where submission_id = ?"),
        (row_get(row, "id"),),
    ).fetchall()
    return {
        "class_id": row_get(row, "class_id"),
        "student_id": row_get(row, "student_id"),
        "name": row_get(row, "name"),
        "exam_id": row_get(row, "exam_id"),
        "total_score": row_get(row, "total_score"),
        "total_max": row_get(row, "total_max"),
        "submitted_at": row_get(row, "submitted_at"),
        "scores": {row_get(r, "question_id"): row_get(r, "score") for r in score_rows},
    }


def teacher_overview(class_id, exam_id):
    exam = EXAM_MAP[exam_id]
    with connect() as conn:
        rows = conn.execute(
            q("""
            select s.*, st.name
            from submissions s
            join students st on st.class_id = s.class_id and st.student_id = s.student_id
            where s.class_id = ? and s.exam_id = ?
            order by cast(s.student_id as integer), s.student_id
            """),
            (class_id, exam_id),
        ).fetchall()
        students = []
        score_maps = []
        for row in rows:
            scores = {
                r["question_id"]: r["score"]
                for r in conn.execute(
                    q("select question_id, score from scores where submission_id = ?"),
                    (row_get(row, "id"),),
                ).fetchall()
            }
            score_maps.append(scores)
            students.append(
                {
                    "class_id": row_get(row, "class_id"),
                    "student_id": row_get(row, "student_id"),
                    "name": row_get(row, "name"),
                    "total_score": row_get(row, "total_score"),
                    "rate": round(row_get(row, "total_score") / row_get(row, "total_max") * 100, 1),
                    "submitted_at": row_get(row, "submitted_at"),
                }
            )

    count = len(students)
    totals = [s["total_score"] for s in students]
    overview = {
        "count": count,
        "average": round(sum(totals) / count, 1) if count else 0,
        "highest": round(max(totals), 1) if count else 0,
        "lowest": round(min(totals), 1) if count else 0,
        "pass_rate": round(sum(1 for x in totals if x >= 60) / count * 100, 1) if count else 0,
        "excellent_rate": round(sum(1 for x in totals if x >= 85) / count * 100, 1) if count else 0,
    }

    item_rows = []
    for item in exam["items"]:
        got = sum(float(scores.get(item["id"], 0) or 0) for scores in score_maps)
        max_score = float(item["max_score"]) * count
        item_rows.append(
            {
                **item,
                "average": round(got / count, 1) if count else 0,
                "rate": round(got / max_score * 100, 1) if max_score else 0,
            }
        )
    item_rows.sort(key=lambda x: x["rate"])

    def aggregate(field):
        buckets = {}
        for item in exam["items"]:
            key = item.get(field) or "未分类"
            if key not in buckets:
                buckets[key] = {"name": key, "count": 0, "score": 0.0, "max": 0.0}
            buckets[key]["count"] += 1
            buckets[key]["score"] += sum(float(scores.get(item["id"], 0) or 0) for scores in score_maps)
            buckets[key]["max"] += float(item["max_score"]) * count
        rows = []
        for row in buckets.values():
            row["score"] = round(row["score"], 1)
            row["max"] = round(row["max"], 1)
            row["rate"] = round(row["score"] / row["max"] * 100, 1) if row["max"] else 0
            rows.append(row)
        return sorted(rows, key=lambda x: x["rate"])

    return {
        "exam": {"id": exam["id"], "name": exam["name"], "total": exam["total"]},
        "class_id": class_id,
        "overview": overview,
        "students": students,
        "items": item_rows,
        "knowledge": aggregate("knowledge"),
        "competency": aggregate("competency"),
        "level": aggregate("level"),
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(APP_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path, query = get_query(self.path)
        if path == "/":
            self.path = "/student.html"
            return super().do_GET()
        if path == "/api/exams":
            return json_response(
                self,
                [{"id": e["id"], "name": e["name"], "total": e["total"], "count": len(e["items"])} for e in EXAMS],
            )
        if path.startswith("/api/exams/"):
            exam_id = path.rsplit("/", 1)[-1]
            exam = EXAM_MAP.get(exam_id)
            if not exam:
                return error_response(self, "没有找到这份练习", 404)
            return json_response(self, exam)
        if path == "/api/student":
            class_id = query.get("class_id", "")
            student_id = query.get("student_id", "")
            exam_id = query.get("exam_id", "")
            if exam_id not in EXAM_MAP:
                return error_response(self, "练习参数不正确")
            with connect() as conn:
                data = get_submission(conn, class_id, student_id, exam_id)
            return json_response(self, {"ok": True, "submission": data})
        if path == "/api/teacher/overview":
            if not teacher_authorized(self):
                return error_response(self, "教师密码不正确", 401)
            class_id = query.get("class_id", "")
            exam_id = query.get("exam_id", "")
            if not class_id or exam_id not in EXAM_MAP:
                return error_response(self, "请选择班级和练习")
            return json_response(self, {"ok": True, "data": teacher_overview(class_id, exam_id)})
        return super().do_GET()

    def do_POST(self):
        path, _ = get_query(self.path)
        if path != "/api/submissions":
            return error_response(self, "未知接口", 404)

        data = read_body(self)
        class_id = str(data.get("class_id", "")).strip().zfill(2)
        student_id = str(data.get("student_id", "")).strip().zfill(2)
        name = str(data.get("name", "")).strip()
        exam_id = str(data.get("exam_id", "")).strip()
        raw_scores = data.get("scores", {})
        if not class_id or not student_id or not name:
            return error_response(self, "请填写班级、学号和姓名")
        if exam_id not in EXAM_MAP:
            return error_response(self, "请选择正确的练习")

        exam = EXAM_MAP[exam_id]
        scores = {}
        for item in exam["items"]:
            value = raw_scores.get(item["id"], 0)
            try:
                score = float(value)
            except (TypeError, ValueError):
                score = 0.0
            score = max(0.0, min(score, float(item["max_score"])))
            scores[item["id"]] = round(score, 1)

        summary = score_summary(exam, scores)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with connect() as conn:
            conn.execute(
                q("""
                insert into students (class_id, student_id, name, updated_at)
                values (?, ?, ?, ?)
                on conflict(class_id, student_id) do update set
                  name = excluded.name,
                  updated_at = excluded.updated_at
                """),
                (class_id, student_id, name, now),
            )
            conn.execute(
                q("""
                insert into submissions (class_id, student_id, exam_id, total_score, total_max, submitted_at)
                values (?, ?, ?, ?, ?, ?)
                on conflict(class_id, student_id, exam_id) do update set
                  total_score = excluded.total_score,
                  total_max = excluded.total_max,
                  submitted_at = excluded.submitted_at
                """),
                (class_id, student_id, exam_id, summary["total_score"], summary["total_max"], now),
            )
            row = conn.execute(
                q("select id from submissions where class_id = ? and student_id = ? and exam_id = ?"),
                (class_id, student_id, exam_id),
            ).fetchone()
            submission_id = row_get(row, "id")
            conn.execute(q("delete from scores where submission_id = ?"), (submission_id,))
            conn.executemany(
                q("insert into scores (submission_id, question_id, score) values (?, ?, ?)"),
                [(submission_id, qid, score) for qid, score in scores.items()],
            )

        return json_response(
            self,
            {
                "ok": True,
                "message": "提交成功",
                "summary": summary,
                "analysis": {
                    "knowledge": summarize_by(exam, scores, "knowledge"),
                    "competency": summarize_by(exam, scores, "competency"),
                    "level": summarize_by(exam, scores, "level"),
                },
            },
        )


if __name__ == "__main__":
    init_db()
    host_ip = get_lan_ip()
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("本机学生端: http://127.0.0.1:%s/student.html" % port)
    print("本机教师端: http://127.0.0.1:%s/teacher.html" % port)
    print("局域网学生端: http://%s:%s/student.html" % (host_ip, port))
    print("局域网教师端: http://%s:%s/teacher.html" % (host_ip, port))
    server.serve_forever()
