# Demo guide (7–10 minutes)

For presenting GlucoGuard AI to examiners or reviewers. GlucoGuard AI is a research prototype,
not a clinical diagnosis tool. Use only the built-in fictional examples or made-up values, never
real patient information.

## Before the demo

| When | Check |
|---|---|
| The day before | Open the live demo (README "Live demo" link) and run `python scripts/smoke_test_deploy.py <url> --skip-burst`; all checks must pass. Free Spaces sleep: open the site a few minutes before presenting, since the first visit after sleep waits for a cold start. |
| Prepare files | Download the combined CSV template from the Batch page in advance; duplicate its example row a few times with different `patient_id` values. |
| Prepare the backup | Start the local container once (section "Backup plan") so the image is built. |
| Browser | One window, zoom 100–125 %, light mode (switch to dark mode during the demo if asked); close other tabs. |

## Script

| Time | Page | Do | Say |
|---|---|---|---|
| 0:00–0:45 | **Home** | Point at the footer notice. | "Three engines, Detect → Protect → Predict, built only on public data. It is a research prototype: the footer says so on every page, and this public demo takes fictional data only (the form says so too)." |
| 0:45–2:30 | **Assessment** | Click **Load an example → P4 Hospital discharge**. Walk through the steps (patient & demographics, body measurements, blood pressure, lab results, lifestyle & history, diabetes, hospital encounter): `*` marks the fields required for the modules that will run (the stars follow the diagnosis and the discharge switch; "Get report" waits until all are filled), computed values such as BMI appear read-only in place, HbA1c appears only for a diagnosed patient, and the diagnosis box shows the ICD-9 name (428 · Heart failure). Open **Review** (the per-module checklist) and submit. | "The checklist shows which modules will answer: this patient has diagnosed diabetes and a hospital encounter, so Module B and Module C apply and Module A says *not applicable* instead of guessing." |
| 2:30–4:30 | **Report** | Show each module's card: probability, risk category, the threshold it was compared with, the top factors (direction and share), the model version. Open **Research view** briefly. Show **Download PDF** (A4: summary, information provided, module details, how to read). | "Explanations show which inputs pushed the estimate up or down and their share, never raw SHAP values. These are associations in survey data, not causes. The research view shows the full kidney model and the exploratory survival model, which are not part of the default report." |
| 4:30–6:00 | **Batch** | Upload the prepared CSV with the combined module; wait for the job; open one row's detail; download the CSV. | "Batch jobs run in the background; each row has its own status. Downloads repeat the research notice and, on the public demo, the 'do not enter real patient information' notice." |
| 6:00–8:00 | **Model performance** | Open Module A elevated risk, then the kidney card. Show the test ROC-AUC with its confidence interval, the calibration plot and the subgroup table. | "These are results on test sets that were opened exactly once, after every model and threshold was fixed. The reduced kidney model is the headline because the full model uses BUN, a kidney-function marker. Subgroups with lower discrimination are flagged, for example adults aged 60 and over." |
| 8:00–9:00 | **Methods & limitations** | Scroll through the limitations and references. | "Cross-sectional labels, a same-survey test cycle, a 1999–2008 hospital database, a changed blood-pressure method: what the results cannot show is written down next to what they show." |
| 9:00–10:00 | API docs (`/api/v1/docs`) | Show the combined endpoint and its example. | "The UI has no model logic; everything comes from this API, which other systems could call." |

Short version (7 minutes): skip the research view and the API docs.

## Backup plan (local Docker)

If the live demo is down or the network fails:

1. On the presenting laptop, with Docker Desktop running and the model bundle in `dist/`
   (`python scripts/package_models.py`, or the downloaded release asset):

   ```bash
   docker compose up -d          # uses .env: POSTGRES_PASSWORD and
                                 # MODELS_RELEASE_URL=file:///bundle/glucoguard-models-v1.0.0.zip
   python scripts/smoke_test_deploy.py http://127.0.0.1:7860 --wait-ready 300 --skip-burst
   ```

2. Open <http://127.0.0.1:7860> and follow the same script. Everything works offline once the
   image is built.
3. Last resort: the screenshots in `documentation/screenshots/` and the final report.

## Ten likely questions and honest answers

1. **Is this a diagnostic tool?** No. It ranks people by how likely a lab-defined condition is
   (Module A), describes associations with complications (Module B) and estimates readmission
   risk (Module C). None of it has been validated clinically, and the HbA1c-based labels are
   single measurements, not diagnoses.
2. **How do you know there is no data leakage?** Label-generating variables (HbA1c, glucose,
   diagnosis questions) are forbidden inputs in Module A and tests enforce it; preprocessing is
   fitted on TRAIN only; Module C splits by patient; test splits are hash-checked and refused by
   the training code; the test sets were evaluated once under a plan committed beforehand
   (`reports/evaluation/TEST_RUN.json`).
3. **Why logistic regression almost everywhere instead of gradient boosting?** The selection
   rules, fixed before training, prefer the simplest model when candidates are tied on
   cross-validation. On the test sets the boosted models were not reliably better; for the
   kidney indicator logistic regression was clearly better, for retinopathy XGBoost was slightly
   better. We report all candidates and did not switch after seeing test results.
4. **Your readmission ROC-AUC is about 0.67. Is that useful?** It is modest. At the
   high-sensitivity threshold the model flags most encounters with a low PPV, so it would only
   make sense as a prioritisation aid, if at all, and only after validation on current data from
   the hospitals that would use it.
5. **NHANES is cross-sectional. Can Module B predict complications?** No. Module B describes
   associations with complications present at the survey visit. Forecasting needs longitudinal
   data (MIMIC-IV, ACCORD, UK Biobank are listed as future work).
6. **Why is the neuropathy result flagged?** Its validation score was unusually high compared with
   cross-validation and its test set is small, so the test score fell back. Its data are from
   1999–2004 and it is tested on a held-out split of the same years.
7. **What about fairness?** Subgroup performance is reported for every model; groups more than
   0.05 below the overall ROC-AUC (with enough cases) are flagged, mostly older adults and some
   race/ethnicity groups. Nothing was tuned per group; the gaps are a stated limitation.
8. **Are the explanations causal?** No. SHAP describes how each model uses its inputs. Correlated
   inputs share credit and some signs are counter-intuitive (collinear blood-pressure inputs), which
   the XAI report documents.
9. **What happens to the data I enter?** The browser keeps it in memory only; the API stores
   outputs and model versions, not inputs (`STORE_INPUTS=false`); batch result files are deleted
   after 24 hours; logs hold no field values. The public demo still asks for fictional data only.
10. **Can I reproduce your results?** Yes: `documentation/reproduce.md` rebuilds everything from
    public data; `scripts/verify_reproducibility.py` rebuilt the datasets and retrained one model
    per module with byte-identical results, and CI checks that every number in the README and
    the final report appears in the committed result files.
