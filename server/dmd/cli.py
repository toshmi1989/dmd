"""Команды обслуживания: python -m dmd.cli <команда>."""
import argparse
import getpass
import sys

from dmd.core.config import settings
from dmd.core.db import session_scope
from dmd.core.events import Actor
from dmd.modules.audit import service as _audit  # noqa: F401
from dmd.modules.identity import service as identity
from dmd.modules.registry import service as registry


def main() -> None:
    ap = argparse.ArgumentParser(prog="dmd")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="создать или обновить схему базы (миграции)")
    sub.add_parser("load-descriptions", help="опубликовать описания из каталога descriptions/")
    sub.add_parser("load-demo", help="загрузить демонстрационные данные: структуру, штат, роли, пациентов, очередь и историю карт")
    adm = sub.add_parser("create-admin", help="создать первого администратора Платформы")
    adm.add_argument("login")
    adm.add_argument("--name", default="Администратор Платформы")
    args = ap.parse_args()
    if args.cmd == "init-db":
        from pathlib import Path

        from alembic import command
        from alembic.config import Config
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
        command.upgrade(cfg, "head")
        print("База приведена к последней версии схемы.")
    elif args.cmd == "load-descriptions":
        with session_scope() as db:
            out = registry.load_dir(db, Actor.system(), settings.descriptions_dir)
            from dmd.modules.staff import service as staff_service
            moved = staff_service.resync_roles(db, Actor.system())
        print(f"Файлов: {out['files']}; опубликовано новых версий: {len(out['published'])}" + (": " + ", ".join(out["published"]) if out["published"] else ""))
        for x in out["kept_constructor"]:
            print(f"ОСТАВЛЕНО (правили в конструкторе): {x['code']} — на сервере v{x['server']}, в репозитории v{x['file']}. Перенесите изменения вручную через конструктор.")
        for x in moved:
            print(f"РОЛЬ ДОЛЖНОСТИ ИЗМЕНЕНА: {x['post']} — {x['from']} → {x['to']} (назначений: {x['assignments']})")
        for x in out["stale"]:
            print(f"ПРОПУЩЕНО (файл изменён без повышения version): {x['code']} — на сервере v{x['server']}, в файле v{x['file']}.")
    elif args.cmd == "load-demo":
        from dmd import demo
        with session_scope() as db:
            out = demo.load(db)
        print("Загружено:", out)
    elif args.cmd == "create-admin":
        password = getpass.getpass("Пароль: ")   # пароль не передаётся аргументом и не попадает в историю команд
        with session_scope() as db:
            acc = identity.create_platform_admin(db, args.login, password, args.name)
        print(f"Создан администратор «{acc.login}». Вход — по логину и паролю.")


if __name__ == "__main__":
    sys.exit(main())
