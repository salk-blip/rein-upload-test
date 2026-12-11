import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .db import Exercise, Lesson, QAMessage, QASession, User
from .services import answer_question


class QuestionForm(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    session_id: int | None = Field(default=None, gt=0)
    exercise_id: int | None = Field(default=None, gt=0)


def session_query(session_id, user_id):
    return select(QASession).where(QASession.id == session_id, QASession.user_id == user_id)


def own_session(db, session_id, user_id):
    item = db.scalar(session_query(session_id, user_id))
    if item is None:
        raise HTTPException(404, "没有找到这个答疑会话。")
    return item


def qa_router(database, identity):
    router = APIRouter(tags=["课程答疑"])

    @router.get("/api/qa/sessions")
    def sessions(user: User = Depends(identity), db: Session = Depends(database)):
        count = select(func.count(QAMessage.id)).where(QAMessage.session_id == QASession.id).scalar_subquery()
        rows = db.execute(select(QASession, count).where(QASession.user_id == user.id)
                          .order_by(QASession.updated.desc(), QASession.id.desc()))
        return [{"id": item.id, "title": item.title, "updated": item.updated, "message_count": count}
                for item, count in rows]

    @router.get("/api/qa/sessions/{session_id}")
    def detail(session_id: int, user: User = Depends(identity), db: Session = Depends(database)):
        item = own_session(db, session_id, user.id)
        messages = db.scalars(select(QAMessage).where(QAMessage.session_id == session_id).order_by(QAMessage.id))
        return {"id": item.id, "title": item.title, "messages": [
            {key: getattr(message, key) for key in ("id", "role", "content", "source", "citations", "created")}
            for message in messages
        ]}

    @router.delete("/api/qa/sessions/{session_id}", status_code=204, response_class=Response)
    def remove(session_id: int, user: User = Depends(identity), db: Session = Depends(database)):
        removed = db.scalar(delete(QASession).where(QASession.id == session_id, QASession.user_id == user.id)
                            .returning(QASession.id))
        if removed is None:
            raise HTTPException(404, "没有找到这个答疑会话。")
        db.execute(delete(QAMessage).where(QAMessage.session_id == session_id))
        db.commit()
        return Response(status_code=204)

    @router.post("/api/ask")
    def ask(form: QuestionForm, user: User = Depends(identity), db: Session = Depends(database)):
        prompt = form.question.strip()
        if len(prompt) < 2:
            raise HTTPException(422, "请输入完整问题。")
        user_id = user.id
        previous = ""
        if form.session_id is not None:
            own_session(db, form.session_id, user_id)
            recent = list(db.scalars(select(QAMessage.content).where(
                QAMessage.session_id == form.session_id, QAMessage.role == "user",
            ).order_by(QAMessage.id.desc()).limit(2)))
            previous = "\n".join(reversed(recent))
        topic = ""
        if form.exercise_id is not None:
            exercise = db.get(Exercise, form.exercise_id)
            if exercise is not None and not exercise.archived:
                topic = exercise.topic
        lessons = list(db.scalars(select(Lesson).where(Lesson.archived.is_(False)).order_by(Lesson.id)))
        db.expunge_all()
        db.rollback()
        answer = answer_question(prompt, lessons, previous_question=previous, topic=topic)

        now = time.time()
        session_id = form.session_id
        if session_id is None:
            item = QASession(user_id=user_id, title=prompt[:100], created=now, updated=now)
            db.add(item)
            db.flush()
            session_id = item.id
        else:
            found = db.scalar(update(QASession).where(QASession.id == session_id, QASession.user_id == user_id)
                              .values(updated=now).returning(QASession.id))
            if found is None:
                raise HTTPException(404, "没有找到这个答疑会话。")
        db.add(QAMessage(session_id=session_id, role="user", content=prompt, source="", citations=[], created=now))
        reply = QAMessage(session_id=session_id, role="assistant", content=answer["text"],
                          source=answer["source"], citations=answer["citations"], created=now)
        db.add(reply)
        db.flush()
        message_id = reply.id
        db.commit()
        return {**answer, "session_id": session_id, "message_id": message_id}

    return router
