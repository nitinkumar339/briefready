"""Stage 1 — Classifier (LLM) with canonical KB normalization and bounded retry."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.knowledge_base import load_kb_file
from app.prompts.stage_prompts import build_classifier_prompt
from app.services.llm_client import LLMClient, LLMInvalidResponseError

_UNDETERMINED_VALUES = {"null", "none", "n/a", "na", "unknown", "unclear", "undetermined"}

_MOBILE_APP_PATTERNS = (
    "mobile app",
    "mobile application",
    "mobile web app",
    "ios app",
    "ios application",
    "android app",
    "android application",
    "cross platform app",
    "cross platform mobile",
    "native app",
    "native mobile",
    "flutter app",
    "react native app",
    "smartphone app",
    "mobile game",
)

_DESKTOP_SOFTWARE_PATTERNS = (
    "desktop software",
    "desktop app",
    "desktop application",
    "windows app",
    "windows application",
    "macos app",
    "macos application",
    "mac app",
    "pc software",
    "installed software",
    "electron app",
)

_WEBSITE_PHRASES = (
    "website",
    "web site",
    "website development",
    "web development",
    "website design",
    "website redesign",
    "web design",
    "e commerce store",
    "ecommerce store",
    "e commerce site",
    "ecommerce site",
    "online store",
    "online storefront",
    "online shop",
    "landing page",
    "web portal",
    "brochure site",
    "marketing site",
    "company site",
    "portfolio site",
    "web application",
    "web app",
    "webapp",
)

_NON_WEB_MODIFIERS = ("mobile", "ios", "android", "desktop", "hardware", "firmware", "embedded")


class ClassificationOutput(BaseModel):
    """Structured output schema for Stage 1 classification."""

    domain: str | None = None
    project_type: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""


def _normalize_key(value: str) -> str:
    """Normalize punctuation, underscores, hyphens, and whitespace for matching."""
    cleaned = re.sub(r"[-_/]+", " ", value.strip().lower())
    cleaned = re.sub(r"[^\w\s&]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _load_domain_catalog() -> tuple[
    dict[str, str],
    dict[str, str],
    dict[str, str],
    dict[str, tuple[bool, float]],
]:
    """Load canonical labels, parent domain map, and KB support/threshold metadata."""
    kb = load_kb_file("domains.json")
    domain_by_key: dict[str, str] = {}
    project_type_by_key: dict[str, str] = {}
    parent_domain_by_type: dict[str, str] = {}
    type_policy_by_label: dict[str, tuple[bool, float]] = {}

    for domain in kb.get("domains", []) or []:
        domain_label = str(domain.get("label") or "").strip()
        domain_id = str(domain.get("id") or "").strip()
        domain_supported = bool(domain.get("supported_in_mvp", False))
        if domain_label:
            domain_by_key[_normalize_key(domain_label)] = domain_label
        if domain_id and domain_label:
            domain_by_key[_normalize_key(domain_id)] = domain_label

        for ptype in domain.get("project_types", []) or []:
            ptype_label = str(ptype.get("label") or "").strip()
            ptype_id = str(ptype.get("id") or "").strip()
            if not ptype_label:
                continue
            project_type_by_key[_normalize_key(ptype_label)] = ptype_label
            if ptype_id:
                project_type_by_key[_normalize_key(ptype_id)] = ptype_label
            if domain_label:
                parent_domain_by_type[ptype_label] = domain_label
            is_supported = domain_supported and bool(ptype.get("supported_in_mvp", False))
            raw_min_conf = ptype.get("min_confidence")
            min_conf = float(raw_min_conf) if raw_min_conf is not None else 0.55
            type_policy_by_label[ptype_label] = (is_supported, min_conf)

    return domain_by_key, project_type_by_key, parent_domain_by_type, type_policy_by_label


def _contains_phrase(norm_text: str, phrase: str) -> bool:
    """Match a space-normalized phrase on word boundaries inside `norm_text`."""
    return re.search(rf"\b{re.escape(phrase)}\b", norm_text) is not None


def _normalize_domain(
    raw_domain: str | None,
    canonical_project_type: str | None,
    domain_by_key: dict[str, str],
    parent_domain_by_type: dict[str, str],
) -> str | None:
    """Normalize domain to canonical domains.json label when matched."""
    if raw_domain and raw_domain.strip():
        norm = _normalize_key(raw_domain)
        if norm in _UNDETERMINED_VALUES:
            raw_domain = None
        elif norm in domain_by_key:
            return domain_by_key[norm]
        elif "software" in norm and "technology" in norm:
            for label in domain_by_key.values():
                if "software" in _normalize_key(label) and "technology" in _normalize_key(label):
                    return label

    if canonical_project_type and canonical_project_type in parent_domain_by_type:
        if not raw_domain or not raw_domain.strip():
            return parent_domain_by_type[canonical_project_type]
        return raw_domain.strip()

    return raw_domain.strip() if raw_domain and raw_domain.strip() else None


def _normalize_project_type(
    raw_project_type: str | None,
    project_type_by_key: dict[str, str],
) -> tuple[str | None, bool]:
    """Normalize model `project_type` to a canonical domains.json label or None.

    Returns `(canonical_label_or_none, is_recognized)`.
    Unsupported project types (Mobile App, Desktop Software) are matched before
    Website variations and are never mapped to Website.
    """
    if raw_project_type is None:
        return None, True

    stripped = raw_project_type.strip().strip("\"'.,;:")
    if not stripped:
        return None, True

    norm = _normalize_key(stripped)
    if not norm or norm in _UNDETERMINED_VALUES:
        return None, True

    # 1. Exact canonical id/label match from domains.json
    if norm in project_type_by_key:
        return project_type_by_key[norm], True

    canonical_labels = set(project_type_by_key.values())

    # 2. Unsupported categories checked BEFORE Website variations
    if "Mobile App" in canonical_labels:
        if any(_contains_phrase(norm, pat) for pat in _MOBILE_APP_PATTERNS):
            return "Mobile App", True

    if "Desktop Software" in canonical_labels:
        if any(_contains_phrase(norm, pat) for pat in _DESKTOP_SOFTWARE_PATTERNS):
            return "Desktop Software", True

    # 3. Supported "Website" variations (only if defined in domains.json and free of non-web modifiers)
    if "Website" in canonical_labels:
        has_non_web_modifier = any(_contains_phrase(norm, mod) for mod in _NON_WEB_MODIFIERS)
        if not has_non_web_modifier and any(_contains_phrase(norm, pat) for pat in _WEBSITE_PHRASES):
            return "Website", True

    return None, False


def _normalize_classification(
    result: ClassificationOutput,
) -> tuple[ClassificationOutput, bool, list[str]]:
    """Normalize `ClassificationOutput` against domains.json canonical categories and policy."""
    (
        domain_by_key,
        project_type_by_key,
        parent_domain_by_type,
        type_policy_by_label,
    ) = _load_domain_catalog()
    canonical_ptype, is_recognized = _normalize_project_type(
        result.project_type,
        project_type_by_key,
    )
    if not is_recognized:
        return result, False, []

    canonical_domain = _normalize_domain(
        result.domain,
        canonical_ptype,
        domain_by_key,
        parent_domain_by_type,
    )
    policy_warnings: list[str] = []
    if canonical_ptype is not None:
        is_supported, min_conf = type_policy_by_label.get(canonical_ptype, (False, 0.55))
        if is_supported and result.confidence < min_conf:
            policy_warnings.append(
                f"Classification confidence ({result.confidence:.2f}) is below the supported minimum threshold ({min_conf:.2f}) for '{canonical_ptype}'."
            )
        elif not is_supported and result.confidence == 0.0:
            policy_warnings.append(
                f"Classified non-MVP project type '{canonical_ptype}' with conservative confidence 0.00; outside supported MVP scope."
            )

    return (
        result.model_copy(
            update={
                "domain": canonical_domain,
                "project_type": canonical_ptype,
            }
        ),
        True,
        policy_warnings,
    )


async def classify_request(
    text: str,
    llm_client: LLMClient,
) -> tuple[ClassificationOutput, list[str]]:
    """Classify the domain and project type of `text` with canonical normalization and 1 retry."""
    warnings: list[str] = []
    prompt = build_classifier_prompt(text)
    last_failure_reason = "schema_error"

    for attempt in range(2):
        try:
            raw_result = await llm_client.generate_json(prompt, ClassificationOutput)
        except LLMInvalidResponseError:
            last_failure_reason = "schema_error"
            if attempt == 0:
                continue
            break

        normalized, is_recognized, policy_warnings = _normalize_classification(raw_result)
        if is_recognized:
            warnings.extend(policy_warnings)
            return normalized, warnings

        last_failure_reason = "unrecognized_category"
        if attempt == 0:
            continue

    if last_failure_reason == "unrecognized_category":
        warnings.append(
            "Classification project type could not be normalized to a known category; project type marked undetermined."
        )
        rationale = "Classification output did not match a canonical category."
    else:
        warnings.append(
            "Classification output could not be parsed; project type marked undetermined."
        )
        rationale = "Classification output failed schema validation."

    return (
        ClassificationOutput(
            domain=None,
            project_type=None,
            confidence=0.0,
            rationale=rationale,
        ),
        warnings,
    )
