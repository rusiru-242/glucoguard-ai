---
title: GlucoGuard AI
emoji: 🩺
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Research prototype for diabetes risk estimates
---

# GlucoGuard AI (public research demo)

**Research prototype: not a clinical diagnosis tool.** This public demo is for trying the
software with fictional data. **Do not enter real patient information.**

GlucoGuard AI estimates three things from routine data:

- **Module A:** elevated HbA1c risk in adults without diagnosed diabetes (NHANES);
- **Module B:** associations with kidney, cardiovascular, eye and nerve complications in adults
  with diagnosed diabetes (NHANES);
- **Module C:** 30-day readmission risk at hospital discharge (UCI Diabetes 130-US Hospitals).

Each estimate comes with the model version, a plain-language explanation of its main factors
and the evaluation results on an independent test set. NHANES is cross-sectional survey data:
Modules A and B describe associations, not forecasts of future disease.

- Source code, documentation and limitations: <https://github.com/rusiru-242/glucoguard-ai>
- API documentation: `/api/v1/docs` on this Space

This Space is built from the repository's `Dockerfile`. At start the container downloads the
trained models from the GitHub release and checks every file's SHA-256 before serving. This
README is copied from `deploy/hf-space/README.md` when the Space is updated
(documentation/deployment.md).
