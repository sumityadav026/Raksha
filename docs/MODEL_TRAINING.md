# Model Training & Evaluation (`raksha-bert-pii`)

## 1. Dataset & Preprocessing
- **Primary Dataset**: `ai4privacy/pii-masking-300k`
- **Leak-Free Splitting**:
  - `train`: 12,000 unique English samples (MD5-deduplicated on normalized `source_text`)
  - `validation`: 2,000 unique English samples (disjoint from `train`)
  - `test`: 2,000 unique English samples (disjoint from `train` and `validation`)
- **Label Alignment**: BIO tags (49 labels across 24 entity types) were derived directly from validated `privacy_mask` character spans mapped to `bert-base-cased` subword `offset_mapping`, with `-100` assigned to special tokens. `GIVENNAME*`/`LASTNAME*` were unified to `PERSON` and `TEL` to `PHONE`; all other AI4Privacy categories were preserved.

## 2. Model Selection & Training Configuration
- **Base Model**: `bert-base-cased` (selected for strong English cased tokenization, 108M parameters, and fast local inference on Apple Silicon MPS / CPU).
- **Hardware**: Apple Silicon MPS (`device=mps`)
- **Hyperparameters**:
  - Epochs: `3`
  - Batch Size: `16`
  - Learning Rate: `3e-5` (AdamW, weight decay `0.01`, linear warmup `10%`)
  - Max Sequence Length: `192`

## 3. Training Progression
| Epoch | Train Loss | Val Precision | Val Recall | Val F1 |
|-------|------------|---------------|------------|--------|
| 1     | 0.4392     | 0.9066        | 0.9467     | 0.9262 |
| 2     | 0.0700     | 0.9309        | 0.9575     | 0.9440 |
| 3     | 0.0461     | 0.9422        | 0.9636     | 0.9528 |

## 4. Measured Test Set Evaluation (`seqeval`, 2,000 held-out samples, 12,830 entities)
- **Baseline (Pre-Fine-Tuning)**: Precision = `0.0006`, Recall = `0.0098`, F1 = `0.0012`
- **Fine-Tuned (`raksha-bert-pii`)**:
  - **Micro Precision**: `0.9356`
  - **Micro Recall**: `0.9611`
  - **Micro F1**: `0.9482`
  - **Macro F1**: `0.9489`

### Per-Entity Test F1 Highlights
- `EMAIL`: `0.9836` | `STATE`: `0.9795` | `IP`: `0.9736` | `STREET`: `0.9697`
- `BUILDING`: `0.9681` | `POSTCODE`: `0.9658` | `CITY`: `0.9589` | `PHONE`: `0.9578`
- `PERSON`: `0.9371` | `IDCARD`: `0.9335` | `PASSPORT`: `0.9300` | `DRIVERLICENSE`: `0.9295`
- `USERNAME`: `0.9204` | `PASS`: `0.8970` | `DATE`: `0.8756`

Full JSON report: `backend/evaluation/eval_report.json`.

## 5. Limitations
- Fine-tuned on English samples of `ai4privacy/pii-masking-300k` (synthetic/template-derived data).
- Indian-specific identifiers (`AADHAAR`, `PAN`, `IFSC`, `UPI_ID`, `PIN_CODE`, Indian mobile formats) are handled by the dedicated rule-based + checksum layer in `backend/app/services/indian_pii.py`.
