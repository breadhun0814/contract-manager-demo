"""Transactional transfer from an existing SQLite project database to an empty PostgreSQL schema."""
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select, text

from store import access, calendars, contracts, evidence_files, jobs, obligations, sessions, users, versions

TABLES = (users, calendars, contracts, access, versions, obligations, jobs, evidence_files)


def sqlite_to_postgres(source_path, target):
    if target.dialect.name != "postgresql":
        raise ValueError("마이그레이션 대상 DATABASE_URL은 PostgreSQL이어야 합니다.")
    source = Path(source_path).resolve(strict=True)
    if not source.is_file():
        raise ValueError("SQLite 원본 파일을 확인하세요.")
    url = source.as_uri() + "?mode=ro"
    origin = create_engine("sqlite://", creator=lambda: sqlite3.connect(url, uri=True))
    try:
        with origin.connect() as read, target.begin() as write:
            # Explicit read transaction gives every table the same SQLite snapshot.
            read.exec_driver_sql("BEGIN")
            present = set(inspect(read).get_table_names())
            required = {table.name for table in TABLES if table not in (evidence_files, calendars)} | {"alembic_version"}
            if required - present:
                raise ValueError("앱의 Alembic SQLite 데이터베이스를 원본으로 선택하세요.")
            revision = read.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one_or_none()
            if revision not in {"0001", "0002", "0003"}:
                raise ValueError("지원하는 원본 스키마 버전은 0001~0003입니다.")
            if revision in ("0002", "0003") and evidence_files.name not in present:
                raise ValueError("SQLite 원본의 첨부 증빙 테이블을 확인할 수 없습니다.")
            if revision == "0003" and calendars.name not in present:
                raise ValueError("SQLite 원본의 영업일 달력 테이블을 확인할 수 없습니다.")
            # Table names come exclusively from static SQLAlchemy metadata.
            names = ", ".join(f'"{table.name}"' for table in (*TABLES, sessions))
            write.execute(text(f"LOCK TABLE {names} IN ACCESS EXCLUSIVE MODE"))
            for table in (*TABLES, sessions):
                if write.execute(select(table.c.id).limit(1)).first():
                    raise ValueError("모든 앱 테이블이 비어 있는 PostgreSQL 스키마가 필요합니다.")
            counts = {}
            for table in TABLES:
                count = 0
                if table.name in present:
                    records = read.execute(select(table).order_by(table.c.id)).mappings()
                    size = 8 if table in (versions, evidence_files) else 100
                    for batch in records.partitions(size):
                        write.execute(table.insert(), [dict(row) for row in batch])
                        count += len(batch)
                counts[table.name] = count
                max_id = write.scalar(select(func.max(table.c.id)))
                write.execute(text("SELECT setval(pg_get_serial_sequence(:name, 'id'), :id, :used)"),
                              {"name": table.name, "id": max_id or 1, "used": max_id is not None})
            return {"source_revision": revision, "rows": counts, "sessions": 0}
    finally:
        origin.dispose()

