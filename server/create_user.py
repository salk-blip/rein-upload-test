import argparse
import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import User, hash_password, initialize, make_engine


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="创建本地平台账号")
    parser.add_argument("username")
    parser.add_argument("name")
    parser.add_argument("role", choices=["student", "teacher"])
    args = parser.parse_args()
    password = getpass.getpass("密码（至少 8 字符）: ")
    if not 1 <= len(args.username) <= 40 or not 1 <= len(args.name) <= 40 or not 8 <= len(password) <= 128:
        parser.exit(2, "用户名、姓名或密码长度不符合要求。\n")
    if getpass.getpass("再次输入密码: ") != password:
        parser.exit(2, "两次密码不一致。\n")
    engine = make_engine()
    initialize(engine)
    with Session(engine) as db:
        if db.scalar(select(User.id).where(User.username == args.username)) is not None:
            parser.exit(2, "该用户名已存在。\n")
        db.add(User(username=args.username, name=args.name, role=args.role, password=hash_password(password)))
        db.commit()
    print("账号已创建。")
