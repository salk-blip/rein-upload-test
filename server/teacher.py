from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Assignment, Exercise, Hint, HintFeedback, Lesson, Login, Submission, User, hash_password
from .services import STATUS_LABELS


COURSE_TIMEZONE = timezone(timedelta(hours=8))


class UserForm(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=40)
    role: Literal["student", "teacher"]
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username", "name")
    @classmethod
    def trim_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("请填写账号和姓名。")
        return value.strip()


class UpdateUserForm(BaseModel):
    active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


def managed_user(item, submissions):
    return {key: getattr(item, key) for key in ("id", "username", "name", "role", "active")} | {
        "submissions": submissions,
    }


def ratio(count, total):
    return count / total if total else 0.0


def analytics(db):
    statuses = Counter()
    attempts = Counter()
    learners = defaultdict(set)
    accepted = defaultdict(set)
    today = datetime.now(COURSE_TIMEZONE).date()
    days = {today - timedelta(days=offset): {"total": 0, "accepted": 0} for offset in range(6, -1, -1)}
    result_status = Submission.result["evaluation"]["status"].as_string()
    for exercise, user, created, status in db.execute(
        select(Submission.exercise_id, Submission.user_id, Submission.created, result_status)
    ):
        statuses[status] += 1
        attempts[exercise] += 1
        learners[exercise].add(user)
        if status == "accepted":
            accepted[exercise].add(user)
        day = datetime.fromtimestamp(created, COURSE_TIMEZONE).date()
        if day in days:
            days[day]["total"] += 1
            days[day]["accepted"] += status == "accepted"

    exercises = list(db.scalars(select(Exercise).where(Exercise.archived.is_(False)).order_by(Exercise.id)))
    hint_counts = dict(db.execute(select(Hint.level, func.count()).group_by(Hint.level)).all())
    votes = defaultdict(Counter)
    for level, helpful, count in db.execute(
        select(Hint.level, HintFeedback.helpful, func.count()).join(HintFeedback)
        .group_by(Hint.level, HintFeedback.helpful)
    ):
        votes[level][helpful] = count
    total = sum(statuses.values())
    return {
        "summary": {
            "students": db.scalar(select(func.count()).select_from(User).where(User.role == "student")),
            "exercises": len(exercises),
            "lessons": db.scalar(select(func.count()).select_from(Lesson).where(Lesson.archived.is_(False))),
            "assignments": db.scalar(select(func.count()).select_from(Assignment)),
            "submissions": total, "accept_rate": ratio(statuses["accepted"], total),
        },
        "status_breakdown": [{"status": status, "label": label, "count": statuses[status]}
                             for status, label in STATUS_LABELS.items()],
        "exercise_stats": [
            {"id": item.id, "title": item.title, "topic": item.topic, "submissions": attempts[item.id],
             "accepted_users": len(accepted[item.id]), "attempted_users": len(learners[item.id]),
             "pass_rate": ratio(len(accepted[item.id]), len(learners[item.id])),
             "average_attempts": ratio(attempts[item.id], len(learners[item.id]))}
            for item in exercises
        ],
        "hint_levels": [
            {"level": level, "count": hint_counts.get(level, 0), "rating_count": votes[level].total(),
             "helpful_rate": ratio(votes[level][True], votes[level].total())}
            for level in (1, 2, 3)
        ],
        "daily_submissions": [{"date": day.isoformat(), **counts} for day, counts in days.items()],
    }


def teacher_router(database, teacher):
    router = APIRouter(prefix="/api/teacher", tags=["教学管理"])

    @router.get("/analytics")
    def get_analytics(user: User = Depends(teacher), db: Session = Depends(database)):
        return analytics(db)

    @router.get("/users")
    def users(user: User = Depends(teacher), db: Session = Depends(database)):
        counts = select(Submission.user_id, func.count().label("submissions")).group_by(Submission.user_id).subquery()
        rows = db.execute(select(User, counts.c.submissions).outerjoin(counts, counts.c.user_id == User.id)
                          .order_by(User.id))
        return [managed_user(item, submissions or 0) for item, submissions in rows]

    @router.post("/users", status_code=201)
    def create_user(form: UserForm, user: User = Depends(teacher), db: Session = Depends(database)):
        if form.username in ("student", "teacher"):
            raise HTTPException(409, "该用户名保留给演示账号。")
        item = User(username=form.username, name=form.name, role=form.role, password=hash_password(form.password))
        db.add(item)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, "该用户名已存在。") from exc
        return managed_user(item, 0)

    @router.patch("/users/{user_id}")
    def update_user(user_id: int, form: UpdateUserForm, user: User = Depends(teacher), db: Session = Depends(database)):
        if form.active is False and user_id == user.id:
            raise HTTPException(409, "不能停用当前登录的教师账号。")
        item = db.get(User, user_id)
        if item is None:
            raise HTTPException(404, "没有找到该账号。")
        if form.active is not None:
            item.active = form.active
        if form.password is not None:
            item.password = hash_password(form.password)
        if form.active is False or form.password is not None:
            db.execute(delete(Login).where(Login.user_id == user_id))
        db.commit()
        count = db.scalar(select(func.count()).select_from(Submission).where(Submission.user_id == user_id))
        return managed_user(item, count)

    return router
