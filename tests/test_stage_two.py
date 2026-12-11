import codecs
import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.app import create_app
from server.db import initialize, make_engine
from server.services import ExternalError, llm_hint


class StageTwoTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"
        self.enterContext(patch.dict("os.environ", {"DEMO_ACCOUNTS": "1", "LLM_BASE_URL": "", "JUDGE0_BASE_URL": ""}))
        self.client = self.enterContext(TestClient(create_app(self.path)))
        self.teacher = self.login("teacher")
        self.student = self.login("student")

    def login(self, username, password="demo1234"):
        response = self.client.post("/api/login", json={"username": username, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def create_user(self, username, role="student", name="测试用户"):
        return self.client.post("/api/teacher/users", headers=self.teacher, json={
            "username": username, "name": name, "password": "demo1234", "role": role,
        })

    def test_qa_history_follow_up_ownership_and_removal(self):
        first = self.client.post("/api/ask", headers=self.student, json={"question": "range(n) 为什么不包含 n？"})
        self.assertEqual(first.status_code, 200, first.text)
        first = first.json()
        session_id = first["session_id"]
        self.assertTrue(first["citations"])
        target = f"/api/qa/sessions/{session_id}"
        self.assertEqual(self.client.get(target, headers=self.teacher).status_code, 404)
        self.assertEqual(self.client.delete(target, headers=self.teacher).status_code, 404)
        self.assertEqual(self.client.post("/api/ask", headers=self.teacher, json={
            "question": "为什么？", "session_id": session_id,
        }).status_code, 404)
        reply = self.client.post("/api/ask", headers=self.student, json={"question": "为什么？", "session_id": session_id})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["citations"][0]["id"], first["citations"][0]["id"])
        listing = self.client.get("/api/qa/sessions", headers=self.student).json()
        self.assertEqual([(row["id"], row["message_count"]) for row in listing], [(session_id, 4)])
        with TestClient(create_app(self.path)) as restarted:
            messages = restarted.get(target, headers=self.student).json()["messages"]
        self.assertEqual([row["role"] for row in messages], ["user", "assistant"] * 2)
        self.assertEqual(messages[-1]["id"], reply.json()["message_id"])
        self.assertEqual(self.client.delete(target, headers=self.student).status_code, 204)
        self.assertEqual(self.client.get(target, headers=self.student).status_code, 404)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM qa_messages").fetchone()[0], 0)

    def test_feedback_counts_error_line_and_teacher_filter(self):
        exercise = self.client.get("/api/exercises", headers=self.student).json()[0]
        response = self.client.post("/api/submissions", headers=self.student,
                                    json={"exercise_id": exercise["id"], "code": "x = 1\nprint(missing)"})
        self.assertEqual(response.status_code, 201)
        item = response.json()
        result = item["result"]
        self.assertEqual([result[key] for key in ("public_passed", "public_total", "hidden_passed", "hidden_total", "error_line")],
                         [0, 2, 0, 3, 2])
        route = f"/api/submissions/{item['id']}"
        vote = route + "/hints/1/feedback"
        self.assertEqual(self.client.post(vote, headers=self.student, json={"helpful": True}).status_code, 404)
        self.assertEqual(self.client.post(route + "/hints/1", headers=self.student).status_code, 200)
        self.assertIsNone(self.client.get(route, headers=self.student).json()["hints"][0]["helpful"])
        self.assertEqual(self.create_user("another").status_code, 201)
        other = self.login("another")
        self.assertEqual(self.client.post(vote, headers=other, json={"helpful": True}).status_code, 404)
        self.assertEqual(self.client.post(vote, headers=self.student, json={"helpful": "false"}).status_code, 422)
        for helpful in (True, False):
            response = self.client.post(vote, headers=self.student, json={"helpful": helpful})
            self.assertEqual(response.json(), {"level": 1, "helpful": helpful})
        self.assertIs(self.client.get(route, headers=self.student).json()["hints"][0]["helpful"], False)
        rows = self.client.get("/api/teacher/submissions", headers=self.teacher,
                               params={"exercise_id": exercise["id"], "status": "runtime_error"}).json()
        self.assertEqual([row["id"] for row in rows], [item["id"]])
        self.assertIs(rows[0]["hints"][0]["helpful"], False)
        self.assertIsNone(rows[0]["assignment_title"])
        self.assertEqual(self.client.get("/api/teacher/submissions", headers=self.teacher,
                                         params={"status": "accepted"}).json(), [])
        self.assertEqual(self.client.get("/api/teacher/analytics", headers=self.student).status_code, 403)
        stats = self.client.get("/api/teacher/analytics", headers=self.teacher).json()
        self.assertEqual(stats["summary"]["submissions"], 1)
        self.assertEqual(stats["hint_levels"][0], {"level": 1, "count": 1, "rating_count": 1, "helpful_rate": 0.0})
        self.assertEqual(stats["exercise_stats"][0]["average_attempts"], 1.0)
        self.assertEqual(len(stats["daily_submissions"]), 7)
        self.assertEqual(stats["daily_submissions"][-1]["total"], 1)

    def test_deletion_preserves_assignment_and_exports_csv(self):
        exercise = self.client.get("/api/exercises", headers=self.student).json()[0]
        due = datetime.now(timezone.utc) + timedelta(hours=1)
        form = {"title": "快照导出验证", "due_at": due.isoformat(), "exercise_ids": [exercise["id"]]}
        published = self.client.post("/api/assignments", headers=self.teacher, json=form)
        self.assertEqual(published.status_code, 201)
        assignment_id = published.json()["id"]
        remove = f"/api/teacher/exercises/{exercise['id']}"
        self.assertEqual(self.client.delete(remove, headers=self.student).status_code, 403)
        self.assertEqual(self.client.delete(remove, headers=self.teacher).status_code, 204)
        self.assertEqual(self.client.delete(remove, headers=self.teacher).status_code, 404)
        self.assertEqual(self.client.post("/api/assignments", headers=self.teacher, json=form).status_code, 404)
        payload = {"exercise_id": exercise["id"], "code": exercise["starter"]}
        self.assertEqual(self.client.post("/api/submissions", headers=self.student, json=payload).status_code, 404)
        result = self.client.post("/api/submissions", headers=self.student, json={**payload, "assignment_id": assignment_id})
        self.assertEqual(result.status_code, 201, result.text)
        rows = self.client.get("/api/teacher/submissions", headers=self.teacher,
                               params={"assignment_id": assignment_id}).json()
        self.assertEqual([(row["id"], row["assignment_title"]) for row in rows], [(result.json()["id"], form["title"])])
        routes = f"/api/assignments/{assignment_id}"
        snapshot = self.client.get(routes, headers=self.student).json()["problems"][0]
        self.assertEqual(snapshot["statement"], exercise["statement"])
        self.assertEqual(self.create_user("teacher2", "teacher").status_code, 201)
        self.assertEqual(self.create_user("formula", name="=1+1").status_code, 201)
        export = routes + "/export"
        self.assertEqual(self.client.get(export, headers=self.student).status_code, 403)
        self.assertEqual(self.client.get(export, headers=self.login("teacher2")).status_code, 404)
        content = self.client.get(export, headers=self.teacher)
        self.assertTrue(content.content.startswith(codecs.BOM_UTF8))
        self.assertEqual(content.headers["content-type"], "text/csv; charset=utf-8")
        records = {row["username"]: row for row in csv.DictReader(io.StringIO(content.content.decode("utf-8-sig")))}
        self.assertEqual(records["student"]["submissions"], "1")
        self.assertEqual(records["formula"]["name"], "'=1+1")
        lesson = self.client.get("/api/lessons", headers=self.student).json()[-1]
        lesson_route = f"/api/teacher/lessons/{lesson['id']}"
        self.assertEqual(self.client.delete(lesson_route, headers=self.student).status_code, 403)
        self.assertEqual(self.client.delete(lesson_route, headers=self.teacher).status_code, 204)
        with TestClient(create_app(self.path)) as restarted:
            for route, item in (("/api/exercises", exercise), ("/api/lessons", lesson)):
                self.assertNotIn(item["id"], [row["id"] for row in restarted.get(route, headers=self.student).json()])

    def test_user_listing_disable_reenable_and_reset(self):
        self.assertEqual(self.client.get("/api/teacher/users", headers=self.student).status_code, 403)
        user = self.create_user("account")
        self.assertEqual(user.status_code, 201, user.text)
        item = user.json()
        self.assertNotIn("password", item)
        self.assertEqual(self.create_user("account").status_code, 409)
        route = f"/api/teacher/users/{item['id']}"
        headers = self.login("account")
        response = self.client.patch(route, headers=self.teacher, json={"active": False})
        self.assertIs(response.json()["active"], False)
        self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 401)
        login = {"username": "account", "password": "demo1234"}
        self.assertEqual(self.client.post("/api/login", json=login).status_code, 401)
        self.assertEqual(self.client.patch(route, headers=self.teacher, json={"active": True}).status_code, 200)
        current = self.login("account")
        self.assertEqual(self.client.patch(route, headers=self.teacher, json={"password": "changed123"}).status_code, 200)
        self.assertEqual(self.client.get("/api/me", headers=current).status_code, 401)
        self.assertEqual(self.client.post("/api/login", json=login).status_code, 401)
        self.login("account", "changed123")
        listing = self.client.get("/api/teacher/users", headers=self.teacher).json()
        self.assertTrue(any(row["id"] == item["id"] and row["active"] for row in listing))
        teacher = next(row for row in listing if row["username"] == "teacher")
        self.assertEqual(self.client.patch(f"/api/teacher/users/{teacher['id']}", headers=self.teacher,
                                           json={"active": False}).status_code, 409)

    def test_existing_database_columns_and_records_survive_upgrade(self):
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("ALTER TABLE users DROP COLUMN active")
            connection.execute("ALTER TABLE exercises DROP COLUMN archived")
            connection.execute("ALTER TABLE lessons DROP COLUMN archived")
            connection.commit()
        engine = make_engine(self.path)
        try:
            initialize(engine)
            initialize(engine)
        finally:
            engine.dispose()
        self.assertEqual(self.client.get("/api/me", headers=self.student).status_code, 200)
        self.assertEqual(len(self.client.get("/api/exercises", headers=self.student).json()), 11)
        self.assertEqual(len(self.client.get("/api/lessons", headers=self.student).json()), 13)

    def test_model_hint_rejects_multiline_solution_without_fences(self):
        problem = {key: "demo" for key in ("title", "statement", "input_spec", "output_spec")}
        with patch("server.services.model_answer", return_value={"text": "for n in nums:\n    print(n)"}):
            with self.assertRaises(ExternalError):
                llm_hint(problem, "pass", 1, {})
