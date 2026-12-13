# Dataset Sources

## Fruits-360

- Official source: https://github.com/fruits-360/fruits-360-100x100
- Format: Classification with original `Training` and `Test` folders
- Purpose: Fruit and vegetable class recognition
- License: Existing repository license metadata should be inspected in `datasets/fruits-360-100x100/LICENSE`; the license was not inferred from this document.
- Source-reported image count: Not recorded by this pipeline
- Actual downloaded image count: Reported by `python data-pipeline/scripts/generate_dataset_report.py` after inspection
- Download: `python data-pipeline/scripts/download_datasets.py --dataset fruits-360`
- Note: Existing clones are preserved. This classification dataset is never converted to YOLO or included in object-detection consolidation.

## Food Ingredients Dataset — foodai-gtltk

- Official source: https://universe.roboflow.com/foodai-gtltk/food-ingredients-dataset-xvg17
- Format: YOLOv8 object detection
- Purpose: Ingredient bounding-box detection
- License: Not verified automatically; verify the Roboflow project page and record the project license before reuse.
- Source-reported image count: Not assumed
- Actual downloaded image count: Generated from disk by the reporting script
- Download: Configure `ROBOFLOW_API_KEY`, then run `python data-pipeline/scripts/download_datasets.py --dataset food-ingredients-4196`
- Note: The pipeline discovers available versions through the Roboflow SDK and does not assume a version.

## Food Ingredients Dataset — deteccion-de-alimentos

- Official source: https://universe.roboflow.com/deteccion-de-alimentos/food-ingredients-dataset-z7iyx
- Format: YOLOv8 object detection
- Purpose: Ingredient bounding-box detection
- License: Not verified automatically; verify the Roboflow project page and record the project license before reuse.
- Source-reported image count: Not assumed
- Actual downloaded image count: Generated from disk by the reporting script
- Download: Configure `ROBOFLOW_API_KEY`, then run `python data-pipeline/scripts/download_datasets.py --dataset food-ingredients-9780`
- Note: The pipeline discovers available versions through the Roboflow SDK and does not assume a version.

## Multi-Class Fruit and Vegetable Detection

- Official source: https://zenodo.org/records/18904638
- Verified title: Multi-Class Fruit and Vegetable Detection Dataset for Computer Vision
- Verified license metadata: CC-BY-4.0
- Format: Original archive structure and annotations are preserved
- Purpose: Multi-class fruit and vegetable object detection
- Source-reported image count: Not assumed
- Actual downloaded image count: Generated from disk by the reporting script
- Download: `python data-pipeline/scripts/download_datasets.py --dataset multiclass-fruits-vegetables`
- Archive: `AgricultureDataset.zip`
