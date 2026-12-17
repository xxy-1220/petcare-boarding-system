"""打印 MySQL 中 petsitter 库的表与数据量，用于确认数据真正落在本地 MySQL。

不是业务代码，是自检脚本：答辩时如果评委问"数据到底存哪"，
跑一遍这个脚本就能看到 16 张表各自的行数，证明不是内存假数据。
"""

from pathlib import Path

import pymysql

BASE = Path(__file__).resolve().parent.parent


def read_env():
    values = {}
    for line in (BASE / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def main():
    env = read_env()
    db = env.get("PET_DB_NAME", "petsitter")
    conn = pymysql.connect(
        host=env.get("PET_DB_HOST", "127.0.0.1"),
        port=int(env.get("PET_DB_PORT", "3306")),
        user=env.get("PET_DB_USER", "root"),
        password=env.get("PET_DB_PASSWORD", ""),
        database=db,
        charset="utf8mb4",
    )
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION(), DATABASE(), @@character_set_database")
        version, database, charset = cur.fetchone()
        print(f"MySQL 版本：{version}")
        print(f"当前库：{database}  字符集：{charset}")

        cur.execute(
            "SELECT table_name, table_rows FROM information_schema.tables "
            "WHERE table_schema = %s ORDER BY table_name", (db,)
        )
        tables = cur.fetchall()

        print("\n业务表实际行数：")
        for name, rows in tables:
            if name.startswith("django_") or name.startswith("auth_"):
                continue
            cur.execute(f"SELECT COUNT(*) FROM `{name}`")
            print(f"  {name:<24} {cur.fetchone()[0]} 行")

        print("\n框架表：")
        for name, rows in tables:
            if name.startswith("django_") or name.startswith("auth_"):
                cur.execute(f"SELECT COUNT(*) FROM `{name}`")
                print(f"  {name:<24} {cur.fetchone()[0]} 行")

        cur.execute("SELECT name FROM django_migrations ORDER BY id DESC LIMIT 5")
        latest = [row[0] for row in cur.fetchall()]
        print("\n最近应用的迁移：" + "、".join(latest))

        cur.execute("SELECT username, is_staff, is_superuser FROM auth_user")
        print("账号：" + "、".join(f"{u}(staff={s},super={su})" for u, s, su in cur.fetchall()))

    conn.close()


if __name__ == "__main__":
    main()
