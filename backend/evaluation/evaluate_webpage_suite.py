"""Evaluate Raksha Hybrid PII Engine on synthetic webpage scenarios (Google, LeetCode, GitHub, Gmail, LinkedIn, ChatGPT, Forms, University, Ordinary)."""

import time
from app.services.bert_ner import bert_pii_service
from app.services.hybrid_detector import hybrid_detector


EVAL_CASES = [
    {
        "name": "Google Account",
        "text": "Basic info\nName\nSumit Yadav\nBirthday\nAugust 15, 1995\nGender\nMale\nLanguage\nEnglish (United States)\nEmail\nsumit@example.com\nPhone\n+91 9876543210",
        "expected": [
            ("PERSON", "Sumit Yadav"),
            ("DATE_OF_BIRTH", "August 15, 1995"),
            ("GENDER", "Male"),
            ("EMAIL", "sumit@example.com"),
            ("PHONE", "+91 9876543210"),
        ],
        "forbidden": ["United States"],
    },
    {
        "name": "LeetCode Profile",
        "text": "Rank 12,345\nSolved Problems\n67/979\n47/2154\n4/128\n2/995\nSubmissions\nList\nSolutions\nDiscuss",
        "expected": [],
        "forbidden": ["67/979", "47/2154", "67", "979", "Submissions\nList\nSolutions"],
    },
    {
        "name": "GitHub Profile",
        "text": "Username: sumit-yadav\nRepositories 24\n2024\n2025\n2026\n450 contributions in the last year",
        "expected": [("USERNAME", "sumit-yadav")],
        "forbidden": ["2024\n2025\n2026", "2024", "2025", "2026"],
    },
    {
        "name": "University Portal",
        "text": "Lovely Professional University\nStudent: Rahul Sharma\nEnrollment No: BT21CSE042\nEmail: rahul@lpu.ac.in",
        "expected": [
            ("ORGANIZATION", "Lovely Professional University"),
            ("PERSON", "Rahul Sharma"),
            ("ENROLLMENT_NUMBER", "BT21CSE042"),
            ("INSTITUTIONAL_EMAIL", "rahul@lpu.ac.in"),
        ],
        "forbidden": [],
    },
    {
        "name": "Gmail / ChatGPT / LinkedIn / Forms",
        "text": "Dear Rahul Sharma, please verify PAN: ABCDE1234F, Passport: K1234567, and API Key: ghp_1234567890abcdefghijklmnop.",
        "expected": [
            ("PAN", "ABCDE1234F"),
            ("PASSPORT", "K1234567"),
            ("API_KEY", "ghp_1234567890abcdefghijklmnop"),
        ],
        "forbidden": [],
    },
]


def main() -> None:
    bert_pii_service.load()
    tp = fp = fn = 0
    complete_matches = 0
    total_expected = 0
    latencies = []

    for case in EVAL_CASES:
        t0 = time.perf_counter()
        res = hybrid_detector.detect_text(case["text"])
        latencies.append((time.perf_counter() - t0) * 1000.0)

        preds = [(d.entity, case["text"][d.start : d.end]) for d in res.detections]
        exp = case["expected"]
        total_expected += len(exp)

        matched_exp = set()
        for p_ent, p_val in preds:
            if (p_ent, p_val) in exp:
                tp += 1
                complete_matches += 1
                matched_exp.add((p_ent, p_val))
            elif p_val in case["forbidden"] or any(f in p_val for f in case["forbidden"]):
                fp += 1
            else:
                # Extra non-forbidden detection
                if not any(e_val in p_val or p_val in e_val for _, e_val in exp):
                    fp += 1

        for e_item in exp:
            if e_item not in matched_exp:
                fn += 1

        print(f"{case['name']:32s} -> preds={preds}")

    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    print(
        f"\nSummary -> TP={tp} FP={fp} FN={fn} | "
        f"Precision={prec:.4f} Recall={rec:.4f} F1={f1:.4f} | "
        f"Complete-Entity Acc={complete_matches}/{total_expected} | "
        f"Avg Latency={sum(latencies)/len(latencies):.1f} ms"
    )


if __name__ == "__main__":
    main()
