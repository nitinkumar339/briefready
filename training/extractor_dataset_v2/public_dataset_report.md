# Public Dataset Research — License & Compatibility Report

## Evaluated Datasets

| Dataset | Original Source / Citation | Verified License | Task & Schema Compatibility | Decision |
|---|---|---|---|---|
| **PURE (PUblic REquirements dataset)** | Ferrari, Spagnolo, & Gnesi (2017), Zenodo record `7118517` (79 public SRS documents) | **CC BY 4.0** | Document/sentence-level industrial SRS across rail, space, telecom, and software; **not** annotated with BriefReady's 16 website-intake `parameter_id`s or Stage 3 span/summary JSON. | **Research reference only** — not imported into Stage 3 training splits. |
| **PROMISE NFR / PROMISE_exp** | Cleland-Huang et al.; Sayyad Shirabad & Menzies (2005), PROMISE Repository | **CC BY-SA 3.0** | Classifies requirements into non-functional categories (Security, Usability, Performance, etc.); incompatible taxonomy and ShareAlike copyleft constraint. | **Research reference only** — not imported. |
| **Dalpiaz Agile User Stories Collection** | Fabiano Dalpiaz (RE-Lab, Utrecht University), Mendeley Data / Zenodo (~1,680 agile user stories across 22 sets) | **CC BY 4.0** | User stories (`As a <role>, I want <goal>...`); already the upstream source for the 35 `proposed_not_human_approved` records in `external_proposed_annotations.json`. | **Kept strictly separate** in `external_weakly_labelled.jsonl` (`proposed_not_human_approved`); never merged into synthetic/gold splits or relabeled `human_reviewed`. |

## Policy Compliance
- No dataset with unclear licensing was imported.
- Incompatible external datasets are documented strictly as research references.
- Upstream Dalpiaz-derived external annotations retain `provenance: "external_weakly_labelled"` and `annotation_status: "proposed_not_human_approved"`.
