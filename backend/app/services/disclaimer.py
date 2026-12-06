"""API-level disclaimer (each module response also carries its predictor's own disclaimer)."""

DISCLAIMER = (
    "Research prototype - not a clinical diagnosis tool. These estimates come from models "
    "trained on survey and historical hospital data; they do not diagnose any condition and do "
    "not replace clinical judgement."
)

# PUBLIC_DEMO=true (the Docker image): added to every batch download (CSV column, XLSX "about"
# sheet). The frontend shows the same sentence on every page (components/ResearchBanner.tsx).
PUBLIC_DEMO_NOTICE = "Public research demo — do not enter real patient information."

__all__ = ["DISCLAIMER", "PUBLIC_DEMO_NOTICE"]
