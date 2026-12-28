"""The web page. It only listens to this computer."""

import re
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agents.library import AGENTS
from agents.model import chat
from agents.runs import Runs

HERE = Path(__file__).parent
EXAMPLES = HERE.parent / "examples"
MAX_FILES, MAX_SIZE, MAX_QUESTION = 12, 1_000_000, 500
HOSTS = ["localhost", "127.0.0.1"]

app = FastAPI(title="AI Agents", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
app.state.runs = Runs(chat)


@app.middleware("http")
async def protect(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and origin != f"{request.url.scheme}://{request.headers.get('host')}":
        return JSONResponse({"detail": "Start agents from the page of this app."}, status_code=403)  # another website tried it
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; connect-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Not "no-referrer": then the browser hides the origin of our own forms too, and the check above refuses them
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


def find_agent(slug: str):
    if slug not in AGENTS:
        raise HTTPException(404)
    return AGENTS[slug]


def examples_of(slug: str) -> list[str]:
    folder = EXAMPLES / slug
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def form_page(request: Request, agent, error: str = "", question: str = "", status: int = 200):
    page = {"agent": agent, "agents": AGENTS.values(), "examples": examples_of(agent.slug), "error": error, "question": question}
    return templates.TemplateResponse(request, "agent.html", page, status_code=status)


async def read_uploads(files: list[UploadFile]) -> dict[str, str]:
    """Reads text files. Raises ValueError with a message for the user."""
    files = [f for f in files if f.filename]
    if len(files) > MAX_FILES:
        raise ValueError(f"Choose at most {MAX_FILES} files.")
    documents, total = {}, 0
    for file in files:
        name = re.sub(r"[^\w. ()-]", "_", Path(file.filename.replace("\\", "/")).name)[:80] or "file"
        data = await file.read(MAX_SIZE + 1)
        total += len(data)
        if total > MAX_SIZE:
            raise ValueError("The files are too big. Together they can be 1 MB.")
        if b"\0" in data:
            raise ValueError(f"{name} is not a text file. PDF and Word files do not work yet.")
        while name in documents:
            name = "_" + name
        documents[name] = data.decode("utf-8", "replace")
    return documents


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"agents": AGENTS.values()})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/agent/{slug}", response_class=HTMLResponse)
def agent_page(request: Request, slug: str):
    return form_page(request, find_agent(slug))


@app.post("/agent/{slug}")
async def start(request: Request, slug: str, question: str = Form(""), text: str = Form(""), example: str = Form(""), files: list[UploadFile] = File([])):
    agent = find_agent(slug)
    question = question.strip()
    try:
        if len(question) > MAX_QUESTION:
            raise ValueError(f"Keep the question under {MAX_QUESTION} characters.")
        documents = {}
        if agent.files:
            if example:
                if example not in examples_of(slug):
                    raise ValueError("That example does not exist.")
                documents = {example: (EXAMPLES / slug / example).read_text("utf-8")}
            else:
                documents = await read_uploads(files)
                if len(text) > MAX_SIZE:
                    raise ValueError("The text is too long.")
                if text.strip():
                    documents["pasted text"] = text.replace("\r\n", "\n")
            if not any(content.strip() for content in documents.values()):
                raise ValueError("Paste a text or choose a file first.")
        elif not question:
            raise ValueError("Type a question first.")
        if app.state.runs.busy():
            raise ValueError("Three agents are already waiting. Try again when one is done.")
    except ValueError as problem:
        return form_page(request, agent, str(problem), question, 400)
    run = app.state.runs.start(agent, documents, question)
    return RedirectResponse(f"/run/{run.id}", status_code=303)


def find_run(run_id: str):
    run = app.state.runs.get(run_id)
    if not run:
        raise HTTPException(404)
    return run


@app.get("/run/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: str):
    return templates.TemplateResponse(request, "run.html", {"run": find_run(run_id), "agent": find_run(run_id).agent, "agents": AGENTS.values()})


@app.get("/run/{run_id}/events")
def events(run_id: str, after: int = 0):
    run = find_run(run_id)
    finished = run.finished  # read this first, so no last event is missed
    return {"events": run.events[max(0, after):], "finished": finished}


@app.exception_handler(404)
def not_found(request: Request, _):
    return templates.TemplateResponse(request, "missing.html", {"agents": AGENTS.values()}, status_code=404)
