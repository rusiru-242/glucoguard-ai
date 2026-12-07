# Data sources and their terms

The MIT licence in [LICENSE](LICENSE) covers the **code and documentation** of this repository.
It does not cover the datasets. **No raw or processed data is in the repository or the
release**: each dataset is downloaded from its publisher by a script in `scripts/`, which
checks it against committed checksums. Anyone who downloads the data must follow the
publisher's terms below.

The trained models in the release bundle (`glucoguard-models-v1.0.0.zip`) are derived from
these datasets. They hold fitted parameters, plus 500 TRAIN rows per model as SHAP backgrounds
(`xai_background.parquet`), so the dataset terms also apply to the bundle.

GlucoGuard AI is a research prototype, not a clinical diagnosis tool.

| Dataset | Used for | Terms | Dataset card |
|---|---|---|---|
| NHANES (CDC / NCHS), 1999-2004, 2011-2018, 2021-2023 | Modules A and B | NCHS data use restrictions | [nhanes.md](documentation/datasets/nhanes.md) |
| NHANES public-use Linked Mortality Files (2019) | Module B survival (exploratory) | NCHS data use restrictions | [nhanes_linked_mortality.md](documentation/datasets/nhanes_linked_mortality.md) |
| UCI Diabetes 130-US Hospitals, 1999-2008 (id 296) | Module C | CC BY 4.0 | [uci_diabetes_130.md](documentation/datasets/uci_diabetes_130.md) |
| Pima Indians Diabetes (NIDDK) | external sanity check of Module A | no licence stated by the download source | [pima.md](documentation/datasets/pima.md) |
| ICD-9-CM code titles (CMS v32; NCHS 2011 tabular list) | names in the form's diagnosis search box | US federal government publications; terms not checked further (see below) | – |

## NHANES and the Linked Mortality Files

- **Publisher.** US Centers for Disease Control and Prevention, National Center for Health
  Statistics (NCHS). Both are public-use files.
- **Terms.** Use is subject to the NCHS data use restrictions:
  <https://www.cdc.gov/nchs/data_access/restrictions.htm>. In summary, the data may be used only
  for statistical reporting and analysis. Users must:
  - make no attempt to learn the identity of any person or establishment in the data;
  - not link the data with other data in order to identify anyone;
  - report any inadvertent discovery of an identity to NCHS and not use or share it.
- **Public domain.** These are US government data, but the page above states no public-domain
  dedication, so none is claimed here.
- **Synthetic values.** The public-use mortality files contain some synthetic values: "For
  certain records, the follow-up time or underlying cause of death were substituted with
  synthetic values."
- **Citation.** The dataset cards above give the citations.

## UCI Diabetes 130-US Hospitals for Years 1999-2008

- **Publisher.** UCI Machine Learning Repository, dataset 296
  (<https://archive.ics.uci.edu/dataset/296>).
- **Licence.** Creative Commons Attribution 4.0 International (CC BY 4.0), as stated on the
  dataset page. Attribution is required.
- **Cite as.** Clore, J., Cios, K., DeShazo, J., & Strack, B. (2014). *Diabetes 130-US Hospitals
  for Years 1999-2008* [Dataset]. UCI Machine Learning Repository.
  <https://doi.org/10.24432/C5230J>, together with Strack et al. (2014), the study that
  describes the data (see the dataset card).

## Pima Indians Diabetes

- **Origin.** National Institute of Diabetes and Digestive and Kidney Diseases (NIDDK). It was
  historically distributed by the UCI Machine Learning Repository.
- **Download source.** <https://raw.githubusercontent.com/plotly/datasets/master/diabetes.csv>.
  The plotly/datasets repository carries an MIT licence, but it gives no separate terms or
  attribution for this file, and that licence cannot grant rights the repository does not hold.
  The OpenML copy (dataset 37) could not be checked: its page returned an error when this file
  was written (2026-12-06).
- **Use here.** Read-only, as a small external sanity check (three features). It is not used
  for training, and it is not redistributed. Confirm the terms before any redistribution.
- **Cite.** Smith, J. W., Everhart, J. E., Dickson, W. C., Knowler, W. C., & Johannes, R. S.
  (1988). Using the ADAP learning algorithm to forecast the onset of diabetes mellitus.
  *Proceedings of the Annual Symposium on Computer Applications in Medical Care*, 261-265.

## ICD-9-CM code titles (CMS and NCHS)

- **Files.** CMS "ICD-9-CM Diagnosis and Procedure Codes: Abbreviated and Full Code Titles",
  version 32 (`icd-9-cm-v32-master-descriptions.zip`), and the NCHS ICD-9-CM 2011 tabular list
  of diseases (`Dtab12.zip`). URLs and SHA-256 are pinned in configs/icd9_names.yaml; the files
  are downloaded by scripts/build_icd9_codes.py into a git-ignored folder.
- **Use here.** Only the official titles of the 874 ICD-9 codes that occur in the Module C
  TRAIN encounters are copied, into modules/hospital_outcome/prediction/icd9_codes.json, to
  label the form's diagnosis search box. They are not model inputs and change no prediction.
- **Terms.** Both are publications of US federal agencies (Centers for Medicare & Medicaid
  Services; CDC National Center for Health Statistics). No licence terms are shipped with the
  files, and their terms pages were not checked when this entry was written (2026-12-07).
  Confirm the terms before redistributing the title list outside this project.
