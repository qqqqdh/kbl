# -*- coding: utf-8 -*-
"""
server.py
FastAPI Web Server for KBL AI Triad Debate Arena (Antigravity x GPT x Claude)
"""

import os
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any

from debate_engine import DebateSession, AGENTS, PRESET_TOPICS

app = FastAPI(title="KBL AI Triad Debate Arena", version="1.0.0")

# In-memory active debate sessions
active_sessions: Dict[str, DebateSession] = {}
default_session = DebateSession(
    topic="KBL 통계예측 모델 v3.1: PPG MAE 유의성(p=0.225) 극복을 위한 3개 시즌 롤링 워크포워드 및 클러스터 부트스트랩 설계",
    topic_id="topic_1_significance"
)
active_sessions["default"] = default_session

class StartDebateRequest(BaseModel):
    topic: str
    topic_id: Optional[str] = None
    api_keys: Optional[Dict[str, str]] = None

class StepDebateRequest(BaseModel):
    session_id: Optional[str] = "default"
    target_agent: Optional[str] = None

class InterveneRequest(BaseModel):
    session_id: Optional[str] = "default"
    message: str
    auto_trigger_agent: Optional[bool] = True

class SetKeysRequest(BaseModel):
    session_id: Optional[str] = "default"
    openai_key: Optional[str] = None
    anthropic_key: Optional[str] = None
    gemini_key: Optional[str] = None

@app.get("/api/meta")
async def get_meta():
    return {
        "agents": AGENTS,
        "topics": PRESET_TOPICS,
        "default_topic": default_session.topic
    }

@app.get("/api/state")
async def get_state(session_id: str = "default"):
    session = active_sessions.get(session_id, default_session)
    return {
        "session_id": session.session_id,
        "topic": session.topic,
        "topic_id": session.topic_id,
        "messages": session.messages,
        "next_speaker": session.next_speaker_id(),
        "has_keys": {
            "openai": bool(session.api_keys.get("openai_key")),
            "anthropic": bool(session.api_keys.get("anthropic_key")),
            "gemini": bool(session.api_keys.get("gemini_key")),
        }
    }

@app.post("/api/debate/start")
async def start_debate(req: StartDebateRequest):
    session = DebateSession(topic=req.topic, topic_id=req.topic_id)
    if req.api_keys:
        session.set_api_keys(req.api_keys)
    
    active_sessions[session.session_id] = session
    active_sessions["default"] = session
    # First turn starts with starter agent
    first_msg = session.step()
    return {
        "session_id": session.session_id,
        "topic": session.topic,
        "first_message": first_msg,
        "next_speaker": session.next_speaker_id()
    }

@app.post("/api/debate/step")
async def step_debate(req: StepDebateRequest):
    session = active_sessions.get(req.session_id, default_session)
    msg = session.step(req.target_agent)
    return {
        "message": msg,
        "next_speaker": session.next_speaker_id(),
        "total_messages": len(session.messages)
    }

@app.post("/api/debate/intervene")
async def intervene(req: InterveneRequest):
    session = active_sessions.get(req.session_id, default_session)
    user_msg = session.add_user_message(req.message)
    response_msg = None
    if req.auto_trigger_agent:
        response_msg = session.step()
    return {
        "user_message": user_msg,
        "response_message": response_msg,
        "next_speaker": session.next_speaker_id(),
        "total_messages": len(session.messages)
    }

@app.post("/api/debate/synthesize")
async def synthesize(session_id: str = "default"):
    session = active_sessions.get(session_id, default_session)
    consensus_md = session.synthesize_consensus()
    return {
        "consensus_markdown": consensus_md
    }

@app.post("/api/debate/keys")
async def set_keys(req: SetKeysRequest):
    session = active_sessions.get(req.session_id, default_session)
    keys = {}
    if req.openai_key:
        keys["openai_key"] = req.openai_key
    if req.anthropic_key:
        keys["anthropic_key"] = req.anthropic_key
    if req.gemini_key:
        keys["gemini_key"] = req.gemini_key
    session.set_api_keys(keys)
    return {"status": "ok", "configured": list(keys.keys())}

# Mount static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir, exist_ok=True)

@app.get("/")
async def serve_index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return HTMLResponse("<h1>KBL Triad Arena</h1><p>index.html not found</p>")

app.mount("/static", StaticFiles(directory=static_dir), name="static")

if __name__ == "__main__":
    import uvicorn
    print("Starting KBL AI Triad Debate Arena at http://localhost:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000)
