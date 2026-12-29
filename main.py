from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from routes import router

BASE_DIR = Path(__file__).resolve().parent


def create_application() -> FastAPI:
    app = FastAPI(
        title="智慧社區智慧垃圾分類與回收站監測系統（乙班第十一組）",
        description="整合 FastAPI 後端 API、分頁式前端管理儀表板、JSON 持久化與 Strategy / Factory / Observer 設計模式",
        version="4.0.0",
    )
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    app.include_router(router)
    return app


app = create_application()


@app.get("/", response_class=FileResponse)
def frontend_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)