#!/usr/bin/env python3
"""香川県オープンデータ「介護保険サービス指定事業所一覧」の最新版を取得し、
data/kagawa/ に UTF-8 の CSV と meta.json を書き出す（GitHub Actions から月1回実行）。
取得に失敗した場合は既存データを残して正常終了する。標準ライブラリのみ使用。"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

BASE = 'https://opendata.pref.kagawa.lg.jp/'
QUERY = '介護保険サービス指定事業所一覧'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'kagawa')
JST = timezone(timedelta(hours=9))
UA = {'User-Agent': 'KaigoRoutePlanner-DataUpdater/1.0'}


def get(url, retries=3):
    for i in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == retries - 1:
                raise
            print(f'retry {i + 1}: {url} ({e})')
            time.sleep(5 * (i + 1))


def decode(b):
    for enc in ('utf-8-sig', 'cp932'):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode('cp932', errors='replace')


def main():
    os.makedirs(OUT, exist_ok=True)
    meta_path = os.path.join(OUT, 'meta.json')
    old = {}
    if os.path.exists(meta_path):
        with open(meta_path, encoding='utf-8') as f:
            old = json.load(f)
    now = datetime.now(JST).strftime('%Y-%m-%d %H:%M')
    try:
        q = urllib.parse.quote(QUERY)
        res = json.loads(get(f'{BASE}api/package_search?q={q}&rows=50&start=0'))
        if not res.get('success'):
            raise RuntimeError(f'API error: {res.get("error")}')
        cands = [d for d in res['result']['results'] if QUERY in d['name']]
        if not cands:
            raise RuntimeError('dataset not found')
        ds = sorted(cands, key=lambda d: str(d['updated']), reverse=True)[0]
        if not ds.get('resources'):
            ds = json.loads(get(f'{BASE}api/package_show?id={ds["uuid"]}'))['result']
        print('dataset:', ds['name'], ds['updated'])
        items, keep = [], set(['meta.json'])
        csvs = [r for r in ds['resources'] if 'csv' in (r.get('format') or r.get('name') or '').lower()]
        for i, r in enumerate(csvs, 1):
            text = decode(get(r['url']))
            fname = f'{i:02d}.csv'
            with open(os.path.join(OUT, fname), 'w', encoding='utf-8', newline='') as f:
                f.write(text)
            keep.add(fname)
            name = r['name']
            svc = name.rsplit('.', 1)[0]
            svc = svc.split('_', 1)[1] if '_' in svc and svc.split('_', 1)[0].isdigit() else svc
            items.append({'name': name, 'svc': svc, 'url': f'data/kagawa/{fname}', 'source': r['url']})
            print(f'  {fname} {svc} {len(text.splitlines()) - 1} rows')
        if not items:
            raise RuntimeError('no CSV resources')
        for fn in os.listdir(OUT):  # 古いファイルを削除
            if fn not in keep:
                os.remove(os.path.join(OUT, fn))
        meta = {'name': ds['name'], 'updated': ds['updated'], 'page': ds.get('url') or BASE,
                'fetchedAt': now, 'checkedAt': now, 'license': 'CC BY（出典：香川県オープンデータ）', 'res': items}
    except Exception as e:  # noqa: BLE001
        print(f'WARNING: update failed, keeping existing data: {e}')
        if not old:
            sys.exit(1)
        meta = dict(old, checkedAt=now, lastError=str(e)[:300])
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print('done')


if __name__ == '__main__':
    main()
