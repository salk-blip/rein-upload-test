import csv
import io
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .db import Assignment, AssignmentAttempt, AssignmentProblem, Exercise, Submission, User, demo_enabled


class DeadlineForm(BaseModel):
    due_at: AwareDatetime


class AssignmentForm(DeadlineForm):
    title: str = Field(min_length=1, max_length=100)
    instructions: str = Field(default="", max_length=2000)
    exercise_ids: list[int] = Field(min_length=1, max_length=12)

    @field_validator("title")
    @classmethod
    def validate_title(cls, title: str) -> str:
        if not title.strip():
            raise ValueError("请填写作业名称。")
        return title.strip()

    @field_validator("exercise_ids")
    @classmethod
    def unique_problems(cls, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise ValueError("每道题只能在作业中出现一次。")
        return ids


def exercise_data(exercise: Exercise, teacher: bool = False) -> dict:
    data = {key: getattr(exercise, key) for key in (
        "id", "title", "topic", "difficulty", "statement", "input_spec", "output_spec", "starter")}
    data["cases"] = exercise.cases if teacher else [case for case in exercise.cases if case["public"]]
    if teacher:
        data["hints"] = exercise.hints
    return data


def public_problem(snapshot: dict) -> dict:
    public = {key: value for key, value in snapshot.items() if key not in ("cases", "hints")}
    return {**public, "cases": [case for case in snapshot["cases"] if case["public"]]}


def submission_problem(db: Session, assignment_id: int, exercise_id: int, submitted_at: float) -> dict:
    row = db.get(AssignmentProblem, (assignment_id, exercise_id))
    if row is None:
        raise HTTPException(404, "这道题不属于该作业。")
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(404, "没有找到这份作业。")
    if submitted_at >= assignment.due_at:
        raise HTTPException(409, "作业已截止，可在题库继续练习。")
    return row.snapshot


def summary(assignment: Assignment) -> dict:
    return {
        "id": assignment.id, "title": assignment.title, "instructions": assignment.instructions,
        "due_at": assignment.due_at, "published_at": assignment.published_at,
        "closed": time.time() >= assignment.due_at, "problem_count": len(assignment.problems),
    }


def assignment_attempts(assignment_id: int):
    return select(Submission).join(AssignmentAttempt).where(AssignmentAttempt.assignment_id == assignment_id)


def student_progress(db: Session, assignment_id: int, student_id: int) -> dict:
    submissions = db.scalars(assignment_attempts(assignment_id).where(Submission.user_id == student_id)
                             .order_by(Submission.created.desc(), Submission.id.desc()))
    progress = {}
    for item in submissions:
        status = item.result["evaluation"]["status"]
        record = progress.setdefault(item.exercise_id, {
            "accepted": False, "last_submission_id": item.id, "last_status": status, "attempts": 0,
        })
        record["attempts"] += 1
        record["accepted"] |= status == "accepted"
    return progress


def teacher_progress(db: Session, assignment_id: int) -> list:
    query = select(User).where(User.role == "student").order_by(User.name, User.id)
    if not demo_enabled():
        query = query.where(User.username != "student")
    attempted = {}
    accepted = {}
    counts = {}
    for item in db.scalars(assignment_attempts(assignment_id)):
        counts[item.user_id] = counts.get(item.user_id, 0) + 1
        attempted.setdefault(item.user_id, set()).add(item.exercise_id)
        if item.result["evaluation"]["status"] == "accepted":
            accepted.setdefault(item.user_id, set()).add(item.exercise_id)
    return [{
        "student_id": user.id, "name": user.name, "username": user.username,
        "attempted": len(attempted.get(user.id, ())), "accepted": len(accepted.get(user.id, ())),
        "submissions": counts.get(user.id, 0),
    } for user in db.scalars(query)]


def csv_text(value):
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def assignments_router(database, identity, teacher) -> APIRouter:
    router = APIRouter(prefix="/api/assignments", tags=["课程作业"])

    @router.get("")
    def assignments(user: User = Depends(identity), db: Session = Depends(database)):
        query = select(Assignment).order_by(Assignment.due_at, Assignment.id.desc())
        if user.role == "teacher":
            query = query.where(Assignment.teacher_id == user.id)
        return [summary(item) for item in db.scalars(query)]

    @router.get("/{assignment_id}")
    def detail(assignment_id: int, user: User = Depends(identity), db: Session = Depends(database)):
        item = db.get(Assignment, assignment_id)
        if item is None or (user.role == "teacher" and item.teacher_id != user.id):
            raise HTTPException(404, "没有找到这份作业。")
        response = {**summary(item), "problems": [public_problem(row.snapshot) for row in item.problems]}
        if user.role == "teacher":
            response["students"] = teacher_progress(db, item.id)
        else:
            response["progress"] = student_progress(db, item.id, user.id)
        return response

    @router.get("/{assignment_id}/export", response_class=Response)
    def export(assignment_id: int, user: User = Depends(teacher), db: Session = Depends(database)):
        item = db.get(Assignment, assignment_id)
        if item is None or item.teacher_id != user.id:
            raise HTTPException(404, "没有找到这份作业。")
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("student_id", "username", "name", "attempted", "accepted", "submissions"))
        for row in teacher_progress(db, item.id):
            writer.writerow((row["student_id"], csv_text(row["username"]), csv_text(row["name"]),
                             row["attempted"], row["accepted"], row["submissions"]))
        return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="assignment-{item.id}.csv"'})

    @router.post("", status_code=201)
    def publish(form: AssignmentForm, user: User = Depends(teacher), db: Session = Depends(database)):
        due_at = form.due_at.timestamp()
        if due_at <= time.time():
            raise HTTPException(422, "请选择未来的截止时间。")
        exercises = {row.id: row for row in db.scalars(select(Exercise).where(Exercise.id.in_(form.exercise_ids), Exercise.archived.is_(False)))}
        if len(exercises) != len(form.exercise_ids):
            raise HTTPException(404, "作业中有不存在的题目。")
        item = Assignment(title=form.title, instructions=form.instructions.strip(), teacher_id=user.id, due_at=due_at)
        item.problems = [AssignmentProblem(exercise_id=exercise_id, position=position,
                                          snapshot=exercise_data(exercises[exercise_id], teacher=True))
                         for position, exercise_id in enumerate(form.exercise_ids)]
        db.add(item)
        db.commit()
        return summary(item)

    @router.put("/{assignment_id}/deadline")
    def extend_deadline(assignment_id: int, form: DeadlineForm,
                        user: User = Depends(teacher), db: Session = Depends(database)):
        item = db.get(Assignment, assignment_id)
        if item is None or item.teacher_id != user.id:
            raise HTTPException(404, "没有找到这份作业。")
        new_due = form.due_at.timestamp()
        if new_due <= time.time():
            raise HTTPException(422, "请选择未来的截止时间。")
        changed_id = db.scalar(update(Assignment).where(Assignment.id == assignment_id, Assignment.due_at < new_due)
                               .values(due_at=new_due).returning(Assignment.id))
        if changed_id is None:
            raise HTTPException(409, "新截止时间必须晚于原截止时间。")
        db.commit()
        return summary(item)

    return router
