from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from secrets import compare_digest, token_urlsafe
import os

from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import operations as ops
from deepseek import generate_assignments
from store import initialize, now, store
from views import admin_workspace, driver_workspace, passenger_workspace, public_user


@asynccontextmanager
async def lifespan(_):
    initialize()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

ACTIONS = {
    "book": ("passenger", ops.book),
    "pay": ("passenger", ops.pay),
    "cancel": ("passenger", ops.cancel),
    "mark-read": ("passenger", ops.mark_read),
    "start-trip": ("driver", ops.start_trip),
    "complete-trip": ("driver", ops.complete_trip),
    "simulate-location": ("driver", ops.simulate_location),
    "save-vehicle": ("admin", ops.save_vehicle),
    "delete-vehicle": ("admin", ops.delete_vehicle),
    "save-driver": ("admin", ops.save_driver),
    "delete-driver": ("admin", ops.delete_driver),
    "manual-plan": ("admin", ops.manual_plan),
    "confirm-plan": ("admin", ops.confirm_plan),
}


class Credentials(BaseModel):
    phone: str
    password: str
    role: str


def session_user(data, authorization):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "请重新登录")
    session = data["sessions"].get(token)
    user = (
        data["users"].get(session["userId"])
        if session and session["expiresAt"] > now().isoformat()
        else None
    )
    if not user:
        raise HTTPException(401, "登录已失效，请重新登录")
    return user


@app.get("/api/health")
def health():
    with store():
        return {"status": "ok"}


@app.post("/api/login")
def login(credentials: Credentials):
    password = os.getenv("DEMO_PASSWORD", "123456")
    if not compare_digest(credentials.password.encode(), password.encode()):
        raise HTTPException(401, "手机号、密码或入口不匹配")
    with store(write=True) as data:
        phone = credentials.phone.strip()
        user = next(
            (row for row in data["users"].values()
             if row["phone"] == phone and row["role"] == credentials.role),
            None,
        )
        if not user:
            raise HTTPException(401, "手机号、密码或入口不匹配")
        token = token_urlsafe(32)
        signed_in_at = now()
        cutoff = signed_in_at.isoformat()
        data["sessions"] = {
            key: value for key, value in data["sessions"].items() if value["expiresAt"] > cutoff
        }
        data["sessions"][token] = {
            "userId": user["id"], "expiresAt": (signed_in_at + timedelta(hours=12)).isoformat(),
        }
    return {"user": public_user(user), "token": token}


@app.get("/api/workspace")
def workspace(authorization: str | None = Header(default=None)):
    with store() as data:
        user = session_user(data, authorization)
        if user["role"] == "admin":
            state = admin_workspace(data)
        elif user["role"] == "driver":
            state = driver_workspace(data, user["id"])
        else:
            state = passenger_workspace(data, user["id"])
        return {"user": public_user(user), **state}


@app.post("/api/actions/dispatch-ai")
def ai_dispatch(authorization: str | None = Header(default=None)):
    with store() as data:
        ops.require(session_user(data, authorization)["role"] == "admin", "请使用管理端账号", 403)
        demands, candidates = ops.ai_input(data)
    assignments = generate_assignments(demands, candidates)
    with store(write=True) as data:
        ops.require(session_user(data, authorization)["role"] == "admin", "请使用管理端账号", 403)
        message = ops.save_ai_plans(data, assignments, demands, candidates)
    return {"message": message}


@app.post("/api/actions/{action}")
def mutate(action: str, body: dict, authorization: str | None = Header(default=None)):
    route = ACTIONS.get(action)
    if not route:
        raise HTTPException(404, "未知操作")
    role, handler = route
    with store(write=True) as data:
        user = session_user(data, authorization)
        ops.require(user["role"] == role, "当前角色无法执行此操作", 403)
        message = handler(data, user, body)
    return {"message": message}


# Mount the packaged frontend after the API routes so they take precedence.
web_dir = Path(__file__).with_name("web")
if web_dir.is_dir():
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
