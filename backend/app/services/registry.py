"""Model registry: loads the three predictors once and describes every served model.

The predictors verify each model file against the ``model_sha256`` in its metadata.json when
they load; the registry also loads the research and exploratory Module B models and checks that
every explained model has its TRAIN background record (``xai_background.json``), so a missing
or changed file fails at startup rather than on the first request.

The registry holds no ML logic: probabilities, categories and explanations come from the
predictors; metrics come from model metadata and reports/evaluation/dashboard (Phase 07).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from modules.complication_intelligence.prediction.predictor import (
    COMPLICATIONS,
    MODEL_DIRS,
    RESEARCH_MODELS,
    SURVIVAL,
    ModuleBPredictor,
)
from modules.early_detection.prediction.predictor import PRIMARY, SECONDARY, ModuleAPredictor
from modules.hospital_outcome.prediction.predictor import LABEL, ModuleCPredictor
from shared.explainability.background import JSON_NAME
from shared.explainability.support import ModelExplanations

MODULES = ("A", "B", "C")
MODULE_NAMES = {"A": "early_detection", "B": "complications", "C": "readmission"}
MODEL_ID_RE = re.compile(r"^module_[abc]\.[a-z0-9_]{1,64}$")


class RegistryError(RuntimeError):
    """A model, its metadata or its explanation background is missing or does not match."""


@dataclass(frozen=True)
class ModulePaths:
    """Where one module's models live (``models_dir``) and the project root they belong to."""

    models_dir: Path
    root: Path


def default_paths(project_root: Path) -> dict[str, ModulePaths]:
    m = project_root / "models"
    return {
        "A": ModulePaths(m / "module_a", project_root),
        "B": ModulePaths(m / "module_b", project_root),
        "C": ModulePaths(m / "module_c", project_root),
    }


def _read_json(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


class ModelRegistry:
    def __init__(
        self,
        a: ModuleAPredictor,
        b: ModuleBPredictor,
        c: ModuleCPredictor,
        reports_dir: Path,
        paths: dict[str, ModulePaths],
    ) -> None:
        self.a, self.b, self.c = a, b, c
        self.reports_dir = reports_dir
        self.paths = paths
        self._dashboard = _read_json(reports_dir / "evaluation" / "dashboard" / "index.json")

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(
        cls,
        project_root: Path,
        paths: dict[str, ModulePaths] | None = None,
        reports_dir: Path | None = None,
        check_backgrounds: bool = True,
    ) -> ModelRegistry:
        paths = paths or default_paths(project_root)
        try:
            a = ModuleAPredictor(paths["A"].models_dir, root=paths["A"].root)
            b = ModuleBPredictor(paths["B"].models_dir, root=paths["B"].root)
            _ = b.research_models, b.survival  # load (and hash-check) on startup, not lazily
            c = ModuleCPredictor(paths["C"].models_dir, root=paths["C"].root)
        except (FileNotFoundError, KeyError, ValueError, RuntimeError) as exc:
            raise RegistryError(f"{type(exc).__name__}: {exc}") from exc
        reg = cls(a, b, c, reports_dir or project_root / "reports", paths)
        if check_backgrounds:
            missing = [
                str(e.model_dir / JSON_NAME)
                for e in reg.explainers()
                if not (e.model_dir / JSON_NAME).exists()
            ]
            if missing:
                raise RegistryError(
                    f"explanation backgrounds missing (run scripts/explain_models.py "
                    f"--backgrounds): {missing}"
                )
        return reg

    def warm(self) -> None:
        """Build every explainer now (backgrounds loaded once, before requests run in threads)."""
        for e in self.explainers():
            _ = e.explainer

    def explainers(self) -> list[ModelExplanations]:
        return [*self.a.explanations.values(), *self.b.explanations.values(), self.c.explanations]

    # ------------------------------------------------------------------ versions
    def versions(
        self, module: str, include_research: bool = False, exploratory: bool = False
    ) -> dict[str, str]:
        """``{model_id: version}`` of the models a module's response is built from."""
        if module == "A":
            return {
                f"module_a.{PRIMARY}": self.a.primary.version,
                f"module_a.{SECONDARY}": self.a.secondary.version,
            }
        if module == "B":
            out = {f"module_b.{MODEL_DIRS[n]}": self.b.models[n].version for n in COMPLICATIONS}
            if include_research:
                out |= {
                    f"module_b.{d}": self.b.research_models[k].version
                    for k, d in RESEARCH_MODELS.items()
                }
            if exploratory:
                out[f"module_b.{SURVIVAL}"] = self.b.survival.version
            return out
        if module == "C":
            return {f"module_c.{LABEL}": self.c.m.version}
        raise KeyError(module)

    def all_versions(self) -> dict[str, str]:
        return {
            **self.versions("A"),
            **self.versions("B", include_research=True, exploratory=True),
            **self.versions("C"),
        }

    # ------------------------------------------------------------------ positive categories
    def high_risk_categories(self) -> dict[str, str]:
        """Category that marks a "high risk" row per model key, read from metadata.

        A: the primary model's positive category; B: each complication model's positive
        category; C: the "high" risk tier (top 20 %, capacity threshold).
        """
        out = {"A": self.a.primary.categories["positive"]}
        for n, m in {**self.b.models, **self.b.research_models}.items():
            out[f"B.{n}"] = m.categories["positive"]
        out["C"] = str(self.c.m.metadata["risk_tiers"]["names"]["high"])
        return out

    # ------------------------------------------------------------------ descriptions
    def _test_entry(self, model_id: str) -> dict[str, Any] | None:
        if not self._dashboard:
            return None
        return next((m for m in self._dashboard["models"] if m["id"] == model_id), None)

    def _entry(
        self,
        model_id: str,
        module: str,
        meta: dict[str, Any],
        role: str,
        served_by_default: bool,
        thresholds: dict[str, float],
    ) -> dict[str, Any]:
        val = meta.get("validation_metrics") or {}
        validation: dict[str, Any] = {}
        if "val" in val:
            validation = {
                k: val["val"].get(k) for k in ("roc_auc", "pr_auc", "brier", "prevalence")
            }
            if "val_ci" in val:
                validation["ci"] = val["val_ci"]
        elif "c_index" in val:
            validation = {"c_index": val["c_index"]}
        test: dict[str, Any] | None = None
        t = self._test_entry(model_id)
        if t is not None:
            test = {
                "roc_auc": t["test_roc_auc"],
                "pr_auc": t["test_pr_auc"],
                "roc_auc_drop_flagged": t["roc_auc_drop_flagged"],
                "calibration_flags": t["calibration_flags"],
                "flagged_subgroups": t["flagged_subgroups"],
            }
        elif self._dashboard and model_id.endswith(SURVIVAL):
            test = {"exploratory": self._dashboard["extras"].get("survival_exploratory")}
        return {
            "id": model_id,
            "module": module,
            "label": meta.get("label"),
            "model_type": meta.get("model_type"),
            "version": meta.get("version"),
            "role": role,
            "selected": True,
            "primary": role == "primary",
            "served_by_default": served_by_default,
            "thresholds": {k: round(v, 4) for k, v in thresholds.items()},
            "validation": validation,
            "test": test,
            "evaluation_available": self.evaluation_path(model_id).exists(),
            "global_explanation_available": self.global_explanation_path(model_id).exists(),
        }

    def describe(self) -> list[dict[str, Any]]:
        """Every served model, in module order (headline metrics only)."""
        a, b, c = self.a, self.b, self.c
        out = [
            self._entry(
                f"module_a.{PRIMARY}",
                "A",
                a.primary.metadata,
                "primary",
                True,
                {"primary": a.primary.threshold},
            ),
            self._entry(
                f"module_a.{SECONDARY}",
                "A",
                a.secondary.metadata,
                "secondary",
                True,
                {"recommend_lab_test": a.secondary.threshold},
            ),
        ]
        for n in COMPLICATIONS:
            m = b.models[n]
            out.append(
                self._entry(
                    f"module_b.{MODEL_DIRS[n]}",
                    "B",
                    m.metadata,
                    "primary",
                    True,
                    {"primary": m.threshold},
                )
            )
        for _key, d in RESEARCH_MODELS.items():
            m = b.research_models[_key]
            out.append(
                self._entry(
                    f"module_b.{d}", "B", m.metadata, "research", False, {"primary": m.threshold}
                )
            )
        out.append(
            self._entry(f"module_b.{SURVIVAL}", "B", b.survival.metadata, "exploratory", False, {})
        )
        out.append(
            self._entry(
                f"module_c.{LABEL}",
                "C",
                c.m.metadata,
                "primary",
                True,
                {"primary": c.m.primary_threshold, "capacity": c.m.capacity_threshold},
            )
        )
        return out

    def evaluation_path(self, model_id: str) -> Path:
        if not MODEL_ID_RE.match(model_id):
            raise KeyError(model_id)
        return self.reports_dir / "evaluation" / "dashboard" / f"{model_id}.json"

    def global_explanation_path(self, model_id: str) -> Path:
        if not MODEL_ID_RE.match(model_id):
            raise KeyError(model_id)
        return self.reports_dir / "xai" / model_id / "global_importance.json"


__all__ = [
    "MODEL_ID_RE",
    "MODULES",
    "MODULE_NAMES",
    "ModelRegistry",
    "ModulePaths",
    "RegistryError",
    "default_paths",
]
