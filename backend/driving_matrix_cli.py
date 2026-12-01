"""Run by the host timer, not by a web worker. Does not import app.py."""
import argparse
import json
import os
import sys
import psycopg2
from psycopg2.extras import RealDictCursor
from driving_matrix_refresh import run_refresh


def connect():
    return psycopg2.connect(host=os.environ.get('DB_HOST', 'db'), port=os.environ.get('DB_PORT', '5432'),
        dbname=os.environ.get('DB_NAME', 'ywddzx'), user=os.environ.get('DB_USER', 'postgres'),
        password=os.environ.get('DB_PASSWORD', 'postgres'), cursor_factory=RealDictCursor,
        options='-c timezone=Asia/Shanghai')


def main():
    parser = argparse.ArgumentParser(description='Refresh the road matrix or publish a reviewed coordinate change set.')
    parser.add_argument('--coordinate-review', action='store_true', help='Read the approved POI change set as JSON from stdin.')
    args = parser.parse_args()
    try:
        result = run_refresh(connect, coordinate_review=(json.load(sys.stdin) or []) if args.coordinate_review else None)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception:
        print('路网采集未完成；已保留旧批次与采集中进度，详情见路网数据。')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
