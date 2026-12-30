const assert = require("assert");
const dictation = require("../static/dictation.js");

function laptopAfter(prev, next) {
  return dictation.normalizeDictation(next, prev);
}

function run(name, fn) {
  fn();
  console.log("ok", name);
}

run("first utterance strips a leading space", () => {
  assert.strictEqual(laptopAfter("", " hello there"), "hello there");
  assert.strictEqual(laptopAfter("", "hello there"), "hello there");
});

run("duplicate phrase is ignored", () => {
  assert.strictEqual(laptopAfter("hello there", "hello there"), "hello there");
  assert.strictEqual(laptopAfter("hello there", " hello there"), "hello there");
  assert.strictEqual(
    dictation.mergeDictationSources(
      ["hello there", "hello there", "hello there"],
      "hello there"
    ),
    "hello there"
  );
});

run("second utterance appends", () => {
  assert.strictEqual(
    laptopAfter("hello there", "how are you"),
    "hello there how are you"
  );
  assert.strictEqual(
    laptopAfter("hello there", "hello there how are you"),
    "hello there how are you"
  );
  assert.strictEqual(
    dictation.mergeDictationSources(
      ["how are you", "how are you"],
      "hello there"
    ),
    "hello there how are you"
  );
});

run("spacer-only field keeps the committed sentence", () => {
  assert.strictEqual(laptopAfter("hello there", " "), "hello there");
  assert.strictEqual(laptopAfter("hello there", ""), "hello there");
});

run("swipe composition grows in place", () => {
  let sent = "";
  for (const step of ["h", "he", "hel", "hell", "hello"]) {
    sent = laptopAfter(sent, step);
  }
  assert.strictEqual(sent, "hello");
});

run("composed phrase appends onto the current base", () => {
  assert.strictEqual(
    dictation.composedFrom("how are you", "hello there"),
    "hello there how are you"
  );
  assert.strictEqual(
    dictation.composedFrom("hello there", "hello there"),
    "hello there"
  );
});

run("one-character backspace is kept", () => {
  assert.strictEqual(laptopAfter("hello there", "hello ther"), "hello ther");
});

run("merge keeps a one-character backspace", () => {
  assert.strictEqual(
    dictation.mergeDictationSources(["hello ther"], "hello there"),
    "hello ther"
  );
});

run("stale first phrase does not replay after append", () => {
  assert.strictEqual(
    dictation.mergeDictationSources(
      ["how are you", "hello there"],
      "hello there"
    ),
    "hello there how are you"
  );
});

run("growing Gboard revision with capitalization stays one sentence", () => {
  let sent = "";
  for (const step of [
    "hello",
    "Hello",
    "Hello there",
    "Hello there how",
    "Hello there how are you",
    "Hello there, how are you?",
  ]) {
    sent = dictation.mergeDictationSources([step], sent);
  }
  assert.strictEqual(sent, "Hello there, how are you?");
});

run("punctuation rewrite of the same sentence is kept", () => {
  assert.strictEqual(
    laptopAfter("Hello there how are you", "Hello there, how are you?"),
    "Hello there, how are you?"
  );
  assert.strictEqual(
    dictation.mergeDictationSources(
      ["Hello there, how are you?"],
      "Hello there how are you"
    ),
    "Hello there, how are you?"
  );
});

run("swipe composition that capitalizes the committed word stays one word", () => {
  assert.strictEqual(laptopAfter("hell", "Hello"), "Hello");
  assert.strictEqual(laptopAfter("hello", "Hello"), "Hello");
  assert.strictEqual(
    dictation.composedFrom("Hello", "hell"),
    "Hello"
  );
});

run("stale lowercase replay does not strip a finished sentence", () => {
  assert.strictEqual(
    laptopAfter("Hello there, how are you?", "hello there how are you"),
    "Hello there, how are you?"
  );
  assert.strictEqual(
    dictation.mergeDictationSources(
      ["Hello there, how are you?", "hello there how are you"],
      "Hello there, how are you?"
    ),
    "Hello there, how are you?"
  );
});

run("capitalized full transcript grows without duplicating", () => {
  assert.strictEqual(
    laptopAfter("hello there", "Hello there how are you"),
    "Hello there how are you"
  );
  assert.strictEqual(
    laptopAfter("Hello there", "hello there how are you"),
    "hello there how are you"
  );
});

console.log("all dictation fixtures passed");
