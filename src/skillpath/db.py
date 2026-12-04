from sqlite3 import Connection

from sqlalchemy import Engine, event
from sqlmodel import SQLModel, create_engine


def create_db_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection: Connection, _record: object) -> None:
        # SQLite ignores foreign keys unless each connection asks for them.
        connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    return engine
