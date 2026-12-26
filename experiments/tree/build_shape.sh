#!/bin/sh
set -eu
unset MACOSX_DEPLOYMENT_TARGET SDKROOT CFLAGS CXXFLAGS LDFLAGS CPPFLAGS TREE_NO_CHECK TREE_COMBINED TREE_REDUCE TREE_WINDOW TREE_BETA TREE_KEEP
python3 -B -m experiments.tree.skaks
for opt in TREE_BASE TREE_NO_CHECK TREE_REDUCE TREE_COMBINED TREE_WINDOW; do
  env "$opt=1" build/tree/audit-tests >"build/tree/$opt.log" 2>&1
  tail -1 "build/tree/$opt.log"
done
