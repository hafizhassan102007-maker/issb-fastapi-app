from sqlmodel import SQLModel, Session, create_engine # type: ignore[reportMissingImports]


# 1. Define the Database URL
# For SQLite, it's 'sqlite:///./filename.db'
sqlite_file_name = "userdatabase.db"
sqlite_url = f"sqlite:///./{sqlite_file_name}"

# 2. Create the Engine
# 'check_same_thread' is ONLY needed for SQLite
engine = create_engine(
  sqlite_url, connect_args={"check_same_thread": False}
)

def _ensure_user_columns():
  with engine.begin() as conn:
    row = conn.exec_driver_sql("PRAGMA table_info('user')").fetchall()
    existing = {column[1] for column in row}
    if 'premium_access' not in existing:
      conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN premium_access BOOLEAN DEFAULT 0')
    if 'premium_activated_at' not in existing:
      conn.exec_driver_sql('ALTER TABLE "user" ADD COLUMN premium_activated_at DATETIME')
def create_db_and_tables():
  SQLModel.metadata.create_all(bind=engine)
  _ensure_user_columns()

def get_session():
  with Session(engine) as session:
    yield session

