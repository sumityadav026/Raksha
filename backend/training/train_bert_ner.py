"""Reproducible training and evaluation pipeline for Raksha BERT PII NER on ai4privacy/pii-masking-300k."""

import argparse
import hashlib
import json
import os
import random
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
from datasets import load_dataset
from seqeval.metrics import classification_report, f1_score, precision_score, recall_score
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
    get_linear_schedule_with_warmup,
)


ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = ROOT_DIR / "backend" / "models" / "raksha-bert-pii"
DEFAULT_EVAL_PATH = ROOT_DIR / "backend" / "evaluation" / "eval_report.json"

# Canonical mapping preserving all 28 AI4Privacy categories without silent drops
LABEL_CANONICAL_MAP: Dict[str, str] = {
    "GIVENNAME1": "PERSON",
    "GIVENNAME2": "PERSON",
    "LASTNAME1": "PERSON",
    "LASTNAME2": "PERSON",
    "LASTNAME3": "PERSON",
    "TEL": "PHONE",
}


def canonical_label(raw_label: str) -> str:
    up = raw_label.strip().upper()
    return LABEL_CANONICAL_MAP.get(up, up)


def build_label_vocab(samples: List[dict]) -> Tuple[List[str], Dict[str, int], Dict[int, str]]:
    entity_types = set()
    for row in samples:
        for span in row.get("privacy_mask") or []:
            lbl = span.get("label")
            if lbl:
                entity_types.add(canonical_label(lbl))
    labels = ["O"]
    for ent in sorted(entity_types):
        labels.append(f"B-{ent}")
        labels.append(f"I-{ent}")
    label2id = {l: i for i, l in enumerate(labels)}
    id2label = {i: l for i, l in enumerate(labels)}
    return labels, label2id, id2label


def align_spans_to_tokens(
    text: str,
    privacy_mask: List[dict],
    tokenizer,
    label2id: Dict[str, int],
    max_length: int = 192,
) -> dict:
    """Tokenize text and derive BIO labels directly from validated character spans."""
    enc = tokenizer(
        text,
        return_offsets_mapping=True,
        truncation=True,
        max_length=max_length,
        padding=False,
    )
    offsets = enc.pop("offset_mapping")
    labels = [-100] * len(offsets)

    # Validate & sort spans
    valid_spans: List[Tuple[int, int, str]] = []
    text_len = len(text)
    for item in privacy_mask or []:
        s = item.get("start")
        e = item.get("end")
        lbl = item.get("label")
        if isinstance(s, int) and isinstance(e, int) and lbl and 0 <= s < e <= text_len:
            valid_spans.append((s, e, canonical_label(lbl)))
    valid_spans.sort(key=lambda x: x[0])

    for tok_idx, (c_start, c_end) in enumerate(offsets):
        if c_start == 0 and c_end == 0:
            labels[tok_idx] = -100
            continue

        assigned = "O"
        for s, e, ent in valid_spans:
            # Token overlaps with span [s, e)
            if c_end > s and c_start < e:
                if c_start <= s or (tok_idx > 0 and labels[tok_idx - 1] not in (label2id.get(f"B-{ent}"), label2id.get(f"I-{ent}"))):
                    assigned = f"B-{ent}"
                else:
                    assigned = f"I-{ent}"
                break
        labels[tok_idx] = label2id.get(assigned, 0)

    enc["labels"] = labels
    return enc


class PIITokenDataset(Dataset):
    def __init__(self, features: List[dict]) -> None:
        self.features = features

    def __len__(self) -> int:
        return len(self.features)

    def __getitem__(self, idx: int) -> dict:
        return self.features[idx]


def evaluate_model(
    model,
    dataloader: DataLoader,
    id2label: Dict[int, str],
    device: str,
) -> dict:
    model.eval()
    true_seqs: List[List[str]] = []
    pred_seqs: List[List[str]] = []

    with torch.no_grad():
        for batch in dataloader:
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)

            logits = model(input_ids=input_ids, attention_mask=attention_mask).logits
            preds = torch.argmax(logits, dim=-1)

            for pred_row, label_row in zip(preds.cpu().tolist(), labels.cpu().tolist()):
                t_seq = []
                p_seq = []
                for p_id, l_id in zip(pred_row, label_row):
                    if l_id == -100:
                        continue
                    t_seq.append(id2label[l_id])
                    p_seq.append(id2label[p_id])
                if t_seq:
                    true_seqs.append(t_seq)
                    pred_seqs.append(p_seq)

    prec = float(precision_score(true_seqs, pred_seqs))
    rec = float(recall_score(true_seqs, pred_seqs))
    f1 = float(f1_score(true_seqs, pred_seqs))
    report_dict = classification_report(true_seqs, pred_seqs, output_dict=True, zero_division=0)
    # Convert numpy types to plain floats
    clean_report = {}
    for k, v in report_dict.items():
        if isinstance(v, dict):
            clean_report[k] = {sk: round(float(sv), 4) for sk, sv in v.items()}
        else:
            clean_report[k] = round(float(v), 4)

    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "per_entity": clean_report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Raksha BERT PII NER")
    parser.add_argument("--model-name", default="bert-base-cased")
    parser.add_argument("--language", default="English")
    parser.add_argument("--max-train-samples", type=int, default=12000)
    parser.add_argument("--max-val-samples", type=int, default=2000)
    parser.add_argument("--max-test-samples", type=int, default=2000)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-5)
    parser.add_argument("--max-length", type=int, default=192)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    if torch.backends.mps.is_available():
        device = "mps"
    elif torch.cuda.is_available():
        device = "cuda"
    else:
        device = "cpu"
    print(f"Using device={device}, model={args.model_name}, language={args.language}")

    ds = load_dataset("ai4privacy/pii-masking-300k")

    def filter_and_dedup(split_data, seen_hashes: set, limit: int) -> List[dict]:
        out = []
        for row in split_data:
            if args.language.lower() != "all" and row.get("language") != args.language:
                continue
            src = row.get("source_text") or ""
            if not src.strip():
                continue
            h = hashlib.md5(src.strip().lower().encode("utf-8")).hexdigest()
            if h in seen_hashes:
                continue
            seen_hashes.add(h)
            out.append(row)
            if len(out) >= limit:
                break
        return out

    seen_hashes: set = set()
    train_rows = filter_and_dedup(ds["train"], seen_hashes, args.max_train_samples)

    # Split deduplicated validation split into disjoint val and test sets
    val_pool = filter_and_dedup(
        ds["validation"], seen_hashes, args.max_val_samples + args.max_test_samples
    )
    random.Random(args.seed).shuffle(val_pool)
    val_rows = val_pool[: args.max_val_samples]
    test_rows = val_pool[args.max_val_samples : args.max_val_samples + args.max_test_samples]

    print(
        f"Leak-free splits -> train={len(train_rows)}, val={len(val_rows)}, test={len(test_rows)}"
    )

    labels, label2id, id2label = build_label_vocab(train_rows + val_rows + test_rows)
    print(f"Total BIO labels: {len(labels)} ({(len(labels) - 1) // 2} entity types)")

    tokenizer = AutoTokenizer.from_pretrained(args.model_name, use_fast=True)

    train_feats = [
        align_spans_to_tokens(r["source_text"], r["privacy_mask"], tokenizer, label2id, args.max_length)
        for r in train_rows
    ]
    val_feats = [
        align_spans_to_tokens(r["source_text"], r["privacy_mask"], tokenizer, label2id, args.max_length)
        for r in val_rows
    ]
    test_feats = [
        align_spans_to_tokens(r["source_text"], r["privacy_mask"], tokenizer, label2id, args.max_length)
        for r in test_rows
    ]

    collator = DataCollatorForTokenClassification(tokenizer=tokenizer)
    train_loader = DataLoader(
        PIITokenDataset(train_feats), batch_size=args.batch_size, shuffle=True, collate_fn=collator
    )
    val_loader = DataLoader(
        PIITokenDataset(val_feats), batch_size=args.batch_size, shuffle=False, collate_fn=collator
    )
    test_loader = DataLoader(
        PIITokenDataset(test_feats), batch_size=args.batch_size, shuffle=False, collate_fn=collator
    )

    model = AutoModelForTokenClassification.from_pretrained(
        args.model_name,
        num_labels=len(labels),
        id2label=id2label,
        label2id=label2id,
    ).to(device)

    print("Evaluating baseline (pre-fine-tuning) on test set...")
    baseline_metrics = evaluate_model(model, test_loader, id2label, device)
    print(
        f"Baseline Test -> P={baseline_metrics['precision']} R={baseline_metrics['recall']} F1={baseline_metrics['f1']}"
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    total_steps = len(train_loader) * args.epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=int(0.1 * total_steps),
        num_training_steps=total_steps,
    )

    best_val_f1 = -1.0
    history = []
    DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(train_loader, start=1):
            optimizer.zero_grad()
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            lbls = batch["labels"].to(device)

            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=lbls)
            loss = outputs.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            total_loss += float(loss.item())

            if step % 150 == 0 or step == len(train_loader):
                print(
                    f"Epoch {epoch}/{args.epochs} | Step {step}/{len(train_loader)} | Loss={total_loss / step:.4f}"
                )

        val_metrics = evaluate_model(model, val_loader, id2label, device)
        avg_loss = round(total_loss / max(1, len(train_loader)), 4)
        print(
            f"Epoch {epoch} Val -> Loss={avg_loss} P={val_metrics['precision']} R={val_metrics['recall']} F1={val_metrics['f1']}"
        )
        history.append(
            {
                "epoch": epoch,
                "train_loss": avg_loss,
                "val_precision": val_metrics["precision"],
                "val_recall": val_metrics["recall"],
                "val_f1": val_metrics["f1"],
            }
        )

        if val_metrics["f1"] > best_val_f1:
            best_val_f1 = val_metrics["f1"]
            model.save_pretrained(str(DEFAULT_OUT_DIR))
            tokenizer.save_pretrained(str(DEFAULT_OUT_DIR))
            print(f"Saved best checkpoint (val_f1={best_val_f1}) to {DEFAULT_OUT_DIR}")

    # Load best checkpoint and evaluate on held-out test set
    best_model = AutoModelForTokenClassification.from_pretrained(str(DEFAULT_OUT_DIR)).to(device)
    test_metrics = evaluate_model(best_model, test_loader, id2label, device)
    print(
        f"Fine-Tuned Test -> P={test_metrics['precision']} R={test_metrics['recall']} F1={test_metrics['f1']}"
    )

    DEFAULT_EVAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    eval_report = {
        "base_model": args.model_name,
        "language": args.language,
        "device": device,
        "dataset": "ai4privacy/pii-masking-300k",
        "splits": {
            "train": len(train_rows),
            "validation": len(val_rows),
            "test": len(test_rows),
        },
        "num_bio_labels": len(labels),
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.lr,
        "training_history": history,
        "baseline_test_metrics": baseline_metrics,
        "finetuned_test_metrics": test_metrics,
    }
    DEFAULT_EVAL_PATH.write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    print(f"Evaluation report written to {DEFAULT_EVAL_PATH}")


if __name__ == "__main__":
    main()
