"""按 .env 配置创建 MySQL 数据库（库不存在时才创建）。

为什么要单独写这个：MySQL 里"库"必须先存在，Django 的 migrate 只会建表不会建库，
所以第一次部署要先跑它（字符集固定 utf8mb4），再执行 manage.py migrate。
"""

import sys
from pathlib import Path

import pymysql

BASE = Path(__file__).resolve().parent.parent


def read_env():
    values = {}
    env_file = BASE / ".env"
    if not env_file.is_file():
        return values
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def main():
    env = read_env()
    name = env.get("PET_DB_NAME", "petsitter")
    conn = pymysql.connect(
        host=env.get("PET_DB_HOST", "127.0.0.1"),
        port=int(env.get("PET_DB_PORT", "3306")),
        user=env.get("PET_DB_USER", "root"),
        password=env.get("PET_DB_PASSWORD", ""),
        charset="utf8mb4",
        autocommit=True,
    )
    with conn.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cursor.execute("SELECT VERSION()")
        version = cursor.fetchone()[0]
        cursor.execute(f"SHOW DATABASES LIKE '{name}'")
        exists = cursor.fetchone()
    conn.close()
    print(f"MySQL {version} 连接成功，数据库 `{name}` {'已就绪' if exists else '创建失败'}")


if __name__ == "__main__":
    sys.exit(main())
