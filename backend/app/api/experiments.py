"""Experiment registry: reproducible benchmark outputs written by
``scripts/run_benchmark.py`` into research/experiments/<id>.json.

These endpoints are public: the files contain only results computed on the
public UCI dataset and synthetic scenarios — never tenant data."""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ..core.config import get_settings

router = APIRouter(prefix="/experiments", tags=["experiments"])
_ID = re.compile(r"^[A-Za-z0-9_\-]{1,80}$")


def experiments_dir() -> Path:
    return get_settings().experiments_dir


def load_experiment(exp_id: str) -> dict:
    if not _ID.match(exp_id):
        raise HTTPException(422, "Invalid experiment id")
    base = experiments_dir().resolve()
    path = (base / f"{exp_id}.json").resolve()
    if path.parent != base or not path.is_file():
        raise HTTPException(404, "Experiment not found")
    return json.loads(path.read_text(encoding="utf-8"))


def list_experiments() -> list[dict]:
    d = experiments_dir()
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        meta = data.get("meta", {})
        out.append({"id": p.stem, "name": meta.get("name", p.stem), "kind": meta.get("kind"),
                    "timestamp": meta.get("timestamp"), "dataset": meta.get("dataset"),
                    "dataset_version": meta.get("dataset_version"), "seed": meta.get("seed"),
                    "n_products": meta.get("n_products")})
    # newest run first, by the timestamp recorded in the experiment itself
    # (file mtimes are not preserved by git checkouts or deployments)
    out.sort(key=lambda e: e.get("timestamp") or "", reverse=True)
    return out


@router.get("")
def index():
    return {"items": list_experiments()}


@router.get("/{exp_id}")
def get(exp_id: str):
    return load_experiment(exp_id)


@router.get("/{exp_id}/export.json")
def export(exp_id: str):
    data = load_experiment(exp_id)
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{exp_id}.json"'})
