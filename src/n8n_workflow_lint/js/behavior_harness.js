// Behaviour harness: run a Code node with real input and capture its output.
//
// This is the part a static linter cannot do. A Code node is a function:
// give it an input, get an output. If the logic is wrong, the wrongness
// shows up in the output -- not in the syntax.
//
// stdin:  {"code": "<js source>", "input": {...}, "timeout": 8000}
// stdout: {"ok": true, "output": <normalised output>}
//         {"ok": false, "error": "<message>", "kind": "reference"|"runtime"}
//
// The output is normalised to what n8n would hand to the next node:
// a list of items, each with a `json` payload.

const vm = require('vm');
const fs = require('fs');

function buildSandbox(input) {
  // n8n's Code node in "Run Once for All Items" mode receives a list of
  // items. A list payload means many items; anything else means one item
  // whose json is that value.
  const items = Array.isArray(input)
    ? input.map(function (entry) { return { json: entry }; })
    : [{ json: input }];
  const item = items[0];
  const nodeRef = {
    first: function () { return item; },
    last: function () { return items[items.length - 1]; },
    all: function () { return items; },
    item: item,
    context: {},
  };
  const inputRef = {
    all: function () { return items; },
    first: function () { return item; },
    item: item,
  };
  const sandbox = {
    $: nodeRef,
    $json: input,
    $input: inputRef,
    $now: new Date(),
    $today: new Date(),
    $workflow: { id: 'test', name: 'test', active: true },
    $execution: { id: 'test', resumeUrl: '', mode: 'manual' },
    $prevNode: { name: 'test', output: items, runIndex: 0 },
    $runIndex: 0,
    $itemIndex: 0,
    items: items,
    Buffer: Buffer,
    console: console,
    atob: function (s) { return Buffer.from(String(s), 'base64').toString('binary'); },
    btoa: function (s) { return Buffer.from(String(s), 'binary').toString('base64'); },
    setTimeout: setTimeout,
    clearTimeout: clearTimeout,
    setInterval: setInterval,
    clearInterval: clearInterval,
    process: { env: {} },
  };
  sandbox.global = sandbox;
  sandbox.globalThis = sandbox;
  return sandbox;
}

// n8n Code nodes return `[{ json: {...} }]`. Accept the other shapes too so a
// test author is not punished for writing the obvious thing.
function normalise(result) {
  if (result === undefined || result === null) return [];
  if (Array.isArray(result)) {
    return result.map(function (entry) {
      if (entry && typeof entry === 'object' && 'json' in entry) return entry;
      return { json: entry };
    });
  }
  if (typeof result === 'object' && 'json' in result) return [result];
  return [{ json: result }];
}

function classify(err) {
  const msg = String((err && err.message) || err);
  if (err instanceof ReferenceError || /is not defined/.test(msg)) return 'reference';
  return 'runtime';
}

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', function (chunk) { raw += chunk; });
process.stdin.on('end', function () {
  let request;
  try {
    request = JSON.parse(raw);
  } catch (e) {
    process.stdout.write(JSON.stringify({ ok: false, error: 'bad request: ' + e.message, kind: 'runtime' }));
    return;
  }
  const code = request.code || '';
  const input = request.input === undefined ? {} : request.input;
  const timeout = request.timeout || 8000;
  const sandbox = buildSandbox(input);
  const ctx = vm.createContext(sandbox);
  const wrapped = '(async function(){\n' + code + '\n})()';
  let promise;
  try {
    promise = vm.runInContext(wrapped, ctx, { timeout: timeout });
  } catch (e) {
    process.stdout.write(JSON.stringify({ ok: false, error: String(e.message || e), kind: classify(e) }));
    return;
  }
  Promise.resolve(promise).then(
    function (result) {
      process.stdout.write(JSON.stringify({ ok: true, output: normalise(result) }));
    },
    function (err) {
      process.stdout.write(JSON.stringify({
        ok: false,
        error: String((err && err.message) || err),
        kind: classify(err),
      }));
    }
  );
});
