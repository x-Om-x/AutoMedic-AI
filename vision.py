import torch
from ultralytics import YOLO

import os
print("Loading damage detection model...")
model_path = os.path.join(os.path.dirname(__file__), "damage_detector", "weights", "best.pt")
damage_model = YOLO(model_path)
device = 'cuda' if torch.cuda.is_available() else 'cpu'
damage_model.to(device)
print(f"YOLO model loaded on device: {device}")


# ------------------------------- Functions -------------------------------

def detect_damage(image_path, threshold=0.25):
    """
    Run YOLO damage detection on the given image.

    threshold lowered from 0.5 → 0.25 so that valid detections
    (e.g. lamp broken, tire flat at ~0.3–0.45 confidence) are not
    silently dropped, which caused "No damage detected" in the UI
    even when YOLO clearly found damage in the terminal output.
    """
    # Normalise Windows backslash paths — cv2/YOLO can fail silently on raw backslashes
    if isinstance(image_path, str):
        image_path = image_path.replace("\\", "/")

    results = damage_model(image_path)
    detections = []

    for r in results:
        for box in r.boxes:
            cls  = int(box.cls[0])
            label = damage_model.names[cls]
            conf  = float(box.conf[0])

            if conf >= threshold:
                # Clean label: convert underscores and hyphens to spaces to match ML model CSV
                clean_label = label.replace("_", " ").replace("-", " ")
                
                detections.append({
                    "label":      clean_label.lower(),
                    "confidence": round(conf, 2),
                })

    return detections


def get_damage_labels(detections):
    """Return a deduplicated list of damage label strings."""
    return list(set([d["label"] for d in detections]))
