import hashlib
import os
import secrets
import time
from pathlib import Path

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from .config import ROOT
from .seed import EXERCISES, EXTRA_EXERCISES, EXTRA_LESSONS, LESSONS


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(40))
    role: Mapped[str] = mapped_column(String(12))
    password: Mapped[str] = mapped_column(String(180))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Login(Base):
    __tablename__ = "logins"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires: Mapped[float] = mapped_column(Float, index=True)


class Exercise(Base):
    __tablename__ = "exercises"
    id: Mapped[int] = mapped_column(primary_key=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    title: Mapped[str] = mapped_column(String(100))
    topic: Mapped[str] = mapped_column(String(24))
    difficulty: Mapped[str] = mapped_column(String(12))
    statement: Mapped[str] = mapped_column(Text)
    input_spec: Mapped[str] = mapped_column(Text)
    output_spec: Mapped[str] = mapped_column(Text)
    starter: Mapped[str] = mapped_column(Text)
    cases: Mapped[list] = mapped_column(JSON)
    hints: Mapped[list] = mapped_column(JSON)


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    title: Mapped[str] = mapped_column(String(100))
    section: Mapped[str] = mapped_column(String(100))
    topic: Mapped[str] = mapped_column(String(24))
    content: Mapped[str] = mapped_column(Text)


class Submission(Base):
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id"), index=True)
    code: Mapped[str] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSON)
    created: Mapped[float] = mapped_column(Float, default=time.time)
    assignment_attempt: Mapped["AssignmentAttempt | None"] = relationship(lazy="selectin")


class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    instructions: Mapped[str] = mapped_column(Text)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    due_at: Mapped[float] = mapped_column(Float, index=True)
    published_at: Mapped[float] = mapped_column(Float, default=time.time)
    problems: Mapped[list["AssignmentProblem"]] = relationship(order_by="AssignmentProblem.position", lazy="selectin")


class AssignmentProblem(Base):
    __tablename__ = "assignment_problems"
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), primary_key=True)
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)


class AssignmentAttempt(Base):
    __tablename__ = "assignment_attempts"
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"), primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), index=True)


class Hint(Base):
    __tablename__ = "hints"
    __table_args__ = (UniqueConstraint("submission_id", "level"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(160))
    prompt_version: Mapped[str] = mapped_column(String(40))


class QASession(Base):
    __tablename__ = "qa_sessions"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(100))
    created: Mapped[float] = mapped_column(Float)
    updated: Mapped[float] = mapped_column(Float)


class QAMessage(Base):
    __tablename__ = "qa_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("qa_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(30))
    citations: Mapped[list] = mapped_column(JSON)
    created: Mapped[float] = mapped_column(Float)


class HintFeedback(Base):
    __tablename__ = "hint_feedbacks"
    __table_args__ = (UniqueConstraint("hint_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hint_id: Mapped[int] = mapped_column(ForeignKey("hints.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    helpful: Mapped[bool] = mapped_column(Boolean)
    created: Mapped[float] = mapped_column(Float, default=time.time)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{key.hex()}"


def verify_password(password, stored):
    salt, _, _ = stored.partition(":")
    return secrets.compare_digest(stored, hash_password(password, salt))


def demo_enabled():
    return os.getenv("DEMO_ACCOUNTS", "1") == "1"


def initialize(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        Base.metadata.create_all(connection)
        for table, column, default in (
            ("users", "active", 1), ("exercises", "archived", 0), ("lessons", "archived", 0),
        ):
            existing = connection.exec_driver_sql(f"PRAGMA table_info({table})")
            if not any(row[1] == column for row in existing):
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {column} BOOLEAN NOT NULL DEFAULT {default}"
                )
    with Session(engine) as db:
        if db.scalar(select(Exercise.id).limit(1)) is None:
            db.add_all(Exercise(**item) for item in EXERCISES)
        if db.scalar(select(Lesson.id).limit(1)) is None:
            db.add_all(Lesson(title=title, section=section, topic=topic, content=content)
                       for title, section, topic, content in LESSONS)
        if demo_enabled():
            titles = set(db.scalars(select(Exercise.title)))
            db.add_all(Exercise(**item) for item in EXTRA_EXERCISES if item["title"] not in titles)
            sections = set(db.execute(select(Lesson.title, Lesson.section)))
            db.add_all(Lesson(title=title, section=section, topic=topic, content=content)
                       for title, section, topic, content in EXTRA_LESSONS if (title, section) not in sections)
            for username, name, role in (("student", "演示学生", "student"), ("teacher", "演示教师", "teacher")):
                if db.scalar(select(User.id).where(User.username == username)) is None:
                    db.add(User(username=username, name=name, role=role, password=hash_password("demo1234")))
        db.commit()


def make_engine(db_file=None):
    path = Path(db_file or os.getenv("COURSE_DB", ROOT / "data" / "course.sqlite3")).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite+pysqlite:///{path.as_posix()}", connect_args={"timeout": 10})
