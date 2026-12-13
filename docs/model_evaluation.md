# YOLO ingredient detector: evaluation

Model: `yolo11n` (2.6 M parameters, 5.5 MB), trained on Google Colab (Tesla T4) with a **12-minute budget** (7 epochs, 512 px).
Data: *Multi-Class Fruit and Vegetable Detection*, Zenodo record 18904638, CC BY 4.0 (30 classes).
Raw log: [colaboutput.md](colaboutput.md). Notebook: `data-pipeline/notebooks/train_yolo_colab.ipynb`.

## Headline results (held-out **test** split: 1,517 images, 15,452 boxes)

| Metric | Value |
|---|---|
| mAP@50 | **0.565** |
| mAP@50-95 | **0.332** |
| Precision | 0.552 |
| Recall | 0.551 |
| Inference | ~2.6 ms/image on a T4 |

The validation split (2,206 images) gave mAP@50 0.498 / mAP@50-95 0.278. The test split was never used to choose the checkpoint. It scores higher than validation, which is plausible given test has a different class mix, but it is a single run and not a statistically careful comparison.

A separate local check through the app's own detector (`conf=0.35`) found 172 of 198 true ingredients (87%) across 200 random test images. That measures "was this ingredient named anywhere in the image", which is much more lenient than mAP (no box overlap, no counting), so the two numbers are not comparable.

## Per-class results (test split)

Classes with fewer than ~20 test boxes (marked in the table by tiny counts, e.g. banana 5, carrot 7, strawberry 3, radish 8) are statistically meaningless: a single box moves their score a lot.

| Class | Images | Boxes | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| apple | 340 | 3635 | 0.594 | 0.781 | 0.748 | 0.448 |
| apricot | 9 | 120 | 0.837 | 0.386 | 0.573 | 0.374 |
| brinjal | 7 | 14 | 0.353 | 0.157 | 0.28 | 0.133 |
| banana | 4 | 5 | 0.802 | 0.811 | 0.967 | 0.608 |
| bean | 5 | 10 | 1 | 0 | 0.131 | 0.0524 |
| carrot | 3 | 7 | 0.345 | 0.857 | 0.789 | 0.379 |
| cherry | 56 | 1825 | 0.803 | 0.23 | 0.271 | 0.167 |
| courgette | 13 | 22 | 0.143 | 0.136 | 0.104 | 0.0394 |
| dragonfruit | 27 | 188 | 0.277 | 0.761 | 0.537 | 0.149 |
| durian | 14 | 40 | 0.751 | 0.9 | 0.889 | 0.498 |
| fig | 142 | 453 | 0.66 | 0.671 | 0.687 | 0.365 |
| grape | 9 | 71 | 0.46 | 0.746 | 0.657 | 0.226 |
| lemon | 29 | 249 | 0.585 | 0.353 | 0.418 | 0.262 |
| lime | 65 | 223 | 0.68 | 0.91 | 0.899 | 0.587 |
| lychee | 82 | 1552 | 0.713 | 0.88 | 0.879 | 0.487 |
| mango | 28 | 164 | 0.687 | 0.829 | 0.827 | 0.531 |
| orange | 260 | 4330 | 0.499 | 0.711 | 0.616 | 0.317 |
| peach | 58 | 488 | 0.569 | 0.335 | 0.382 | 0.235 |
| pear | 26 | 226 | 0.358 | 0.575 | 0.438 | 0.278 |
| pepper | 6 | 12 | 0.159 | 0.167 | 0.233 | 0.078 |
| pineapple | 27 | 60 | 0.609 | 0.75 | 0.715 | 0.283 |
| plum | 5 | 55 | 0.731 | 0.4 | 0.428 | 0.25 |
| pomegranate | 29 | 408 | 0.481 | 0.167 | 0.286 | 0.131 |
| quince | 13 | 194 | 0.266 | 0.152 | 0.157 | 0.0794 |
| radish | 3 | 8 | 0 | 0 | 0.0736 | 0.0276 |
| rice | 19 | 60 | 0.858 | 0.517 | 0.73 | 0.442 |
| strawberry | 3 | 3 | 0.647 | 1 | 1 | 1 |
| tomato | 211 | 983 | 0.601 | 0.879 | 0.81 | 0.565 |
| watermelon | 20 | 47 | 0.525 | 0.915 | 0.869 | 0.636 |

`salad` appears in the model's classes but has no test samples, so it is absent from this table (and has no score at all).

## What works and what doesn't

- **Reliable (mAP50 >= 0.75 with enough samples):** apple, lychee, lime, tomato, watermelon, mango, durian.
- **Weak:** bean (0 recall), courgette, radish, pepper, brinjal, quince, pomegranate, cherry (recall 0.23 despite 1,825 test boxes). Treat detections of these as suggestions that the user confirms (the app already requires confirmation).
- **Under-trained:** validation mAP was still rising every epoch (0.17 → 0.50) when the time cap stopped training. More time is the cheapest improvement: raise `TRAIN_MINUTES` to 40-60, or use `yolo11s`.
- **Imbalance:** apple/orange/cherry/lychee have thousands of boxes; many classes have a handful. Fruit trees with hundreds of small fruits per image (up to 812 boxes) dominate the box counts.
- **Coverage gap:** onion, potato, egg, chicken, spinach, garlic and other staples are not in this dataset, so YOLO cannot detect them. The hybrid route falls back to the vision LLM for those.
- **Data quality:** Ultralytics skipped 37 train / 13 val / 5 test images whose label files mix polygon and box rows (mostly apple-tree photos). It also warned about 176 stray polygon rows. Harmless, but the labels should be cleaned in a longer run.
- **Dataset caveat:** images are web photos of produce, often on plain backgrounds or on trees. Performance on cluttered home-kitchen photos has **not** been measured.
