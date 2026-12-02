from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest, token_urlsafe
import os

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from psycopg.errors import UniqueViolation
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

import operations as ops
from db import connect, initialize
from deepseek import generate_assignments
from views import USER_FIELDS, admin_workspace, driver_workspace, passenger_workspace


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


def session_user(db, authorization):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "请重新登录")
    user = db.execute(
        f"SELECT {USER_FIELDS} FROM users WHERE id = "
        "(SELECT user_id FROM sessions WHERE token = %s AND expires_at > now())",
        (token,),
    ).fetchone()
    if not user:
        raise HTTPException(401, "登录已失效，请重新登录")
    return user


@app.get("/api/health")
def health():
    with connect() as db:
        db.execute("SELECT 1")
    return {"status": "ok"}


@app.post("/api/login")
def login(credentials: Credentials):
    password = os.getenv("DEMO_PASSWORD", "123456")
    if not compare_digest(credentials.password.encode(), password.encode()):
        raise HTTPException(401, "手机号、密码或入口不匹配")
    with connect() as db:
        user = db.execute(
            f"SELECT {USER_FIELDS} FROM users WHERE phone = %s AND role = %s",
            (credentials.phone.strip(), credentials.role),
        ).fetchone()
        if not user:
            raise HTTPException(401, "手机号、密码或入口不匹配")
        token = token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at <= now()")
        db.execute("INSERT INTO sessions (token,user_id) VALUES (%s,%s)", (token, user["id"]))
    return {"user": user, "token": token}


@app.get("/api/workspace")
def workspace(authorization: str | None = Header(default=None)):
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        user = session_user(db, authorization)
        if user["role"] == "admin":
            state = admin_workspace(db)
        elif user["role"] == "driver":
            state = driver_workspace(db, user["id"])
        else:
            state = passenger_workspace(db, user["id"])
        return {"user": user, **state}


@app.post("/api/actions/dispatch-ai")
def ai_dispatch(authorization: str | None = Header(default=None)):
    with connect() as db:
        ops.require(session_user(db, authorization)["role"] == "admin", "请使用管理端账号", 403)
        demands, candidates = ops.ai_input(db)
    assignments = generate_assignments(demands, candidates)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(71701)")
        ops.require(session_user(db, authorization)["role"] == "admin", "请使用管理端账号", 403)
        message = ops.save_ai_plans(db, assignments, demands, candidates)
    return {"message": message}


@app.post("/api/actions/{action}")
def mutate(action: str, body: dict, authorization: str | None = Header(default=None)):
    route = ACTIONS.get(action)
    if not route:
        raise HTTPException(404, "未知操作")
    role, handler = route
    try:
        with connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(71701)")
            user = session_user(db, authorization)
            ops.require(user["role"] == role, "当前角色无法执行此操作", 403)
            message = handler(db, user, body)
    except UniqueViolation as error:
        raise HTTPException(409, "手机号、车牌、座位或车辆绑定已被使用") from error
    return {"message": message}


web_root = Path(os.getenv("BUS_WEB_ROOT", "/app/web"))
if (web_root / "index.html").is_file():
    web_files = StaticFiles(directory=web_root)

    async def serve_web(scope, receive, send):
        if scope["type"] != "http":
            return await app.router.not_found(scope, receive, send)

        path = web_files.get_path(scope)
        namespace = path.split(os.sep, 1)[0]
        if namespace == "api":
            raise HTTPException(404)
        try:
            response = await web_files.get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or Path(path).suffix or namespace in {"assets", "canvaskit", "icons"}:
                raise
            response = await web_files.get_response("index.html", scope)
        # Flutter release assets use stable names across builds.
        response.headers["Cache-Control"] = "no-cache"
        await response(scope, receive, send)

    # Let API routes retain their own redirects and method errors.
    app.router.default = serve_web
