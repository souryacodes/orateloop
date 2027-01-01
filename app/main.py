"""FastAPI entry point for orateloop."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import __version__, agent, db
from app.metrics import (
    attempt_issues,
    compute_metrics,
    skill_severities,
    weakest_skill,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="OrateLoop API",
    version=__version__,
    description=(
        "Self-improving speaking coach API. Scores are computed in code; "
        "coaching text has a deterministic rule-based fallback."
    ),
)


class ScoreRequest(BaseModel):
    transcript: str = ""
    duration_sec: float = Field(ge=0)
    long_pauses: int = Field(ge=0)


class DiagnoseRequest(BaseModel):
    user_id: str = Field(min_length=1)
    task_type: str = Field(min_length=1)
    transcript: str = ""
    duration_sec: float = Field(ge=0)
    long_pauses: int = Field(ge=0)
    memory: bool = True


class VerifyRequest(BaseModel):
    experience_id: int
    user_id: str = Field(min_length=1)
    transcript: str = ""
    duration_sec: float = Field(ge=0)
    long_pauses: int = Field(ge=0)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/score")
def score_attempt(payload: ScoreRequest) -> dict:
    metrics = compute_metrics(
        payload.transcript,
        payload.duration_sec,
        payload.long_pauses,
    )
    issues = attempt_issues(payload.duration_sec, metrics["word_count"])
    weak = weakest_skill(metrics)
    severities = skill_severities(metrics)

    return {
        **metrics,
        "valid": not issues,
        "invalid_reasons": issues,
        "weakest_skill": weak,
        "weakest_severity": severities[weak] if weak else 0.0,
    }


@app.post("/api/diagnose")
def diagnose_attempt(payload: DiagnoseRequest) -> dict:
    return agent.diagnose(
        payload.user_id,
        payload.task_type,
        payload.transcript,
        payload.duration_sec,
        payload.long_pauses,
        memory=payload.memory,
    )


@app.post("/api/verify")
def verify_attempt(payload: VerifyRequest) -> dict:
    try:
        return agent.verify_experience(
            payload.experience_id,
            payload.user_id,
            payload.transcript,
            payload.duration_sec,
            payload.long_pauses,
        )
    except agent.ExperienceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except agent.ExperienceAlreadyVerifiedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.delete("/api/user/{user_id}")
def delete_user_data(user_id: str) -> dict:
    deleted = db.delete_user(user_id)
    return {"status": "deleted", "user_id": user_id, "deleted": deleted}


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
