"""
generate_dataset.py
--------------------
The original repo (sahilkhan-7/accident-damage-detection) only stores a flat
Make -> Model -> Part -> fixed_price lookup table (car_parts_prices.json) and
returns that number directly as the "repair cost" once YOLOv8 detects a part.

There is no real cost-history dataset in the repo to train a model on, so this
script builds a realistic SYNTHETIC training set that layers the real,
extracted part prices with the other variables that actually drive a repair
bill in the real world:

  - Damage severity (minor / moderate / severe) -> changes whether the part
    is just repainted, dent-repaired, or fully replaced.
  - Vehicle age -> older cars lean on cheaper aftermarket parts.
  - Labor hours & labor rate -> severity-dependent mechanic time.
  - Random noise -> shop-to-shop / region-to-region price variation.

This keeps the ML model grounded in the repo's real pricing data instead of
inventing prices out of thin air, while giving it enough signal to learn
something beyond "copy the dictionary value".
"""

import json
import random
import pandas as pd
import numpy as np

RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

PRICE_TABLE_PATH = "data/car_parts_prices.json"
OUTPUT_CSV_PATH = "data/repair_cost_dataset.csv"

# Severity -> (part cost multiplier, labor hours range, label)
# minor    -> paint / minor dent repair, part itself barely touched
# moderate -> dent repair + partial part replacement
# severe   -> full part replacement
SEVERITY_PROFILE = {
    "Minor":    {"part_multiplier": (0.15, 0.30), "labor_hours": (0.5, 1.5)},
    "Moderate": {"part_multiplier": (0.40, 0.70), "labor_hours": (1.5, 3.5)},
    "Severe":   {"part_multiplier": (0.90, 1.30), "labor_hours": (3.0, 6.0)},
}

LABOR_RATE_PER_HOUR = 600  # INR, typical Indian multi-brand garage rate
N_SAMPLES_PER_COMBO = 25   # rows generated per (make, model, part) combination


def load_price_table(path: str) -> dict:
    with open(path, "r") as f:
        return json.load(f)


def age_depreciation_factor(age_years: int) -> float:
    """Older cars more often use cheaper aftermarket/used parts.
    Caps the discount at 40% off for very old vehicles."""
    factor = 1 - min(age_years * 0.025, 0.40)
    return factor


def generate_row(make, model, part, base_price):
    severity = random.choice(list(SEVERITY_PROFILE.keys()))
    profile = SEVERITY_PROFILE[severity]

    car_age = random.randint(0, 15)
    dep_factor = age_depreciation_factor(car_age)

    part_multiplier = random.uniform(*profile["part_multiplier"])
    labor_hours = round(random.uniform(*profile["labor_hours"]), 1)

    part_cost = base_price * part_multiplier * dep_factor
    labor_cost = labor_hours * LABOR_RATE_PER_HOUR

    # small amount of real-world noise (shop variation, taxes, misc)
    noise = np.random.normal(loc=0, scale=0.05) * (part_cost + labor_cost)

    total_cost = max(500, part_cost + labor_cost + noise)

    return {
        "Make": make,
        "Model": model,
        "Part": part,
        "Severity": severity,
        "Car_Age_Years": car_age,
        "Labor_Hours": labor_hours,
        "Base_Part_Price": base_price,
        "Total_Repair_Cost": round(total_cost, 2),
    }


def main():
    price_table = load_price_table(PRICE_TABLE_PATH)

    rows = []
    for make, models in price_table.items():
        for model, parts in models.items():
            for part, base_price in parts.items():
                for _ in range(N_SAMPLES_PER_COMBO):
                    rows.append(generate_row(make, model, part, base_price))

    df = pd.DataFrame(rows)
    df.to_csv(OUTPUT_CSV_PATH, index=False)
    print(f"Generated {len(df)} rows -> {OUTPUT_CSV_PATH}")
    print(df.head())
    print("\nTotal_Repair_Cost stats:")
    print(df["Total_Repair_Cost"].describe())


if __name__ == "__main__":
    main()
