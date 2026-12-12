from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from seismoscope.core.errors import AppError


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, error: AppError) -> JSONResponse:
        return JSONResponse({"code": error.code, "detail": str(error)}, status_code=error.status_code)
