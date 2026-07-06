"""
train_model.py
---------------
Trains and compares two regression models (Random Forest, Gradient Boosting)
to predict total vehicle repair cost from:

    Make, Model, Part, Severity, Car_Age_Years, Labor_Hours, Base_Part_Price

Saves the best-performing model + the fitted encoders to model/ so they can be
reused by predict.py (and eventually called from app.py after YOLOv8 detects
damaged parts, in place of the original repo's flat dictionary lookup).
"""

import json
import joblib
import pandas as pd
import numpy as np

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OrdinalEncoder
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DATA_PATH = "data/repair_cost_dataset.csv"
MODEL_PATH = "model/repair_cost_model.joblib"
ENCODER_PATH = "model/encoders.joblib"
METRICS_PATH = "model/metrics.json"

CATEGORICAL_COLS = ["Make", "Model", "Part", "Severity"]
NUMERIC_COLS = ["Car_Age_Years", "Labor_Hours", "Base_Part_Price"]
TARGET_COL = "Total_Repair_Cost"


def load_data():
    df = pd.read_csv(DATA_PATH)
    return df


def encode_features(df, encoder=None, fit=False):
    if fit:
        encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
        encoded = encoder.fit_transform(df[CATEGORICAL_COLS])
    else:
        encoded = encoder.transform(df[CATEGORICAL_COLS])

    encoded_df = pd.DataFrame(encoded, columns=CATEGORICAL_COLS, index=df.index)
    features = pd.concat([encoded_df, df[NUMERIC_COLS]], axis=1)
    return features, encoder


def evaluate(model, X_test, y_test, name):
    preds = model.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    rmse = np.sqrt(mean_squared_error(y_test, preds))
    r2 = r2_score(y_test, preds)
    print(f"\n{name}")
    print(f"  MAE  : Rs. {mae:,.2f}")
    print(f"  RMSE : Rs. {rmse:,.2f}")
    print(f"  R^2  : {r2:.4f}")
    return {"mae": mae, "rmse": rmse, "r2": r2}


def main():
    df = load_data()

    X = df[CATEGORICAL_COLS + NUMERIC_COLS]
    y = df[TARGET_COL]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    X_train_enc, encoder = encode_features(X_train, fit=True)
    X_test_enc, _ = encode_features(X_test, encoder=encoder, fit=False)

    candidates = {
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=300, max_depth=14, min_samples_leaf=2,
            random_state=42, n_jobs=-1
        ),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            n_estimators=300, max_depth=4, learning_rate=0.05, random_state=42
        ),
    }

    results = {}
    fitted_models = {}
    for name, model in candidates.items():
        model.fit(X_train_enc, y_train)
        results[name] = evaluate(model, X_test_enc, y_test, name)
        fitted_models[name] = model

    best_name = min(results, key=lambda n: results[n]["rmse"])
    best_model = fitted_models[best_name]
    print(f"\nBest model: {best_name} (lowest RMSE)")

    # Feature importance from the best model
    importances = pd.Series(
        best_model.feature_importances_, index=X_train_enc.columns
    ).sort_values(ascending=False)
    print("\nFeature importances:")
    print(importances)

    joblib.dump(best_model, MODEL_PATH)
    joblib.dump(encoder, ENCODER_PATH)

    with open(METRICS_PATH, "w") as f:
        json.dump(
            {
                "best_model": best_name,
                "results": results,
                "feature_importances": importances.to_dict(),
            },
            f,
            indent=2,
        )

    print(f"\nSaved model -> {MODEL_PATH}")
    print(f"Saved encoder -> {ENCODER_PATH}")
    print(f"Saved metrics -> {METRICS_PATH}")


if __name__ == "__main__":
    main()
