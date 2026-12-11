#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取多来源双色球分析数据，输出 analysis_data.json（供专题页嵌入使用）"""
import json, re, html, sys, time, os, urllib.request

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
BASE = 'https://www.17500.cn'


def get(url, referer=None, timeout=15, encoding='utf-8'):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Referer': referer or BASE + '/',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    try:
        return raw.decode(encoding, errors='ignore')
    except Exception:
        return raw.decode('gb18030', errors='ignore')


def plain(s):
    s = re.sub(r'<script.*?</script>', '', s, flags=re.S | re.I)
    s = re.sub(r'<style.*?</style>', '', s, flags=re.S | re.I)
    s = re.sub(r'<[^>]+>', '\n', s)
    s = html.unescape(s)
    lines = [x.strip() for x in s.split('\n')]
    return [x for x in lines if x]


def issue_of(t):
    m = re.search(r'(20\d{2})\s*年\s*第?\s*(\d{3})\s*期', t)
    if m:
        return m.group(1) + m.group(2)
    m = re.search(r'(20\d{2})(\d{3})\s*期', t)
    if m:
        return m.group(1) + m.group(2)
    m = re.search(r'第\s*(\d{5,7})\s*期', t)
    if m:
        return m.group(1)
    m = re.search(r'第\s*(\d{2,3})\s*期', t)
    return m.group(1) if m else ''


def pick_text(page):
    """详情页正文：取第一个 show-box 内的 <p>，<br> 转行"""
    m = re.search(r'<div[^>]*class="[^"]*show-box[^"]*"[^>]*>(.*?)</div>', page, flags=re.S | re.I)
    if not m:
        return ''
    raw = m.group(1).replace('<br/>', '\n').replace('<br>', '\n').replace('<br />', '\n')
    txt = html.unescape(re.sub(r'<[^>]+>', '', raw))
    lines = [x.strip() for x in txt.split('\n') if x.strip()]
    return '｜'.join(lines)[:600]


def meta_desc(page):
    m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', page, flags=re.I)
    return html.unescape(m.group(1)).strip() if m else ''


def parse_list(page_html, kind):
    items, seen = [], set()
    anchors = re.findall(r'<a[^>]+href="(/arts/detail-\d+\.html)"[^>]*>(.*?)</a>',
                         page_html, flags=re.S | re.I)
    # 作者：紧邻的 my-xxx 链接
    authors = {}
    for u, a in re.findall(r'<a[^>]+href="(/arts/my-\d+\.html)"[^>]*>(.*?)</a>',
                           page_html, flags=re.S | re.I):
        authors[u] = re.sub(r'<[^>]+>', '', a).strip()
    for u, title in anchors:
        t = html.unescape(re.sub(r'<[^>]+>', '', title)).strip()
        t = re.sub(r'\s+', ' ', t)
        if len(t) < 8 or '公告' in t or '声明' in t:
            continue
        if not re.search(r'双色球|红球|蓝球|杀|胆|预测|分析|推荐', t):
            continue
        if u in seen:
            continue
        seen.add(u)
        items.append({
            'kind': kind,
            'source': '乐彩网',
            'title': t,
            'issue': issue_of(t),
            'url': BASE + u,
            'summary': '',
            'text': '',
            'author': '',
            'date': '',
        })
    return items


def _txt(page):
    body = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', page, flags=re.S | re.I)
    body = html.unescape(re.sub(r'<[^>]+>', '\n', body))
    return [x.strip() for x in body.split('\n') if x.strip()]


def fetch_zhcw(errors):
    """中彩网 数据分析栏目（精华）：列表 + 详情正文"""
    items, seen = [], set()
    page = get('https://www.zhcw.com/czfw/sjfx/ssq/', referer='https://www.zhcw.com/', encoding='utf-8')
    blocks = re.findall(r'<a[^>]+href="(/c/(\d{4}-\d{2}-\d{2})/(\d+)\.shtml)"[^>]*>(.*?)</a>', page, flags=re.S | re.I)
    for rel, date, aid, body in blocks:
        if rel in seen:
            continue
        seen.add(rel)
        tm = re.search(r'<strong[^>]*>(.*?)</strong>', body, flags=re.S)
        if not tm:
            continue
        title = html.unescape(re.sub(r'<[^>]+>', '', tm.group(1))).strip()
        if '双色球' not in title:
            continue
        ex = re.search(r'<div[^>]*class="[^"]*N-zw[^"]*"[^>]*>(.*?)</div>', body, flags=re.S)
        summary = html.unescape(re.sub(r'<[^>]+>', ' ', ex.group(1))).strip() if ex else ''
        summary = re.sub(r'\s+', ' ', summary)
        mm = re.match(r'【中彩网-([^】]+)】', title)
        items.append({
            'kind': 'essence', 'source': '中彩网',
            'title': re.sub(r'^【[^】]*】', '', title).strip() or title,
            'full_title': title,
            'issue': issue_of(title), 'url': 'https://www.zhcw.com' + rel,
            'summary': summary, 'text': '',
            'author': mm.group(1) if mm else '中彩网',
            'date': date,
        })
    items = items[:16]
    for it in items:
        try:
            page = get(it['url'], referer='https://www.zhcw.com/czfw/sjfx/ssq/')
            m = re.search(r'<div[^>]*class="[^"]*jj-xq-zw[^"]*"[^>]*>(.*?)</div>', page, flags=re.S)
            if m:
                raw = m.group(1)
                lines = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip()
                         for x in re.split(r'</p>|<br\s*/?>', raw)]
                txt = '｜'.join([x for x in lines if x])[:600]
                it['text'] = txt
                it['summary'] = it['summary'] or txt[:180]
            time.sleep(0.4)
        except Exception as e:
            errors.append('中彩网详情失败 %s: %s' % (it['url'], e))
    return items

def fetch_cjcp(errors):
    """彩经网 双色球专家频道（GBK）"""
    items, seen = [], set()
    try:
        page = get('https://www.cjcp.cn/ssq/', referer='https://www.cjcp.cn/', encoding='gb18030')
    except Exception as e:
        errors.append('彩经网列表抓取失败: %s' % e)
        return items
    anchors = re.findall(r'<a[^>]+href="(https://www\.cjcp\.cn/expert/ssq/[^"]+\.html)"[^>]*>(.*?)</a>',
                         page, flags=re.S | re.I)
    for u, t in anchors:
        title = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', t))).strip()
        if len(title) < 8 or '双色球' not in title or u in seen:
            continue
        seen.add(u)
        m = re.search(r'/expert/ssq/(\d{4})/(\d{2})(\d{2})/', u)
        date = '%s-%s-%s 00:00' % (m.group(1), m.group(2), m.group(3)) if m else ''
        items.append({'kind': 'predict', 'source': '彩经网', 'title': title,
                      'issue': issue_of(title), 'url': u, 'summary': '', 'text': '',
                      'author': '', 'date': date})
        if len(items) >= 10:
            break
    for it in items[:8]:
        try:
            page = get(it['url'], referer='https://www.cjcp.cn/ssq/', encoding='gb18030')
            lines = _txt(page)
            for ln in lines:
                m = re.search(r'发表时间[:：]\s*(20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2})', ln)
                if m:
                    it['date'] = m.group(1)
                m2 = re.search(r'作者[:：]\s*([^\s]{2,12})', ln)
                if m2 and not it['author']:
                    it['author'] = m2.group(1)
            tm = re.search(r'<title>(.*?)</title>', page, flags=re.S | re.I)
            if tm:
                real = re.sub(r'\s*-?彩经网.*$', '', html.unescape(tm.group(1))).strip()
                real = re.sub(r'\s*免费推荐.*$', '', real).strip()
                if len(real) >= 8:
                    it['title'] = real
                    it['issue'] = issue_of(real)
            body = [x for x in lines if len(x) >= 16 and it['title'] not in x
                    and '彩币' not in x and '彩经网' not in x and '信心文章' not in x
                    and '充值' not in x and '会员' not in x][:3]
            txt = '｜'.join(body)[:600]
            it['text'] = '' if ('彩币' in txt or not txt) else txt
            it['summary'] = meta_desc(page) or it['text'][:180]
        except Exception as e:
            errors.append('彩经网详情失败 %s: %s' % (it['url'], e))
    items = [x for x in items if x['issue']]
    return items


def fetch_cz89(errors):
    """牛彩网 双色球频道"""
    items, seen = [], set()
    try:
        page = get('http://www.cz89.com/ssq', referer='http://www.cz89.com/')
    except Exception as e:
        errors.append('牛彩网列表抓取失败: %s' % e)
        return items
    for u, t in re.findall(r'<a[^>]+href="(/read_\d+\.htm)"[^>]*>(.*?)</a>', page, flags=re.S | re.I):
        title = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', t))).strip()
        if len(title) < 8 or not re.search(r'双色球', title) or u in seen:
            continue
        if not re.search(r'\d{3}\s*期|20\d{5}', title) or re.search(r'汇总|历史上的今天', title):
            continue
        seen.add(u)
        items.append({'kind': 'predict', 'source': '牛彩网', 'title': title,
                      'issue': issue_of(title), 'url': 'http://www.cz89.com' + u,
                      'summary': '', 'text': '', 'author': '',
                      'date': time.strftime('%Y-%m-%d %H:%M')})
        if len(items) >= 10:
            break
    for it in items[:8]:
        try:
            page = get(it['url'], referer='http://www.cz89.com/ssq')
            m = re.search(r'<div[^>]*class="detail"[^>]*>(.*?)</div>', page, flags=re.S | re.I)
            raw = m.group(1) if m else page
            body = [x.strip() for x in re.sub(r'<[^>]+>', '\n', html.unescape(raw)).split('\n') if x.strip()]
            body = [x for x in body if '$(' not in x and '});' not in x and not x.startswith('{')
                    and '牛彩网欢迎' not in x]
            it['text'] = '｜'.join(body)[:600]
            it['summary'] = it['text'][:180]
            dm = re.search(r'发表于[:：]\s*(20\d{2})/(\d{2})/(\d{2})\s+(\d{2}):(\d{2})', page)
            if dm:
                it['date'] = '%s-%s-%s %s:%s' % (dm.group(1), dm.group(2), dm.group(3), dm.group(4), dm.group(5))
        except Exception as e:
            errors.append('牛彩网详情失败 %s: %s' % (it['url'], e))
    return items


def main():
    data = {'fetched_at': time.strftime('%Y-%m-%d %H:%M'), 'sources': [], 'predicts': [], 'essence': [],
            'zhcw': [], 'lc_draws': [], 'errors': []}

    # 1) 乐彩网 双色球频道：开奖表 + 专家预测
    lc_html = ''
    try:
        lc_html = get(BASE + '/ssq.html')
    except Exception as e:
        data['errors'].append('乐彩网频道抓取失败: %s' % e)

    if lc_html:
        rows = re.findall(
            r'(\d{7})\s*</a>?\s*<[^>]*>\s*([\d-]{8,10})\s*<.*?(\d{2})\s*(\d{2})\s*(\d{2})\s*(\d{2})\s*(\d{2})\s*(\d{2}).{0,200}?\+?\s*(\d{2})',
            lc_html, flags=re.S)
        # 乐彩网开奖表用纯文本更稳：按行解析
        lines = plain(lc_html)
        for i, ln in enumerate(lines):
            m = re.match(r'^(20\d{5})$', ln)
            if not m:
                continue
            nxt = lines[i + 1] if i + 1 < len(lines) else ''
            dm = re.match(r'^(\d{4}-\d{2}-\d{2})$', nxt)
            if not dm:
                continue
            # 之后 6 个红球 + 1 蓝球，有的行是 "10 15 20 28 32 33 + 01"
            nums = []
            for j in range(i + 2, min(i + 12, len(lines))):
                tok = lines[j].replace('+', ' ').split()
                if all(x.isdigit() and len(x) == 2 for x in tok) and tok:
                    nums.extend(tok)
                if len(nums) >= 7:
                    break
            if len(nums) >= 7:
                rec = {'code': m.group(1), 'date': dm.group(1),
                       'red': ','.join(nums[:6]), 'blue': nums[6]}
                # 后续行里的 "注数/单注奖金" 与 "销量/奖池"
                pairs, moneys = [], []
                for j in range(i + 2, min(i + 14, len(lines))):
                    ln2 = lines[j].replace(' ', '')
                    pm = re.match(r'^(\d+)/([\d,]+)$', ln2)
                    if pm:
                        pairs.append((pm.group(1), pm.group(2).replace(',', '')))
                    mm = re.match(r'^([\d,]{6,})$', ln2)
                    if mm and not pm and 6 <= len(mm.group(1).replace(',', '')) <= 11:
                        moneys.append(mm.group(1).replace(',', ''))
                if len(pairs) >= 1:
                    rec['p1cnt'], rec['p1amt'] = pairs[0]
                if len(pairs) >= 2:
                    rec['p2cnt'], rec['p2amt'] = pairs[1]
                if len(moneys) >= 1:
                    rec['sales'] = moneys[0]
                if len(moneys) >= 2:
                    rec['pool'] = moneys[1]
                data['lc_draws'].append(rec)
        # 只保留连续期号序列，页面“同期/往期”区块混入的号码一律丢弃
        seq = []
        for r in data['lc_draws']:
            if r['date'][:4] != r['code'][:4]:
                continue
            if not seq:
                seq.append(r); continue
            diff = int(seq[-1]['code']) - int(r['code'])
            if 1 <= diff <= 6:
                seq.append(r)
            else:
                break
        data['lc_draws'] = seq[:30]

        preds = parse_list(lc_html, 'predict')
        # 补充作者
        for it in preds:
            it['author'] = ''
        data['predicts'] = preds[:18]

    # 2) 乐彩网 原创分析列表（精华分析）
    try:
        lst = get(BASE + '/arts/list-1-ssq-0-0.html')
        ess = parse_list(lst, 'essence')
        data['essence'] = ess[:16]
    except Exception as e:
        data['errors'].append('原创分析列表抓取失败: %s' % e)

    # 2.4) 中彩网 精华分析
    try:
        zh = fetch_zhcw(data['errors'])
        data['zhcw'] = zh
    except Exception as e:
        data['errors'].append('中彩网抓取失败: %s' % e)
        data['zhcw'] = []

    # 2.5) 追加多来源：彩经网 / 牛彩网
    cj = fetch_cjcp(data['errors'])
    cz = fetch_cz89(data['errors'])
    seen_url = set(x['url'] for x in data['predicts'])
    for it in cj + cz:
        if it['url'] in seen_url:
            continue
        seen_url.add(it['url'])
        data['predicts'].append(it)
    data['predicts'] = data['predicts'][:36]

    # 3) 抓取前若干篇详情，补正文
    for bucket in ('predicts', 'essence', 'zhcw'):
        for it in data[bucket]:
            if it['text']:
                continue
            try:
                page = get(it['url'], referer=BASE + '/ssq.html')
                if len(page) < 5000:
                    time.sleep(1.2)
                    page = get(it['url'], referer=BASE + '/')
                time.sleep(0.8)
                it['text'] = pick_text(page)
                it['summary'] = (it['summary'] or it['text'] or meta_desc(page))[:180]
                lines = plain(page)
                for ln in lines:
                    if re.fullmatch(r'\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}', ln or ''):
                        it['date'] = ln
                        break
                # 作者：标题行后面紧跟的短文本（非数字、非日期、非标题）
                try:
                    idx = lines.index(it['title'])
                except ValueError:
                    idx = -1
                if idx > 0:
                    for ln in lines[idx + 1:idx + 6]:
                        if (1 <= len(ln) <= 12 and not ln.isdigit()
                                and not re.match(r'\d{4}-', ln) and '期' not in ln):
                            it['author'] = ln
                            break
            except Exception as e:
                data['errors'].append('详情抓取失败 %s: %s' % (it['url'], e))

    # 4) 来源清单
    data['sources'] = [
        {'key': 'cwl', 'name': '中国福彩网', 'channel': 'https://www.cwl.gov.cn/ygkj/wqkjgg/',
         'h5': 'https://www.cwl.gov.cn/ygkj/wqkjgg/',
         'status': 'ok', 'note': '官方开奖公告，本站开奖数据来源'},
        {'key': 'lc', 'name': '乐彩网', 'channel': BASE + '/ssq.html', 'h5': 'https://m.17500.cn/',
         'status': 'ok' if data['predicts'] else 'limited', 'note': '专家预测、原创分析'},
        {'key': 'zhcw', 'name': '中彩网', 'channel': 'https://www.zhcw.com/kjxx/ssq/',
         'h5': 'https://m.zhcw.com/', 'status': 'ok', 'note': '开奖信息与数据图表（多源核对）'},
        {'key': 'cjcp', 'name': '彩经网', 'channel': 'https://www.cjcp.cn/ssq/',
         'h5': 'https://www.cjcp.cn/ssq/', 'status': 'ok' if cj else 'limited', 'note': '双色球专家推荐与分析'},
        {'key': 'cz89', 'name': '牛彩网', 'channel': 'http://www.cz89.com/ssq',
         'h5': 'http://www.cz89.com/ssq', 'status': 'ok' if cz else 'limited', 'note': '名家精选与专家预测'},
        {'key': 'sina', 'name': '新浪彩票', 'channel': 'https://lottery.sina.com.cn/',
         'h5': 'https://lotto.sina.cn/', 'status': 'limited', 'note': '移动端频道，动态加载'},
        {'key': '500', 'name': '500彩票网', 'channel': 'https://www.500.com/',
         'h5': 'https://m.500.com/', 'status': 'limited', 'note': '移动端可访问，数据页动态渲染'},
    ]

    # 3.5) 兜底：仍无正文的条目重试一次，用通用文本抽取，避免前端卡片空白
    for bucket in ('predicts', 'essence', 'zhcw'):
        for it in data[bucket]:
            if it.get('text') or it.get('summary'):
                continue
            for _try in range(3):
                try:
                    page = get(it['url'], referer=BASE + '/')
                    lines = [x for x in _txt(page)
                             if '$(' not in x and '});' not in x and not x.startswith('{')
                             and '欢迎您' not in x and len(x) >= 6]
                    txt = '｜'.join(lines)[:300]
                    if txt:
                        it['text'] = txt
                        it['summary'] = txt[:180]
                        break
                except Exception as e:
                    data['errors'].append('兜底抓取失败 %s: %s' % (it['url'], e))
                time.sleep(1.5)

    # 4) 归档：按 URL 累积历史期数据，新期到来时保留老期内容
    BASE_DIR = os.environ.get('SSQ_DIR') or os.path.dirname(os.path.abspath(__file__))
    ARCH = os.path.join(BASE_DIR, 'analysis_archive.json')
    def norm_issue(v):
        t = re.sub(r'\D', '', str(v or ''))
        if len(t) == 3:
            t = '2026' + t
        elif len(t) == 5:
            t = '2026' + t[-3:]
        return t if len(t) == 7 else ''
    try:
        arch = json.load(open(ARCH, encoding='utf-8'))
        if not isinstance(arch, dict) or 'items' not in arch:
            arch = {'items': {}}
    except Exception:
        arch = {'items': {}}
    items = arch.get('items') or {}
    for bucket in ('predicts', 'essence', 'zhcw'):
        for it in data[bucket]:
            it['issue'] = norm_issue(it.get('issue'))
            if not it['issue']:
                continue
            key = bucket + '|' + (it.get('url') or (it['issue'] + '|' + it['title']))
            old = items.get(key) or {}
            merged = dict(old)
            merged.update(it)
            if not merged.get('text') and old.get('text'):
                merged['text'] = old['text']
            if not merged.get('summary') and old.get('summary'):
                merged['summary'] = old['summary']
            merged['bucket'] = bucket
            merged['seen_at'] = time.strftime('%Y-%m-%d %H:%M')
            items[key] = merged
    # 归档最多保留最近 12 期，展示最近 3 期
    issues = sorted({v.get('issue') for v in items.values() if v.get('issue')}, reverse=True)
    keep_issues = set(issues[:12])
    items = {k: v for k, v in items.items() if v.get('issue') in keep_issues}
    arch = {'items': items, 'issues': sorted(keep_issues, reverse=True), 'updated': time.strftime('%Y-%m-%d %H:%M')}
    with open(ARCH, 'w', encoding='utf-8') as f:
        json.dump(arch, f, ensure_ascii=False)
    show_issues = set(issues[:3])
    for bucket in ('predicts', 'essence', 'zhcw'):
        sel = [v for v in items.values() if v.get('bucket') == bucket and v.get('issue') in show_issues]
        sel.sort(key=lambda x: (str(x.get('issue') or ''), str(x.get('date') or '')), reverse=True)
        data[bucket] = sel[:80]
    data['archive_issues'] = sorted(show_issues, reverse=True)

    out = os.path.join(BASE_DIR, 'analysis_data.json')
    # 头条资讯由 crawl_news.py 单独维护，这里必须沿用上一次的结果，避免覆盖
    try:
        prev = json.load(open(out, encoding='utf-8'))
        if prev.get('news'):
            data['news'] = prev['news']
    except Exception:
        pass
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print('analysis ok predicts=%d essence=%d lc_draws=%d errors=%d -> %s' % (
        len(data['predicts']), len(data['essence']), len(data['lc_draws']),
        len(data['errors']), out))


if __name__ == '__main__':
    main()
