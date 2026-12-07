# Sample patient reports

Printed reports (A4 PDF) of the fictional example patients P1–P5
(demo_data/super_cases.json). Research prototype, not a clinical diagnosis tool.

They are written by the Playwright print test with the real models on a local SQLite API:

```
cd frontend
npm run build
SCREENSHOTS=1 npx playwright test e2e/print.spec.ts
```

The report ID is random and the "Generated" time is the time of the run, so these change on
every refresh. The probabilities and categories in them are the expected outputs listed in
[../testing/manual_test_sheet.md](../testing/manual_test_sheet.md).
