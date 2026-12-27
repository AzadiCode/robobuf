"""لایه‌ی MongoDB برای مدل‌ها: Column، کوئری و Session (بدون SQL)."""
import copy, threading, uuid
from pymongo.errors import DuplicateKeyError as IntegrityError
import mongo

OPS = {"eq": lambda a, b: a == b, "ne": lambda a, b: a != b, "in": lambda a, b: a in b,
       "lt": lambda a, b: a is not None and a < b, "le": lambda a, b: a is not None and a <= b,
       "gt": lambda a, b: a is not None and a > b, "ge": lambda a, b: a is not None and a >= b}
String = Text = Integer = Boolean = Float = JSON = lambda *a, **k: None

def DateTime(*a, **k): return None
def ForeignKey(*a, **k): return None
def Index(*a, **k): return None

class UniqueConstraint:
    def __init__(self, *names, **k): self.names = names

class Column:
    def __init__(self, *a, primary_key=False, default=None, unique=False, **k):
        self.pk, self.default, self.unique = primary_key, default, unique
    def __set_name__(self, owner, name): self.name = name
    def __get__(self, obj, owner): return self if obj is None else None
    def __eq__(self, v): return (self.name, "eq", v)
    def __ne__(self, v): return (self.name, "ne", v)
    def __lt__(self, v): return (self.name, "lt", v)
    def __le__(self, v): return (self.name, "le", v)
    def __gt__(self, v): return (self.name, "gt", v)
    def __ge__(self, v): return (self.name, "ge", v)
    def in_(self, v): return (self.name, "in", list(v))
    def is_(self, v): return (self.name, "eq", v)
    def desc(self): return (self.name, True)
    def asc(self): return (self.name, False)
    def __add__(self, n): return Add(self.name, n)
    __hash__ = object.__hash__

class Add:
    def __init__(self, name, n): self.name, self.n = name, n

class DeclarativeBase:
    models = []
    def __init_subclass__(cls, **k):
        super().__init_subclass__(**k)
        if "__tablename__" in cls.__dict__:
            cls.cols = {n: c for n, c in cls.__dict__.items() if isinstance(c, Column)}
            cls.pk = next(n for n, c in cls.cols.items() if c.pk)
            DeclarativeBase.models.append(cls)
    def __init__(self, **values):
        for n, c in self.cols.items():
            d = c.default
            self.__dict__[n] = values[n] if n in values else (d() if callable(d) else copy.copy(d))

def coll(cls): return getattr(mongo.get(), cls.__tablename__)

def doc(obj):
    d = {n: copy.deepcopy(obj.__dict__.get(n)) for n in obj.cols}
    d["_id"] = d[obj.pk]
    return d

def create_indexes():
    for cls in DeclarativeBase.models:
        uniques = [[n] for n, c in cls.cols.items() if c.unique]
        uniques += [list(u.names) for u in getattr(cls, "__table_args__", ()) if isinstance(u, UniqueConstraint)]
        for names in uniques:
            coll(cls).create_index([(n, 1) for n in names], unique=True)

class Query:
    def __init__(self, session, cls):
        self.s, self.cls, self.conds, self.order, self.skip, self.top = session, cls, [], [], 0, None
    def filter(self, *c): self.conds += c; return self
    def order_by(self, *o):
        self.order += [(x.name, False) if isinstance(x, Column) else x for x in o]; return self
    def offset(self, n): self.skip = n; return self
    def limit(self, n): self.top = n; return self
    def _key(self, n): return "_id" if n == self.cls.pk else n
    def _equal(self): return {self._key(n): v for n, op, v in self.conds if op == "eq"}
    def _docs(self):
        self.s.flush()
        rows = [d for d in coll(self.cls).find(self._equal())
                if all(OPS[op](d.get(n), v) for n, op, v in self.conds)]
        for name, reverse in reversed(self.order):
            rows.sort(key=lambda d: (d.get(name) is not None, d.get(name)), reverse=reverse)
        return rows[self.skip:][:self.top]
    def all(self): return [self.s.track(self.cls, d) for d in self._docs()]
    def first(self):
        rows = self._docs()
        return self.s.track(self.cls, rows[0]) if rows else None
    def count(self): return len(self._docs())
    def delete(self, **k):
        rows = self._docs()
        for d in rows:
            coll(self.cls).delete_one({"_id": d["_id"]})
            self.s.seen.pop((self.cls, d["_id"]), None)
        return len(rows)
    def update(self, values, **k):
        done = 0
        for d in self._docs():
            changes = {}
            for key, value in values.items():
                name = key if isinstance(key, str) else key.name
                changes[name] = (d.get(value.name) or 0) + value.n if isinstance(value, Add) else value
            # شرط‌های برابری دوباره در همان عملیات اتمیک بررسی می‌شوند (برداشتن Job)
            done += coll(self.cls).find_one_and_update({**self._equal(), "_id": d["_id"]}, {"$set": changes}) is not None
        return done

class SessionObject:
    def __init__(self): self.new, self.gone, self.seen = [], [], {}
    def track(self, cls, d):
        key = (cls, d["_id"])
        obj, old = self.seen.get(key, (None, None))
        if obj is None:
            obj = cls.__new__(cls)
        elif doc(obj) != old:
            return obj
        for n, c in cls.cols.items():
            obj.__dict__[n] = copy.deepcopy(d.get(n))
        self.seen[key] = (obj, doc(obj))
        return obj
    def query(self, cls): return Query(self, cls)
    def get(self, cls, pk):
        self.flush()
        d = coll(cls).find_one({"_id": pk})
        return self.track(cls, d) if d else None
    def add(self, obj): self.new.append(obj)
    def delete(self, obj): self.gone.append(obj)
    def flush(self):
        while self.new:
            obj = self.new.pop(0)
            if obj.__dict__.get(obj.pk) is None:
                obj.__dict__[obj.pk] = uuid.uuid4().hex
            coll(type(obj)).insert_one(doc(obj))
            self.seen[(type(obj), obj.__dict__[obj.pk])] = (obj, doc(obj))
        for key, (obj, old) in list(self.seen.items()):
            now = doc(obj)
            if now != old:
                changes = {n: v for n, v in now.items() if n != "_id" and v != old.get(n)}
                coll(key[0]).update_one({"_id": key[1]}, {"$set": changes})
                self.seen[key] = (obj, now)
        while self.gone:
            obj = self.gone.pop()
            coll(type(obj)).delete_one({"_id": obj.__dict__[obj.pk]})
            self.seen.pop((type(obj), obj.__dict__[obj.pk]), None)
    commit = flush
    def rollback(self): self.__init__()

class Scoped:
    local = threading.local()
    def __call__(self):
        if getattr(self.local, "s", None) is None:
            self.local.s = SessionObject()
        return self.local.s
    def remove(self): self.local.s = None
