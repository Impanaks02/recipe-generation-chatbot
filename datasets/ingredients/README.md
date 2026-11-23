# Ingredient detector dataset

No images, labels, trained weights, or performance claims are included yet. The YOLO adapter remains unavailable until a custom checkpoint exists and its class names match `data.yaml` exactly. Generic COCO weights are intentionally rejected as ingredient predictions.

## Collection and labeling

- Collect consented, representative ingredient photographs across packaging, lighting, backgrounds, varieties, and occlusion conditions.
- Select a manageable set of visually distinguishable ingredient classes; revise `data.yaml` and labels together when the taxonomy changes.
- Annotate each visible object with a tight YOLO-format box: `class_id x_center y_center width height`, with coordinates normalized to `[0, 1]`.
- Keep each photograph and its `.txt` label paired in `images/<split>` and `labels/<split>`.
- Split by source session/household, not by near-duplicate image: suggested 70% train, 15% validation, 15% test. Keep the test set held out until final evaluation.
- Apply training-only augmentations such as moderate color/brightness changes, horizontal flips where semantically valid, and modest scale/crop variation. Avoid transformations that alter class identity.

## Training and evaluation

Use a current Ultralytics detection model as an initialization, train it on this dataset, then evaluate on the held-out test split. Review class-wise precision, recall, mAP@0.5, mAP@0.5:0.95, and confusion matrices, plus real-world false positives. Do not ship a checkpoint until class mapping and evaluation are reviewed.

The runtime accepts a model path in `YOLO_MODEL_PATH` and checks that the loaded model class names equal `data.yaml`. Store the custom checkpoint under `datasets/ingredients/models/` locally; model weights are excluded from Git.
