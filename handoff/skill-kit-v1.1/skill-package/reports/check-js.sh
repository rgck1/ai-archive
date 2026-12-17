#!/usr/bin/env bash
# 用法: bash check-js.sh <html文件>
# 提取最后一个内联 script 做 node --check 语法校验
set -e
HTML="${1:?用法: check-js.sh <html文件>}"
PY="${PY:-python}"
TMP="_check_js_$$.js"
"$PY" - "$HTML" "$TMP" <<'PYEOF'
import re, sys
h = open(sys.argv[1], encoding="utf-8").read()
scripts = re.findall(r'<script(?![^>]*src)[^>]*>(.*?)</script>', h, re.S)
open(sys.argv[2], "w", encoding="utf-8").write(scripts[-1] if scripts else "")
print("内联JS长度:", len(scripts[-1]) if scripts else 0)
PYEOF
node --check "$TMP"
echo "JS 语法校验通过"
rm -f "$TMP"
