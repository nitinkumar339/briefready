import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from evaluate_extractor import (  # noqa: E402
    DEFAULT_TEST_FILE,
    evaluate_predictions,
    load_allowed_parameters,
    load_jsonl,
    main as eval_main,
)


def _make_record(rec_id: str, client_text: str, statements: list[dict]) -> dict:
    return {
        "source_record_id": rec_id,
        "messages": [
            {"role": "system", "content": "sys"},
            {
                "role": "user",
                "content": f"<untrusted_client_request>\n{client_text}\n</untrusted_client_request>",
            },
            {"role": "assistant", "content": json.dumps({"statements": statements})},
        ],
    }


def test_evaluate_predictions_perfect_and_resolver_metrics():
    allowed = load_allowed_parameters()
    rec1 = _make_record(
        "r1",
        "We need a B2B SaaS marketing site with a $12,000 budget.",
        [
            {
                "parameter_id": "website_type",
                "quote": "B2B SaaS marketing site",
                "quote_start": None,
                "quote_end": None,
                "summary": "Build a B2B SaaS marketing website.",
            },
            {
                "parameter_id": "budget",
                "quote": "$12,000 budget",
                "quote_start": None,
                "quote_end": None,
                "summary": "Project budget is $12,000.",
            },
        ],
    )
    preds = {
        "r1": json.dumps(
            {
                "statements": [
                    {
                        "parameter_id": "website_type",
                        "quote": "B2B SaaS marketing site",
                        "quote_start": None,
                        "quote_end": None,
                        "summary": "Client wants a B2B SaaS marketing website.",
                    },
                    {
                        "parameter_id": "budget",
                        "quote": "$12,000 budget",
                        "quote_start": None,
                        "quote_end": None,
                        "summary": "Total budget is $12,000.",
                    },
                ]
            }
        )
    }

    report = evaluate_predictions([rec1], preds, allowed)
    mm = report["model_metrics"]
    rm = report["deterministic_offset_resolver_metrics"]

    assert mm["json_validity_rate"] == 1.0
    assert mm["schema_validity_rate"] == 1.0
    assert mm["null_offset_compliance_rate"] == 1.0
    assert mm["unknown_parameter_id_count"] == 0
    assert mm["parameter_id"]["f1"] == 1.0
    assert mm["quote_pair_match"]["f1"] == 1.0
    assert mm["exact_quote_accuracy"] == 1.0
    assert mm["missing_statements_count"] == 0
    assert mm["hallucinated_statements"]["non_verbatim_quotes"] == 0
    assert mm["summary_quality"]["non_verbatim_paraphrase_rate"] == 1.0
    assert mm["per_parameter"]["budget"]["f1"] == 1.0
    assert mm["per_parameter"]["website_type"]["f1"] == 1.0

    assert rm["evaluated_statements"] == 2
    assert rm["resolved_count"] == 2
    assert rm["missing_count"] == 0
    assert rm["duplicate_count"] == 0
    assert rm["resolver_success_rate"] == 1.0


def test_evaluate_predictions_separates_invalid_json_hallucinations_and_duplicates():
    allowed = load_allowed_parameters()
    rec_invalid = _make_record("r_bad", "Launch in June.", [])
    rec_dup = _make_record(
        "r_dup",
        "We need mobile friendly design. Yes, mobile friendly design for phones.",
        [
            {
                "parameter_id": "responsive_requirements",
                "quote": "mobile friendly design",
                "quote_start": None,
                "quote_end": None,
                "summary": "Site must be mobile-friendly.",
            }
        ],
    )
    rec_halluc = _make_record(
        "r_hal",
        "Need Stripe payments.",
        [
            {
                "parameter_id": "integrations",
                "quote": "Stripe payments",
                "quote_start": None,
                "quote_end": None,
                "summary": "Integrate Stripe for payments.",
            }
        ],
    )

    preds = {
        "r_bad": "not valid json {",
        "r_dup": json.dumps(
            {
                "statements": [
                    {
                        "parameter_id": "responsive_requirements",
                        "quote": "mobile friendly design",
                        "quote_start": None,
                        "quote_end": None,
                        "summary": "mobile friendly design",  # verbatim copy, not paraphrased
                    }
                ]
            }
        ),
        "r_hal": json.dumps(
            {
                "statements": [
                    {
                        "parameter_id": "made_up_param",
                        "quote": "PayPal checkout",  # hallucinated quote
                        "quote_start": 0,  # non-null offset violation
                        "quote_end": 15,
                        "summary": "Use PayPal checkout.",
                    }
                ]
            }
        ),
    }

    report = evaluate_predictions([rec_invalid, rec_dup, rec_halluc], preds, allowed)
    mm = report["model_metrics"]
    rm = report["deterministic_offset_resolver_metrics"]

    assert mm["json_validity_rate"] == round(2 / 3, 4)
    assert mm["schema_validity_rate"] == round(1 / 3, 4)
    assert mm["unknown_parameter_id_count"] == 1
    assert mm["null_offset_compliance_rate"] == 0.5
    assert mm["hallucinated_statements"]["non_verbatim_quotes"] == 1
    assert mm["missing_statements_count"] == 1
    assert mm["summary_quality"]["non_verbatim_paraphrase_rate"] == 0.5

    # Resolver separates duplicate vs missing quotes accurately
    assert rm["evaluated_statements"] == 2
    assert rm["resolved_count"] == 0
    assert rm["duplicate_count"] == 1
    assert rm["missing_count"] == 1
    assert rm["resolver_success_rate"] == 0.0


def test_offline_cli_comparison_on_test_split(tmp_path: Path):
    test_records = load_jsonl(DEFAULT_TEST_FILE)[:3]
    mini_test = tmp_path / "mini_test.jsonl"
    mini_test.write_text("\n".join(json.dumps(r) for r in test_records) + "\n", encoding="utf-8")

    base_preds = tmp_path / "base.jsonl"
    tuned_preds = tmp_path / "tuned.jsonl"
    out_json = tmp_path / "eval_report.json"

    base_preds.write_text(
        "\n".join(
            json.dumps({"source_record_id": r["source_record_id"], "raw_output": '{"statements": []}'})
            for r in test_records
        )
        + "\n",
        encoding="utf-8",
    )
    tuned_preds.write_text(
        "\n".join(
            json.dumps(
                {
                    "source_record_id": r["source_record_id"],
                    "raw_output": r["messages"][2]["content"],
                }
            )
            for r in test_records
        )
        + "\n",
        encoding="utf-8",
    )

    rc = eval_main(
        [
            "--test-file",
            str(mini_test),
            "--base-preds",
            str(base_preds),
            "--tuned-preds",
            str(tuned_preds),
            "--output-json",
            str(out_json),
        ]
    )
    assert rc == 0
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["fine_tuned"]["model_metrics"]["schema_validity_rate"] == 1.0
    assert report["fine_tuned"]["model_metrics"]["parameter_id"]["f1"] == 1.0
    assert report["delta_fine_tuned_minus_base"]["parameter_f1_delta"] > 0.0
    assert report["fine_tuned"]["limitations"]
