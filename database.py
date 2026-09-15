import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient
from dotenv import load_dotenv
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList


load_dotenv(Path(__file__).resolve().parent / ".env")
MONGODB_URI = os.environ.get("MONGODB_URI")
MONGODB_DATABASE = os.environ.get("MONGODB_DATABASE", "issb")
if not MONGODB_URI:
  raise RuntimeError("MONGODB_URI must be set in .env before starting the app")

client = MongoClient(
  MONGODB_URI,
  serverSelectionTimeoutMS=5000,
  connectTimeoutMS=5000,
  socketTimeoutMS=30000,
)
database = client[MONGODB_DATABASE]


def _model_name(model: type) -> str:
  return model.__tablename__ if hasattr(model, "__tablename__") else model.__name__.lower()


def _field_name(expression: Any) -> str:
  return expression.key if hasattr(expression, "key") else str(expression)


def _condition(expression: Any) -> dict:
  if isinstance(expression, BooleanClauseList):
    return {"$and": [_condition(item) for item in expression.clauses]}
  if not isinstance(expression, BinaryExpression):
    raise TypeError(f"Unsupported MongoDB filter: {expression!r}")
  field_name = _field_name(expression.left)
  value = expression.right.value if hasattr(expression.right, "value") else expression.right
  operator = expression.operator.__name__
  if operator == "eq":
    return {field_name: value}
  if operator == "in_op":
    return {field_name: {"$in": list(value)}}
  if operator == "ne":
    return {field_name: {"$ne": value}}
  raise TypeError(f"Unsupported MongoDB operator: {operator}")


@dataclass
class MongoResult:
  documents: list[Any]
  scalar: Any = None

  def all(self):
    return self.documents

  def first(self):
    return self.documents[0] if self.documents else None

  def one(self):
    return self.scalar if self.scalar is not None else self.documents[0]


class MongoQuery:
  def __init__(self, model: type):
    self.model = model
    self.filters: list[Any] = []
    self.sorts: list[tuple[str, int]] = []
    self.max_results: int | None = None

  def where(self, expression: Any):
    self.filters.append(expression)
    return self

  def order_by(self, expression: Any):
    modifier = getattr(expression, "modifier", None)
    descending = modifier is not None and modifier.__name__ == "desc_op"
    element = expression.element if hasattr(expression, "element") else expression
    self.sorts.append((_field_name(element), DESCENDING if descending else ASCENDING))
    return self

  def limit(self, value: int):
    self.max_results = value
    return self


def select(model: type) -> MongoQuery:
  return MongoQuery(model)


class MongoSession:
  def __init__(self):
    self.pending: list[Any] = []
    self.deleted: list[Any] = []

  def __enter__(self):
    return self

  def __exit__(self, *_args):
    self.close()

  def exec(self, query: MongoQuery) -> MongoResult:
    collection = database[_model_name(query.model)]
    filters = {"$and": [_condition(item) for item in query.filters]} if query.filters else {}
    cursor = collection.find(filters)
    if query.sorts:
      cursor = cursor.sort(query.sorts)
    if query.max_results is not None:
      cursor = cursor.limit(query.max_results)
    return MongoResult([self._from_document(query.model, document) for document in cursor])

  def add(self, entity: Any):
    self.pending.append(entity)

  def get(self, model: type, entity_id: Any):
    document = database[_model_name(model)].find_one({"id": entity_id})
    return self._from_document(model, document) if document else None

  def delete(self, entity: Any):
    self.deleted.append(entity)

  def commit(self):
    for entity in self.pending:
      collection = database[_model_name(type(entity))]
      if getattr(entity, "id", None) is None:
        latest = collection.find_one(sort=[("id", DESCENDING)])
        entity.id = (latest.get("id", 0) if latest else 0) + 1
      collection.replace_one({"id": entity.id}, entity.model_dump(), upsert=True)
    for entity in self.deleted:
      database[_model_name(type(entity))].delete_one({"id": entity.id})
    self.pending.clear()
    self.deleted.clear()

  def refresh(self, entity: Any):
    refreshed = self.get(type(entity), entity.id)
    if refreshed:
      for name in refreshed.model_fields:
        setattr(entity, name, getattr(refreshed, name))

  def close(self):
    self.pending.clear()
    self.deleted.clear()

  @staticmethod
  def _from_document(model: type, document: dict | None):
    if not document:
      return None
    document = dict(document)
    document.pop("_id", None)
    return model.model_validate(document)


def create_db_and_tables():
  client.admin.command("ping")


def get_session():
  with MongoSession() as session:
    yield session

