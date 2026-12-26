#!/bin/zsh
set -eu
cd "${0:A:h}"

url=http://127.0.0.1:8765
if /usr/bin/curl --silent --fail --max-time 2 "$url/api/library" >/dev/null; then
  exec /usr/bin/open "$url"
fi

if [[ -x .venv/bin/python ]]; then
  python=.venv/bin/python
elif [[ -x /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 ]]; then
  python=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
else
  python=python3
fi
print "正在启动 PoseKit · 人像摆姿工坊。使用期间请保留此窗口，按 Control+C 停止。"
exec "$python" app.py --open
