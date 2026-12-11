import secrets
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, model_validator
from sqlalchemy import delete, desc, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .assignments import assignments_router, exercise_data, submission_problem
from .config import ROOT, settings
from .db import (
    Assignment, AssignmentAttempt, Exercise, Hint, HintFeedback, Lesson, Login, Submission, User,
    demo_enabled, digest, initialize, make_engine, verify_password,
)
from .qa import qa_router
from .teacher import teacher_router
from .services import evaluate, generate_hint, lesson_data, model_ready


class LoginForm(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class SubmissionForm(BaseModel):
    exercise_id: int
    code: str = Field(min_length=1, max_length=8000)
    assignment_id: int | None = Field(default=None, gt=0)


class HintFeedbackForm(BaseModel):
    helpful: StrictBool


class LessonForm(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    section: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=24)
    content: str = Field(min_length=10, max_length=6000)


class CaseForm(BaseModel):
    input: str = Field(max_length=500)
    expected: str = Field(max_length=500)
    public: bool = False


class ExerciseForm(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=24)
    difficulty: str = Field(min_length=1, max_length=12)
    statement: str = Field(min_length=1, max_length=2000)
    input_spec: str = Field(min_length=1, max_length=500)
    output_spec: str = Field(min_length=1, max_length=500)
    starter: str = Field(default="", max_length=8000)
    cases: list[CaseForm] = Field(min_length=2, max_length=8)
    hints: list[str] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def check_cases(self):
        if not any(case.public for case in self.cases) or all(case.public for case in self.cases):
            raise ValueError("至少需要一个公开和一个隐藏测试用例。")
        if any(not hint.strip() or len(hint) > 500 for hint in self.hints):
            raise ValueError("请填写三个不超过 500 字的离线提示。")
        return self


def user_data(user):
    return {"id": user.id, "username": user.username, "name": user.name, "role": user.role}


def hint_data(hint):
    return {key: getattr(hint, key) for key in ("level", "text", "source", "model", "prompt_version")}


def submission_hints(db, submissions):
    grouped = {}
    rows = db.execute(select(Hint, HintFeedback.helpful).outerjoin(HintFeedback)
                      .where(Hint.submission_id.in_(submissions)).order_by(Hint.level))
    for hint, helpful in rows:
        grouped.setdefault(hint.submission_id, []).append({**hint_data(hint), "helpful": helpful})
    return grouped


def submission_data(item, include_code=False):
    data = {"id": item.id, "exercise_id": item.exercise_id, "title": item.result["exercise"]["title"],
            "result": item.result["evaluation"], "created": item.created,
            "assignment_id": item.assignment_attempt.assignment_id if item.assignment_attempt else None}
    if include_code:
        data["code"] = item.code
    return data


def create_app(db_file=None):
    engine = make_engine(db_file)

    @asynccontextmanager
    async def lifespan(_):
        initialize(engine)
        try:
            yield
        finally:
            engine.dispose()

    api = FastAPI(title="程答 · 程序设计课程平台 API", version="1.0.0", lifespan=lifespan)

    def database():
        with Session(engine) as db:
            yield db

    def identity(authorization: str = Header(default=""), db: Session = Depends(database)):
        prefix, _, token = authorization.partition(" ")
        if prefix.lower() != "bearer" or not token or len(token) > 128:
            raise HTTPException(401, "请先登录。")
        login = db.get(Login, digest(token))
        if login is None or login.expires < time.time():
            raise HTTPException(401, "登录已失效，请重新登录。")
        user = db.get(User, login.user_id)
        if user is None or not user.active or (user.username in ("student", "teacher") and not demo_enabled()):
            raise HTTPException(401, "账号不可用。")
        return user

    def teacher(user: User = Depends(identity)):
        if user.role != "teacher":
            raise HTTPException(403, "需要教师账号。")
        return user

    def student(user: User = Depends(identity)):
        if user.role != "student":
            raise HTTPException(403, "需要学生账号。")
        return user

    api.include_router(assignments_router(database, identity, teacher))
    api.include_router(qa_router(database, identity))
    api.include_router(teacher_router(database, teacher))

    def own_submission(submission_id, user, db):
        record = db.get(Submission, submission_id)
        if record is None or record.user_id != user.id:
            raise HTTPException(404, "没有找到这次提交。")
        return record

    @api.get("/api/status")
    def status():
        config = settings()
        return {"demo_accounts": demo_enabled(), "model_enabled": model_ready(config),
                "judge": "judge0" if config["judge_url"] else "offline"}

    @api.post("/api/login")
    def login(form: LoginForm, db: Session = Depends(database)):
        user = db.scalar(select(User).where(User.username == form.username.strip()))
        if user is None or not user.active or (user.username in ("student", "teacher") and not demo_enabled()) or not verify_password(form.password, user.password):
            raise HTTPException(401, "用户名或密码不正确。")
        authenticated_id, authenticated_password = user.id, user.password
        token = secrets.token_urlsafe(32)
        db.execute(delete(Login).where(Login.expires < time.time()))
        still_valid = db.scalar(select(User.id).where(
            User.id == authenticated_id, User.active.is_(True), User.password == authenticated_password,
        ))
        if still_valid is None:
            raise HTTPException(401, "账号状态已变更，请重新登录。")
        db.add(Login(digest=digest(token), user_id=user.id, expires=time.time() + 8 * 60 * 60))
        db.commit()
        return {"token": token, "user": user_data(user)}

    @api.post("/api/logout", status_code=204, response_class=Response)
    def logout(authorization: str = Header(default=""), user: User = Depends(identity), db: Session = Depends(database)):
        db.execute(delete(Login).where(Login.digest == digest(authorization.split(" ", 1)[1])))
        db.commit()
        return Response(status_code=204)

    @api.get("/api/me")
    def me(user: User = Depends(identity)):
        return user_data(user)

    @api.get("/api/exercises")
    def exercises(user: User = Depends(identity), db: Session = Depends(database)):
        return [exercise_data(item, user.role == "teacher")
                for item in db.scalars(select(Exercise).where(Exercise.archived.is_(False)).order_by(Exercise.id))]

    @api.get("/api/lessons")
    def lessons(user: User = Depends(identity), db: Session = Depends(database)):
        return [lesson_data(item) for item in db.scalars(select(Lesson).where(Lesson.archived.is_(False)).order_by(Lesson.id))]

    @api.get("/api/submissions")
    def submissions(user: User = Depends(student), db: Session = Depends(database)):
        rows = db.scalars(select(Submission).where(Submission.user_id == user.id)
                          .order_by(desc(Submission.id)).limit(80))
        return [submission_data(item) for item in rows]

    @api.get("/api/progress")
    def progress(user: User = Depends(student), db: Session = Depends(database)):
        ids = db.scalars(select(Submission.exercise_id).where(
            Submission.user_id == user.id,
            Submission.result["evaluation"]["status"].as_string() == "accepted",
        ).distinct())
        return {"solved": list(ids)}

    @api.get("/api/submissions/{submission_id}")
    def submission(submission_id: int, user: User = Depends(student), db: Session = Depends(database)):
        item = own_submission(submission_id, user, db)
        return {**submission_data(item, True), "hints": submission_hints(db, [item.id]).get(item.id, [])}

    @api.post("/api/submissions", status_code=201)
    def submit(form: SubmissionForm, user: User = Depends(student), db: Session = Depends(database)):
        submitted_at = time.time()
        if not form.code.strip() or "\x00" in form.code:
            raise HTTPException(422, "请输入有效的程序代码。")
        if form.assignment_id is not None:
            snapshot = dict(submission_problem(db, form.assignment_id, form.exercise_id, submitted_at))
        else:
            exercise = db.get(Exercise, form.exercise_id)
            if exercise is None or exercise.archived:
                raise HTTPException(404, "没有找到这道题。")
            snapshot = exercise_data(exercise, True)
        user_id = user.id
        cases = snapshot.pop("cases")
        db.rollback()
        result = evaluate(form.code, cases)
        record = Submission(exercise_id=form.exercise_id, user_id=user_id, code=form.code, created=submitted_at,
                            result={"evaluation": result, "exercise": snapshot})
        if form.assignment_id is not None:
            record.assignment_attempt = AssignmentAttempt(assignment_id=form.assignment_id)
        db.add(record)
        db.commit()
        return {**submission_data(record, True), "hints": []}

    @api.post("/api/submissions/{submission_id}/hints/{level}")
    def reveal_hint(submission_id: int, level: int, user: User = Depends(student), db: Session = Depends(database)):
        item = own_submission(submission_id, user, db)
        if level not in (1, 2, 3):
            raise HTTPException(404, "提示层级不存在。")
        if item.result["evaluation"]["status"] in ("accepted", "service_error", "unsupported"):
            raise HTTPException(409, "这次评测状态暂不支持调试提示。")
        existing = {hint.level: hint for hint in db.scalars(select(Hint).where(Hint.submission_id == item.id))}
        if level in existing:
            helpful = db.scalar(select(HintFeedback.helpful).where(
                HintFeedback.hint_id == existing[level].id, HintFeedback.user_id == user.id,
            ))
            return {**hint_data(existing[level]), "helpful": helpful}
        if level > 1 and level - 1 not in existing:
            raise HTTPException(409, "请先查看上一层提示。")
        data, code = item.result, item.code
        db.rollback()
        result = generate_hint(data["exercise"], code, data["evaluation"], level)
        hint = Hint(submission_id=submission_id, level=level, **result)
        db.add(hint)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            hint = db.scalar(select(Hint).where(Hint.submission_id == submission_id, Hint.level == level))
            if hint is None:
                raise
        return {**hint_data(hint), "helpful": None}

    @api.post("/api/submissions/{submission_id}/hints/{level}/feedback")
    def rate_hint(submission_id: int, level: int, form: HintFeedbackForm,
                  user: User = Depends(student), db: Session = Depends(database)):
        own_submission(submission_id, user, db)
        hint_id = db.scalar(select(Hint.id).where(Hint.submission_id == submission_id, Hint.level == level))
        if hint_id is None:
            raise HTTPException(404, "请先查看这一级提示。")
        db.execute(insert(HintFeedback).values(hint_id=hint_id, user_id=user.id, helpful=form.helpful)
                   .on_conflict_do_update(index_elements=["hint_id", "user_id"], set_={"helpful": form.helpful}))
        db.commit()
        return {"level": level, "helpful": form.helpful}

    @api.get("/api/teacher/submissions")
    def teacher_submissions(exercise_id: int | None = Query(None, gt=0),
                            assignment_id: int | None = Query(None, gt=0), status: str | None = None,
                            user: User = Depends(teacher), db: Session = Depends(database)):
        query = (select(Submission, User.name, Assignment.title).join(User, User.id == Submission.user_id)
                 .outerjoin(AssignmentAttempt).outerjoin(Assignment))
        if exercise_id is not None:
            query = query.where(Submission.exercise_id == exercise_id)
        if assignment_id is not None:
            query = query.where(AssignmentAttempt.assignment_id == assignment_id)
        if status is not None:
            query = query.where(Submission.result["evaluation"]["status"].as_string() == status)
        rows = db.execute(query.order_by(desc(Submission.id)).limit(100)).all()
        hints = submission_hints(db, [item.id for item, _, _ in rows])
        return [
            {**submission_data(item, True), "student": name, "assignment_title": title,
             "hints": hints.get(item.id, [])}
            for item, name, title in rows
        ]

    @api.post("/api/teacher/lessons", status_code=201)
    def add_lesson(form: LessonForm, user: User = Depends(teacher), db: Session = Depends(database)):
        item = Lesson(**form.model_dump())
        db.add(item)
        db.commit()
        return lesson_data(item)

    @api.put("/api/teacher/lessons/{resource_id}")
    def edit_lesson(resource_id: int, form: LessonForm, user: User = Depends(teacher), db: Session = Depends(database)):
        item = db.get(Lesson, resource_id)
        if item is None or item.archived:
            raise HTTPException(404, "没有找到这份资料。")
        for key, value in form.model_dump().items():
            setattr(item, key, value)
        db.commit()
        return lesson_data(item)

    @api.post("/api/teacher/exercises", status_code=201)
    def add_exercise(form: ExerciseForm, user: User = Depends(teacher), db: Session = Depends(database)):
        item = Exercise(**form.model_dump())
        db.add(item)
        db.commit()
        return exercise_data(item, True)

    @api.put("/api/teacher/exercises/{exercise_id}")
    def edit_exercise(exercise_id: int, form: ExerciseForm, user: User = Depends(teacher), db: Session = Depends(database)):
        item = db.get(Exercise, exercise_id)
        if item is None or item.archived:
            raise HTTPException(404, "没有找到这道题。")
        for key, value in form.model_dump().items():
            setattr(item, key, value)
        db.commit()
        return exercise_data(item, True)

    def archive_resource(model, resource_id, db):
        item = db.get(model, resource_id)
        if item is None or item.archived:
            raise HTTPException(404, "没有找到该资源。")
        item.archived = True
        db.commit()
        return Response(status_code=204)

    @api.delete("/api/teacher/exercises/{exercise_id}", status_code=204, response_class=Response)
    def archive_exercise(exercise_id: int, user: User = Depends(teacher), db: Session = Depends(database)):
        return archive_resource(Exercise, exercise_id, db)

    @api.delete("/api/teacher/lessons/{resource_id}", status_code=204, response_class=Response)
    def archive_lesson(resource_id: int, user: User = Depends(teacher), db: Session = Depends(database)):
        return archive_resource(Lesson, resource_id, db)

    dist = ROOT / "dist"
    if (dist / "assets").is_dir():
        api.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @api.get("/", include_in_schema=False)
    def index():
        if not (dist / "index.html").is_file():
            raise HTTPException(503, "尚未构建网页，请运行 npm ci 与 npm run build。")
        return FileResponse(dist / "index.html")

    return api


app = create_app()

