#!/usr/bin/env bash
# Lấy 5 chương trình của AWS CardDemo (Apache-2.0) vào data/carddemo, kèm copybook chúng dùng và job chạy chúng.
# Ghim đúng commit mà gold/rules.jsonl dùng để đánh số dòng. Chạy lại được: thư mục có sẵn thì chỉ giữ lại các file dưới đây.
set -euo pipefail
COMMIT=59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e
DEST=data/carddemo
if [ ! -d "$DEST/.git" ]; then
  git clone -q --no-checkout https://github.com/aws-samples/aws-mainframe-modernization-carddemo.git "$DEST"
fi
git -C "$DEST" sparse-checkout set --no-cone \
  /LICENSE \
  /app/cbl/{COSGN00C,COTRN02C,COBIL00C,CBTRN02C,CBACT04C}.cbl \
  /app/cpy-bms/{COSGN00,COTRN02,COBIL00}.CPY \
  /app/cpy/{COCOM01Y,COTTL01Y,CSDAT01Y,CSMSG01Y,CSUSR01Y}.cpy \
  /app/cpy/{CVACT01Y,CVACT03Y,CVTRA01Y,CVTRA02Y,CVTRA05Y,CVTRA06Y}.cpy \
  /app/jcl/{POSTTRAN,INTCALC}.jcl
git -C "$DEST" checkout -q "$COMMIT"
echo "CardDemo @ $COMMIT, 5 chương trình -> $DEST"
