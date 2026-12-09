import assert from "node:assert/strict";
import test from "node:test";
import {
  formatListItemsForEditing,
  parseLineList,
} from "../src/lib/briefListUtils";
import { TO_BE_CONFIRMED } from "../src/types/analysis";

test("parseLineList preserves commas inside single-line prose, names, and currency", () => {
  assert.deepEqual(
    parseLineList("We need pages for Home, About, Classes and Contact."),
    ["We need pages for Home, About, Classes and Contact."]
  );
  assert.deepEqual(parseLineList("Acme, Inc."), ["Acme, Inc."]);
  assert.deepEqual(parseLineList("$1,500"), ["$1,500"]);
});

test("parseLineList supports multiline entries without splitting on commas", () => {
  const raw = [
    "We need pages for Home, About, Classes and Contact.",
    "  Acme, Inc.  ",
    "",
    "$1,500",
  ].join("\n");
  assert.deepEqual(parseLineList(raw), [
    "We need pages for Home, About, Classes and Contact.",
    "Acme, Inc.",
    "$1,500",
  ]);
});

test("parseLineList and formatListItemsForEditing serialize empty lists to [TO_BE_CONFIRMED]", () => {
  assert.deepEqual(parseLineList(""), [TO_BE_CONFIRMED]);
  assert.deepEqual(parseLineList("   \r\n  \n  "), [TO_BE_CONFIRMED]);
  assert.equal(formatListItemsForEditing([]), TO_BE_CONFIRMED);
  assert.equal(formatListItemsForEditing(["  ", ""]), TO_BE_CONFIRMED);
});

test("round-trip list serialization preserves items containing commas", () => {
  const original = [
    "We need pages for Home, About, Classes and Contact.",
    "Acme, Inc.",
    "$1,500",
  ];
  const serialized = formatListItemsForEditing(original);
  assert.equal(
    serialized,
    "We need pages for Home, About, Classes and Contact.\nAcme, Inc.\n$1,500"
  );
  assert.deepEqual(parseLineList(serialized), original);
});
