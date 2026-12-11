#!/bin/bash
# 抓取中国福利彩票官网双色球开奖，写入 Supabase 表 ssq_draws
# 后台定时任务每周二/四/日 21:30 调用
#
# 写入密钥（二选一）：
#   1. 环境变量 SSQ_WRITE_KEY
#   2. 同目录 ssq_service_key.txt（内容只放 service_role key 一行）
# 开奖表收回匿名写权限后，必须用 service_role key，否则写入会被拒（401/403）。

DIR="$(cd "$(dirname "$0")" && pwd)"
BASE="https://bdzjoecuaqwlmkdrmgfh.supabase.co"
API="https://www.cwl.gov.cn/cwl_admin/front/cwlkj/search/kjxx/findDrawNotice?name=ssq&issueCount=3000&pageNo=1&pageSize=3000"
ANON="sb_publishable_SlE7Z88lLWXMlTC50kphLg_y0fOmYlz"

KEY="${SSQ_WRITE_KEY:-}"
if [ -z "$KEY" ] && [ -f "$DIR/ssq_service_key.txt" ]; then
  KEY=$(tr -d ' \r\n\t' < "$DIR/ssq_service_key.txt")
fi
if [ -z "$KEY" ]; then
  KEY="$ANON"
  echo "[$(date '+%F %T')] WARN 未找到 service_role key，暂用 anon key（开奖表收权后会写入失败）"
fi

RAW=$(curl -s -m 25 "$API" \
  -H "Referer: https://www.cwl.gov.cn/ygkj/wqkjgg/ssq/" \
  -H "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")

ROWS=$(printf '%s' "$RAW" | jq -c '[.result[] | select(.code != null) | {
  code:.code, draw_date:.date, red:.red, blue:.blue,
  sales:(.sales|tonumber? // null),
  pool_money:(.poolmoney|tonumber? // null),
  p1_count:([.prizegrades[]? | select(.type==1) | .typenum][0] // null),
  p1_amount:([.prizegrades[]? | select(.type==1) | .typemoney][0] // null),
  p1_places:(.content // null),
  p2_count:([.prizegrades[]? | select(.type==2) | .typenum][0] // null),
  p2_amount:([.prizegrades[]? | select(.type==2) | .typemoney][0] // null)
}]' 2>/dev/null)

# 各奖级明细（含福运奖）：prizes 列建好后写入
ROWS_FULL=$(printf '%s' "$RAW" | jq -c '[.result[] | select(.code != null) | {
  code:.code, draw_date:.date, red:.red, blue:.blue,
  sales:(.sales|tonumber? // null),
  pool_money:(.poolmoney|tonumber? // null),
  p1_count:([.prizegrades[]? | select(.type==1) | .typenum][0] // null),
  p1_amount:([.prizegrades[]? | select(.type==1) | .typemoney][0] // null),
  p1_places:(.content // null),
  p2_count:([.prizegrades[]? | select(.type==2) | .typenum][0] // null),
  p2_amount:([.prizegrades[]? | select(.type==2) | .typemoney][0] // null),
  prizes:(
    ([.prizegrades[]? | {type:(.type|tonumber? // .type),
                        count:(.typenum|tonumber? // .typenum),
                        amount:(.typemoney|tonumber? // .typemoney)}]
     + (if (.fyjCount // "") != "" and (.fyjCount|tonumber? // 0) > 0
        then [{type:7, count:(.fyjCount|tonumber? // .fyjCount), amount:(.fyjMoney|tonumber? // .fyjMoney)}]
        else [] end)
     + (if (.z2add // "") != "" and (.z2add|tonumber? // 0) > 0
        then [{type:8, count:(.z2add|tonumber? // .z2add), amount:(.m2add|tonumber? // .m2add)}]
        else [] end)
     + (if (.zj6 // "") != "" and (.zj6|tonumber? // 0) > 0
        then [{type:9, count:(.zj6|tonumber? // .zj6), amount:(.mj6|tonumber? // .mj6)}]
        else [] end))
    | if length > 0 then . else null end)
}]' 2>/dev/null)

# prizes 列还没建：退回不含 prizes 的完整公告列
ROWS=$(printf '%s' "$ROWS_FULL" | jq -c '[.[] | del(.prizes)]' 2>/dev/null)

# 公告字段还没建表时，退回到基础四列，保证开奖号码照常入库
ROWS_BASE=$(printf '%s' "$RAW" | jq -c '[.result[] | select(.code != null) | {code:.code, draw_date:.date, red:.red, blue:.blue}]' 2>/dev/null)

if [ -z "$ROWS" ] || [ "$ROWS" = "null" ] || [ "$ROWS" = "[]" ]; then
  echo "[$(date '+%F %T')] FETCH_FAIL"
  exit 1
fi

COUNT=$(printf '%s' "$ROWS" | jq 'length')
printf '%s' "$ROWS" > /tmp/ssq_all.json
printf '%s' "$ROWS_FULL" > /tmp/ssq_full.json
printf '%s' "$ROWS_BASE" > /tmp/ssq_base.json

CHUNK=100
USE_KEY="$KEY"
USE_BASE=0
USE_PRIZE=0
CODE=000
LAST_OUT=""

post_file(){
  curl -s -m 90 -o /tmp/ssq_post.out -w "%{http_code}" -X POST \
    "$BASE/rest/v1/ssq_draws?on_conflict=code" \
    -H "apikey: $USE_KEY" \
    -H "Authorization: Bearer $USE_KEY" \
    -H "Content-Type: application/json" \
    -H "Prefer: resolution=merge-duplicates,return=minimal" \
    --data-binary @"$1"
}

I=0
while [ "$I" -lt "$COUNT" ]; do
  J=$((I + CHUNK))
  SRC=/tmp/ssq_full.json
  if [ "$USE_BASE" = "1" ]; then
    SRC=/tmp/ssq_base.json
  elif [ "$USE_PRIZE" = "1" ]; then
    SRC=/tmp/ssq_all.json
  fi
  jq -c ".[$I:$J]" "$SRC" > /tmp/ssq_chunk.json

  CODE=$(post_file /tmp/ssq_chunk.json)

  # prizes 列还没建：先不退到基础列，改用不含 prizes 的公告列
  if { [ "$CODE" = "400" ] || [ "$CODE" = "404" ]; } && [ "$USE_BASE" = "0" ] && [ "$USE_PRIZE" = "0" ]; then
    echo "[$(date '+%F %T')] WARN prizes 列未建，暂不写各奖级明细（执行 开奖各级奖项字段.sql 后恢复完整）"
    USE_PRIZE=1
    jq -c ".[$I:$J]" /tmp/ssq_all.json > /tmp/ssq_chunk.json
    CODE=$(post_file /tmp/ssq_chunk.json)
  fi

  # 公告字段还没建：退回基础四列，后续分片沿用
  if { [ "$CODE" = "400" ] || [ "$CODE" = "404" ]; } && [ "$USE_BASE" = "0" ]; then
    echo "[$(date '+%F %T')] WARN 公告字段未建，先只写开奖号码（执行 开奖公告字段.sql 后恢复完整）"
    USE_BASE=1
    jq -c ".[$I:$J]" /tmp/ssq_base.json > /tmp/ssq_chunk.json
    CODE=$(post_file /tmp/ssq_chunk.json)
  fi

  # service_role 无表权限：回退 anon，后续分片沿用
  if [ "$CODE" = "403" ] && [ "$USE_KEY" != "$ANON" ]; then
    echo "[$(date '+%F %T')] WARN service_role 无表权限，回退 anon 重试（请尽快执行开奖表收权.sql）"
    USE_KEY="$ANON"
    CODE=$(post_file /tmp/ssq_chunk.json)
  fi

  LAST_OUT=$(cat /tmp/ssq_post.out 2>/dev/null)
  if [ "$CODE" != "201" ] && [ "$CODE" != "200" ]; then
    echo "[$(date '+%F %T')] WARN 分片 $I-$J 写入失败 http=$CODE"
    break
  fi
  I=$J
done

echo "[$(date '+%F %T')] rows=$COUNT http=$CODE latest=$(printf '%s' "$ROWS" | jq -r '.[0].code')"
if [ "$CODE" != "201" ] && [ "$CODE" != "200" ]; then
  echo "$LAST_OUT"
fi
exit 0
