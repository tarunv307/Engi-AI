"""Safely migrate EngiAI 3.0 data from local SQLite backup to Supabase PostgreSQL."""
import os
import sys
from sqlalchemy import Integer, MetaData, create_engine, text
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app.core.config import get_settings
from app.core.database import Base
import app.models  # noqa: F401


def migrate(source_url: str, target_url: str):
    if target_url.startswith("postgres://"):
        target_url = target_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if target_url.startswith("sqlite"):
        raise RuntimeError("Target DATABASE_URL must be PostgreSQL/Supabase, not SQLite.")

    src_engine = create_engine(source_url, connect_args={"check_same_thread": False})
    dst_engine = create_engine(target_url, connect_args={"connect_timeout": 10}, pool_pre_ping=True)

    src_meta = MetaData()
    src_meta.reflect(bind=src_engine)

    SrcSession = sessionmaker(bind=src_engine)
    DstSession = sessionmaker(bind=dst_engine)

    skipped_vendor_ids = set()
    if "vendors" in src_meta.tables:
        with SrcSession() as s:
            v_tbl = src_meta.tables["vendors"]
            for row in s.execute(v_tbl.select()).mappings().all():
                if str(row.get("name", "")).strip().lower() == "vendor offer":
                    skipped_vendor_ids.add(row["id"])

    summary = []
    with SrcSession() as src, DstSession() as dst:
        for table in Base.metadata.sorted_tables:
            if table.name not in src_meta.tables:
                continue
            src_tbl = src_meta.tables[table.name]
            rows = src.execute(src_tbl.select()).mappings().all()
            existing_count = dst.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar() or 0
            if existing_count > 0:
                summary.append((table.name, len(rows), existing_count, "skipped_non_empty"))
                continue

            target_cols = {c.name for c in table.columns}
            payload = []
            for r in rows:
                row_dict = {k: v for k, v in dict(r).items() if k in target_cols}
                if table.name == "vendors" and row_dict.get("id") in skipped_vendor_ids:
                    continue
                if "vendor_id" in row_dict and row_dict["vendor_id"] in skipped_vendor_ids:
                    if table.name == "documents":
                        row_dict["vendor_id"] = None
                    else:
                        continue
                payload.append(row_dict)

            if payload:
                dst.execute(table.insert(), payload)
                dst.commit()
            dest_count = dst.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar() or 0
            summary.append((table.name, len(rows), dest_count, "migrated"))

        if dst_engine.dialect.name == "postgresql":
            for table in Base.metadata.sorted_tables:
                if "id" in table.c and isinstance(table.c["id"].type, Integer):
                    dst.execute(
                        text(
                            f"SELECT setval(pg_get_serial_sequence('\"{table.name}\"', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM \"{table.name}\"), 1), true);"
                        )
                    )
            dst.commit()

    print(f"Skipped placeholder vendor IDs: {sorted(skipped_vendor_ids)}")
    for tname, src_c, dst_c, status in summary:
        if src_c or dst_c:
            print(f"  {tname:25s} src={src_c:4d} dst={dst_c:4d} ({status})")


if __name__ == "__main__":
    settings = get_settings()
    sqlite_arg = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(__file__)), "engiai3.db.bak")
    db_url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    migrate(f"sqlite:///{os.path.abspath(sqlite_arg)}", db_url)
