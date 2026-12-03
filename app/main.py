"""Web routes and page rendering. Local single-user tool: no authentication."""
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import database, reporting
from app.importer import MAX_BYTES, PLATFORMS, ImportFailed, import_csv

APP = Path(__file__).resolve().parent
SAMPLE = APP.parent / "samples" / "trailside_campaigns.csv"

app = FastAPI(title="Paid Media Reporting Assistant")
# Blocks DNS rebinding; "testserver" is the host FastAPI's TestClient sends.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.mount("/static", StaticFiles(directory=APP / "static"), name="static")
templates = Jinja2Templates(directory=APP / "templates")
templates.env.filters.update({name: getattr(reporting, name) for name in (
    "money", "ratio", "count", "percent", "date_range", "display_name", "alert_text")})
templates.env.globals["RULE_LABELS"] = reporting.RULE_LABELS


def same_origin(request):
    """Stop other websites from posting data into this local app."""
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Cross-site request blocked")


def page(request, data=None):
    result = errors = None
    if data is not None:
        try:
            result = import_csv(data)
        except ImportFailed as failure:
            errors = failure.errors
    with database.connect() as conn:
        stored = conn.execute(
            "SELECT COUNT(*), MIN(date), MAX(date), COALESCE(SUM(spend_cents), 0) "
            "FROM campaign_daily").fetchone()
    return templates.TemplateResponse(
        request, "import.html",
        {"result": result, "errors": errors, "stored": stored},
        status_code=422 if errors else 200)


@app.get("/")
def home(request: Request):
    return page(request)


@app.post("/load-sample")
def load_sample(request: Request):
    same_origin(request)
    return page(request, SAMPLE.read_bytes())


@app.post("/upload")
def upload(request: Request, file: UploadFile):
    same_origin(request)
    return page(request, file.file.read(MAX_BYTES + 1))


@app.get("/sample.csv")
def sample_csv():
    return FileResponse(SAMPLE, media_type="text/csv", filename=SAMPLE.name)


def filtered_page(request, template, end, platform):
    """Render a page for the selected filters; blank values mean the defaults."""
    data = error = None
    try:
        if platform and platform not in PLATFORMS:
            raise ValueError("unknown platform")
        data = reporting.report(end or None, platform or None)
    except ValueError:
        error = "Check the filters: use a real date and a listed platform."
    return templates.TemplateResponse(
        request, template,
        {"data": data, "error": error, "platform": platform, "platforms": PLATFORMS},
        status_code=400 if error else 200)


@app.get("/dashboard")
def dashboard(request: Request, end: str = "", platform: str = ""):
    return filtered_page(request, "dashboard.html", end, platform)


@app.get("/report")
def report_page(request: Request, end: str = "", platform: str = ""):
    return filtered_page(request, "report.html", end, platform)
