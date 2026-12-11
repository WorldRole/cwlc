#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓今日头条「双色球 + 分类词」资讯，写入 analysis_data.json 的 news 字段
字段对齐参考应用：t 标题 / s 来源 / tm 时间 / p 期号 / k 状态(分类) / a 正文摘要 / u 链接
"""
import html
import json
import re
import time
import urllib.parse
import urllib.request
import http.cookiejar
import datetime
from bs4 import BeautifulSoup

import os
BASE_DIR = os.environ.get('SSQ_DIR') or os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE_DIR, 'analysis_data.json')
CATS = ['开奖', '中奖', '派奖', '公益', '规则', '兑奖']
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

CJ = http.cookiejar.CookieJar()
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CJ))
OPENER.addheaders = [('User-Agent', UA), ('Accept-Language', 'zh-CN,zh;q=0.9'),
                     ('Referer', 'https://so.toutiao.com/')]

TAIL = re.compile(r'(\S{1,20})\s+((?:\d+分钟前|\d+小时前|\d+天前|昨天\s*\d{2}:\d{2}|'
                  r'今天\s*\d{2}:\d{2}|\d{1,2}-\d{2}\s+\d{2}:\d{2}))$')


def get(url):
    with OPENER.open(url, timeout=25) as r:
        return r.read().decode('utf-8', 'ignore')


def rel_time(ts):
    now = time.time()
    d = max(0, int(now - ts))
    if d < 3600:
        return '%d分钟前' % max(1, d // 60)
    if d < 86400:
        return '%d小时前' % (d // 3600)
    dt = datetime.datetime.fromtimestamp(ts)
    today = datetime.date.today()
    if dt.date() == today:
        return '今天 %02d:%02d' % (dt.hour, dt.minute)
    if (today - dt.date()).days == 1:
        return '昨天 %02d:%02d' % (dt.hour, dt.minute)
    if (today - dt.date()).days < 7:
        return '%d天前' % (today - dt.date()).days
    return '%02d-%02d %02d:%02d' % (dt.month, dt.day, dt.hour, dt.minute)


def norm_issue(*texts):
    year = datetime.date.today().year
    for t in texts:
        if not t:
            continue
        m = re.search(r'20\d{2}[-\s]?\d{3}\s*期', t)
        if m:
            return re.sub(r'\D', '', m.group(0))[:7]
        m = re.search(r'20\d{2}\s*年\s*第?\s*\d{3}\s*期', t)
        if m:
            return re.sub(r'\D', '', m.group(0))[:7]
        m = re.search(r'第?\s*(2[0-9]\d{4})\s*期', t)
        if m:
            return str(year) + m.group(1)[-3:]
        m = re.search(r'第?\s*(\d{3})\s*期', t)
        if m:
            return str(year) + m.group(1)
    return ''


def status_of(t, a):
    s = (t or '') + (a or '')
    if re.search(r'派奖', s):
        return '派奖'
    if re.search(r'规则|玩法|怎么买|扣税|奖金参照|中奖规则', s):
        return '规则'
    if re.search(r'公益', s):
        return '公益'
    if re.search(r'兑奖|领奖', s):
        return '兑奖'
    if re.search(r'一等奖|头奖|大奖|中奖', s):
        return '中奖'
    return '开奖'


def parse_dom(dom):
    soup = BeautifulSoup(dom, 'html.parser')
    out = []
    for div in soup.select('div.l-card-title'):
        title = re.sub(r'\s+', '', div.get_text('', strip=True)).strip()
        if not title:
            continue
        node, text, gid, ts = div, '', '', 0
        for _ in range(6):
            node = node.parent
            if node is None:
                break
            for el in node.find_all(attrs={'data-log-extra': True})[:1]:
                try:
                    j = json.loads(html.unescape(el.get('data-log-extra') or ''))
                    gid = str(j.get('group_id') or '')
                    ts = int(j.get('createTime') or 0)
                except Exception:
                    pass
                if gid:
                    break
            t2 = node.get_text(' ', strip=True)
            if gid and len(t2) > len(title) + 20:
                text = t2
                break
        if not gid:
            continue
        rest = text[len(title):].strip() if text.startswith(title) else text
        src, tm = '', ''
        mtail = TAIL.search(rest)
        if mtail:
            src, tm = mtail.group(1), mtail.group(2)
            rest = rest[:mtail.start()].strip()
        a = re.sub(r'\s+', ' ', rest).strip()
        issue = norm_issue(title, a)
        itemsrc = src if src and len(src) <= 20 and not re.search(r'前$|今天|昨天', src) else '今日头条'
        out.append({
            't': title, 's': itemsrc,
            'tm': tm or (rel_time(ts) if ts else ''),
            'p': issue, 'k': status_of(title, a), 'a': a[:200],
            'u': 'http://www.toutiao.com/a%s/' % gid,
            'ts': ts,
        })
    return out


def main():
    try:
        data = json.load(open(DATA, encoding='utf-8'))
    except Exception:
        data = {}
    seen, items, ok_cat = set(), [], []
    for cat in CATS:
        kw = urllib.parse.quote('双色球 %s' % cat)
        url = 'https://so.toutiao.com/search/?keyword=%s&pd=information&format=json' % kw
        try:
            dom = json.loads(get(url)).get('dom', '')
        except Exception as e:
            print('WARN %s: %s' % (cat, e))
            continue
        got = parse_dom(dom)
        if got:
            ok_cat.append(cat)
        for it in got:
            key = it['u']
            if key in seen:
                continue
            if '双色球' not in it['t'] and '双色球' not in it['a'] and '福彩' not in it['t']:
                continue
            seen.add(key)
            items.append(it)
        time.sleep(1.2)

    items.sort(key=lambda x: x['ts'], reverse=True)
    data['news'] = items[:24]
    data['fetched_at'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(data, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False)
    print('news=%d cats=%s at=%s' % (len(data['news']), '/'.join(ok_cat), data['fetched_at']))


if __name__ == '__main__':
    main()
