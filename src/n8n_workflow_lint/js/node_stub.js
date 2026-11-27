// Sandbox stub for linting n8n Code nodes.
//
// Why this exists: `node --check` only validates syntax. A placeholder like
// `__UTIL__` is perfectly valid JavaScript, but throws ReferenceError the
// moment the workflow runs. A linter that stops at syntax will never catch
// the class of bug that actually breaks a workflow.
//
// So we execute the Code node's JavaScript inside a vm context with n8n's
// built-in globals injected, and report only the failures that indicate a
// real defect:
//
//   ReferenceError  -> the code references something that does not exist
//   anything else   -> almost always the stub's incomplete data, not the
//                      workflow's fault
//
// Usage:  echo "<code>" | node node_stub.js
// Output: OK | REFERENCE_ERROR: <msg> | RUNTIME_OTHER: <msg>

const vm = require('vm');

function makeNodeRef() {
  const item = { json: {} };
  return {
    first: function () { return item; },
    last: function () { return item; },
    all: function () { return [item]; },
    item: item,
    context: {},
  };
}

function buildSandbox() {
  // n8n keeps this between runs of the same workflow, keyed by scope.
  const staticData = {};

  const sandbox = {
    $: makeNodeRef,
    $json: {},
    $input: {
      all: function () { return []; },
      first: function () { return { json: {} }; },
      item: { json: {} },
    },
    $now: new Date(),
    $today: new Date(),
    $workflow: { id: 'lint', name: 'lint', active: true },
    $execution: { id: 'lint', resumeUrl: '', mode: 'manual' },
    $prevNode: { name: 'lint', output: [], runIndex: 0 },
    $runIndex: 0,
    $itemIndex: 0,
    items: [],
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

  // Globals n8n exposes to Code nodes. A workflow that uses one of these is
  // correct, so the stub has to have it -- otherwise the linter reports a
  // ReferenceError that only exists in the sandbox.
  sandbox.$getWorkflowStaticData = function (scope) {
    const key = scope || 'global';
    if (!staticData[key]) {
      staticData[key] = {};
    }
    return staticData[key];
  };
  sandbox.$vars = {};
  sandbox.$env = {};
  sandbox.$secrets = {};
  sandbox.$node = {};
  sandbox.$parameter = function () { return undefined; };

  sandbox.global = sandbox;
  sandbox.globalThis = sandbox;
  return sandbox;
}

function run(code, timeoutMs) {
  const sandbox = buildSandbox();
  const ctx = vm.createContext(sandbox);
  const wrapped = '(async function(){\n' + code + '\n})()';
  return vm.runInContext(wrapped, ctx, { timeout: timeoutMs || 5000 });
}

let code = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', function (chunk) { code += chunk; });
process.stdin.on('end', function () {
  Promise.resolve(run(code, 5000)).then(
    function () { process.stdout.write('OK'); },
    function (err) {
      const msg = String((err && err.message) || err);
      if (err instanceof ReferenceError || /is not defined/.test(msg)) {
        process.stdout.write('REFERENCE_ERROR: ' + msg);
      } else {
        process.stdout.write('RUNTIME_OTHER: ' + msg);
      }
    }
  );
});
