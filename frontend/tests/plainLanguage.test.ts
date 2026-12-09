import assert from "node:assert/strict";
import test from "node:test";
import {
  PARAMETER_GUIDANCE,
  PRIORITY_LABELS,
  STATUS_LABELS,
  getParameterTitle,
} from "../src/lib/plainLanguage";

test("plain-language status and priority mappings match user-facing terminology", () => {
  assert.equal(STATUS_LABELS.Confirmed, "Understood");
  assert.equal(STATUS_LABELS.Unclear, "Needs clarification");
  assert.equal(STATUS_LABELS.Missing, "Not provided yet");
  assert.equal(STATUS_LABELS.Conflict, "Potential conflict");

  assert.equal(PRIORITY_LABELS.Blocker, "Essential");
  assert.equal(PRIORITY_LABELS.Important, "Recommended");
  assert.equal(PRIORITY_LABELS.Optional, "Optional");
});

test("parameter guidance provides client-friendly titles, reasons, and examples", () => {
  assert.equal(getParameterTitle("budget"), "Estimated Budget");
  assert.equal(getParameterTitle("unknown_param", "Custom Field"), "Custom Field");
  assert.ok(PARAMETER_GUIDANCE.timeline.whyItMatters.length > 0);
  assert.ok(PARAMETER_GUIDANCE.features.multiline === true);
});
