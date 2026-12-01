# Dataset Analysis & Licensing (`ai4privacy/pii-masking-300k`)

## Source
- **Dataset**: `ai4privacy/pii-masking-300k` on Hugging Face Hub
- **Inspection Script**: `backend/datasets/inspect_ai4privacy.py`
- **Inspection Report**: `backend/datasets/inspection_report.json`

## Verified Schema & Splits
- `train`: 177,677 rows
- `validation`: 47,728 rows
- Columns: `source_text`, `target_text`, `privacy_mask` (list of `{value, start, end, label}`), `span_labels`, `mbert_text_tokens`, `mbert_bio_labels`, `id`, `language`, `set`.

## Language Distribution (Train Split)
- French: 31,447
- German: 29,976
- English: 29,908
- Italian: 29,066
- Spanish: 28,847
- Dutch: 28,433

## Data Quality Findings
- Missing `source_text`: 0
- Malformed `privacy_mask`: 0
- Out-of-bounds spans (`s < 0` or `e > len(source_text)`): 7 (filtered during preprocessing)
- Exact duplicate `source_text` hashes in `train`: 25 (deduplicated via MD5 hash before splitting)
- **Test Split**: Because the upstream dataset provides only `train` and `validation`, Raksha creates a leak-free held-out `test` split from `validation` after removing all `source_text` hashes present in `train`.

## Licensing & Usage Restrictions (`LICENSE.md`)
- **Copyright**: Ai4Privacy 2024. All rights reserved.
- **Academic / Non-Commercial Use**: Permitted exclusively for academic research and non-commercial purposes, with attribution to AI4Privacy.
- **Commercial Use**: Strictly prohibited without prior discussion and an explicit commercial license from `licensing@ai4privacy.com`.
- **Redistribution & Derivative Works**: Redistribution, uploading to databases, or dissemination of derivative works requires explicit written permission from AI4Privacy.
- **Watermarking**: The dataset is watermarked to ensure license compliance.
