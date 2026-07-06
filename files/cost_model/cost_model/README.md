# Vehicle Repair Cost Estimation Model

Built on top of the real part-price data extracted from
[sahilkhan-7/accident-damage-detection](https://github.com/sahilkhan-7/accident-damage-detection).

## Why this exists

The original repo detects damaged parts with YOLOv8, then estimates cost by
directly reading a fixed `Make -> Model -> Part -> price` lookup table
(`car_parts_prices.json`). That's a reasonable demo, but it can't reflect:

- **Damage severity** (a scratch vs. a fully smashed part cost very differently)
- **Vehicle age** (older cars often use cheaper aftermarket parts)
- **Labor cost** (mechanic time, not just the part itself)

This project keeps the repo's real pricing data as ground truth, but wraps it
in an actual regression model trained on severity/age/labor-aware synthetic
data, so the estimate responds to more than just "which part is damaged."

## Pipeline

```
data/car_parts_prices.json        <- real prices, extracted from the repo
        |
        v
src/generate_dataset.py           <- builds repair_cost_dataset.csv
        |                            (severity multiplier + age depreciation
        |                             + labor cost + noise, on top of the
        |                             real base prices)
        v
data/repair_cost_dataset.csv
        |
        v
src/train_model.py                <- trains RandomForest & GradientBoosting,
        |                             picks the best by RMSE
        v
model/repair_cost_model.joblib    <- trained model
model/encoders.joblib             <- fitted categorical encoder
model/metrics.json                <- MAE / RMSE / R^2 / feature importances
        |
        v
src/predict.py                    <- inference: predict_repair_cost(...)
```

## Results

| Model | MAE (INR) | RMSE (INR) | R² |
|---|---|---|---|
| Random Forest | ~854 | ~1,253 | 0.961 |
| Gradient Boosting (selected) | ~834 | ~1,213 | 0.963 |

Feature importance confirms the model is using sensible signal: **Severity**
and **Base_Part_Price** dominate, with Car_Age and Labor_Hours contributing
secondary adjustments — Make/Model/Part barely matter on their own once
Base_Part_Price already encodes that information (as expected).

## Usage

```bash
pip install pandas numpy scikit-learn joblib

# 1. Build the synthetic training set from the real price table
python src/generate_dataset.py

# 2. Train and save the model
python src/train_model.py

# 3. Predict a cost
python src/predict.py --make HONDA --model City --part Bumper --severity Severe --age 5
```

As a library, for plugging into the Flask app in place of the dictionary lookup:

```python
from src.predict import predict_repair_cost, predict_for_detected_parts

# Single part
cost = predict_repair_cost("HONDA", "City", "Bumper", severity="Severe", car_age=5)

# Multiple parts detected by YOLOv8 in one image
breakdown = predict_for_detected_parts(
    "TOYOTA", "Fortuner",
    detected_parts=[("Bumper", "Severe"), ("Light", "Minor"), ("Door", "Moderate")],
    car_age=3,
)
# {'Bumper': 20403.23, 'Light': 1843.74, 'Door': 17115.94, 'TOTAL': 39362.91}
```

## Honest limitations

- **The training data is synthetic.** The repo has no historical claims/cost
  dataset, so severity multipliers, labor rates, and depreciation curves are
  reasonable assumptions, not fitted from real repair invoices. Swap in real
  claims data (insurer records, garage invoices) for production use, and the
  same pipeline (encode -> train -> predict) will hold.
- **Severity must currently be supplied** (e.g., from a separate
  classifier or manual input) — YOLOv8 in the original repo detects *which*
  part is damaged but not *how badly*. A natural next step is training a
  second small classifier (minor/moderate/severe) on bounding-box size /
  damage-area ratio from the detection output, then feeding that into
  `predict_repair_cost()` automatically.
- **Labor rate (₹600/hr) is a fixed assumption** — make it configurable per
  region/garage if deploying this for real users.
