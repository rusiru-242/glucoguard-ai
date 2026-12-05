# Dataset card – Pima Indians Diabetes

| | |
|---|---|
| **Original source** | National Institute of Diabetes and Digestive and Kidney Diseases (NIDDK); historically distributed by the UCI Machine Learning Repository |
| **Download source** | <https://raw.githubusercontent.com/plotly/datasets/master/diabetes.csv> |
| **Fallback** | OpenML dataset 37 via `sklearn.datasets.fetch_openml(data_id=37)` (columns renamed to match) |
| **Format** | CSV |
| **Local path** | `datasets/early_detection/external/pima/diabetes.csv` |
| **Used by** | Module A – **limited external sanity check only** |
| **Download** | `python scripts/download_pima.py` |
| **Validation** | 768 rows, 9 columns including `Outcome` (as documented by the source) |

## Terms of use

The plotly/datasets copy does not state separate terms for this file. The data originate from
NIDDK and are widely redistributed for research and teaching. Use for non-commercial research
only, cite the original study, and confirm terms before any redistribution.

## Population

Women aged 21 and over of Pima Indian heritage living near Phoenix, Arizona.

## Variables

`Pregnancies`, `Glucose`, `BloodPressure`, `SkinThickness`, `Insulin`, `BMI`,
`DiabetesPedigreeFunction`, `Age`, `Outcome` (diabetes, 0/1).

## Known limitations

- **Narrow population** (one sex, one community, age 21 and over). Results do not generalise to
  the NHANES population.
- **Includes plasma glucose** (an oral glucose tolerance test value), a label-defining
  measurement that Module A excludes from its inputs. Feature sets therefore differ, and the
  dataset can only serve as a limited sanity check, not as external validation.
- **Physiologically impossible zeros** (e.g. `BloodPressure`, `BMI`, `Insulin` = 0) encode
  missing values.
- Old and small; label definition and time frame differ from NHANES.

## Citation

Smith, J. W., Everhart, J. E., Dickson, W. C., Knowler, W. C., & Johannes, R. S. (1988). Using
the ADAP learning algorithm to forecast the onset of diabetes mellitus. *Proceedings of the
Annual Symposium on Computer Applications in Medical Care*, 261-265.
