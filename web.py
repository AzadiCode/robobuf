"""Flask با مسیرهای async: همه‌ی Handlerها و Worker روی یک حلقه‌ی رویداد پس‌زمینه اجرا می‌شوند."""
import asyncio, inspect, json, os, re, threading
import flask

class HTTPException(Exception):
    def __init__(self, status_code, detail=""):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail

def JSONResponse(content=None, status_code=200):
    return flask.Response(json.dumps(content, ensure_ascii=False), status_code, mimetype="application/json")

def HTMLResponse(content, status_code=200):
    return flask.Response(content, status_code, mimetype="text/html")

def FileResponse(path, headers=None):
    response = flask.send_file(path)
    response.headers.update(headers or {})
    return response

async def run_in_threadpool(fn, *args, **kw):
    return await asyncio.to_thread(fn, *args, **kw)

class Request:
    def __init__(self):
        r = flask.request
        self.headers, self.query_params, self._raw = r.headers, r.args, r.get_data()
    async def body(self): return self._raw
    async def json(self): return json.loads(self._raw)

class App:
    def __init__(self, lifespan=None, **_):
        self.flask = flask.Flask(__name__, static_folder=None)
        self.flask.config["MAX_CONTENT_LENGTH"] = 2_000_000
        self.lifespan, self.pid, self.context, self.lock = lifespan, None, None, threading.Lock()
        self.flask.before_request(self.start)
        self.exception_handler(HTTPException)(self._http_error)

    async def _http_error(self, _request, exc):
        return JSONResponse({"detail": exc.detail}, exc.status_code)

    def start(self):
        with self.lock:  # بعد از fork هر پروسه حلقه و Worker خودش را می‌سازد
            if self.pid == os.getpid():
                return
            self.loop = asyncio.new_event_loop()
            threading.Thread(target=self.loop.run_forever, daemon=True).start()
            if self.lifespan:
                self.context = self.lifespan(self)
                self.run(self.context.__aenter__())
            self.pid = os.getpid()

    def stop(self):
        if self.pid == os.getpid():
            if self.context:
                self.run(self.context.__aexit__(None, None, None))
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.pid = self.context = None

    def run(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout=110)

    def __call__(self, environ, start_response):
        return self.flask(environ, start_response)

    def exception_handler(self, kind):
        def register(handler):
            def handle(exc):
                return self.run(handler(None, exc))
            self.flask.register_error_handler(kind, handle)
            return handler
        return register

    def add_middleware(self, _cls, **_):
        @self.flask.after_request
        def cors(response):
            response.headers.update({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*",
                                     "Access-Control-Allow-Methods": "*"})
            return response

    def _route(self, method, path):
        def register(fn):
            params = inspect.signature(fn).parameters
            def view(**path_args):
                kwargs = {}
                for name, p in params.items():
                    if name == "request":
                        kwargs[name] = Request()
                        continue
                    value = path_args.get(name, flask.request.args.get(name))
                    if value is None:
                        continue
                    if p.annotation in (int, "int"):
                        try:
                            value = int(value)
                        except ValueError:
                            raise HTTPException(422, f"مقدار {name} باید عدد باشد")
                    kwargs[name] = value
                async def call():
                    # context درخواست Flask همراه coroutine منتقل نمی‌شود
                    with ctx:
                        return await fn(**kwargs)
                ctx = flask.current_app.test_request_context(flask.request.full_path)
                result = self.run(call())
                return JSONResponse(result) if isinstance(result, (dict, list)) else result
            rule = re.sub(r"\{(\w+)(:path)?\}", lambda m: f"<path:{m[1]}>" if m[2] else f"<{m[1]}>", path)
            self.flask.add_url_rule(rule, f"{method} {path}", view, methods=[method])
            return fn
        return register

    def get(self, path, **_): return self._route("GET", path)
    def post(self, path, **_): return self._route("POST", path)
    def put(self, path, **_): return self._route("PUT", path)
    def delete(self, path, **_): return self._route("DELETE", path)

class TestClient:
    """کلاینت تست با همان رابطی که test_all.py استفاده می‌کند."""
    __test__ = False
    def __init__(self, app): self.app, self.c = app, app.flask.test_client()
    def __enter__(self): self.app.start(); return self
    def __exit__(self, *a): self.app.stop()
    def _send(self, method, url, headers=None, json=None, params=None, data=None, content=None):
        r = self.c.open(url, method=method, headers=headers, json=json, query_string=params, data=data or content)
        body = r.get_data(as_text=True)
        return type("R", (), {"status_code": r.status_code, "text": body, "headers": r.headers,
                              "json": lambda _: __import__("json").loads(body)})()
    def get(self, url, **k): return self._send("GET", url, **k)
    def post(self, url, **k): return self._send("POST", url, **k)
    def put(self, url, **k): return self._send("PUT", url, **k)
    def delete(self, url, **k): return self._send("DELETE", url, **k)
