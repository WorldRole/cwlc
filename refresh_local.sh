#!/bin/bash
# 本机/服务器运行：抓数据 → 注入 → 生成 dist/index.html
# 用法： bash refresh_local.sh     （每 10 分钟跑一次即可，见 crontab 示例）
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

export SSQ_DIR="$DIR"
export SSQ_HTML="$DIR/site/index.html"
export SSQ_OUT="$DIR/dist/index.html"
[ -f "$DIR/ssq_service_key.txt" ] && export SSQ_WRITE_KEY="$(tr -d ' \r\n\t' < "$DIR/ssq_service_key.txt")"

echo "== 1) 官网开奖入库 =="
bash scripts/fetch_ssq.sh || echo "SSQ_FETCH_WARN"

echo "== 2) 多来源分析（乐彩/彩经/牛彩/中彩）=="
python3 scripts/crawl_analysis.py || { echo "ANALYSIS_FAIL"; exit 1; }

echo "== 3) 今日头条资讯 =="
python3 scripts/crawl_news.py || echo "NEWS_FETCH_WARN"

echo "== 4) 注入页面 =="
python3 scripts/inject_analysis.py || { echo "INJECT_FAIL"; exit 1; }

echo "== 5) 产出 dist =="
touch dist/.nojekyll
python3 scripts/build_live_json.py || echo "LIVE_JSON_WARN"
echo "DONE $(date '+%F %T') -> $DIR/dist/index.html"

# crontab（每 10 分钟）：
# */10 * * * * cd /path/to/ssq && bash refresh_local.sh >> refresh.log 2>&1
