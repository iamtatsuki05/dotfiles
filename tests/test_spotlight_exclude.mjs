import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../config/nix/darwin/spotlight-exclude.js", import.meta.url), "utf8");

function loadScript(api) {
  const context = {
    ObjC: { import() {}, bindFunction() {}, deepUnwrap: value => value },
    $: Object.assign(value => value, api),
  };
  runInNewContext(script, context);
  return context.run;
}

test("repeated activation adds only the requested Spotlight exclusion once", () => {
  const paths = ["/existing"];
  const run = loadScript({
    _MDCopyExclusionList: () => [...paths],
    _MDSetExclusion(path, flag) {
      assert.equal(flag, 1);
      paths.push(path);
      return 0;
    },
  });
  run(["/src"]);
  run(["/src"]);
  assert.deepEqual(paths, ["/existing", "/src"]);
});

test("activation fails if the new or a previous exclusion is missing after the write", () => {
  for (const after of [["/existing"], ["/src"]]) {
    const reads = [["/existing"], after];
    const run = loadScript({
      _MDCopyExclusionList: () => reads.shift(),
      _MDSetExclusion: () => 0,
    });
    assert.throws(() => run(["/src"]), /Could not verify Spotlight exclusions/);
  }
});
