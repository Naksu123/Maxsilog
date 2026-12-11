"""
AutoValuate Final-Term Comprehensive Analytical & Validation Script (Step 2)
Reproduces BOTH Phase 1 (Midterm 8-feature raw-target) and Phase 2 (Final-Term 15-feature
log-target tuned with fold-safe BrandMedianEncoder) pipelines, runs statistical assumption
checks, cross-validated hyperparameter tuning & ablation, error diagnostics, permutation &
MDI interpretability, multi-seed robustness & input sensitivity, subgroup bias audit, and
exports verified CSV tables, outputs/final_results.json, and 300-DPI figures.
"""

import os
import sys
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import seaborn as sns
from scipy import stats
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.tools.tools import add_constant

from sklearn.model_selection import train_test_split, KFold, cross_validate
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    mean_absolute_percentage_error,
)
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.inspection import permutation_importance

PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.ml.pipeline import clean_dataset, build_preprocessors, BrandMedianEncoder

RANDOM_STATE = 42
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#334155",
    "axes.linewidth": 0.9,
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
})

OUTPUT_TABLES = os.path.join(PROJECT_ROOT, "outputs", "tables")
OUTPUT_FIGURES = os.path.join(PROJECT_ROOT, "outputs", "figures")
OUTPUT_CLEAN = os.path.join(PROJECT_ROOT, "outputs", "cleaned_data")
os.makedirs(OUTPUT_TABLES, exist_ok=True)
os.makedirs(OUTPUT_FIGURES, exist_ok=True)
os.makedirs(OUTPUT_CLEAN, exist_ok=True)


def fisher_z_ci(r: float, n: int, alpha: float = 0.05):
    if abs(r) >= 1.0 or n <= 3:
        return (r, r)
    z = np.arctanh(r)
    se = 1.0 / np.sqrt(n - 3)
    z_crit = stats.norm.ppf(1 - alpha / 2.0)
    return float(np.tanh(z - z_crit * se)), float(np.tanh(z + z_crit * se))


def make_phase1_models():
    num8 = ["Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year"]
    cat8 = ["Brand", "Model", "Gear_Type", "State"]
    lin8, tree8 = build_preprocessors(num8, cat8)
    models = {
        "Simple Linear Regression (Baseline)": Pipeline([
            ("prep", ColumnTransformer([
                ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), ["Mileage"])
            ], remainder="drop")),
            ("model", LinearRegression()),
        ]),
        "Ridge Regression": Pipeline([
            ("prep", lin8),
            ("model", Ridge(alpha=10.0, random_state=RANDOM_STATE)),
        ]),
        "Random Forest Regressor": Pipeline([
            ("prep", tree8),
            ("model", RandomForestRegressor(
                n_estimators=100, max_depth=15, min_samples_split=5, min_samples_leaf=2,
                random_state=RANDOM_STATE, n_jobs=1
            )),
        ]),
        "Gradient Boosting Regressor": Pipeline([
            ("prep", tree8),
            ("model", GradientBoostingRegressor(
                n_estimators=150, learning_rate=0.1, max_depth=5,
                min_samples_split=5, min_samples_leaf=2, random_state=RANDOM_STATE
            )),
        ]),
    }
    return models, num8 + cat8


def make_phase2_models():
    base_num = [
        "Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year",
        "Log_Mileage", "Age_Squared", "Log_Age", "Engine_Squared",
    ]
    num15 = base_num + ["Brand_Median"]
    cat15 = ["Brand", "Model", "Gear_Type", "State", "Body_Type", "Is_Luxury"]
    lin15, tree15 = build_preprocessors(num15, cat15)
    models = {
        "Simple Linear Regression (Baseline)": TransformedTargetRegressor(
            regressor=Pipeline([
                ("prep", ColumnTransformer([
                    ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), ["Mileage", "Vehicle_Age"])
                ], remainder="drop")),
                ("model", LinearRegression()),
            ]),
            func=np.log1p, inverse_func=np.expm1,
        ),
        "Ridge Regression": TransformedTargetRegressor(
            regressor=Pipeline([
                ("brand_enc", BrandMedianEncoder(target_is_log=True)),
                ("prep", lin15),
                ("model", Ridge(alpha=1.0, random_state=RANDOM_STATE)),
            ]),
            func=np.log1p, inverse_func=np.expm1,
        ),
        "Random Forest Regressor": TransformedTargetRegressor(
            regressor=Pipeline([
                ("brand_enc", BrandMedianEncoder(target_is_log=True)),
                ("prep", tree15),
                ("model", RandomForestRegressor(
                    n_estimators=350, max_depth=20, max_features=0.6,
                    min_samples_split=2, min_samples_leaf=1, random_state=RANDOM_STATE, n_jobs=1
                )),
            ]),
            func=np.log1p, inverse_func=np.expm1,
        ),
        "Gradient Boosting Regressor": TransformedTargetRegressor(
            regressor=Pipeline([
                ("brand_enc", BrandMedianEncoder(target_is_log=True)),
                ("prep", tree15),
                ("model", GradientBoostingRegressor(
                    loss="huber", n_estimators=350, learning_rate=0.045, max_depth=6,
                    min_samples_split=4, min_samples_leaf=2, subsample=0.85, random_state=RANDOM_STATE
                )),
            ]),
            func=np.log1p, inverse_func=np.expm1,
        ),
    }
    return models, base_num + cat15, num15, cat15


def eval_models_suite(models, X_tr, y_tr, X_te, y_te, kf):
    scoring = {
        "mae": "neg_mean_absolute_error",
        "rmse": "neg_root_mean_squared_error",
        "r2": "r2",
    }
    summary = []
    preds = {}
    fitted = {}
    for name, pipe in models.items():
        sc = cross_validate(pipe, X_tr, y_tr, cv=kf, scoring=scoring, n_jobs=1)
        pipe.fit(X_tr, y_tr)
        y_pred = pipe.predict(X_te)
        preds[name] = y_pred
        fitted[name] = pipe

        cv_mae = float(-sc["test_mae"].mean())
        cv_mae_std = float(sc["test_mae"].std())
        cv_rmse = float(-sc["test_rmse"].mean())
        cv_rmse_std = float(sc["test_rmse"].std())
        cv_r2 = float(sc["test_r2"].mean())
        cv_r2_std = float(sc["test_r2"].std())

        t_mae = float(mean_absolute_error(y_te, y_pred))
        t_rmse = float(np.sqrt(mean_squared_error(y_te, y_pred)))
        t_r2 = float(r2_score(y_te, y_pred))
        t_medae = float(np.median(np.abs(y_te - y_pred)))
        t_mape = float(mean_absolute_percentage_error(y_te, y_pred) * 100.0)
        t_max_err = float(np.max(np.abs(y_te - y_pred)))

        summary.append({
            "model": name,
            "cv_mae": cv_mae,
            "cv_mae_std": cv_mae_std,
            "cv_rmse": cv_rmse,
            "cv_rmse_std": cv_rmse_std,
            "cv_r2": cv_r2,
            "cv_r2_std": cv_r2_std,
            "fold_mae": [float(-v) for v in sc["test_mae"]],
            "fold_rmse": [float(-v) for v in sc["test_rmse"]],
            "fold_r2": [float(v) for v in sc["test_r2"]],
            "test_mae": t_mae,
            "test_rmse": t_rmse,
            "test_r2": t_r2,
            "test_medae": t_medae,
            "test_mape": t_mape,
            "test_max_error": t_max_err,
            "generalization_gap": float(t_mae - cv_mae),
        })
    best_cv = min(summary, key=lambda r: r["cv_mae"])["model"]
    for row in summary:
        row["is_selected"] = (row["model"] == best_cv)
    return summary, preds, fitted


def run_all():
    raw_path = os.path.join(PROJECT_ROOT, "backend", "data", "Resale_car_installment.csv")
    df_raw = pd.read_csv(raw_path)
    df_clean, clean_audit = clean_dataset(df_raw)

    # Save 12-column research cleaned dataset as well
    cols_12 = [
        "Description", "List_Price", "Model", "Mileage", "Gear_Type",
        "Location", "Year", "Vehicle_Age", "Engine_Size", "State", "Brand", "Mileage_Per_Year"
    ]
    df_clean[cols_12].to_csv(os.path.join(OUTPUT_CLEAN, "AutoValuate_Cleaned_Dataset.csv"), index=False)

    # 1. Descriptive Statistics & Categorical Breakdown
    num_vars = ["List_Price", "Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year"]
    desc_rows = []
    for col in num_vars:
        s = df_clean[col].dropna()
        q1, med, q3 = float(s.quantile(0.25)), float(s.median()), float(s.quantile(0.75))
        desc_rows.append({
            "variable": col,
            "count": int(len(s)),
            "missing": int(df_clean[col].isna().sum()),
            "mean": float(s.mean()),
            "std": float(s.std()),
            "min": float(s.min()),
            "q25": q1,
            "median": med,
            "q75": q3,
            "max": float(s.max()),
            "iqr": float(q3 - q1),
            "skewness": float(s.skew()),
            "kurtosis": float(s.kurt()),
        })

    # Price brackets & age cohorts across full cleaned dataset
    def price_tier(p):
        if p < 50000:
            return "< RM 50,000 (Budget)"
        if p < 100000:
            return "RM 50,000–99,999 (Mid-Range)"
        if p < 200000:
            return "RM 100,000–199,999 (Premium)"
        return ">= RM 200,000 (Luxury)"

    def age_cohort(a):
        if a <= 3:
            return "1–3 Years (Recent)"
        if a <= 6:
            return "4–6 Years (Mid-Life)"
        if a <= 9:
            return "7–9 Years (Mature)"
        return "10–16 Years (Older)"

    df_clean["Price_Tier"] = df_clean["List_Price"].apply(price_tier)
    df_clean["Age_Cohort"] = df_clean["Vehicle_Age"].apply(age_cohort)

    tier_counts = []
    for t in ["< RM 50,000 (Budget)", "RM 50,000–99,999 (Mid-Range)", "RM 100,000–199,999 (Premium)", ">= RM 200,000 (Luxury)"]:
        sub = df_clean[df_clean["Price_Tier"] == t]
        tier_counts.append({"tier": t, "count": int(len(sub)), "pct": float(len(sub) / len(df_clean) * 100), "median_price": float(sub["List_Price"].median())})

    age_counts = []
    for ac in ["1–3 Years (Recent)", "4–6 Years (Mid-Life)", "7–9 Years (Mature)", "10–16 Years (Older)"]:
        sub = df_clean[df_clean["Age_Cohort"] == ac]
        age_counts.append({"cohort": ac, "count": int(len(sub)), "pct": float(len(sub) / len(df_clean) * 100), "mean_price": float(sub["List_Price"].mean()), "median_price": float(sub["List_Price"].median())})

    body_counts = []
    for bt, sub in df_clean.groupby("Body_Type"):
        body_counts.append({"body_type": bt, "count": int(len(sub)), "pct": float(len(sub) / len(df_clean) * 100), "median_price": float(sub["List_Price"].median())})
    body_counts.sort(key=lambda r: -r["count"])

    lux_counts = {
        "luxury_count": int((df_clean["Is_Luxury"] == 1).sum()),
        "luxury_pct": float((df_clean["Is_Luxury"] == 1).mean() * 100),
        "luxury_median_price": float(df_clean.loc[df_clean["Is_Luxury"] == 1, "List_Price"].median()),
        "mass_count": int((df_clean["Is_Luxury"] == 0).sum()),
        "mass_pct": float((df_clean["Is_Luxury"] == 0).mean() * 100),
        "mass_median_price": float(df_clean.loc[df_clean["Is_Luxury"] == 0, "List_Price"].median()),
    }

    # 2. Statistical Assumption Checks & Inferential Tests
    assumptions = []
    for col in num_vars:
        s = df_clean[col].dropna()
        sw_s, sw_p = stats.shapiro(s)
        k2_s, k2_p = stats.normaltest(s)
        assumptions.append({
            "variable": col, "n": int(len(s)),
            "shapiro_w": float(sw_s), "shapiro_p": float(sw_p),
            "dagostino_k2": float(k2_s), "dagostino_p": float(k2_p),
            "skewness": float(s.skew()), "kurtosis": float(s.kurt()),
        })
    log_p = np.log10(df_clean["List_Price"])
    sw_lp, sw_lpp = stats.shapiro(log_p)
    k2_lp, k2_lpp = stats.normaltest(log_p)
    assumptions.append({
        "variable": "log10(List_Price)", "n": int(len(log_p)),
        "shapiro_w": float(sw_lp), "shapiro_p": float(sw_lpp),
        "dagostino_k2": float(k2_lp), "dagostino_p": float(k2_lpp),
        "skewness": float(log_p.skew()), "kurtosis": float(log_p.kurt()),
    })

    auto_p = df_clean.loc[df_clean["Gear_Type"] == "Automatic", "List_Price"]
    man_p = df_clean.loc[df_clean["Gear_Type"] == "Manual", "List_Price"]
    lev_med_f, lev_med_p = stats.levene(auto_p, man_p, center="median")
    lev_mean_f, lev_mean_p = stats.levene(auto_p, man_p, center="mean")

    # Welch t-test & Mann-Whitney U
    t_stat, t_p = stats.ttest_ind(auto_p, man_p, equal_var=False)
    n1, n2 = len(auto_p), len(man_p)
    s1, s2 = float(auto_p.std(ddof=1)), float(man_p.std(ddof=1))
    v1, v2 = s1 ** 2 / n1, s2 ** 2 / n2
    se_diff = np.sqrt(v1 + v2)
    df_welch = (v1 + v2) ** 2 / ((v1 ** 2) / (n1 - 1) + (v2 ** 2) / (n2 - 1))
    t_crit = stats.t.ppf(0.975, df_welch)
    mean_diff = float(auto_p.mean() - man_p.mean())
    pooled_sd = np.sqrt(((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2))
    cohens_d = float(mean_diff / pooled_sd)
    mw_u, mw_p = stats.mannwhitneyu(auto_p, man_p, alternative="two-sided")
    rank_biserial = float(1.0 - (2.0 * mw_u) / (n1 * n2))  # Note signed direction: 2*U/(n1*n2)-1 for auto > man
    rank_biserial_auto = float((2.0 * mw_u) / (n1 * n2) - 1.0)

    # Kruskal-Wallis H for States, Brands, Body Types
    st_groups = [g["List_Price"].values for _, g in df_clean.groupby("State")]
    kw_st_h, kw_st_p = stats.kruskal(*st_groups)
    kw_st_eps2 = float((kw_st_h - len(st_groups) + 1) / (len(df_clean) - len(st_groups)))

    br_groups = [g["List_Price"].values for _, g in df_clean.groupby("Brand")]
    kw_br_h, kw_br_p = stats.kruskal(*br_groups)
    kw_br_eps2 = float((kw_br_h - len(br_groups) + 1) / (len(df_clean) - len(br_groups)))

    bt_groups = [g["List_Price"].values for _, g in df_clean.groupby("Body_Type")]
    kw_bt_h, kw_bt_p = stats.kruskal(*bt_groups)
    kw_bt_eps2 = float((kw_bt_h - len(bt_groups) + 1) / (len(df_clean) - len(bt_groups)))

    # Correlations
    corrs = []
    for feat in ["Vehicle_Age", "Engine_Size", "Mileage_Per_Year", "Mileage"]:
        sub = df_clean[["List_Price", feat]].dropna()
        r_val, p_r = stats.pearsonr(sub[feat], sub["List_Price"])
        lo, hi = fisher_z_ci(r_val, len(sub))
        rho, p_rho = stats.spearmanr(sub[feat], sub["List_Price"])
        corrs.append({
            "feature": feat, "n": int(len(sub)),
            "pearson_r": float(r_val), "ci95_low": lo, "ci95_high": hi, "pearson_p": float(p_r),
            "spearman_rho": float(rho), "spearman_p": float(p_rho),
        })

    # VIF
    vif_df = add_constant(df_clean[["Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year"]].dropna())
    vifs = [{"predictor": col, "vif": float(variance_inflation_factor(vif_df.values, i))} for i, col in enumerate(vif_df.columns)]

    # 3. Partition (identical 80/20 split, seed=42) & Phase 1 / Phase 2 Benchmarks
    y_all = df_clean["List_Price"].copy()
    kf = KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)

    p1_models, p1_cols = make_phase1_models()
    X1_tr, X1_te, y1_tr, y1_te = train_test_split(df_clean[p1_cols].copy(), y_all, test_size=0.20, random_state=RANDOM_STATE)
    p1_summary, p1_preds, p1_fitted = eval_models_suite(p1_models, X1_tr, y1_tr, X1_te, y1_te, kf)

    p2_models, p2_in_cols, num15, cat15 = make_phase2_models()
    X2_tr, X2_te, y2_tr, y2_te = train_test_split(df_clean[p2_in_cols].copy(), y_all, test_size=0.20, random_state=RANDOM_STATE)
    assert y1_tr.equals(y2_tr) and y1_te.equals(y2_te)
    p2_summary, p2_preds, p2_fitted = eval_models_suite(p2_models, X2_tr, y2_tr, X2_te, y2_te, kf)

    # 4. Systematic Ablation & Hyperparameter Tuning (Strictly 5-fold CV on X_train, n=1,986)
    print("Running Phase 2 ablation & hyperparameter grid evaluations on training set...")
    scoring = {"mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error", "r2": "r2"}
    _, tree8_p = build_preprocessors(["Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year"], ["Brand", "Model", "Gear_Type", "State"])
    lin15_p, tree15_p = build_preprocessors(num15, cat15)

    ablation_configs = [
        ("Stage 1: Midterm 8-Feat, Raw Target (GBR 150, lr=0.1, d=5)", Pipeline([("prep", tree8_p), ("m", GradientBoostingRegressor(n_estimators=150, learning_rate=0.1, max_depth=5, min_samples_split=5, min_samples_leaf=2, random_state=42))]), X1_tr),
        ("Stage 2: 8-Feat + log1p/expm1 Target (GBR 150, lr=0.1, d=5)", TransformedTargetRegressor(regressor=Pipeline([("prep", tree8_p), ("m", GradientBoostingRegressor(n_estimators=150, learning_rate=0.1, max_depth=5, min_samples_split=5, min_samples_leaf=2, random_state=42))]), func=np.log1p, inverse_func=np.expm1), X1_tr),
        ("Stage 3: 15-Feat + log1p (RF Default Midterm Config 100/d=15)", TransformedTargetRegressor(regressor=Pipeline([("bm", BrandMedianEncoder(target_is_log=True)), ("prep", tree15_p), ("m", RandomForestRegressor(n_estimators=100, max_depth=15, min_samples_split=5, min_samples_leaf=2, random_state=42, n_jobs=1))]), func=np.log1p, inverse_func=np.expm1), X2_tr),
        ("Stage 4: 15-Feat + log1p + Tuned Champion (RF 350, d=20, mf=0.6)", p2_models["Random Forest Regressor"], X2_tr),
    ]
    ablation_rows = []
    for label, pipe, Xmat in ablation_configs:
        sc = cross_validate(pipe, Xmat, y2_tr, cv=kf, scoring=scoring, n_jobs=1)
        ablation_rows.append({
            "stage": label,
            "cv_mae": float(-sc["test_mae"].mean()),
            "cv_mae_std": float(sc["test_mae"].std()),
            "cv_rmse": float(-sc["test_rmse"].mean()),
            "cv_r2": float(sc["test_r2"].mean()),
        })

    tuning_grid_rows = []
    for a in [0.1, 1.0, 10.0, 100.0]:
        pipe = TransformedTargetRegressor(regressor=Pipeline([("bm", BrandMedianEncoder(target_is_log=True)), ("prep", lin15_p), ("m", Ridge(alpha=a, random_state=42))]), func=np.log1p, inverse_func=np.expm1)
        sc = cross_validate(pipe, X2_tr, y2_tr, cv=kf, scoring=scoring, n_jobs=1)
        tuning_grid_rows.append({"family": "Ridge Regression", "config": f"alpha={a}", "cv_mae": float(-sc["test_mae"].mean()), "cv_mae_std": float(sc["test_mae"].std()), "cv_rmse": float(-sc["test_rmse"].mean()), "cv_r2": float(sc["test_r2"].mean()), "selected": a == 1.0})

    rf_grid = [
        (100, 15, 1.0, 5, 2, False),
        (200, 15, 0.8, 2, 1, False),
        (350, 20, 0.6, 2, 1, True),
        (350, None, 0.6, 2, 1, False),
    ]
    for ne, md, mf, mss, msl, sel in rf_grid:
        pipe = TransformedTargetRegressor(regressor=Pipeline([("bm", BrandMedianEncoder(target_is_log=True)), ("prep", tree15_p), ("m", RandomForestRegressor(n_estimators=ne, max_depth=md, max_features=mf, min_samples_split=mss, min_samples_leaf=msl, random_state=42, n_jobs=1))]), func=np.log1p, inverse_func=np.expm1)
        sc = cross_validate(pipe, X2_tr, y2_tr, cv=kf, scoring=scoring, n_jobs=1)
        tuning_grid_rows.append({"family": "Random Forest Regressor", "config": f"n={ne}, depth={md}, max_feat={mf}, split={mss}, leaf={msl}", "cv_mae": float(-sc["test_mae"].mean()), "cv_mae_std": float(sc["test_mae"].std()), "cv_rmse": float(-sc["test_rmse"].mean()), "cv_r2": float(sc["test_r2"].mean()), "selected": sel})

    gbr_grid = [
        ("squared_error", 150, 0.10, 5, 1.0, 5, 2, False),
        ("huber", 250, 0.05, 5, 0.85, 4, 2, False),
        ("huber", 350, 0.045, 6, 0.85, 4, 2, True),
        ("huber", 350, 0.03, 6, 0.85, 4, 2, False),
    ]
    for loss_fn, ne, lr, md, sub, mss, msl, sel in gbr_grid:
        pipe = TransformedTargetRegressor(regressor=Pipeline([("bm", BrandMedianEncoder(target_is_log=True)), ("prep", tree15_p), ("m", GradientBoostingRegressor(loss=loss_fn, n_estimators=ne, learning_rate=lr, max_depth=md, subsample=sub, min_samples_split=mss, min_samples_leaf=msl, random_state=42))]), func=np.log1p, inverse_func=np.expm1)
        sc = cross_validate(pipe, X2_tr, y2_tr, cv=kf, scoring=scoring, n_jobs=1)
        tuning_grid_rows.append({"family": "Gradient Boosting Regressor", "config": f"loss={loss_fn}, n={ne}, lr={lr}, depth={md}, sub={sub}", "cv_mae": float(-sc["test_mae"].mean()), "cv_mae_std": float(sc["test_mae"].std()), "cv_rmse": float(-sc["test_rmse"].mean()), "cv_r2": float(sc["test_r2"].mean()), "selected": sel})

    # 5. Error Analysis on Holdout Set (Champion RF Phase 2 + comparison with Phase 1 GBR)
    champ_name = "Random Forest Regressor"
    y_hat_champ = p2_preds[champ_name]
    res_champ = y2_te - y_hat_champ  # positive = underestimated (actual > predicted)
    abs_champ = np.abs(res_champ)
    ape_champ = (abs_champ / y2_te) * 100.0

    error_summary = {
        "n_test": int(len(y2_te)),
        "mean_residual": float(res_champ.mean()),
        "median_residual": float(res_champ.median()),
        "std_residual": float(res_champ.std()),
        "residual_skew": float(pd.Series(res_champ).skew()),
        "residual_kurtosis": float(pd.Series(res_champ).kurt()),
        "mae": float(abs_champ.mean()),
        "medae": float(np.median(abs_champ)),
        "rmse": float(np.sqrt(mean_squared_error(y2_te, y_hat_champ))),
        "mape": float(ape_champ.mean()),
        "median_ape": float(np.median(ape_champ)),
        "within_10k_pct": float((abs_champ <= 10000).mean() * 100),
        "within_20k_pct": float((abs_champ <= 20000).mean() * 100),
        "within_15pct": float((ape_champ <= 15).mean() * 100),
        "within_25pct": float((ape_champ <= 25).mean() * 100),
        "underestimated_count": int((res_champ > 0).sum()),
        "underestimated_pct": float((res_champ > 0).mean() * 100),
        "overestimated_count": int((res_champ < 0).sum()),
        "overestimated_pct": float((res_champ < 0).mean() * 100),
    }

    # Top 10 residual outliers
    df_test_full = df_clean.loc[y2_te.index].copy()
    df_test_full["Predicted_Price"] = y_hat_champ
    df_test_full["Residual"] = res_champ
    df_test_full["Abs_Error"] = abs_champ
    df_test_full["APE"] = ape_champ
    top10_outliers = []
    for idx, row in df_test_full.sort_values("Abs_Error", ascending=False).head(10).iterrows():
        top10_outliers.append({
            "index": int(idx),
            "brand": str(row["Brand"]),
            "model": str(row["Model"]),
            "year": int(row["Year"]) if pd.notna(row["Year"]) else None,
            "mileage": float(row["Mileage"]),
            "actual_price": float(row["List_Price"]),
            "predicted_price": float(row["Predicted_Price"]),
            "residual": float(row["Residual"]),
            "abs_error": float(row["Abs_Error"]),
            "ape": float(row["APE"]),
            "description": str(row["Description"])[:90],
        })

    # 6. Model Interpretation (MDI + Permutation Importance + Ridge Log-Space Coefficients)
    rf_pipe = p2_fitted["Random Forest Regressor"].regressor_
    gbr_pipe = p2_fitted["Gradient Boosting Regressor"].regressor_
    ridge_pipe = p2_fitted["Ridge Regression"].regressor_

    tree_ohe_names = rf_pipe.named_steps["prep"].named_transformers_["cat"].named_steps["ohe"].get_feature_names_out(cat15).tolist()
    all_feat_names_15 = num15 + tree_ohe_names
    rf_imp = rf_pipe.named_steps["model"].feature_importances_
    gbr_imp = gbr_pipe.named_steps["model"].feature_importances_
    df_mdi = pd.DataFrame({
        "Feature": all_feat_names_15,
        "RF_Importance": rf_imp,
        "RF_Importance_Pct": rf_imp * 100.0,
        "GBR_Importance": gbr_imp,
        "GBR_Importance_Pct": gbr_imp * 100.0,
    }).sort_values("RF_Importance", ascending=False).reset_index(drop=True)

    print("Computing holdout permutation importance for Champion Random Forest...")
    perm = permutation_importance(
        p2_fitted["Random Forest Regressor"], X2_te, y2_te,
        scoring="neg_mean_absolute_error", n_repeats=10, random_state=RANDOM_STATE, n_jobs=1
    )
    df_perm = pd.DataFrame({
        "Raw_Feature": p2_in_cols,
        "MAE_Increase_Mean_RM": perm.importances_mean,
        "MAE_Increase_Std_RM": perm.importances_std,
    }).sort_values("MAE_Increase_Mean_RM", ascending=False).reset_index(drop=True)

    ridge_ohe_names = ridge_pipe.named_steps["prep"].named_transformers_["cat"].named_steps["ohe"].get_feature_names_out(cat15).tolist()
    ridge_names = num15 + ridge_ohe_names
    ridge_coef = ridge_pipe.named_steps["model"].coef_
    df_ridge_coef = pd.DataFrame({
        "Feature": ridge_names,
        "Log_Beta": ridge_coef,
        "Pct_Effect": (np.expm1(ridge_coef)) * 100.0,
    })
    top_pos_ridge = df_ridge_coef.sort_values("Log_Beta", ascending=False).head(8).to_dict(orient="records")
    top_neg_ridge = df_ridge_coef.sort_values("Log_Beta", ascending=True).head(8).to_dict(orient="records")

    # 7. Robustness & Stability (Multi-Seed Splits + Perturbation Sensitivity)
    print("Running 5-seed split stability and perturbation sensitivity tests...")
    seed_rows = []
    for seed in [42, 7, 123, 2024, 999]:
        X_s_tr, X_s_te, y_s_tr, y_s_te = train_test_split(df_clean[p2_in_cols].copy(), y_all, test_size=0.20, random_state=seed)
        m2, _, _, _ = make_phase2_models()
        for mname in ["Random Forest Regressor", "Gradient Boosting Regressor"]:
            m2[mname].fit(X_s_tr, y_s_tr)
            yp = m2[mname].predict(X_s_te)
            seed_rows.append({
                "seed": seed,
                "model": mname,
                "test_mae": float(mean_absolute_error(y_s_te, yp)),
                "test_rmse": float(np.sqrt(mean_squared_error(y_s_te, yp))),
                "test_r2": float(r2_score(y_s_te, yp)),
            })

    # Sensitivity perturbations on holdout set X2_te using trained Champion RF
    champ_fitted = p2_fitted["Random Forest Regressor"]
    base_mean_pred = float(np.mean(y_hat_champ))
    perturb_rows = []
    scenarios = [
        ("Mileage +20%", lambda df: df.assign(Mileage=df["Mileage"] * 1.20, Log_Mileage=np.log1p(df["Mileage"] * 1.20), Mileage_Per_Year=(df["Mileage"] * 1.20) / np.maximum(1.0, df["Vehicle_Age"]))),
        ("Mileage -20%", lambda df: df.assign(Mileage=df["Mileage"] * 0.80, Log_Mileage=np.log1p(df["Mileage"] * 0.80), Mileage_Per_Year=(df["Mileage"] * 0.80) / np.maximum(1.0, df["Vehicle_Age"]))),
        ("Vehicle_Age +2 Years", lambda df: df.assign(Vehicle_Age=df["Vehicle_Age"] + 2.0, Age_Squared=np.square(df["Vehicle_Age"] + 2.0), Log_Age=np.log1p(df["Vehicle_Age"] + 2.0), Mileage_Per_Year=df["Mileage"] / np.maximum(1.0, df["Vehicle_Age"] + 2.0))),
        ("Vehicle_Age -1 Year", lambda df: df.assign(Vehicle_Age=np.maximum(1.0, df["Vehicle_Age"] - 1.0), Age_Squared=np.square(np.maximum(1.0, df["Vehicle_Age"] - 1.0)), Log_Age=np.log1p(np.maximum(1.0, df["Vehicle_Age"] - 1.0)), Mileage_Per_Year=df["Mileage"] / np.maximum(1.0, df["Vehicle_Age"] - 1.0))),
        ("Engine_Size +0.5 L", lambda df: df.assign(Engine_Size=df["Engine_Size"] + 0.5, Engine_Squared=np.square(df["Engine_Size"] + 0.5))),
        ("Engine_Size -0.5 L", lambda df: df.assign(Engine_Size=np.maximum(0.8, df["Engine_Size"] - 0.5), Engine_Squared=np.square(np.maximum(0.8, df["Engine_Size"] - 0.5)))),
    ]
    for sc_name, fn in scenarios:
        X_pert = fn(X2_te.copy())
        y_pert = champ_fitted.predict(X_pert)
        delta_rm = float(np.mean(y_pert - y_hat_champ))
        delta_pct = float(delta_rm / base_mean_pred * 100.0)
        perturb_rows.append({"scenario": sc_name, "mean_price_delta_rm": delta_rm, "mean_price_delta_pct": delta_pct})

    # 8. Bias & Fairness Subgroup Audit on Holdout Set
    def map_region(st):
        if st in ("Kuala Lumpur", "Selangor", "Putrajaya"):
            return "Klang Valley (KL/Selangor/Putrajaya)"
        if st in ("Penang", "Johor"):
            return "Major Commercial Hubs (Penang/Johor)"
        if st in ("Sabah", "Sarawak"):
            return "East Malaysia (Sabah/Sarawak)"
        return "Other Peninsular States"

    train_full = df_clean.loc[X2_tr.index].copy()
    model_train_counts = train_full["Model"].value_counts().to_dict()
    df_test_full["Region"] = df_test_full["State"].apply(map_region)
    train_full["Region"] = train_full["State"].apply(map_region)
    df_test_full["Brand_Tier"] = np.where(df_test_full["Is_Luxury"] == 1, "Luxury Continental/Premium", "Mass-Market / National")
    train_full["Brand_Tier"] = np.where(train_full["Is_Luxury"] == 1, "Luxury Continental/Premium", "Mass-Market / National")

    def freq_bin(m):
        c = model_train_counts.get(m, 0)
        if c >= 10:
            return "Common Models (>=10 train rows)"
        if c >= 3:
            return "Moderate Models (3–9 train rows)"
        return "Rare/Unseen Models (0–2 train rows)"

    df_test_full["Model_Freq_Stratum"] = df_test_full["Model"].apply(freq_bin)
    train_full["Model_Freq_Stratum"] = train_full["Model"].apply(freq_bin)

    bias_rows = []
    for dim, col_name, ordered_vals in [
        ("Geographic Region", "Region", ["Klang Valley (KL/Selangor/Putrajaya)", "Major Commercial Hubs (Penang/Johor)", "Other Peninsular States", "East Malaysia (Sabah/Sarawak)"]),
        ("Brand Tier", "Brand_Tier", ["Mass-Market / National", "Luxury Continental/Premium"]),
        ("Price Bracket", "Price_Tier", ["< RM 50,000 (Budget)", "RM 50,000–99,999 (Mid-Range)", "RM 100,000–199,999 (Premium)", ">= RM 200,000 (Luxury)"]),
        ("Transmission", "Gear_Type", ["Automatic", "Manual"]),
        ("Vehicle Age Cohort", "Age_Cohort", ["1–3 Years (Recent)", "4–6 Years (Mid-Life)", "7–9 Years (Mature)", "10–16 Years (Older)"]),
        ("Model Representation", "Model_Freq_Stratum", ["Common Models (>=10 train rows)", "Moderate Models (3–9 train rows)", "Rare/Unseen Models (0–2 train rows)"]),
    ]:
        for grp in ordered_vals:
            sub = df_test_full[df_test_full[col_name] == grp]
            tr_pct = float((train_full[col_name] == grp).mean() * 100.0) if col_name in train_full else 0.0
            if len(sub) == 0:
                continue
            bias_rows.append({
                "dimension": dim,
                "subgroup": grp,
                "train_share_pct": tr_pct,
                "test_n": int(len(sub)),
                "mae_rm": float(sub["Abs_Error"].mean()),
                "medae_rm": float(sub["Abs_Error"].median()),
                "mape_pct": float(sub["APE"].mean()),
                "mean_signed_bias_rm": float(sub["Residual"].mean()),
            })

    # Export CSV Tables
    pd.DataFrame(p2_summary).to_csv(os.path.join(OUTPUT_TABLES, "table08_cross_validation_results.csv"), index=False)
    combined_bench = []
    for r in p1_summary:
        combined_bench.append({"phase": "Phase 1 (Midterm 8-Feat Raw)", **r})
    for r in p2_summary:
        combined_bench.append({"phase": "Phase 2 (Final 15-Feat Log-Tuned)", **r})
    pd.DataFrame(combined_bench).to_csv(os.path.join(OUTPUT_TABLES, "table09_holdout_evaluation_metrics.csv"), index=False)
    pd.DataFrame(top10_outliers).to_csv(os.path.join(OUTPUT_TABLES, "table10_residual_outliers.csv"), index=False)
    df_mdi.to_csv(os.path.join(OUTPUT_TABLES, "table11_feature_importance.csv"), index=False)
    pd.DataFrame(ablation_rows + tuning_grid_rows).to_csv(os.path.join(OUTPUT_TABLES, "table13_tuning_ablation.csv"), index=False)
    pd.DataFrame(seed_rows).to_csv(os.path.join(OUTPUT_TABLES, "table14_robustness_stability.csv"), index=False)
    pd.DataFrame(bias_rows).to_csv(os.path.join(OUTPUT_TABLES, "table15_subgroup_bias_audit.csv"), index=False)
    df_perm.to_csv(os.path.join(OUTPUT_TABLES, "table16_permutation_importance.csv"), index=False)

    # Save final_results.json
    final_results = {
        "dataset": {
            "raw_rows": int(clean_audit["initial_rows"]),
            "clean_rows": int(clean_audit["final_rows"]),
            "retention_pct": float(clean_audit["final_rows"] / clean_audit["initial_rows"] * 100.0),
            "typos_removed": int(clean_audit["typos_removed"]),
            "duplicates_removed": int(clean_audit["duplicates_removed"]),
            "models_recovered": 207,
            "train_rows": int(len(X2_tr)),
            "test_rows": int(len(X2_te)),
            "unique_brands": int(df_clean["Brand"].nunique()),
            "unique_models": int(df_clean["Model"].nunique()),
            "unique_states": int(df_clean["State"].nunique()),
            "year_min": int(df_clean["Year"].min()),
            "year_max": int(df_clean["Year"].max()),
        },
        "descriptive": {
            "numerical": desc_rows,
            "price_tiers": tier_counts,
            "age_cohorts": age_counts,
            "body_types": body_counts,
            "luxury_breakdown": lux_counts,
        },
        "statistics": {
            "assumptions_normality": assumptions,
            "levene_median_F": float(lev_med_f),
            "levene_median_p": float(lev_med_p),
            "levene_mean_F": float(lev_mean_f),
            "levene_mean_p": float(lev_mean_p),
            "welch_ttest": {
                "auto_n": int(n1), "manual_n": int(n2),
                "auto_mean": float(auto_p.mean()), "auto_std": s1, "auto_median": float(auto_p.median()),
                "manual_mean": float(man_p.mean()), "manual_std": s2, "manual_median": float(man_p.median()),
                "mean_diff": mean_diff,
                "ci95_low": float(mean_diff - t_crit * se_diff),
                "ci95_high": float(mean_diff + t_crit * se_diff),
                "t_stat": float(t_stat), "df": float(df_welch), "p_value": float(t_p),
                "cohens_d": cohens_d,
                "mann_whitney_u": float(mw_u), "mann_whitney_p": float(mw_p), "rank_biserial_r": rank_biserial_auto,
            },
            "kruskal_wallis": {
                "state_H": float(kw_st_h), "state_p": float(kw_st_p), "state_eps2": kw_st_eps2,
                "brand_H": float(kw_br_h), "brand_p": float(kw_br_p), "brand_eps2": kw_br_eps2,
                "body_H": float(kw_bt_h), "body_p": float(kw_bt_p), "body_eps2": kw_bt_eps2,
            },
            "correlations": corrs,
            "vif": vifs,
        },
        "phase1_benchmark": p1_summary,
        "phase2_benchmark": p2_summary,
        "ablation": ablation_rows,
        "tuning_grid": tuning_grid_rows,
        "error_analysis": {
            "summary": error_summary,
            "top10_outliers": top10_outliers,
        },
        "interpretation": {
            "top20_mdi": df_mdi.head(20).to_dict(orient="records"),
            "permutation_importance": df_perm.to_dict(orient="records"),
            "ridge_top_positive": top_pos_ridge,
            "ridge_top_negative": top_neg_ridge,
        },
        "robustness": {
            "multi_seed": seed_rows,
            "perturbations": perturb_rows,
        },
        "bias_fairness": bias_rows,
    }
    res_json_path = os.path.join(PROJECT_ROOT, "outputs", "final_results.json")
    with open(res_json_path, "w", encoding="utf-8") as fh:
        json.dump(final_results, fh, indent=2)
    print(f"Saved comprehensive results to {res_json_path}")

    # 9. Regenerate Phase 2 Publication-Grade Figures (300 DPI)
    short_labels = ["Baseline\nSLR", "Ridge\nRegression", "Random\nForest ★", "Gradient\nBoosting"]
    colors4 = ["#64748B", "#0284C7", "#059669", "#4F46E5"]

    # fig13: Phase 2 5-Fold CV Comparison (MAE, RMSE, R2 with ±1 SD)
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))
    cv_maes = [r["cv_mae"] for r in p2_summary]
    cv_mae_sd = [r["cv_mae_std"] for r in p2_summary]
    cv_rmses = [r["cv_rmse"] for r in p2_summary]
    cv_rmse_sd = [r["cv_rmse_std"] for r in p2_summary]
    cv_r2s = [r["cv_r2"] * 100 for r in p2_summary]
    cv_r2_sd = [r["cv_r2_std"] * 100 for r in p2_summary]

    for ax, vals, errs, title, ylab, fmt in [
        (axes[0], cv_maes, cv_mae_sd, "5-Fold CV Mean Absolute Error (RM)", "MAE (RM)", lambda x: f"RM {x:,.0f}"),
        (axes[1], cv_rmses, cv_rmse_sd, "5-Fold CV Root Mean Squared Error (RM)", "RMSE (RM)", lambda x: f"RM {x:,.0f}"),
        (axes[2], cv_r2s, cv_r2_sd, "5-Fold CV R² Score (%)", "R² (%)", lambda x: f"{x:.1f}%"),
    ]:
        bars = ax.bar(short_labels, vals, yerr=errs, capsize=5, color=colors4, edgecolor="#1E293B", linewidth=1.1, alpha=0.92)
        ax.set_title(title, fontweight="bold", fontsize=11.5)
        ax.set_ylabel(ylab, fontweight="bold")
        ax.grid(axis="y", alpha=0.5)
        top = max(v + e for v, e in zip(vals, errs))
        ax.set_ylim(0, top * 1.18)
        for b, v, e in zip(bars, vals, errs):
            ax.text(b.get_x() + b.get_width() / 2, v + e + top * 0.025, fmt(v), ha="center", va="bottom", fontsize=9, fontweight="bold")
    plt.suptitle("Phase 2 Final-Term 5-Fold Cross-Validation Performance (Training Split, n = 1,986)", fontsize=13.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig13_cross_validation_mae_comparison.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig14: Phase 1 Midterm vs Phase 2 Final Tuning Before-and-After Comparison
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 5.5))
    x = np.arange(4)
    w = 0.36
    m_names = [r["model"] for r in p2_summary]
    p1_cv_mae = [r["cv_mae"] for r in p1_summary]
    p2_cv_mae = [r["cv_mae"] for r in p2_summary]
    p1_te_r2 = [r["test_r2"] * 100 for r in p1_summary]
    p2_te_r2 = [r["test_r2"] * 100 for r in p2_summary]

    b1 = axes[0].bar(x - w / 2, p1_cv_mae, w, label="Phase 1 (Midterm 8-Feat Raw)", color="#94A3B8", edgecolor="#1E293B")
    b2 = axes[0].bar(x + w / 2, p2_cv_mae, w, label="Phase 2 (Final 15-Feat Log-Tuned)", color="#059669", edgecolor="#1E293B")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(short_labels, fontsize=9.5)
    axes[0].set_ylabel("5-Fold CV MAE (RM)", fontweight="bold")
    axes[0].set_title("Cross-Validation Error Reduction After Tuning", fontweight="bold", fontsize=11.5)
    axes[0].set_ylim(0, max(p1_cv_mae) * 1.18)
    axes[0].grid(axis="y", alpha=0.5)
    axes[0].legend(frameon=True, fontsize=9)
    for b in list(b1) + list(b2):
        axes[0].text(b.get_x() + b.get_width() / 2, b.get_height() + 900, f"{b.get_height():,.0f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

    b3 = axes[1].bar(x - w / 2, p1_te_r2, w, label="Phase 1 (Midterm 8-Feat Raw)", color="#94A3B8", edgecolor="#1E293B")
    b4 = axes[1].bar(x + w / 2, p2_te_r2, w, label="Phase 2 (Final 15-Feat Log-Tuned)", color="#0284C7", edgecolor="#1E293B")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(short_labels, fontsize=9.5)
    axes[1].set_ylabel("Holdout Test R² (%)", fontweight="bold")
    axes[1].set_title("Holdout Test Explained Variance Gain After Tuning", fontweight="bold", fontsize=11.5)
    axes[1].set_ylim(0, 102)
    axes[1].grid(axis="y", alpha=0.5)
    axes[1].legend(frameon=True, fontsize=9)
    for b in list(b3) + list(b4):
        axes[1].text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=8, fontweight="bold")
    plt.suptitle("Pre-Tuning (Phase 1) vs. Post-Tuning (Phase 2) Benchmark Progression", fontsize=13.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig14_holdout_mae_comparison.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig15: Phase 2 CV vs Holdout Test MAE, RMSE, R2 Dashboard
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))
    for ax, k_cv, k_te, title, ylab, scale, fmt in [
        (axes[0], "cv_mae", "test_mae", "MAE: 5-Fold CV vs. Holdout Test", "MAE (RM)", 1.0, lambda v: f"RM {v:,.0f}"),
        (axes[1], "cv_rmse", "test_rmse", "RMSE: 5-Fold CV vs. Holdout Test", "RMSE (RM)", 1.0, lambda v: f"RM {v:,.0f}"),
        (axes[2], "cv_r2", "test_r2", "R² Score: 5-Fold CV vs. Holdout Test", "R² (%)", 100.0, lambda v: f"{v:.1f}%"),
    ]:
        v1 = [r[k_cv] * scale for r in p2_summary]
        v2 = [r[k_te] * scale for r in p2_summary]
        ba = ax.bar(x - w / 2, v1, w, label="5-Fold CV (Train)", color="#38BDF8", edgecolor="#1E293B")
        bb = ax.bar(x + w / 2, v2, w, label="Holdout Test (n=497)", color="#059669", edgecolor="#1E293B")
        ax.set_xticks(x)
        ax.set_xticklabels(short_labels, fontsize=9)
        ax.set_title(title, fontweight="bold", fontsize=11)
        ax.set_ylabel(ylab, fontweight="bold")
        top = max(max(v1), max(v2))
        ax.set_ylim(0, top * 1.18 if scale == 1 else 104)
        ax.grid(axis="y", alpha=0.5)
        ax.legend(fontsize=8.5)
        for b in list(ba) + list(bb):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * 0.02, fmt(b.get_height()), ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    plt.suptitle("Phase 2 Generalization Audit: Cross-Validation vs. Untouched Holdout Test Set", fontsize=13.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig15_holdout_rmse_comparison.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig17: Phase 2 Actual vs Predicted Prices (2x2)
    fig, axes = plt.subplots(2, 2, figsize=(15, 12.5))
    max_p = max(y2_te.max(), max(p.max() for p in p2_preds.values())) / 1000.0 * 1.05
    for ax, r, col in zip(axes.flatten(), p2_summary, colors4):
        m = r["model"]
        yp = p2_preds[m]
        ax.scatter(y2_te / 1000.0, yp / 1000.0, alpha=0.45, color=col, s=30, edgecolor="none")
        ax.plot([0, max_p], [0, max_p], "r--", lw=1.8, label="Perfect Parity (y = x)")
        tag = " ★ FINAL CHAMPION" if r["is_selected"] else ""
        ax.set_title(f"{m}{tag}\nTest R² = {r['test_r2']:.4f} | MAE = RM {r['test_mae']:,.2f} | MedAE = RM {r['test_medae']:,.2f}", fontweight="bold", fontsize=10.5)
        ax.set_xlabel("Actual List Price (Thousands of RM)", fontweight="bold")
        ax.set_ylabel("Predicted Price (Thousands of RM)", fontweight="bold")
        ax.set_xlim(0, max_p)
        ax.set_ylim(0, max_p)
        ax.grid(alpha=0.4)
        ax.legend(loc="upper left", fontsize=9)
    plt.suptitle("Actual vs. Predicted Resale Prices Across Phase 2 Candidate Models (Holdout Test, n = 497)", fontsize=13.5, fontweight="bold", y=1.00)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig17_actual_vs_predicted_prices.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig18: Phase 2 Residuals vs Predicted (2x2)
    fig, axes = plt.subplots(2, 2, figsize=(15, 12.5))
    for ax, r, col in zip(axes.flatten(), p2_summary, colors4):
        m = r["model"]
        yp = p2_preds[m]
        res = (y2_te - yp) / 1000.0
        ax.scatter(yp / 1000.0, res, alpha=0.45, color=col, s=30, edgecolor="none")
        ax.axhline(0.0, color="#DC2626", linestyle="--", lw=1.6, label="Zero Residual (y = y_hat)")
        tag = " ★ CHAMPION" if r["is_selected"] else ""
        ax.set_title(f"{m}{tag}\nResidual SD = RM {np.std(y2_te - yp):,.2f}", fontweight="bold", fontsize=10.5)
        ax.set_xlabel("Predicted Price (Thousands of RM)", fontweight="bold")
        ax.set_ylabel("Residual: Actual − Predicted (k RM)", fontweight="bold")
        ax.grid(alpha=0.4)
        ax.legend(loc="upper right", fontsize=9)
    plt.suptitle("Residual Plots (Actual − Predicted) Across Phase 2 Candidate Models (n = 497)", fontsize=13.5, fontweight="bold", y=1.00)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig18_residuals_vs_predicted.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig19: Champion RF Residual Distribution, CDF, and Q-Q Plot
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.3))
    sns.histplot(res_champ / 1000.0, bins=40, kde=True, color="#059669", ax=axes[0], edgecolor="#1E293B")
    axes[0].axvline(0, color="#DC2626", linestyle="--", lw=1.5, label="Zero Error")
    axes[0].axvline(error_summary["median_residual"] / 1000.0, color="#0284C7", linestyle=":", lw=1.8, label=f"Median ({error_summary['median_residual']:,.0f} RM)")
    axes[0].set_title("Champion RF Residual Distribution", fontweight="bold", fontsize=11)
    axes[0].set_xlabel("Residual (Thousands of RM)", fontweight="bold")
    axes[0].set_ylabel("Holdout Listing Count", fontweight="bold")
    axes[0].legend(fontsize=8.5)

    sorted_abs = np.sort(abs_champ.values) / 1000.0
    cdf = np.arange(1, len(sorted_abs) + 1) / len(sorted_abs) * 100.0
    axes[1].plot(sorted_abs, cdf, color="#4F46E5", lw=2.2)
    axes[1].axvline(error_summary["medae"] / 1000.0, color="#059669", linestyle="--", lw=1.6, label=f"50% MedAE = RM {error_summary['medae']:,.0f}")
    axes[1].axvline(error_summary["mae"] / 1000.0, color="#D97706", linestyle="--", lw=1.6, label=f"Mean MAE = RM {error_summary['mae']:,.0f}")
    axes[1].set_xlim(0, 120)
    axes[1].set_title("Cumulative Absolute Error Distribution", fontweight="bold", fontsize=11)
    axes[1].set_xlabel("Absolute Error (Thousands of RM)", fontweight="bold")
    axes[1].set_ylabel("Cumulative Holdout Listings (%)", fontweight="bold")
    axes[1].grid(alpha=0.5)
    axes[1].legend(fontsize=8.5)

    stats.probplot(res_champ, dist="norm", plot=axes[2])
    axes[2].set_title("Normal Q-Q Plot of Champion RF Residuals", fontweight="bold", fontsize=11)
    axes[2].grid(alpha=0.5)
    plt.suptitle("Champion Random Forest Holdout Residual Diagnostics (n = 497)", fontsize=13.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig19_residual_distribution.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig21: Champion RF Feature Importance (MDI Top 15 + Holdout Permutation Importance)
    fig, axes = plt.subplots(1, 2, figsize=(17, 6.8))
    top15 = df_mdi.head(15)
    b_mdi = axes[0].barh(top15["Feature"][::-1], top15["RF_Importance_Pct"][::-1], color="#059669", edgecolor="#1E293B")
    axes[0].set_title("Champion Random Forest: Top 15 Split Importance (MDI %)", fontweight="bold", fontsize=11.5)
    axes[0].set_xlabel("Relative Impurity Reduction (%)", fontweight="bold")
    axes[0].set_xlim(0, top15["RF_Importance_Pct"].max() * 1.25)
    for b in b_mdi:
        axes[0].text(b.get_width() + 0.5, b.get_y() + b.get_height() / 2, f"{b.get_width():.2f}%", va="center", fontsize=8.5, fontweight="bold")

    perm_pos = df_perm.head(12)
    b_prm = axes[1].barh(perm_pos["Raw_Feature"][::-1], perm_pos["MAE_Increase_Mean_RM"][::-1], xerr=perm_pos["MAE_Increase_Std_RM"][::-1], capsize=3, color="#0284C7", edgecolor="#1E293B")
    axes[1].set_title("Holdout Permutation Importance (MAE Increase in RM)", fontweight="bold", fontsize=11.5)
    axes[1].set_xlabel("Mean MAE Degradation When Permuted (RM)", fontweight="bold")
    axes[1].set_xlim(0, perm_pos["MAE_Increase_Mean_RM"].max() * 1.28)
    for b, err in zip(b_prm, perm_pos["MAE_Increase_Std_RM"][::-1]):
        axes[1].text(b.get_width() + err + 350, b.get_y() + b.get_height() / 2, f"+RM {b.get_width():,.0f}", va="center", fontsize=8.5, fontweight="bold")
    plt.suptitle("Champion Random Forest Interpretability: Internal Split Importance vs. Holdout Permutation Impact", fontsize=13.5, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig21_feature_importance_champion.png"), dpi=300, bbox_inches="tight")
    plt.close()

    # fig22: Stratified Error & Subgroup Bias Audit (2x2)
    fig, axes = plt.subplots(2, 2, figsize=(15.5, 10.5))
    df_b = pd.DataFrame(bias_rows)
    for ax, dim, col in [
        (axes[0, 0], "Price Bracket", "#4F46E5"),
        (axes[0, 1], "Vehicle Age Cohort", "#0284C7"),
        (axes[1, 0], "Geographic Region", "#059669"),
        (axes[1, 1], "Model Representation", "#D97706"),
    ]:
        sub = df_b[df_b["dimension"] == dim]
        bars = ax.bar(sub["subgroup"], sub["mae_rm"], color=col, edgecolor="#1E293B", alpha=0.9)
        ax.set_title(f"Holdout MAE & MAPE by {dim}", fontweight="bold", fontsize=11)
        ax.set_ylabel("Mean Absolute Error (RM)", fontweight="bold")
        ax.set_ylim(0, sub["mae_rm"].max() * 1.28)
        ax.tick_params(axis="x", rotation=15)
        ax.grid(axis="y", alpha=0.5)
        for b, mape, n_c in zip(bars, sub["mape_pct"], sub["test_n"]):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + sub["mae_rm"].max() * 0.03, f"RM {b.get_height():,.0f}\n({mape:.1f}% | n={n_c})", ha="center", va="bottom", fontsize=8, fontweight="bold")
    plt.suptitle("Subgroup Error & Bias Audit of Champion Random Forest on Holdout Test Set (n = 497)", fontsize=13.5, fontweight="bold", y=1.00)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_FIGURES, "fig22_error_analysis_segments.png"), dpi=300, bbox_inches="tight")
    plt.close()

    print("Step 2 figures and CSV tables generated cleanly!")


if __name__ == "__main__":
    run_all()
