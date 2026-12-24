"""Authenticated, fetch-compatible SSE responses for Genie."""
import asyncio
import json
import logging
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Profile, User
from ..schemas import StrictModel
from ..security import current_user, bearer

router=APIRouter(prefix="/api/chat",tags=["genie"])
log=logging.getLogger(__name__)


class ChatInput(StrictModel):
    message: str=Field(min_length=1,max_length=2000)


@router.get("/mode")
def mode(request: Request, _user: User=Depends(current_user)):
    provider=request.app.state.agent.provider
    return {"mode":"llm" if provider.enabled else "demo",
            "model":provider.model if provider.enabled else None}


@router.post("/stream")
async def chat_stream(body:ChatInput,request:Request,user:User=Depends(current_user),
                      credentials=Depends(bearer),db:Session=Depends(get_db)):
    row=db.get(Profile,user.id)
    profile={"diet":row.diet,"allergens":list(row.allergens),"city":row.city,"budget":row.budget_paise//100}
    uid=user.id
    token=credentials.credentials
    agent=request.app.state.agent

    async def stream():
        queue=asyncio.Queue()
        async def emit(kind,data):
            await queue.put((kind,data))
        async def run():
            try:
                await emit("start",{"mode":"llm" if agent.provider.enabled else "demo"})
                await agent.turn(uid,profile,token,body.message.strip(),emit)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Don't log raw provider, auth or confirmation values.
                log.warning("Genie turn failed; no private payload logged")
                await emit("error",{"message":"Genie could not finish this request. Check your connection and try again."})
            finally:
                await emit("done",{})
        task=asyncio.create_task(run())
        try:
            while True:
                kind,data=await queue.get()
                yield f"event: {kind}\ndata: {json.dumps(data,ensure_ascii=False)}\n\n"
                if kind=="done":
                    break
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    return StreamingResponse(stream(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
