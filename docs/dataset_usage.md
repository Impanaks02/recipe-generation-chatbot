# Dataset Pipeline Usage

## Setup

Use Python 3.12 and install the dataset dependencies:

```bash
python3.12 -m venv .venv-datasets
source .venv-datasets/bin/activate
pip install -r data-pipeline/requirements.txt
cp .env.example .env
```

Set `ROBOFLOW_API_KEY` in `.env` only if downloading Roboflow datasets. Never commit `.env`.

## Download

```bash
python data-pipeline/scripts/download_datasets.py --all
python data-pipeline/scripts/download_datasets.py --dataset fruits-360
python data-pipeline/scripts/download_datasets.py --dataset food-ingredients-4196
python data-pipeline/scripts/download_datasets.py --dataset food-ingredients-9780
python data-pipeline/scripts/download_datasets.py --dataset multiclass-fruits-vegetables
python data-pipeline/scripts/download_datasets.py --dataset fruits-360 --directory /custom/path
```

Downloads are logged to `datasets/raw/download_log.json`.

## Extract

```bash
python data-pipeline/scripts/extract_datasets.py
python data-pipeline/scripts/extract_datasets.py --directory /custom/path
```

Archives are extracted safely. Original ZIP files are retained.

## Inspect and validate

```bash
python data-pipeline/scripts/inspect_datasets.py
python data-pipeline/scripts/validate_annotations.py
python data-pipeline/scripts/detect_duplicates.py
python data-pipeline/scripts/generate_dataset_report.py
python data-pipeline/scripts/generate_class_mapping.py
```

Reports are written to `datasets/metadata/` and `datasets/reports/`. Invalid and duplicate images are not deleted.

## Consolidate

After reviewing the source datasets and their licenses:

```bash
python data-pipeline/scripts/consolidate_datasets.py --source datasets --output datasets/processed
```

Consolidation is optional and excludes Fruits-360. It only processes discovered `data.yaml` YOLO sources, remaps normalized class names, preserves train/validation/test separation, and rejects repeated and cross-split hashes.
