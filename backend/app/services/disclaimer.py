"""API-level disclaimer (each module response also carries its predictor's own disclaimer)."""

DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. These estimates come from models "
    "trained on survey and historical hospital data; they do not diagnose any condition and do "
    "not replace clinical judgement."
)

__all__ = ["DISCLAIMER"]
