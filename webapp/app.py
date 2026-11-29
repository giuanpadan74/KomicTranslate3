"""Headless web frontend for KomicTranslate3.

Run locally:
    QT_QPA_PLATFORM=offscreen uvicorn webapp.app:app --host 0.0.0.0 --port 8000

On Hetzner use docker-compose.yml (FastAPI + Caddy for HTTPS).
Authentication is optional: set KT3_WEB_TOKEN to require ``X-API-Key``.
"""

from __future__ import annotations

import os
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .runner import JobRunner, RunnerError

# Qt must run without a display on a headless Linux server.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

UPLOAD_ROOT = Path(os.getenv("KT3_WEB_DATA", "/tmp/komictranslate-web"))
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

MAX_FILES = int(os.getenv("KT3_MAX_FILES", "200"))
ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".zip", ".cbz"}
TOKEN = os.getenv("KT3_WEB_TOKEN", "").strip()

app = FastAPI(title="KomicTranslate3 Web", version="0.1.0")
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kt3-job")


@dataclass
class Job:
    id: str
    source_lang: str = "Japanese"
    target_lang: str = "Italian"
    translator: str = os.getenv("KT3_TRANSLATOR", "gemini")
    status: str = "queued"  # queued | running | done | error
    progress: int = 0
    total: int = 0
    message: str = ""
    error: str = ""
    inputs: list[Path] = field(default_factory=list)
    outputs: list[Path] = field(default_factory=list)
    archive: Path | None = None


JOBS: dict[str, Job] = {}
LOCK = threading.Lock()


def require_token(
    x_api_key: str | None = Header(default=None),
    token: str | None = None,  # query param, used by the download link
) -> None:
    if TOKEN and TOKEN not in (x_api_key, token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def _safe_name(name: str) -> str:
    return Path(name.replace("\\", "/")).name


def _expand_inputs(job: Job) -> list[Path]:
    """Expand archives into images, keeping the original order."""
    from modules.utils import archives  # existing helper in the fork

    images: list[Path] = []
    for p in job.inputs:
        if p.suffix.lower() in {".zip", ".cbz"}:
            folder = p.with_suffix("")
            folder.mkdir(parents=True, exist_ok=True)
            fn = getattr(archives, "extract_archive", None) or getattr(archives, "extract", None)
            if fn is None:
                raise RunnerError("No archive extractor found in modules.utils.archives")
            fn(str(p), str(folder))
            images.extend(sorted(x for x in folder.rglob("*") if x.suffix.lower() in ALLOWED_SUFFIXES - {".zip", ".cbz"}))
        else:
            images.append(p)
    return images


def _run_job(job: Job) -> None:
    try:
        with LOCK:
            job.status = "running"
            job.message = "Preparing pages…"
        images = _expand_inputs(job)
        job.total = len(images)
        if not images:
            raise RunnerError("No supported images found")

        runner = JobRunner(
            source_lang=job.source_lang,
            target_lang=job.target_lang,
            translator=job.translator,
        )

        def on_progress(done: int, total: int, message: str) -> None:
            with LOCK:
                job.progress = done
                job.total = total or job.total
                job.message = message

        outputs = runner.process(images, on_progress)

        out_dir = UPLOAD_ROOT / job.id / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        for src, img in zip(images, outputs):
            dest = out_dir / f"{src.stem}_translated.png"
            img.save(dest)

        import zipfile

        archive = out_dir.parent / "result.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(out_dir.glob("*.png")):
                zf.write(f, f.name)

        with LOCK:
            job.outputs = sorted(out_dir.glob("*.png"))
            job.archive = archive
            job.progress = job.total
            job.status = "done"
            job.message = f"Done: {len(job.outputs)} page(s)"
    except Exception as exc:  # noqa: BLE001 - job errors must be reported to the UI
        with LOCK:
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            job.message = "Failed"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "auth": bool(TOKEN), "jobs": len(JOBS)}


@app.post("/api/jobs")
async def create_job(
    files: list[UploadFile] = File(...),
    source_lang: str = "Japanese",
    target_lang: str = "Italian",
    translator: str = os.getenv("KT3_TRANSLATOR", "gemini"),
    _: None = Depends(require_token),
) -> JSONResponse:
    if not files or len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Provide 1–{MAX_FILES} files")

    job = Job(id=uuid.uuid4().hex[:12], source_lang=source_lang, target_lang=target_lang, translator=translator)
    folder = UPLOAD_ROOT / job.id / "input"
    folder.mkdir(parents=True, exist_ok=True)

    for upload in files:
        name = _safe_name(upload.filename or "image.png")
        if Path(name).suffix.lower() not in ALLOWED_SUFFIXES:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {name}")
        data = await upload.read()
        (folder / name).write_bytes(data)
        job.inputs.append(folder / name)

    with LOCK:
        JOBS[job.id] = job
    executor.submit(_run_job, job)
    return JSONResponse({"id": job.id, "status": job.status}, status_code=202)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, _: None = Depends(require_token)) -> dict[str, Any]:
    with LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Unknown job")
        return {
            "id": job.id,
            "status": job.status,
            "progress": job.progress,
            "total": job.total,
            "message": job.message,
            "error": job.error,
            "pages": len(job.outputs),
        }


@app.get("/api/jobs/{job_id}/result")
def get_result(job_id: str, _: None = Depends(require_token)) -> FileResponse:
    with LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Unknown job")
        if job.status != "done" or job.archive is None:
            raise HTTPException(status_code=409, detail="Result not ready")
        path = job.archive
    return FileResponse(path, filename="KomicTranslate3_translated.zip", media_type="application/zip")


app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
