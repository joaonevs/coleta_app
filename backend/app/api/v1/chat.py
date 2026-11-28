from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.ai.agent import Agent
from app.api.deps import get_db
from app.core.config import get_settings
from app.core.security import require_api_key
from app.db.base import utcnow
from app.models import ChatMessage, ChatSession

# O chat sempre exige a chave: gera custo de IA e guarda perguntas dos usuários.
router = APIRouter(prefix="/api/v1/chat", tags=["assistente"], dependencies=[Depends(require_api_key)])


class MessageIn(BaseModel):
    content: str = Field(min_length=1)


class SessionIn(BaseModel):
    title: str | None = Field(default=None, max_length=255)


def _msg(m: ChatMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "citations": m.citations or [],
            "suggestions": m.suggestions or [], "meta": m.meta or {}, "created_at": m.created_at}


def _sess(db: Session, sid: int) -> ChatSession:
    s = db.get(ChatSession, sid)
    if s is None:
        raise HTTPException(404, "Conversa não encontrada.")
    return s


@router.post("/sessions", status_code=201)
def create_session(body: SessionIn, db: Session = Depends(get_db)):
    s = ChatSession(title=(body.title or "Nova conversa").strip() or "Nova conversa")
    db.add(s); db.commit()
    return {"id": s.id, "title": s.title, "created_at": s.created_at, "updated_at": s.updated_at, "message_count": 0}


@router.get("/sessions")
def list_sessions(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(ChatMessage.session_id, func.count()).group_by(ChatMessage.session_id)).all())
    rows = db.scalars(select(ChatSession).order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())).all()
    return [{"id": s.id, "title": s.title, "created_at": s.created_at, "updated_at": s.updated_at,
             "message_count": counts.get(s.id, 0)} for s in rows]


@router.get("/sessions/{sid}")
def get_session(sid: int, db: Session = Depends(get_db)):
    s = _sess(db, sid)
    return {"id": s.id, "title": s.title, "messages": [_msg(m) for m in s.messages]}


@router.patch("/sessions/{sid}")
def rename_session(sid: int, body: SessionIn, db: Session = Depends(get_db)):
    s = _sess(db, sid)
    if not (body.title or "").strip():
        raise HTTPException(422, "Informe um título.")
    s.title = body.title.strip()
    db.commit()
    return {"id": s.id, "title": s.title}


@router.delete("/sessions/{sid}", status_code=204)
def delete_session(sid: int, db: Session = Depends(get_db)):
    db.delete(_sess(db, sid)); db.commit()


@router.post("/sessions/{sid}/messages")
def send_message(sid: int, body: MessageIn, request: Request, db: Session = Depends(get_db)):
    st = get_settings()
    s = _sess(db, sid)
    question = body.content.strip()
    if not question:
        raise HTTPException(422, "Escreva uma pergunta.")
    if len(question) > st.chat_max_question_chars:
        raise HTTPException(422, f"Pergunta longa demais (máximo {st.chat_max_question_chars} caracteres).")
    history = [{"role": m.role, "content": m.content} for m in s.messages[-st.chat_max_history:]]
    user_msg = ChatMessage(session_id=s.id, role="user", content=question, created_at=utcnow())
    db.add(user_msg); db.commit()  # a pergunta fica salva mesmo se a resposta falhar
    agent = Agent(db, request.app.state.llm_factory(), request.app.state.fetcher_factory(), st)
    reply = agent.ask(question, history)
    meta = {**reply.meta, "mode": reply.mode, "sufficient": reply.sufficient, "answered_at": utcnow().isoformat()}
    bot = ChatMessage(session_id=s.id, role="assistant", content=reply.answer, citations=reply.citations,
                      suggestions=reply.suggestions, meta=meta, created_at=utcnow())
    db.add(bot)
    if s.title == "Nova conversa":
        s.title = question[:60]
    s.updated_at = utcnow()
    db.commit()
    return {"user_message": _msg(user_msg), "assistant_message": _msg(bot)}
