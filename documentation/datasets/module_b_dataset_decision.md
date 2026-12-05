# Module B – Complication Intelligence: dataset options and decision

**Date:** 2026-12-05 · **Status:** Decided (Phase 02) · **Owner:** GlucoGuard AI project

Module B estimates complication risk for people with **diagnosed diabetes**, with one model
each for kidney, cardiovascular, neurological and eye complications. This document compares
candidate data sources and records the decision.

## Options compared

| Option | Access | Design | Complications covered | Feasibility for this project |
|---|---|---|---|---|
| **NHANES cross-sectional complication indicators** (2011-2018; 1999-2004 for neuropathy) | Public download, no application | Cross-sectional survey | Kidney (urine albumin-to-creatinine ratio, serum creatinine → eGFR, "weak/failing kidneys"), CV (self-reported CHD, MI, angina, heart failure, stroke), eye (self-reported diabetic retinopathy), neuro (monofilament exam, 1999-2004 only) | **High.** Already downloaded with Module A data and fully scripted |
| **NHANES public-use Linked Mortality Files** | Public download, no application | Prospective follow-up of NHANES participants through 2019 | CV and all-cause mortality (time-to-event) | **High.** Joins on `SEQN`, so survival models are possible |
| **MIMIC-IV** (PhysioNet) | Credentialed access: PhysioNet account, CITI human-subjects training and a signed data use agreement; no redistribution | Longitudinal EHR of hospital, ICU and ED patients at a single U.S. academic centre | Diagnoses (ICD), labs and procedures across admissions | **Medium-low.** Credentialing takes time, and data must stay in an approved environment. Hospitalised, single-centre population |
| **ACCORD** (via NHLBI BioLINCC) | Application with research plan, IRB approval or exemption and a data use agreement; review period | Randomised trial in type 2 diabetes with high CV risk; adjudicated outcomes | CV events (adjudicated), kidney, eye (ACCORD-Eye) and neuropathy measures | **Low within project timeline.** Application overhead; trial population is not representative |
| **UK Biobank** | Approved-research application, access fee and institutional sign-off; data stay on the UKB research platform | Prospective cohort with linked hospital and death records | Incident CV, kidney, eye and neuro outcomes via linked records | **Low within project timeline.** Cost and approval time; UK population |

## What each option can and cannot claim

- **NHANES cross-sectional:** can estimate the *association* between current risk factors
  and the *presence* of a complication in a nationally sampled population. It **cannot**
  show that a model predicts *future* complications. Most complication labels are
  self-reported (CV, retinopathy) or single measurements (ACR, eGFR), so they are noisy and
  under-ascertained.
- **NHANES linked mortality:** can support time-to-event models for *cardiovascular death*
  (with prospective follow-up). It cannot capture non-fatal events. Follow-up ends in 2019, and
  some public-use values are perturbed, so it is suited to research-grade survival estimates,
  not clinical risk scores.
- **MIMIC-IV:** longitudinal hospital trajectories. Hospitalised patients only, a single
  centre, and outcomes depend on coding.
- **ACCORD:** high-quality adjudicated outcomes. A trial population under protocol care, so
  results do not generalise without care.
- **UK Biobank:** large prospective cohort with incident outcomes. Volunteer (healthy-cohort)
  bias and a UK population.

## Decision

**Use NHANES cross-sectional complication indicators + NHANES public-use Linked Mortality
Files for Module B.** MIMIC-IV, ACCORD (BioLINCC) and UK Biobank are **future work**, to be
pursued if credentialed access is obtained.

| Complication | Data | Label approach (to be finalised in Phase 03) | Model family |
|---|---|---|---|
| Kidney | NHANES 2011-2018 (ALB_CR, BIOPRO, KIQ_U) | Albuminuria (ACR) and/or reduced eGFR from serum creatinine; self-reported kidney disease | XGBoost / LightGBM (cross-sectional) |
| Cardiovascular | NHANES 2011-2018 (MCQ) + LMF | Self-reported CVD (cross-sectional) and CV death (`UCOD_LEADING` heart / cerebrovascular) during follow-up | XGBoost / LightGBM; Cox / survival models (lifelines) |
| Neurological | NHANES 1999-2004 (LEXPN) | Monofilament-based peripheral neuropathy | XGBoost / LightGBM (optional set) |
| Eye | NHANES 2011-2018 (DIQ) | Self-reported diabetic retinopathy | XGBoost / LightGBM |

### Rationale

1. Public, scripted and reproducible: one command downloads the data with checksums.
2. The same population and variable definitions as Module A, so pipelines can be shared.
3. Linked mortality adds a real prospective outcome for the CV model.
4. Access requirements for the alternatives do not fit the project timeline.

### Consequences and safeguards

- Documentation and UI must describe cross-sectional Module B outputs as *associations with
  current complication status*, not predictions of future complications. Only the LMF survival
  model has a prospective outcome.
- Eligibility: only participants with diagnosed diabetes. Others receive `not_applicable`.
- Labels that come from the same measurement as an input (e.g. ACR for the kidney label) must
  not be used as model inputs (leakage rule).
- The neuropathy model depends on the optional 1999-2004 set. If those files are unavailable,
  Module B returns `insufficient_data` for neuropathy.
