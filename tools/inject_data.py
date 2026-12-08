#!/usr/bin/env python3
"""index.html 의 <script id="embedded-data"> 블록에 lotto_data.json 을 인라인 삽입한다.
(미니앱은 네트워크가 막혀 있어 초기 렌더링에는 인라인 데이터가 필요하다.)
"""
import json
import re
import sys

html_path = sys.argv[1] if len(sys.argv) > 1 else "index.html"
json_path = sys.argv[2] if len(sys.argv) > 2 else "lotto_data.json"

data = json.load(open(json_path, encoding="utf-8"))
compact = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

html = open(html_path, encoding="utf-8").read()
pattern = re.compile(r'(<script id="embedded-data" type="application/json">)(.*?)(</script>)', re.S)
if not pattern.search(html):
    sys.exit("embedded-data 블록을 찾지 못했습니다")
html = pattern.sub(lambda m: m.group(1) + compact + m.group(3), html, count=1)
open(html_path, "w", encoding="utf-8").write(html)
print(f"injected {len(compact)} chars into {html_path}")
