import argparse
from contextlib import closing
import getpass
import os
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from api import add_version, change, checked, Draft, plan
from documents import parse
from sample_data import SAMPLES
from security import password_hash
from store import access, configure, contracts, evidence_files, jobs, now, obligations, sessions, transaction, users, versions

def create_user(connection, name, password, role):
    found = connection.execute(select(users.c.id).where(users.c.name == name)).scalar()
    if found:
        return found
    return connection.execute(users.insert().values(name=name, password=password_hash(password),
                                                     role=role)).inserted_primary_key[0]

def seed(connection):
    names = ("demo", "reviewer", "assignee", "viewer")
    ids = [create_user(connection, name, "Demo-Contract-2026!", role)
           for name, role in zip(names, ("admin", "reviewer", "assignee", "viewer"))]
    actor = {"name": "demo"}
    for index, (title, counterparty, text, party, action, rule) in enumerate(SAMPLES):
        title = "[가상 자료] " + title
        if any(row["title"] == title for row in connection.execute(select(contracts.c.info)).scalars()):
            continue
        contract_id = connection.execute(contracts.insert().values(owner=ids[1], created=now(),
            info={"title": title, "counterparty": counterparty, "start": None, "end": None,
                  "assignee": "assignee" if index < 4 else ""})).inserted_primary_key[0]
        for member in ids[2:]:
            connection.execute(access.insert().values(contract_id=contract_id, user_id=member))

        def insert_sample(body, rule, approved=False, previous_id=None):
            raw = ("[가상 자료 · 샘플 분석]\n" + body).encode()
            filename = f"demo-{index+1}.txt"
            blocks, state = parse(filename, raw)
            version_id = add_version(connection, contract_id, filename, raw, blocks, state)
            data = Draft(party=party, action=action, deadline_text=body, rule=rule,
                         assignee="assignee" if index < 4 else "", previous_id=previous_id,
                         reason={4:"주체 및 연도 확인", 5:"예외와 즉시의 해석 확인", 6:"두 조항의 날짜가 충돌함"}.get(index, ""),
                         condition="검수 완료" if index == 2 else "",
                         exception="보존 명령 대상 제외" if index == 5 else "",
                         refs=[{"id": b["id"], "quote": b["text"]} for b in blocks[1:]]).model_dump(mode="json")
            data = checked(data, {"blocks": blocks, "contract_id": contract_id,
                                  "number": 2 if previous_id else 1}, connection)
            data["source"] = "demo"
            return connection.execute(obligations.insert().values(version_id=version_id,
                state="approved" if approved else "candidate", progress="todo", data=data,
                schedule=plan(data) if approved else {}, history=[change(actor, "샘플 분석 초기 적재")],
                revision=1)).inserted_primary_key[0]

        item = insert_sample(text, rule, index == 7)
        if index == 7:
            insert_sample("공급자는 2027-04-09까지 부품을 납품한다.",
                          {"kind":"fixed", "date":"2027-04-09"}, previous_id=item)

def purge(connection, identifier, confirm):
    from ai_routes import drop_collection
    from langgraph.checkpoint.sqlite import SqliteSaver
    from qdrant_client import QdrantClient
    contract = connection.execute(select(contracts.c.id).where(contracts.c.id == identifier)).scalar()
    if not contract:
        print("지정한 계약이 없습니다.")
        return
    rows = connection.execute(select(versions.c.id, versions.c.sha).where(
        versions.c.contract_id == identifier)).all()
    version_ids = [row.id for row in rows]
    tables = [(jobs, jobs.c.version_id.in_(version_ids)),
              (evidence_files, evidence_files.c.obligation_id.in_(select(obligations.c.id).where(
                  obligations.c.version_id.in_(version_ids)))),
              (obligations, obligations.c.version_id.in_(version_ids)),
              (versions, versions.c.contract_id == identifier),
              (access, access.c.contract_id == identifier),
              (contracts, contracts.c.id == identifier)]
    count = {table.name: len(connection.execute(select(table.c.id).where(criteria)).all())
             for table, criteria in tables}
    if confirm != str(identifier):
        print({"mode":"dry-run","contract":identifier,"rows":count,
               "checkpoint_threads":len(rows),"qdrant_prefix":f"contract_{identifier}_"})
        return
    checkpoint = Path(os.getenv("AI_CHECKPOINT_PATH", "runs/analysis.sqlite"))
    if checkpoint.is_file():
        with closing(sqlite3.connect(checkpoint)) as db:
            saver = SqliteSaver(db)
            for row in rows:
                saver.delete_thread(f"{row.sha}-{row.id}")
    index = Path(os.getenv("AI_INDEX_PATH", "runs/qdrant"))
    removed = []
    if index.is_dir():
        with closing(QdrantClient(path=str(index))) as client:
            for collection in client.get_collections().collections:
                if collection.name.startswith(f"contract_{identifier}_"):
                    drop_collection(client, collection.name)
                    if (index / "collection" / collection.name).exists():
                        raise RuntimeError("Qdrant 데이터 파일 삭제를 확인할 수 없습니다.")
                    removed.append(collection.name)
    for table, criteria in tables:
        connection.execute(table.delete().where(criteria))
    return {"mode":"deleted","contract":identifier,"rows":count,"qdrant_collections":len(removed)}

def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("upgrade")
    commands.add_parser("seed-demo")
    backup = commands.add_parser("backup-sqlite", help="앱을 중지한 상태에서 로컬 저장소를 백업합니다.")
    backup.add_argument("archive")
    restore = commands.add_parser("restore-sqlite", help="검증한 백업을 새 폴더로 복원합니다.")
    restore.add_argument("archive")
    restore.add_argument("destination")
    move = commands.add_parser("migrate-sqlite")
    move.add_argument("path")
    reset = commands.add_parser("reset-demo")
    reset.add_argument("--yes", action="store_true", required=True)
    cleanup = commands.add_parser("purge-contract")
    cleanup.add_argument("id", type=int)
    cleanup.add_argument("--confirm")
    account = commands.add_parser("create-user")
    account.add_argument("name")
    account.add_argument("role", choices=["admin", "reviewer", "assignee", "viewer"])
    args = parser.parse_args()
    if args.command in ("backup-sqlite", "restore-sqlite"):
        from sqlite_snapshot import restore_local, snapshot_from_environment
        try:
            snapshot = (snapshot_from_environment(args.archive) if args.command == "backup-sqlite"
                        else restore_local(args.archive, args.destination))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"검증 대상 파일 {len(snapshot['files'])}개를 처리했습니다.")
        return
    if args.command == "upgrade":
        command.upgrade(Config("alembic.ini"), "head")
        return
    engine = configure()
    if args.command == "migrate-sqlite":
        from transfer import sqlite_to_postgres
        try:
            print(sqlite_to_postgres(args.path, engine))
        finally:
            engine.dispose()
        return
    with transaction(engine) as connection:
        if args.command == "purge-contract":
            result = purge(connection, args.id, args.confirm)
        elif args.command == "create-user":
            password = getpass.getpass("비밀번호 (12자 이상): ")
            if not 12 <= len(password) <= 256:
                parser.error("12~256자를 입력하세요.")
            if connection.execute(select(users.c.id).where(users.c.name == args.name)).scalar():
                parser.error("같은 이름의 계정이 있습니다.")
            create_user(connection, args.name, password, args.role)
        else:
            if os.getenv("ENABLE_DEMO") != "1":
                parser.error("별도 데모 DB를 사용하고 ENABLE_DEMO=1로 설정하세요.")
            if args.command == "reset-demo":
                if any(not info["title"].startswith("[가상 자료] ") for info in
                       connection.execute(select(contracts.c.info)).scalars()):
                    parser.error("일반 계약이 있는 DB는 초기화할 수 없습니다.")
                if any(name not in {"demo", "reviewer", "assignee", "viewer"} for name in
                       connection.execute(select(users.c.name)).scalars()):
                    parser.error("일반 계정이 있는 DB는 초기화할 수 없습니다.")
                for table in (jobs, evidence_files, obligations, versions, access, contracts, sessions, users):
                    connection.execute(table.delete())
            seed(connection)
    if args.command == "purge-contract" and result:
        print(result)

if __name__ == "__main__":
    main()

