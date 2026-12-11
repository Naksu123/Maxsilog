# AutoValuate: A Machine Learning-Based Web Application for Used-Car Price Prediction and Market Analysis in Malaysia

[![Live Web App](https://img.shields.io/badge/Live%20Demo-maxsilog--car.vercel.app-2563EB?logo=vercel&logoColor=white)](https://maxsilog-car.vercel.app/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js 16](https://img.shields.io/badge/Frontend-Next.js%2016-black?logo=next.js&logoColor=white)](https://nextjs.org)
[![Scikit-Learn](https://img.shields.io/badge/ML-Scikit--Learn%201.4+-F7931E?logo=scikitlearn&logoColor=white)](https://scikit-learn.org)
[![Champion Test R²](https://img.shields.io/badge/Holdout%20Test%20R%C2%B2-0.8550-059669)](#7-model-performance-and-evaluation-metrics)
[![Tests Passing](https://img.shields.io/badge/Pytest-48%20Passed-10B981?logo=pytest&logoColor=white)](#15-testing-instructions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

**AutoValuate** is an end-to-end supervised machine learning regression pipeline and decoupled full-stack web application designed to estimate Malaysian secondary automotive asking prices (`List_Price` in Malaysian Ringgit, `RM`) and deliver interactive market intelligence.

- **Live Production Website:** <https://maxsilog-car.vercel.app/>
- **Public Source Repository:** <https://github.com/Naksu123/Maxsilog>

---

## Table of Contents
1. [Project Title & Overview](#1-project-title--overview)
2. [Project Overview & Research Context](#2-project-overview--research-context)
3. [Research Objectives (SO1–SO5)](#3-research-objectives-so1so5)
4. [Key System Features](#4-key-system-features)
5. [Machine Learning Methodology](#5-machine-learning-methodology)
6. [Dataset Information & Usage Permissions](#6-dataset-information--usage-permissions)
7. [Model Performance and Evaluation Metrics](#7-model-performance-and-evaluation-metrics)
8. [System Architecture & Folder Organization](#8-system-architecture--folder-organization)
9. [Technology Stack](#9-technology-stack)
10. [Installation & Clean-Copy Reproducibility](#10-installation--clean-copy-reproducibility)
11. [Backend Execution & Result Reproduction](#11-backend-execution--result-reproduction)
12. [Frontend Setup Instructions](#12-frontend-setup-instructions)
13. [Environment Variable Configuration](#13-environment-variable-configuration)
14. [API Documentation & Endpoints](#14-api-documentation--endpoints)
15. [Testing Instructions](#15-testing-instructions)
16. [Application Architecture & Visual Interfaces](#16-application-architecture--visual-interfaces)
17. [Deployment & Automated CI/CD](#17-deployment--automated-cicd)
18. [Project Limitations & Responsible Use](#18-project-limitations--responsible-use)
19. [Future Improvements & Troubleshooting](#19-future-improvements--troubleshooting)
20. [Authors, Course Context & Acknowledgments](#20-authors-course-context--acknowledgments)
21. [License and Citation Information](#21-license-and-citation-information)

---

## 1. Project Title & Overview

**Title:** *AutoValuate: A Machine Learning-Based Web Application for Used-Car Price Prediction and Market Analysis in Malaysia*  
**Course:** COPE0683X — Introduction to Data Science (College of Information Technology, University of Negros Occidental – Recoletos, Inc.)  
**Group:** `IDS_K42_9_MAKSILOG`

AutoValuate transforms noisy Malaysian automotive classified listings into reproducible, leakage-free valuation predictions equipped with error corridors, multi-model consensus comparisons, regional analytics, hire-purchase amortization simulation, and automated daily model governance.

---

## 2. Project Overview & Research Context

Malaysia's secondary car market exhibits severe price dispersion (`RM 10,300` to `RM 1,166,900`, positive skewness `3.09`) and pronounced valuation asymmetry between dealerships and retail buyers. AutoValuate operationalizes hedonic pricing theory and audited Scikit-Learn ensemble pipelines behind a responsive Next.js interface so everyday buyers, sellers, and researchers can examine fair-market screening estimates backed by transparent statistical diagnostics.

---

## 3. Research Objectives (SO1–SO5)

| Objective | Scope | Verified Outcome |
| :--- | :--- | :--- |
| **SO1: Dataset Profiling & Remediation** | Clean `2,500` raw ads, recover missing models via regex, audit skewness | Retained `2,483` clean rows (`99.32%`), Mean `RM 103,356` vs. Median `RM 68,400` |
| **SO2: Statistical Driver Analysis** | Check normality/variance & execute Pearson, Spearman, Welch *t*, Kruskal-Wallis | `Engine_Size` *r* = .55, `Vehicle_Age` *r* = −.46, Brand *H* = 1,161.68 (*p* < .001) |
| **SO3: Leakage Purge & Feature Eng.** | Remove `Monthly_Installment`; add Phase 2 features & fold-safe target encoding | Zero leakage verified by unit tests; CV MAE lowered by `RM 3,702` |
| **SO4: Model Benchmarking & Selection** | Compare 4 models via 5-fold CV (`n = 1,986`) and untouched holdout (`n = 497`) | Champion **Random Forest**: Holdout *R²* = `0.8550`, MAE = `RM 18,194.30`, MedAE = `RM 6,319.37` |
| **SO5: Web Operationalization** | Deploy FastAPI + Next.js platform with daily retraining, rollback, and bias audit | Live at <https://maxsilog-car.vercel.app/>; 48 automated backend tests passing |

---

## 4. Key System Features

- **Real-Time ML Price Valuation (`/predict`):** Single-vehicle price estimation across `37` automotive brands, `213` models, `6` body styles, `15` Malaysian states/federal territories, manufacturing year, odometer mileage, engine capacity (`L`), and transmission (`Automatic` / `Manual`), displaying `± 0.75 × CV MAE` screening bounds and side-by-side consensus across all 4 models.
- **Interactive Market Analytics (`/analytics`):** Live market KPIs, top vehicle models by volume/valuation, regional price disparities across 15 states, odometer vs. price distributions, and histogram breakdowns.
- **Model Benchmark & Methodology Viewer (`/benchmark`):** Side-by-side 5-fold cross-validation vs. untouched holdout metrics, feature-importance interpretability, and error diagnostics.
- **Malaysian Hire-Purchase Calculator (`/financing`):** Monthly loan amortization schedule adhering to flat-rate financing calculation conventions.
- **Authenticated Admin Lifecycle Portal (`/admin`):** Manual retraining trigger (`X-Admin-Key`), SHA-256 dataset fingerprinting with smart skipping, training/rollback audit logs, and 1-click atomic rollback to archived versions.

---

## 5. Machine Learning Methodology

AutoValuate strictly distinguishes **cross-validation model selection (`n = 1,986` training split)** from **untouched final holdout evaluation (`n = 497`, `random_state = 42`)**:

1. **Deterministic Cleaning (`backend/ml/pipeline.py`):**
   - Parsed currency strings (`RM 83,000` -> `83000.0`) and interval odometer strings (`70 - 75K KM` -> `72500.0`).
   - Recovered all `207` missing `Model` values (`8.28%`) via regular-expression extraction from `Description`.
   - Removed `0` duplicates and purged `17` non-luxury clerical entry outliers exceeding `RM 300,000`.
   - **Target Leakage Exclusion:** Permanently purged `Monthly_Installment` prior to partitioning because monthly installments are deterministically computed from asking prices.
2. **Phase 1 vs. Phase 2 Feature Pipeline:**
   - **Phase 1 (Midterm):** `8` base predictors (`Mileage`, `Vehicle_Age`, `Engine_Size`, `Mileage_Per_Year`, `Brand`, `Model`, `Gear_Type`, `State`) against raw RM targets.
   - **Phase 2 (Final-Term):** Expanded to `15` predictors adding `Log_Mileage`, `Age_Squared`, `Log_Age`, `Engine_Squared`, `Body_Type`, `Is_Luxury`, and `Brand_Median`, wrapping target estimation inside `TransformedTargetRegressor(func=np.log1p, inverse_func=np.expm1)`.
   - **Fold-Safe Target Encoding:** Custom picklable `BrandMedianEncoder(target_is_log=True)` executes exclusively *inside* each Scikit-Learn `Pipeline` fold (`Pipeline -> ColumnTransformer`) so validation/holdout observations never influence training brand anchors.

---

## 6. Dataset Information & Usage Permissions

- **Source:** *Malaysia second hand car price (Malaysia_Resale_Carlist)* compiled by `zj (n.d.)` on Kaggle from public automotive classified listings.
- **Verified Clean Sample:** `N = 2,483` records (`99.32%` retention from `2,500` raw records), spanning manufacturing years `2008–2023`, `37` makes, `213` models, and `15` Malaysian administrative territories.
- **Tracked SHA-256 Fingerprint (`data/Resale_car_installment.csv`):** `fdc09b76cd985e40dbe49b27d34811b437dd6adeb743192a0581675eb3febad8`.
- **Privacy & Redistribution Note:** Listings contain zero personally identifiable seller metadata (no names, phone numbers, VINs, MyKad numbers, or exact street addresses). Dataset artifacts included in this repository are strictly for non-commercial academic research and reproducibility auditing in accordance with source terms and Malaysian PDPA principles.

---

## 7. Model Performance and Evaluation Metrics

### Phase 1 (Midterm 8-Feature Raw Target) vs. Phase 2 (Final 15-Feature Tuned Log-Target)

| Phase & Algorithm | 5-Fold CV MAE | 5-Fold CV R² | Holdout Test MAE | Holdout Test MedAE | Holdout Test RMSE | Holdout Test R² | Gen Gap | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| P1: Simple Linear Regression | RM 65,207.06 | -0.0049 | RM 67,360.32 | RM 51,277.58 | RM 99,506.91 | 0.0026 | +2,153 | Baseline |
| P1: Ridge Regression | RM 32,386.46 | 0.6814 | RM 31,883.30 | RM 18,436.09 | RM 50,233.36 | 0.7458 | -503 | Regularized Linear |
| P1: Random Forest Regressor | RM 22,909.58 | 0.7900 | RM 21,663.89 | RM 8,574.89 | RM 40,902.41 | 0.8315 | -1,246 | Candidate Ensemble |
| P1: Gradient Boosting Regressor | RM 22,072.07 | 0.8079 | RM 21,821.65 | RM 10,684.66 | RM 40,731.90 | 0.8329 | -250 | Phase 1 Selected |
| P2: Simple Linear Regression | RM 51,716.01 | 0.1384 | RM 53,280.87 | RM 27,284.46 | RM 92,035.32 | 0.1468 | +1,565 | Phase 2 Baseline |
| P2: Ridge Regression (`alpha=1.0`) | RM 21,931.42 | 0.7705 | RM 20,929.52 | RM 8,357.65 | RM 39,952.84 | 0.8392 | -1,002 | Regularized Linear |
| **P2: Random Forest Regressor** | **RM 19,207.73** | **0.8252** | **RM 18,194.30** | **RM 6,319.37** | **RM 37,945.33** | **0.8550** | **-1,013** | **Final Champion (`v_20261210_223957`)** |
| P2: Gradient Boosting Regressor | RM 19,465.52 | 0.8134 | RM 18,523.50 | RM 6,072.20 | RM 37,975.12 | 0.8547 | -942 | Close Runner-Up |

- **Holdout Error Coverage (`n = 497`):** `64.79%` within `±RM 10,000`, `78.27%` within `±RM 20,000`, `83.90%` within `±25%`, median residual `+RM 41.74`, median APE `8.52%`.
- **Multi-Seed Stability (Seeds `42, 7, 123, 2024, 999`):** Champion Random Forest maintained Holdout Test *R²* = `0.8493–0.8767` (MAE `RM 16,083–RM 18,837`), outperforming Gradient Boosting on 4 of 5 random partitions.

---

## 8. System Architecture & Folder Organization

```text
├── AutoValuate_Data_Science_Analysis.ipynb # Complete reproducible EDA, inferential & Phase 2 ML notebook
├── backend/
│   ├── app/
│   │   ├── main.py                         # FastAPI app, lifespan scheduler & core REST endpoints
│   │   ├── admin.py                        # Authenticated admin training, status & rollback API
│   │   ├── schemas.py                      # Pydantic v2 request/response schemas
│   │   └── analytics.py                    # Market analytics & empirical summary computations
│   ├── ml/
│   │   ├── pipeline.py                     # Cleaning, regex recovery, BrandMedianEncoder & transforms
│   │   ├── train.py                        # 5-fold CV training, evaluation & artifact serialization
│   │   ├── dataset_manager.py              # Dataset schema validation & SHA-256 checksum computation
│   │   ├── retrain_manager.py              # Atomic promotion, versioning & rollback manager
│   │   └── scheduler.py                    # APScheduler daily 02:00 AM MYT runner & CLI entry
│   ├── data/                               # Primary & cleaned CSV datasets + vehicle inventory lookup
│   ├── models/                             # Active serialized Joblib pipelines, metrics.json & versions/
│   ├── tests/                              # 48 pytest unit, leakage, API, admin & rollback tests
│   └── requirements.txt
├── frontend/
│   ├── src/app/                            # Next.js App Router pages (/predict, /analytics, /benchmark, /financing, /admin)
│   ├── src/components/                     # Navigation, layout, and chart UI components
│   ├── src/lib/                            # Typed REST client & design theme tokens
│   └── package.json
├── outputs/
│   ├── final_results.json                  # Authoritative machine-readable benchmark & statistical archive
│   ├── figures/                            # 22 high-DPI analytical & diagnostic plots
│   └── tables/                             # Exported CSV tables (table01–table16)
├── scripts/
│   └── run_final_analysis.py               # Reproducible CLI script regenerating final_results.json & Phase 2 PNGs
├── docs/screenshots/                       # Architecture diagram & application interface screenshots
├── .github/workflows/                      # Automated CI testing & daily scheduled retraining workflows
├── docker-compose.yml / Dockerfile.*       # Containerized multi-service deployment definitions
├── run_backend.py / requirements.txt       # Root backend launcher & cloud dependencies
├── .env.example                            # Safe placeholder environment variables template
└── README.md
```

---

## 9. Technology Stack

- **Machine Learning & Data Science:** Python `3.11+`, Scikit-Learn `>= 1.4.0`, Pandas `>= 2.0.0`, NumPy `>= 1.24.0`, SciPy, Joblib `>= 1.3.0`, Matplotlib/Seaborn (analysis scripts & notebook).
- **Backend API & MLOps:** FastAPI `>= 0.110.0`, Uvicorn, Pydantic v2, APScheduler `>= 3.10.4`, Pytest `>= 8.0.0`, HTTPX `>= 0.27.0`.
- **Frontend Web App:** Next.js `16.4.2`, React `19.3.0`, TypeScript `5`, Tailwind CSS `4`, Recharts `3.10.1`, Framer Motion, Three.js, Lucide React.
- **Deployment & CI/CD:** Vercel (Frontend), Render (Backend Web Service), GitHub Actions (`ci.yml`, `daily-retraining.yml`), Docker.

---

## 10. Installation & Clean-Copy Reproducibility

### Prerequisites
- **Python `3.11+`** (`python --version`)
- **Node.js `20+`** and `npm` (`node -v`, `npm -v`)
- **Git**

### Step 1: Clone the Repository
```bash
git clone https://github.com/Naksu123/Maxsilog.git
cd Maxsilog
```

### Step 2: Configure Environment Files (No Secrets Committed)
```bash
cp .env.example .env
# Edit .env to set your own strong local ADMIN_API_KEY before starting
```

### Step 3: Install Backend Dependencies
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r backend/requirements.txt
```

### Step 4: Install Frontend Dependencies
```bash
cd frontend
npm install
cd ..
```

---

## 11. Backend Execution & Result Reproduction

Run all steps from the repository root (`Maxsilog/`):

1. **Train & Export Production Models (5-fold CV + Holdout Serialization):**
   ```bash
   python backend/ml/train.py
   ```
   Generates `backend/models/{baseline,ridge,rf,gbr}_model.joblib`, `metrics.json`, `metadata.json`, `manifest.json`, and a stamped archive inside `backend/models/versions/`.

2. **Reproduce All Chapter 5 Statistics, Tables, and Phase 2 Figures:**
   ```bash
   python scripts/run_final_analysis.py
   ```
   Updates `outputs/final_results.json`, `outputs/tables/*.csv`, and `outputs/figures/*.png`.

3. **Load Saved Champion Model Programmatically in Python:**
   ```python
   import joblib, pandas as pd

   model = joblib.load("backend/models/rf_model.joblib")
   sample = pd.DataFrame([{
       "Mileage": 65000.0,
       "Vehicle_Age": 5.0,
       "Engine_Size": 1.5,
       "Mileage_Per_Year": 13000.0,
       "Log_Mileage": 11.082158,
       "Age_Squared": 25.0,
       "Log_Age": 1.791759,
       "Engine_Squared": 2.25,
       "Brand": "Honda",
       "Model": "Honda City",
       "Gear_Type": "Automatic",
       "State": "Selangor",
       "Body_Type": "Sedan",
       "Is_Luxury": 0,
   }])
   print("Estimated Price (RM):", round(float(model.predict(sample)[0]), 2))
   ```

4. **Start FastAPI Server:**
   ```bash
   python run_backend.py
   # Or directly via Uvicorn:
   uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
   Interactive OpenAPI Docs (when `ENVIRONMENT=development`): <http://localhost:8000/docs>

5. **CLI Scheduler Execution:**
   ```bash
   python -m backend.ml.scheduler --run-now          # Skips cleanly if SHA-256 unchanged
   python -m backend.ml.scheduler --run-now --force  # Forces clean retraining run
   ```

---

## 12. Frontend Setup Instructions

In a second terminal:
```bash
cd frontend
# Optional: set NEXT_PUBLIC_API_URL=http://localhost:8000 in frontend/.env.local
npm run dev
```
Open <http://localhost:3000> in your browser (`/predict`, `/analytics`, `/benchmark`, `/financing`, `/admin`).

---

## 13. Environment Variable Configuration

| Variable | Scope | Default / Placeholder | Purpose |
| :--- | :--- | :--- | :--- |
| `PORT` | Backend | `8000` | FastAPI HTTP bind port |
| `HOST` | Backend | `0.0.0.0` | Server bind address |
| `ENVIRONMENT` | Backend | `development` | Enables `/docs` in `development`; enforces strict `ADMIN_API_KEY` requirement in `production` |
| `CORS_ORIGINS` | Backend | `http://localhost:3000,http://127.0.0.1:3000` | Allowed frontend CORS origins |
| `ADMIN_API_KEY` | Backend | `change-me-to-a-strong-secret-key` | Secret required in `X-Admin-Key` / Bearer header for `/api/admin/*` |
| `MODEL_VERSION` | Backend | `v_20261210_223957` | Expected reference version identifier |
| `NEXT_PUBLIC_API_URL` | Frontend | `http://localhost:8000` | FastAPI backend base URL consumed by Next.js |

---

## 14. API Documentation & Endpoints

### Public Analytical & Inference Endpoints
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Service banner and active champion identifier |
| `GET` | `/api/health` | Health status, loaded model count, and runtime readiness |
| `GET` | `/api/metadata` | Supported brands, models, states, gear types, and year bounds |
| `POST` | `/api/predict` | Generate ML point valuation (`RM`), `±0.75×CV MAE` corridor & 4-model consensus |
| `GET` | `/api/analytics/summary` | Dataset KPI aggregates (`mean`, `median`, `min`, `max`, counts) |
| `GET` | `/api/analytics/top-cars` | Top vehicle models ranked by listing frequency and median price |
| `GET` | `/api/analytics/top-regions` | State-level market volume and pricing comparisons |
| `GET` | `/api/analytics/price-vs-mileage` | Filtered scatter points for odometer-price exploration |
| `GET` | `/api/analytics/price-distribution` | Binned asking-price histogram counts |
| `GET` | `/api/analytics/mileage-distribution` | Binned odometer histogram counts |
| `GET` | `/api/model/metrics` | 5-fold CV and untouched holdout scores across all 4 benchmark models |
| `POST` | `/api/financing/calculate` | Malaysian hire-purchase monthly installment schedule |

### Secured Administrator Endpoints (`X-Admin-Key` or `Authorization: Bearer`)
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/admin/login` | Validate admin key and issue session token |
| `GET` | `/api/admin/verify` | Verify active administrator session token |
| `GET` | `/api/admin/training/status` | Scheduler status, SHA-256 dataset checksum, and active version |
| `GET` | `/api/admin/training/history` | Paginated execution history (`completed`, `skipped`, `failed`) |
| `GET` | `/api/admin/models` | List versioned artifact candidates and metrics |
| `GET` | `/api/admin/rollback/history` | Persistent promotion and rollback audit ledger |
| `POST` | `/api/admin/training/run` | Trigger non-blocking background retraining job |
| `POST` | `/api/admin/models/{version}/rollback` | Atomically restore an archived model version |

---

## 15. Testing Instructions

Execute the complete pytest verification suite (data-leakage assertions, feature extraction unit tests, FastAPI integration contracts, administrator authentication, and versioned rollback isolation):

```bash
python -m pytest backend/tests -v
```
- **Verified Status:** All `48` backend automated tests pass (`48 passed`).
- **Frontend Verification:** `npm --prefix frontend run build` builds clean production bundles cleanly via TypeScript & Next.js Turbopack.

---

## 16. Application Architecture & Visual Interfaces

### System Architecture
![AutoValuate Decoupled System Architecture](./docs/screenshots/architecture.png)

### Core Web Application Modules
| Valuation Interface (`/predict`) | Market Analytics Suite (`/analytics`) | Admin Governance (`/admin`) |
| :---: | :---: | :---: |
| ![Predict Interface](./docs/screenshots/predict.png) | ![Analytics Interface](./docs/screenshots/analytics.png) | ![Admin Portal](./docs/screenshots/admin.png) |

---

## 17. Deployment & Automated CI/CD

- **Frontend (Vercel):** Deployed continuously from `main` to <https://maxsilog-car.vercel.app/> with `NEXT_PUBLIC_API_URL` targeting the backend service.
- **Backend (Render):** Defined in [render.yaml](./render.yaml) (`uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT`). *Note:* configure `ADMIN_API_KEY` directly in the Render Environment dashboard (`sync: false` keeps secrets out of Git).
- **GitHub Actions Workflows:**
  - `.github/workflows/ci.yml`: Runs `pytest backend/tests -v` and `npm run build` on pushes and pull requests to `main`.
  - `.github/workflows/daily-retraining.yml`: Runs daily at `18:00 UTC` (`02:00 AM MYT`) and commits updated manifests only when data changes or forced manually.

---

## 18. Project Limitations & Responsible Use

- **Asking vs. Settlement Price Bias:** Classified data capture seller asking prices rather than verified settlement transactions.
- **Unrecorded Condition Factors:** Accident history, flood exposure, tire/engine wear, service history, and explicit hybrid/EV powertrain indicators are absent from source columns.
- **Subgroup Disparities:** Luxury listings `>= RM 200,000` show higher absolute MAE (`RM 56,408.40`, mean underestimation `+RM 38,480.11`), as do manual specialty cars (`MAE RM 38,172.64`) and rare models (`0–2` training samples).
- **Advisory Guardrail:** AutoValuate predictions must serve strictly as informational screening anchors accompanied by human judgment and physical PUSPAKOM/mechanical inspection—never as binding loan underwriting or claims authority.

---

## 19. Future Improvements & Troubleshooting

### Future Improvements
1. Replace constant MAE corridors with quantile / conformalized prediction intervals calibrated for high-price heteroscedasticity.
2. Add NLP description embeddings/keyword flags (`RS`, `SVR`, `AMG Line`, `Facelift`, hybrid/EV markers).
3. Expand listings across Sabah, Sarawak, East Coast Peninsular states, and auction settlement records.
4. Compress or prune `rf_model.joblib` (`51.46 MB`) for smaller container footprints and add automated input-drift alerts in `/admin`.

### Troubleshooting
- **`401 Unauthorized` on `/api/admin/*`:** Ensure `ADMIN_API_KEY` is exported locally (or uses `dev-local-admin-key` when `ENVIRONMENT=development`) and matches the `X-Admin-Key` header.
- **Module Import Errors (`No module named 'backend'`):** Run scripts from the repository root with `PYTHONPATH=.` (already handled automatically by `run_backend.py`).
- **Missing Joblib Artifacts on Fresh Clone:** Re-run `python backend/ml/train.py` cleanly before starting Uvicorn.

---

## 20. Authors, Course Context & Acknowledgments

- **Researchers (Group `IDS_K42_9_MAKSILOG`):**
  - **Lemuel A. Ballaran**
  - **Kent Jason Dele Serna**
  - **Ricarte Florez III L. Montaner**
- **Faculty Instructor / Adviser:** Mr. Maxil S. Urocay, MSCS Candidate
- **Institution:** College of Information Technology, University of Negros Occidental – Recoletos, Inc., Bacolod City, Philippines
- **Responsible AI Disclosure:** Generative AI coding/editorial tools assisted documentation formatting and software refactoring strictly under researcher verification; all empirical metrics, hypothesis tests, and serialized models were generated locally and independently verified against Python outputs.

---

## 21. License and Citation Information

This repository is licensed under the **MIT License** — see [LICENSE](./LICENSE).

### APA 7th Edition Citation
> Ballaran, L. A., Dele Serna, K. J., & Montaner, R. F. III L. (2026). *AutoValuate: A machine learning-based web application for used-car price prediction and market analysis in Malaysia* [Source code and web platform]. GitHub. https://github.com/Naksu123/Maxsilog

### BibTeX
```bibtex
@software{ballaran2026autovaluate,
  author  = {Ballaran, Lemuel A. and Dele Serna, Kent Jason and Montaner, Ricarte Florez III L.},
  title   = {AutoValuate: A Machine Learning-Based Web Application for Used-Car Price Prediction and Market Analysis in Malaysia},
  year    = {2026},
  url     = {https://github.com/Naksu123/Maxsilog}
}
```
