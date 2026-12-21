#!/usr/bin/env python3
"""把 analysis_data.json 压成前端运行时拉取用的 live_data.json（放到 dist 下随 Pages 发布）。"""
import json, os, sys

BASE = os.environ.get('SSQ_DIR') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, 'analysis_data.json')
OUT = os.environ.get('SSQ_OUT_DIR') or os.path.join(BASE, 'dist')
DST = os.path.join(OUT, 'live_data.json')


def clip(s, n=800):
    s = '' if s is None else str(s)
    s = s.replace('\r', ' ').replace('\n', ' ').strip()
    return s[:n]


def arts(items, limit=80):
    out = []
    for it in (items or [])[:limit]:
        out.append({
            'author': it.get('author') or it.get('source') or '',
            'title': clip(it.get('title'), 200),
            'issue': str(it.get('issue') or ''),
            'date': clip(it.get('date') or it.get('tm'), 24),
            'text': clip(it.get('text') or it.get('summary'), 800),
            'url': it.get('url') or '',
            'source': it.get('source') or '',
        })
    return out


def news(items):
    return [{k: clip(it.get(k), 900 if k in ('s', 't') else 60) for k in ('t', 's', 'tm', 'a', 'u', 'p', 'k', 'ts')}
            for it in (items or [])[:24]]


def main():
    try:
        with open(SRC, encoding='utf-8') as f:
            d = json.load(f)
    except Exception as e:
        print('live json skip:', e)
        return 0
    out = {
        'fetched_at': d.get('fetched_at') or '',
        'sources': d.get('sources') or [],
        'predicts': arts(d.get('predicts')),
        'essence': arts(d.get('essence')),
        'news': news(d.get('news')),
        'lc_draws': d.get('lc_draws') or [],
        'zhcw': d.get('zhcw') or [],
    }
    os.makedirs(OUT, exist_ok=True)
    with open(DST, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print('live json -> %s bytes=%d at=%s' % (DST, os.path.getsize(DST), out['fetched_at']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
