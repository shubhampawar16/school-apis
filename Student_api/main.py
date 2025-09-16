"""FastAPI application setup for the Student API.

This module initializes the FastAPI app and includes all the routers.
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from .auth import router as auth_router
from .routers.schools import router as schools_router
from .routers.teachers import router as teachers_router
from .routers.students import router as students_router
from .routers.relations import router as relations_router
# from .routers.populate import router as populate_router
from .database import engine, Base
from .logging_config import api_logger, error_logger, security_logger
import time



Base.metadata.create_all(bind=engine)

app = FastAPI()

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    
    log_data = {
        "message": "Request processed",
        "request": {"method": request.method, "url": str(request.url)},
        "response": {"status_code": response.status_code},
        "duration": f"{duration:.2f}s"
    }

    if response.status_code == 401:
        security_logger.warning({
            "message": "Unauthorized access attempt",
            "request": log_data['request'],
            "client_ip": request.client.host
        })
    
    api_logger.info(log_data)
    return response

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    error_logger.error({
        "message": f"Unhandled exception for {request.method} {request.url}",
        "exception": str(exc)
    }, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error"},
    )

app.include_router(auth_router)
app.include_router(schools_router)
app.include_router(teachers_router)
app.include_router(students_router)
app.include_router(relations_router)
# app.include_router(populate_router)


if __name__ == "__main__":
    import uvicorn

    # Pass the app as a string to enable reloading, which is great for development.
    uvicorn.run("student_api.main:app", host="0.0.0.0", port=8000, reload=True)