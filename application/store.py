import os
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import (JSON, Column, ForeignKey, Integer, LargeBinary, MetaData, String,
                        Table, UniqueConstraint, create_engine, event)

metadata = MetaData()

def table(name, *columns):
    return Table(name, metadata, Column("id", Integer, primary_key=True), *columns)

users = table("users", Column("name", String(100), unique=True, nullable=False),
              Column("password", String(256), nullable=False), Column("role", String(20), nullable=False))
sessions = table("sessions", Column("user_id", ForeignKey("users.id"), nullable=False),
                 Column("digest", String(64), unique=True, nullable=False), Column("expires", Integer, nullable=False))
contracts = table("contracts", Column("owner", ForeignKey("users.id"), nullable=False),
                  Column("info", JSON, nullable=False), Column("created", String(40), nullable=False))
access = table("contract_access", Column("contract_id", ForeignKey("contracts.id"), nullable=False),
               Column("user_id", ForeignKey("users.id"), nullable=False),
               UniqueConstraint("contract_id", "user_id"))
versions = table("versions", Column("contract_id", ForeignKey("contracts.id"), nullable=False),
                 Column("number", Integer, nullable=False), Column("filename", String(255), nullable=False),
                 Column("sha", String(64), nullable=False), Column("raw", LargeBinary, nullable=False),
                 Column("blocks", JSON, nullable=False), Column("state", String(30), nullable=False),
                 Column("created", String(40), nullable=False),
                 UniqueConstraint("contract_id", "number"), UniqueConstraint("contract_id", "sha"))
obligations = table("obligations", Column("version_id", ForeignKey("versions.id"), nullable=False),
                    Column("state", String(20), nullable=False), Column("progress", String(20), nullable=False),
                    Column("data", JSON, nullable=False), Column("schedule", JSON, nullable=False),
                    Column("history", JSON, nullable=False), Column("revision", Integer, nullable=False),
                    Column("candidate_key", String(64)), UniqueConstraint("version_id", "candidate_key"))
jobs = table("jobs", Column("version_id", ForeignKey("versions.id"), nullable=False, unique=True),
             Column("state", String(30), nullable=False), Column("details", JSON, nullable=False))
evidence_files = table("evidence_files",
    Column("obligation_id", ForeignKey("obligations.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("filename", String(255), nullable=False),
    Column("sha", String(64), nullable=False),
    Column("raw", LargeBinary, nullable=False),
    Column("created", String(40), nullable=False))
calendars = table("business_calendars",
    Column("name", String(120), nullable=False),
    Column("name_key", String(160), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("weekend", JSON, nullable=False),
    Column("holidays", JSON, nullable=False),
    Column("created", String(40), nullable=False),
    UniqueConstraint("name_key", "revision"))

def now():
    return datetime.now(timezone.utc).isoformat()

def configure(url=None):
    engine = create_engine(url or os.getenv("DATABASE_URL", "sqlite:///contracts.sqlite"))
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine

@contextmanager
def transaction(engine):
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.begin()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

