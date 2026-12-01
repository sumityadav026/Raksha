"""Inspect the actual ai4privacy/pii-masking-300k dataset schema, splits, labels, and license."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from datasets import load_dataset
from huggingface_hub import HfApi


REPORT_PATH = Path(__file__).resolve().parent / "inspection_report.json"


def main() -> None:
    print("Loading ai4privacy/pii-masking-300k...")
    dataset = load_dataset("ai4privacy/pii-masking-300k")

    report = {
        "dataset_id": "ai4privacy/pii-masking-300k",
        "splits": {},
        "license_info": {},
        "language_distribution": {},
        "entity_label_distribution": {},
        "bio_label_sample": [],
        "quality_checks": {},
        "sample_rows": {},
    }

    # Fetch dataset card / license metadata from HF Hub
    try:
        api = HfApi()
        info = api.dataset_info("ai4privacy/pii-masking-300k")
        card_data = info.card_data.to_dict() if info.card_data else {}
        report["license_info"] = {
            "license": card_data.get("license"),
            "license_name": card_data.get("license_name"),
            "license_link": card_data.get("license_link"),
            "tags": info.tags[:20] if info.tags else [],
        }
    except Exception as exc:
        report["license_info"] = {"error": str(exc)}

    for split_name, split_ds in dataset.items():
        report["splits"][split_name] = {
            "num_rows": len(split_ds),
            "columns": split_ds.column_names,
            "features": {k: str(v) for k, v in split_ds.features.items()},
        }
        if len(split_ds) > 0:
            row0 = split_ds[0]
            # Truncate very long lists for readability
            sample = {}
            for k, v in row0.items():
                if isinstance(v, list) and len(v) > 12:
                    sample[k] = v[:12] + [f"... ({len(v)} items)"]
                else:
                    sample[k] = v
            report["sample_rows"][split_name] = sample

    # Detailed analysis on train split (and validation if present)
    train_ds = dataset["train"]
    lang_counter: Counter = Counter()
    label_counter: Counter = Counter()
    bio_counter: Counter = Counter()
    missing_source = 0
    malformed_mask = 0
    span_mismatch = 0
    token_bio_mismatch = 0
    seen_hashes = set()
    exact_duplicates = 0

    cols = set(train_ds.column_names)
    for idx, row in enumerate(train_ds):
        lang = row.get("language", "unknown")
        lang_counter[lang] += 1

        src = row.get("source_text")
        if not src or not isinstance(src, str):
            missing_source += 1
        else:
            h = hashlib.md5(src.strip().lower().encode("utf-8")).hexdigest()
            if h in seen_hashes:
                exact_duplicates += 1
            else:
                seen_hashes.add(h)

        # Check privacy_mask / span_labels
        pm = row.get("privacy_mask")
        if pm is None or not isinstance(pm, list):
            malformed_mask += 1
        else:
            for item in pm:
                if isinstance(item, dict):
                    lbl = item.get("label") or item.get("entity_type") or "UNKNOWN"
                    label_counter[lbl] += 1
                    s, e = item.get("start"), item.get("end")
                    if isinstance(s, int) and isinstance(e, int) and src:
                        if s < 0 or e > len(src) or s >= e:
                            span_mismatch += 1
                else:
                    malformed_mask += 1

        # Check pre-tokenized mbert fields if present
        if "mbert_text_tokens" in cols and "mbert_bio_labels" in cols:
            toks = row.get("mbert_text_tokens") or []
            bios = row.get("mbert_bio_labels") or []
            if len(toks) != len(bios):
                token_bio_mismatch += 1
            if idx < 5000:
                for b in bios:
                    bio_counter[b] += 1

    report["language_distribution"] = dict(lang_counter.most_common())
    report["entity_label_distribution"] = dict(label_counter.most_common())
    report["bio_label_sample"] = dict(bio_counter.most_common(40))
    report["quality_checks"] = {
        "train_total": len(train_ds),
        "missing_source_text": missing_source,
        "malformed_privacy_mask": malformed_mask,
        "span_out_of_bounds": span_mismatch,
        "token_bio_length_mismatch": token_bio_mismatch,
        "exact_duplicate_source_texts": exact_duplicates,
    }

    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Inspection complete. Report saved to {REPORT_PATH}")
    print("Splits:", json.dumps(report["splits"], indent=2))
    print("License:", json.dumps(report["license_info"], indent=2))
    print("Languages:", json.dumps(report["language_distribution"], indent=2))
    print("Top 25 entity labels:", json.dumps(list(label_counter.most_common(25)), indent=2))
    print("Quality checks:", json.dumps(report["quality_checks"], indent=2))


if __name__ == "__main__":
    main()
