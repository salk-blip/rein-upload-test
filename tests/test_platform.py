import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.app import create_app
from server.seed import EXERCISES
from server.services import ExternalError, answer_question, evaluate, generate_hint, judge0_run
from server.runner import run_sample

CORRECT = "nums = list(map(int, input().split()))\ncount = 0\nfor x in nums:\n    if x > 0:\n        count += 1\nprint(count)"
OFFLINE = {"model_url": "", "model": "", "model_key": "", "judge_url": "", "judge_token": "", "judge_language": "71"}


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.mock_config = patch.dict("os.environ", {"DEMO_ACCOUNTS": "1", "LLM_BASE_URL": "", "JUDGE0_BASE_URL": ""})
        cls.mock_config.start()
        cls.client = TestClient(create_app(Path(cls.temp.name) / "test.sqlite3"))
        cls.client.__enter__()
        cls.student = cls.login("student")
        cls.teacher = cls.login("teacher")

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.mock_config.stop()
        cls.temp.cleanup()

    @classmethod
    def login(cls, name):
        response = cls.client.post("/api/login", json={"username": name, "password": "demo1234"})
        if response.status_code != 200:
            raise RuntimeError(response.text)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def test_assignment_feedback_and_retry(self):
        items = self.client.get("/api/exercises", headers=self.student).json()
        exercise = items[0]
        self.assertTrue(all(case["public"] for case in exercise["cases"]))
        self.assertNotIn("hints", exercise)
        payload = {"exercise_id": exercise["id"], "code": exercise["starter"]}
        result = self.client.post("/api/submissions", headers=self.student, json=payload)
        self.assertEqual(result.status_code, 201)
        failed = result.json()
        self.assertEqual(failed["result"]["status"], "wrong_answer")
        self.assertEqual(failed["result"]["failure"]["input"], "-2 1")
        self.assertEqual(len(failed["result"]["public"]), 2)
        prefix = f"/api/submissions/{failed['id']}"
        self.assertEqual(self.client.post(prefix + "/hints/2", headers=self.student).status_code, 409)
        for level in (1, 2, 3):
            response = self.client.post(prefix + f"/hints/{level}", headers=self.student)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["level"], level)
        detail = self.client.get(prefix, headers=self.student).json()
        self.assertEqual(len(detail["hints"]), 3)
        self.assertEqual(self.client.post(prefix + "/hints/1", headers=self.student).json(), detail["hints"][0])
        payload["code"] = CORRECT
        accepted = self.client.post("/api/submissions", headers=self.student, json=payload).json()
        self.assertEqual(accepted["result"]["status"], "accepted")
        progress = self.client.get("/api/progress", headers=self.student).json()
        self.assertIn(exercise["id"], progress["solved"])
        self.assertEqual(self.client.get(prefix, headers=self.teacher).status_code, 403)
        teacher_rows = self.client.get("/api/teacher/submissions", headers=self.teacher).json()
        self.assertTrue(any(row["id"] == accepted["id"] for row in teacher_rows))

    def test_knowledge_base_and_authorization(self):
        self.assertEqual(self.client.get("/api/exercises").status_code, 401)
        form = {"title": "排序讲义", "section": "第 1 节 · 选择排序", "topic": "排序",
                "content": "选择排序每一轮选择剩余区间内最小的元素，再交换到当前区间首位。"}
        self.assertEqual(self.client.post("/api/teacher/lessons", json=form, headers=self.student).status_code, 403)
        response = self.client.post("/api/teacher/lessons", json=form, headers=self.teacher)
        self.assertEqual(response.status_code, 201)
        course = self.client.post("/api/ask", json={"question": "range(n) 为什么不包含 n？"}, headers=self.student).json()
        self.assertIn("循环边界", course["citations"][0]["section"])
        custom = self.client.post("/api/ask", json={"question": "选择排序每一轮交换什么元素？"}, headers=self.student).json()
        self.assertEqual(custom["citations"][0]["id"], response.json()["id"])
        outside = self.client.post("/api/ask", json={"question": "宇宙微波背景辐射的温度"}, headers=self.student).json()
        self.assertEqual(outside["source"], "no_evidence")
        self.assertEqual(outside["citations"], [])

    def test_teacher_problem_edit(self):
        item = self.client.get("/api/exercises", headers=self.teacher).json()[1]
        self.assertTrue(any(not case["public"] for case in item["cases"]))
        self.assertEqual(len(item["hints"]), 3)
        item["statement"] += " 请逐项累计。"
        route = f"/api/teacher/exercises/{item['id']}"
        invalid = {**item, "cases": [dict(case, public=True) for case in item["cases"]]}
        self.assertEqual(self.client.put(route, headers=self.teacher, json=invalid).status_code, 422)
        response = self.client.put(route, headers=self.teacher, json=item)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["statement"], item["statement"])

    def test_published_assignment_deadline_snapshots_and_progress(self):
        exercises = self.client.get("/api/exercises", headers=self.teacher).json()
        problem = exercises[0]
        original = problem["statement"]
        due = datetime.now(timezone.utc) + timedelta(hours=1)
        form = {"title": "循环作业", "instructions": "检查边界", "due_at": due.isoformat(),
                "exercise_ids": [problem["id"], exercises[1]["id"]]}
        self.assertEqual(self.client.post("/api/assignments", headers=self.student, json=form).status_code, 403)
        publication = self.client.post("/api/assignments", headers=self.teacher, json=form)
        self.assertEqual(publication.status_code, 201, publication.text)
        assignment_id = publication.json()["id"]
        path = f"/api/assignments/{assignment_id}"
        plain_submission = {"exercise_id": problem["id"], "code": CORRECT}
        practice = self.client.post("/api/submissions", headers=self.student, json=plain_submission).json()
        self.assertIsNone(practice["assignment_id"])
        self.assertEqual(self.client.get(path, headers=self.student).json()["progress"], {})

        edit_url = f"/api/teacher/exercises/{problem['id']}"
        changed = {**problem, "statement": "教师后来修改了题库。"}
        changed["cases"] = [{**case, "expected": "unexpected"} for case in problem["cases"]]
        self.assertEqual(self.client.put(edit_url, headers=self.teacher, json=changed).status_code, 200)
        try:
            detail = self.client.get(path, headers=self.student).json()
            self.assertEqual(detail["problems"][0]["statement"], original)
            self.assertNotIn("hints", detail["problems"][0])
            self.assertTrue(all(case["public"] for case in detail["problems"][0]["cases"]))
            self.assertNotIn("students", detail)

            formal = {**plain_submission, "assignment_id": assignment_id}
            inappropriate = {**formal, "exercise_id": exercises[2]["id"]}
            self.assertEqual(self.client.post("/api/submissions", headers=self.student, json=inappropriate).status_code, 404)
            accepted = self.client.post("/api/submissions", headers=self.student, json=formal).json()
            self.assertEqual(accepted["assignment_id"], assignment_id)
            self.assertEqual(accepted["result"]["status"], "accepted")
            wrong = {**formal, "code": problem["starter"]}
            attempt = self.client.post("/api/submissions", headers=self.student, json=wrong).json()
            detail = self.client.get(path, headers=self.student).json()
            progress = detail["progress"][str(problem["id"])]
            self.assertTrue(progress["accepted"])
            self.assertEqual(progress["last_submission_id"], attempt["id"])
            self.assertEqual(progress["last_status"], "wrong_answer")
            students = self.client.get(path, headers=self.teacher).json()["students"]
            self.assertEqual((students[0]["attempted"], students[0]["accepted"], students[0]["submissions"]), (1, 1, 2))

            with patch("server.app.time.time", return_value=time.time() + 2 * 3600):
                self.assertEqual(self.client.post("/api/submissions", headers=self.student, json=formal).status_code, 409)
                self.assertTrue(self.client.get(path, headers=self.student).json()["closed"])
                new_due = {"due_at": (due + timedelta(hours=2)).isoformat()}
                self.assertEqual(self.client.put(path + "/deadline", headers=self.student, json=new_due).status_code, 403)
                self.assertEqual(self.client.put(path + "/deadline", headers=self.teacher, json=new_due).status_code, 200)
                self.assertEqual(self.client.post("/api/submissions", headers=self.student, json=formal).status_code, 201)
        finally:
            self.client.put(edit_url, headers=self.teacher, json=problem)

    def test_logout(self):
        auth = self.login("student")
        self.assertEqual(self.client.post("/api/logout", headers=auth).status_code, 204)
        self.assertEqual(self.client.get("/api/me", headers=auth).status_code, 401)

    def test_extended_offline_interpreter(self):
        programs = [
            ("def f(n):\n    if n < 2: return 1\n    return n * f(n-1)\nprint(f(5))", "120"),
            ("for i, c in enumerate('abcd'):\n    if i == 0: continue\n    if c == 'c': break\n    print(c)", "b"),
            ("words = [w.lower() for w in 'Hi,A,TO'.split(',') if len(w) > 1]\nwords.append('x')\nwords.reverse()\nprint('-'.join(words))", "x-to-hi"),
            ("counts = {}\nfor a, b in zip('aba', 'xxx'):\n    counts[a] = counts.get(a, 0) + 1\nfor key, value in counts.items():\n    print(f'{key}:{value / 2:.1f}')", "a:1.0\nb:0.5"),
            ("print(len(set('aba')), round(float('2.6')), chr(ord('q')), bool(dict()))", "2 3 q False"),
        ]
        for source, expected in programs:
            with self.subTest(source=source):
                self.assertEqual(run_sample(source, ""), ("ok", expected))
        self.assertEqual(run_sample("def f(): return f()\nf()", "")[0], "time_limit")
        self.assertEqual(run_sample("a = []\na.append(a)", "")[0], "unsupported")
        self.assertEqual(run_sample("print('x' * 1025)", "")[0], "time_limit")
        self.assertEqual(run_sample("print({}['missing'])", "")[0], "runtime_error")

    def test_offline_interpreter(self):
        range_solution = "a, b = map(int, input().split())\nprint(sum(range(a, b + 1)))"
        palindrome = 's = input()\nprint("YES" if s == s[::-1] else "NO")'
        second = 'nums = list(map(int, input().split()))\nbig = max(nums)\nsecond = None\nfor x in nums:\n    if x < big and (second is None or x > second):\n        second = x\nprint("NONE" if second is None else second)'
        for exercise, code in zip(EXERCISES, (CORRECT, range_solution, palindrome, second)):
            self.assertEqual(evaluate(code, exercise["cases"], OFFLINE)["status"], "accepted", exercise["title"])
        self.assertEqual(run_sample("if True\n    print(1)", "")[0], "syntax_error")
        self.assertEqual(run_sample("print(1 // 0)", "")[0], "runtime_error")
        self.assertEqual(run_sample("while True:\n    pass", "")[0], "time_limit")
        self.assertEqual(run_sample("def f():\n    pass\nprint(f())", ""), ("ok", "None"))

    def test_model_and_judge_contracts(self):
        config = {**OFFLINE, "model_url": "https://model.example/v1", "model": "configured",
                  "model_key": "dummy", "judge_url": "https://judge.example"}
        result = evaluate(EXERCISES[0]["starter"], EXERCISES[0]["cases"], OFFLINE)
        with patch("server.services.model_answer", return_value={"text": "记录循环访问的下标。"}):
            hint = generate_hint(EXERCISES[0], EXERCISES[0]["starter"], result, 1, config)
        self.assertEqual(hint["source"], "llm")
        with patch("server.services.model_answer", side_effect=ExternalError):
            hint = generate_hint(EXERCISES[0], EXERCISES[0]["starter"], result, 1, config)
        self.assertEqual(hint["source"], "service_fallback")
        with patch("server.services.request_json", side_effect=[{"token": "abc"}, {"status": {"id": 3}, "stdout": "7\n"}]) as api:
            self.assertEqual(judge0_run("print(7)", "", config), ("ok", "7\n"))
        first = api.call_args_list[0]
        self.assertFalse(first.args[1]["enable_network"])


if __name__ == "__main__":
    unittest.main()
