# Manual test checklist

Automated checks cover a lot (pytest tiers, Vitest, Playwright smoke, axe-core on every page in
light and dark mode, CSP, wording). They cannot judge how the app *feels* to use with a keyboard,
a screen reader, a printer or a tablet. Run this checklist before a release or demo, and after
any change to layout, forms or the report.

GlucoGuard AI is a research prototype, not for clinical diagnosis. Use only the fictional example
patients (the "Load an example" buttons on Assess) or the API's upload templates; never real patient data.

## Setup

1. Start the API on SQLite and the built frontend (not the dev server, so the production CSP
   applies):

   ```bash
   # terminal 1 (repository root)
   DATABASE_URL=sqlite:///var/manual.db DATABASE_URL_DIRECT= python scripts/run_api.py
   # terminal 2
   cd frontend && npm run build && npm run preview -- --port 5180
   ```

2. Open http://localhost:5180 in a current Chrome / Edge, and repeat the starred (★) items in
   Firefox.
3. Record the date, commit (`git rev-parse --short HEAD`), browser and result of each item in
   the log at the end.

## 1. Keyboard-only flow (no mouse) ★

- [ ] `Tab` from the address bar reaches the skip link first; `Enter` moves focus to the main
      content.
- [ ] Every interactive element shows a visible focus ring; the focus order follows the visual
      order on Home, Assess, Report, Batch, Models and About.
- [ ] Main navigation and the theme toggle work with `Enter` / `Space`.
- [ ] **Assess:** load the "P4 Hospital discharge" example; move through all form steps with
      the step buttons; change a numeric field, a yes/no field and a select; submit with
      "Get report". Validation errors are announced next to their field and focus is not lost.
      `Tab` moves through each step's inputs in the order of
      [manual_test_sheet.md](manual_test_sheet.md).
- [ ] **Example patients:** for P1–P5, check the values and expected outputs in
      [manual_test_sheet.md](manual_test_sheet.md) (generated from configs/form_layout.yaml and
      demo_data/super_cases.json).
- [ ] **Report:** reach every module card, the explanation details, "Prepared for" and
      "Download PDF".
- [ ] **Batch:** the file chooser opens from the keyboard; upload the combined template; the
      results table scrolls horizontally with the arrow keys once focused; "Details for row N"
      opens the row dialog; `Esc` closes it and focus returns to the same button.
- [ ] **Models:** arrow keys move between model tabs; "Show as table" opens with `Enter`.
- [ ] No keyboard trap anywhere (dialogs release focus when closed).

## 2. Screen-reader spot check ★

Use NVDA (Windows) or VoiceOver (macOS) for 10-15 minutes.

- [ ] The research-prototype notice in the footer is read on every page.
- [ ] Headings form a sensible outline (one `h1` per page); landmarks: banner, navigation,
      main, contentinfo.
- [ ] Form fields read their label, unit and range; errors are announced.
- [ ] Status badges read as words ("OK", "Not applicable", "Insufficient data"), not only as
      colour or icon; risk tiers read their category text.
- [ ] Explanation factors read their direction in words ("associated with a higher estimated
      risk") and their share, never raw SHAP values.
- [ ] Charts are skipped (they are decorative and inert) and their "Show as table" view reads
      as a table with headers.
- [ ] Batch job progress is announced while the job runs and when it finishes.

## 3. Print to PDF

- [ ] From the Report page, type a "Prepared for" label, then **Download PDF** → "Save as PDF"
      (A4). The suggested name is `GlucoGuard_Report_<PatientID>_<date>.pdf`.
- [ ] Every page has the header (logo, "Research prototype — not for clinical diagnosis.",
      report ID, patient ID, generated time) and the footer ("Page X of Y", version, notice).
      The notice appears nowhere else in the printout; the demo notice prints once on page 1.
- [ ] Page 1 holds the "At a glance" table and data completeness; "Information provided"
      starts a new page and lists the inputs in form order; "How to read this report" is last.
- [ ] No blank or nearly blank pages; table rows and sub-card headings are not split.
- [ ] Navigation, footer, theme toggle, buttons and research-view controls are not printed;
      the "Prepared for" label is.
- [ ] Text, chips and tiers stay legible in greyscale (icons, borders and patterns, not colour
      alone).
- [ ] Repeat once with the dark theme active: the printout is still light-on-white.
- [ ] Compare with the sample PDFs in [documentation/sample_reports/](../sample_reports/).

## 4. Dark mode

- [ ] Toggle dark mode on every page; the choice persists for the session only (it is not stored
      on disk; reloading returns to the system preference).
- [ ] Text, tier badges, direction bars (orange / blue with arrows and words) and chart lines
      stay readable; no white flashes on navigation.
- [ ] Focus rings are visible on dark surfaces.
- [ ] Windows "High contrast" / forced-colours mode: content is usable, badges keep their text.

## 5. Tablet width

Use the browser's device toolbar at 768 × 1024 (portrait) and 1024 × 768 (landscape), plus one
real tablet if available.

- [ ] No horizontal page scroll; wide tables scroll inside their own frame.
- [ ] Navigation wraps without overlapping the logo or theme toggle.
- [ ] Form steps, the report cards and the batch upload area fit and stay usable by touch
      (targets at least 24 × 24 px).
- [ ] Row-detail dialog fits the viewport and can be closed.
- [ ] Zoom to 200 % at desktop width: content reflows without loss (WCAG 1.4.10).

## 6. Wording and disclaimers (spot check)

- [ ] Every result screen, the printed report and both batch downloads (CSV: `*_disclaimer`
      columns; XLSX: "about" sheet) carry the research-prototype disclaimer.
- [ ] Explanations say "associated with", never "causes"; no advice is addressed to the
      reader.
- [ ] The one allowed exception appears only where expected and word for word: Module A's
      screening recommendation **"Consider an HbA1c or fasting glucose test"** (the
      `recommend_lab_test` flag) on the report card, in the batch results and in the batch
      downloads.

**Allowlisted exception (screening recommendation).** "Consider an HbA1c or fasting glucose
test" is advice-like wording kept on purpose. It is Module A's pre-registered screening
recommendation, decided 2026-12-05 (configs/module_a_training.yaml, decisions log in
CLAUDE.md). It prompts a lab test and is not a diabetes prediction or diagnosis. It is part of
the API output, so changing it would change prediction output. `tests/test_wording.py` lists it
in `ALLOWED` with this reason, and `test_lab_test_prompt_is_pinned` fails if the text changes.
Any other "consider", "recommend" or causal wording fails the test.

## Log

| Date | Commit | Browser / AT / device | Sections run | Result and issues |
|---|---|---|---|---|
| | | | | |
