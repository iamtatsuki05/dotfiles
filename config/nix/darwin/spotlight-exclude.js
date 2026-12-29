// mdutil controls entire volumes. Search Privacy uses private CoreServices functions for folders.
ObjC.import("CoreServices");
ObjC.bindFunction("_MDCopyExclusionList", ["id", []]);
ObjC.bindFunction("_MDSetExclusion", ["int", ["id", "unsigned char"]]);

function exclusions() {
  const paths = ObjC.deepUnwrap($._MDCopyExclusionList());
  if (!Array.isArray(paths)) {
    throw new Error("Cannot read Spotlight Search Privacy settings");
  }
  return paths;
}

function run([path]) {
  const before = exclusions();
  if (before.includes(path)) return;

  const status = $._MDSetExclusion($(path), 1);
  if (status !== 0) {
    throw new Error("Failed to exclude " + path + " from Spotlight (status " + status + ")");
  }
  const after = exclusions();
  if (!after.includes(path) || !before.every(entry => after.includes(entry))) {
    throw new Error("Could not verify Spotlight exclusions after adding " + path);
  }
}
