from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.i18n import pick_lang, t


class ErrorCode(StrEnum):
    UNAUTHORIZED = "UNAUTHORIZED"
    RATE_LIMITED = "RATE_LIMITED"
    VALIDATION = "VALIDATION"
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    JOB_NOT_READY = "JOB_NOT_READY"
    QUERY_INVALID = "QUERY_INVALID"
    DOWNLOAD_FAILED = "DOWNLOAD_FAILED"
    NO_AUDIO = "NO_AUDIO"
    RANGE_INVALID = "RANGE_INVALID"
    TOO_LONG = "TOO_LONG"
    INTERRUPTED = "INTERRUPTED"
    LYRICS_NOT_FOUND = "LYRICS_NOT_FOUND"
    META_NOT_FOUND = "META_NOT_FOUND"
    PARSE_NOT_FOUND = "PARSE_NOT_FOUND"
    AI_UNAVAILABLE = "AI_UNAVAILABLE"
    INSTRUMENTAL_NOT_REQUESTED = "INSTRUMENTAL_NOT_REQUESTED"
    INTERNAL = "INTERNAL"


class ApiError(Exception):
    def __init__(self, code: ErrorCode, status: int, **params):
        super().__init__(code)
        self.code = code
        self.status = status
        self.params = params


def error_body(code: ErrorCode, lang: str, **params) -> dict:
    return {"error": {"code": str(code), "message": t(f"error.{code}", lang, **params)}}


def install_error_handlers(app: FastAPI) -> None:
    def lang(req: Request) -> str:
        return pick_lang(req.headers.get("accept-language"))

    @app.exception_handler(ApiError)
    async def _api(req: Request, exc: ApiError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.code == ErrorCode.UNAUTHORIZED else None
        return JSONResponse(error_body(exc.code, lang(req), **exc.params), exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(req: Request, exc: RequestValidationError):
        detail = "; ".join(f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
        return JSONResponse(error_body(ErrorCode.VALIDATION, lang(req), detail=detail), 422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(req: Request, exc: StarletteHTTPException):
        code = ErrorCode.JOB_NOT_FOUND if exc.status_code == 404 else ErrorCode.INTERNAL
        return JSONResponse(error_body(code, lang(req)), exc.status_code)
