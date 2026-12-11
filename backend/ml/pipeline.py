"""
AutoValuate Machine Learning Preprocessing and Feature Engineering Pipeline
Research-aligned with Malaysian used-vehicle resale valuation study.
"""

import re
import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any, List
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.impute import SimpleImputer


class BrandMedianEncoder(BaseEstimator, TransformerMixin):
    """
    Leakage-free fold-safe Brand Median price encoder.
    Fits brand-level median prices strictly on the active training fold's target
    and maps unseen brands to the training fold's global median price.
    When nested inside TransformedTargetRegressor(func=log1p, inverse_func=expm1),
    target_is_log=True converts log1p(y) back to Ringgit Malaysia (RM) before
    computing medians so the feature scale remains interpretable in RM.
    """

    def __init__(
        self,
        brand_col: str = "Brand",
        out_col: str = "Brand_Median",
        target_is_log: bool = True,
    ):
        self.brand_col = brand_col
        self.out_col = out_col
        self.target_is_log = target_is_log

    def fit(self, X: pd.DataFrame, y: Any = None):
        if y is None:
            raise ValueError("BrandMedianEncoder requires target values y during fit().")
        y_arr = np.asarray(y, dtype=float)
        if self.target_is_log:
            y_arr = np.expm1(y_arr)
        brands = X[self.brand_col].reset_index(drop=True)
        y_series = pd.Series(y_arr).reset_index(drop=True)
        self.brand_medians_ = y_series.groupby(brands).median().to_dict()
        self.global_median_ = float(np.median(y_arr))
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X_out = X.copy()
        X_out[self.out_col] = (
            X_out[self.brand_col].map(self.brand_medians_).fillna(self.global_median_)
        )
        return X_out


def clean_currency_to_float(val: Any) -> float:
    """Extract numeric value in Malaysian Ringgit (RM) from formatted string."""
    if pd.isna(val):
        return np.nan
    cleaned = re.sub(r"[^\d.]", "", str(val))
    try:
        return float(cleaned) if cleaned else np.nan
    except ValueError:
        return np.nan


def parse_mileage_to_numeric(val: Any) -> float:
    """
    Parse odometer mileage string to continuous float in kilometers.
    Handles ranges like '70 - 75K KM' -> midpoint (72,500 KM)
    and point observations like '88300 KM' -> 88,300 KM.
    """
    if pd.isna(val):
        return np.nan
    s = str(val).strip().upper().replace("KM", "").strip()

    # Match interval ranges (e.g. '70 - 75K')
    m_range = re.match(r"^([\d.]+)\s*-\s*([\d.]+)\s*K?$", s)
    if m_range:
        low = float(m_range.group(1))
        high = float(m_range.group(2))
        mid = (low + high) / 2.0
        if high <= 500:
            mid *= 1000.0
        return mid

    # Match direct mileage number (e.g. '88300')
    m_single = re.match(r"^([\d.]+)$", s)
    if m_single:
        num = float(m_single.group(1))
        if num <= 500:
            num *= 1000.0
        return num

    return np.nan


def extract_manufacturing_year(desc: Any) -> float:
    """Extract 4-digit manufacturing year from listing title. If dual (2012/2013), use registration year."""
    if not isinstance(desc, str):
        return np.nan
    m = re.match(r"^(\d{4})(?:/(\d{4}))?", desc.strip())
    if m:
        return float(m.group(2)) if m.group(2) else float(m.group(1))
    return np.nan


def extract_engine_displacement(desc: Any) -> float:
    """Derive engine displacement in Liters (e.g. 1.8, 2.0) from description text."""
    if not isinstance(desc, str):
        return np.nan
    m = re.search(r"\b([0-5]\.[0-9])\b", desc)
    return float(m.group(1)) if m else np.nan


def extract_state_from_location(loc: Any) -> str:
    """Derive Malaysian administrative state/territory from Location column."""
    if not isinstance(loc, str) or not loc.strip():
        return "Unknown"
    return loc.split(",")[0].strip()


def extract_brand_from_description_or_model(val: Any) -> str:
    """
    Extract automotive manufacturer / brand from model or description text.
    Handles compound names in Malaysia (e.g. Mercedes-Benz, Land Rover, Alfa Romeo).
    """
    if not isinstance(val, str) or not val.strip():
        return "Unknown"
    s = val.strip()
    if re.search(r"\bMercedes(?:-Benz)?\b", s, re.IGNORECASE):
        return "Mercedes-Benz"
    if re.search(r"\bLand\s+Rover\b", s, re.IGNORECASE):
        return "Land Rover"
    if re.search(r"\bAlfa\s+Romeo\b", s, re.IGNORECASE):
        return "Alfa Romeo"
    tokens = s.split()
    return tokens[0] if tokens else "Unknown"


def is_luxury_brand(brand: Any) -> int:
    """Flag luxury / premium continental automotive brands."""
    luxury_brands = {
        "MERCEDES-BENZ", "BMW", "PORSCHE", "AUDI", "LEXUS", "LAND ROVER",
        "JAGUAR", "VOLVO", "MINI", "ALFA ROMEO", "MASERATI", "BENTLEY", "FERRARI"
    }
    b = str(brand).strip().upper()
    return 1 if b in luxury_brands else 0


def extract_body_type(desc: Any) -> str:
    """Extract automotive body segment from description or model text."""
    if not isinstance(desc, str) or not desc.strip():
        return "Sedan"
    s = str(desc).upper()
    if re.search(r"\bSUV\b|\bCROSSOVER\b|\b4X4\b|\b4WD\b", s):
        return "SUV"
    if re.search(r"\bMPV\b|\bVAN\b", s):
        return "MPV"
    if re.search(r"\bHATCHBACK\b", s):
        return "Hatchback"
    if re.search(r"\bPICKUP\b|\bTRUCK\b|\bHILUX\b|\bD-MAX\b|\bRANGER\b|\bNAVARA\b|\bTRITON\b", s):
        return "Pickup"
    if re.search(r"\bCOUPE\b|\bCONVERTIBLE\b|\bCABRIOLET\b|\bSPORTS\b", s):
        return "Coupe"
    return "Sedan"


def clean_dataset(df_raw: pd.DataFrame, filter_typos: bool = True) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Execute full leakage-free data cleansing and feature extraction on the Malaysian car dataset.
    Strictly removes 'Monthly_Installment' to prevent target leakage.
    Filters extreme data-entry typographical errors (e.g., non-luxury sedans priced over RM 300,000).
    """
    df = df_raw.copy()
    initial_rows = len(df)
    audit: Dict[str, Any] = {
        "initial_rows": initial_rows,
        "raw_columns": list(df.columns)
    }

    # Standardize column header spacing and naming
    df.columns = [c.strip() for c in df.columns]
    if "Milleage" in df.columns and "Mileage" not in df.columns:
        df.rename(columns={"Milleage": "Mileage"}, inplace=True)

    # 1. Target Variable Cleaning
    df["List_Price"] = df["List_Price"].apply(clean_currency_to_float)

    # 2. Mileage Parsing
    df["Mileage"] = df["Mileage"].apply(parse_mileage_to_numeric)

    # 3. Model Imputation for missing records via Description
    extracted_model = df["Description"].str.extract(
        r"^\d{4}(?:/\d{4})?\s+([A-Za-z0-9-]+(?:\s+[A-Za-z0-9.-]+){1,2})"
    )[0]
    df["Model"] = df["Model"].fillna(extracted_model).fillna("Unknown").astype(str).str.strip()

    # 4. Standardize Categorical Columns
    for col in ["Gear_Type", "Location"]:
        if col in df.columns:
            df[col] = df[col].fillna("Unknown").astype(str).str.strip()

    # 5. Feature Engineering
    df["Year"] = df["Description"].apply(extract_manufacturing_year)
    # Reference year 2024 as per baseline study
    df["Vehicle_Age"] = 2024.0 - df["Year"]
    df["Engine_Size"] = df["Description"].apply(extract_engine_displacement)
    df["State"] = df["Location"].apply(extract_state_from_location)
    df["Brand"] = df["Model"].apply(extract_brand_from_description_or_model)
    df["Body_Type"] = df["Description"].apply(extract_body_type)
    df["Is_Luxury"] = df["Brand"].apply(is_luxury_brand)
    df["Log_Mileage"] = np.log1p(df["Mileage"])
    df["Age_Squared"] = np.square(df["Vehicle_Age"].fillna(5.0))
    df["Log_Age"] = np.log1p(df["Vehicle_Age"].fillna(5.0))
    df["Engine_Squared"] = np.square(df["Engine_Size"].fillna(1.8))
    df["Mileage_Per_Year"] = df["Mileage"] / np.maximum(1.0, df["Vehicle_Age"].fillna(5.0))

    # 6. Target Leakage Prevention: STRICT PURGE of Monthly_Installment
    if "Monthly_Installment" in df.columns:
        df.drop(columns=["Monthly_Installment"], inplace=True)
        audit["target_leakage_purged"] = True
    else:
        audit["target_leakage_purged"] = False

    # 7. Deduplication & Validity check
    df = df.dropna(subset=["List_Price", "Mileage"])
    df = df.loc[df["List_Price"] > 0]
    dedup_subset = [c for c in ["Description", "List_Price", "Mileage", "Model", "Location"] if c in df.columns]
    before_dedup = len(df)
    df = df.drop_duplicates(subset=dedup_subset).reset_index(drop=True)
    audit["duplicates_removed"] = before_dedup - len(df)

    # 8. Anomaly & Data-Entry Typo Purge (Research Data Quality)
    if filter_typos:
        luxury_brands = [
            "Porsche", "Land Rover", "Lexus", "BMW", "Mercedes-Benz",
            "Audi", "Jaguar", "Alfa Romeo", "Ford"
        ]
        is_luxury_toyota = (df["Brand"] == "Toyota") & df["Model"].str.contains(
            r"Alphard|Vellfire|Land Cruiser|Supra|Granace|Century", case=False, na=False
        )
        is_legit_high_tier = df["Brand"].isin(luxury_brands) | is_luxury_toyota
        typo_mask = (df["List_Price"] > 300000.0) & (~is_legit_high_tier)
        typos_count = int(typo_mask.sum())
        df = df.loc[~typo_mask].reset_index(drop=True)
        audit["typos_removed"] = typos_count
    else:
        audit["typos_removed"] = 0

    audit["final_rows"] = len(df)
    audit["final_columns"] = list(df.columns)

    return df, audit


def build_preprocessors(
    numerical_features: List[str] = [
        "Mileage", "Vehicle_Age", "Engine_Size", "Mileage_Per_Year",
        "Log_Mileage", "Age_Squared", "Log_Age", "Engine_Squared", "Brand_Median"
    ],
    categorical_features: List[str] = ["Brand", "Model", "Gear_Type", "State", "Body_Type", "Is_Luxury"]
) -> Tuple[ColumnTransformer, ColumnTransformer]:
    """
    Construct scikit-learn ColumnTransformers for:
    - linear models (with StandardScaler on numeric features)
    - tree ensemble models (without scaling to preserve natural split thresholds)
    """
    # Linear Preprocessor (StandardScaler)
    num_pipeline_scaled = Pipeline([
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler())
    ])

    # Tree Preprocessor (No scaling)
    num_pipeline_unscaled = Pipeline([
        ('imputer', SimpleImputer(strategy='median'))
    ])

    cat_pipeline = Pipeline([
        ('imputer', SimpleImputer(strategy='constant', fill_value='Missing')),
        ('ohe', OneHotEncoder(handle_unknown='ignore', sparse_output=False))
    ])

    linear_preprocessor = ColumnTransformer(
        transformers=[
            ('num', num_pipeline_scaled, numerical_features),
            ('cat', cat_pipeline, categorical_features)
        ],
        remainder='drop'
    )

    tree_preprocessor = ColumnTransformer(
        transformers=[
            ('num', num_pipeline_unscaled, numerical_features),
            ('cat', cat_pipeline, categorical_features)
        ],
        remainder='drop'
    )

    return linear_preprocessor, tree_preprocessor

