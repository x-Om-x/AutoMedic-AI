"""
predict.py
----------
Inference interface for the trained repair-cost model.

This is what would replace the original repo's flat dictionary lookup in
app.py: once YOLOv8 detects which parts are damaged, call
`predict_repair_cost()` per part (with an assumed/inputted severity) instead
of just reading car_parts_prices.json directly.

Usage (CLI):
    python src/predict.py --make HONDA --model City --part Bumper \
        --severity Moderate --age 4

Usage (as a library):
    from predict import predict_repair_cost
    cost = predict_repair_cost("HONDA", "City", "Bumper", "Moderate", car_age=4)
"""

import json
import argparse
import joblib
import pandas as pd

import os

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model", "repair_cost_model.joblib")
ENCODER_PATH = os.path.join(BASE_DIR, "model", "encoders.joblib")
PRICE_TABLE_PATH = os.path.join(BASE_DIR, "data", "car_parts_prices.json")

CATEGORICAL_COLS = ["Make", "Model", "Part", "Severity"]
NUMERIC_COLS = ["Car_Age_Years", "Labor_Hours", "Base_Part_Price"]

# Same labor-hour midpoints used to build the training data, kept in sync
# so a caller who doesn't know labor hours gets a sensible default.
DEFAULT_LABOR_HOURS = {"Minor": 1.0, "Moderate": 2.5, "Severe": 4.5}

_model = None
_encoder = None
_price_table = None


def _load_artifacts():
    global _model, _encoder, _price_table
    if _model is None:
        _model = joblib.load(MODEL_PATH)
    if _encoder is None:
        _encoder = joblib.load(ENCODER_PATH)
    if _price_table is None:
        with open(PRICE_TABLE_PATH, "r") as f:
            _price_table = json.load(f)


def get_base_price(make: str, model: str, part: str) -> float:
    _load_artifacts()
    try:
        return float(_price_table[make.upper()][model][part])
    except KeyError:
        raise ValueError(
            f"No price entry for Make='{make}', Model='{model}', Part='{part}'. "
            f"Check spelling/casing against car_parts_prices.json."
        )


def predict_repair_cost(
    make: str,
    model: str,
    part: str,
    severity: str = "Moderate",
    car_age: int = 0,
    labor_hours: float = None,
) -> float:
    """Predict total repair cost (in INR) for one damaged part.

    Args:
        make: e.g. "HONDA" (must match car_parts_prices.json keys)
        model: e.g. "City"
        part: one of Bonnet, Bumper, Dickey, Door, Fender, Light, Windshield
        severity: "Minor" | "Moderate" | "Severe"
        car_age: vehicle age in years
        labor_hours: optional override; defaults to a severity-based estimate
    """
    _load_artifacts()

    severity = severity.capitalize()
    if severity not in DEFAULT_LABOR_HOURS:
        raise ValueError("severity must be one of: Minor, Moderate, Severe")

    base_price = get_base_price(make, model, part)
    if labor_hours is None:
        labor_hours = DEFAULT_LABOR_HOURS[severity]

    row = pd.DataFrame([{
        "Make": make.upper(),
        "Model": model,
        "Part": part,
        "Severity": severity,
        "Car_Age_Years": car_age,
        "Labor_Hours": labor_hours,
        "Base_Part_Price": base_price,
    }])

    encoded = _encoder.transform(row[CATEGORICAL_COLS])
    encoded_df = pd.DataFrame(encoded, columns=CATEGORICAL_COLS, index=row.index)
    features = pd.concat([encoded_df, row[NUMERIC_COLS]], axis=1)

    predicted_cost = _model.predict(features)[0]
    return round(float(predicted_cost), 2)


def predict_for_detected_parts(make, model, detected_parts, car_age=0):
    """Convenience helper: given a list of (part, severity) tuples detected
    by YOLOv8, returns a per-part cost breakdown + total."""
    breakdown = {}
    for part, severity in detected_parts:
        breakdown[part] = predict_repair_cost(
            make, model, part, severity=severity, car_age=car_age
        )
    breakdown["TOTAL"] = round(sum(breakdown.values()), 2)
    return breakdown


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Predict vehicle repair cost")
    parser.add_argument("--make", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--part", required=True)
    parser.add_argument("--severity", default="Moderate", choices=["Minor", "Moderate", "Severe"])
    parser.add_argument("--age", type=int, default=0, help="car age in years")
    args = parser.parse_args()

    cost = predict_repair_cost(
        args.make, args.model, args.part, severity=args.severity, car_age=args.age
    )
    print(f"Estimated repair cost: Rs. {cost:,.2f}")
