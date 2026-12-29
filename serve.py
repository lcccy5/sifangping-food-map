"""运行 python serve.py 后打开 http://127.0.0.1:8787/ 。按 Ctrl+C 停止。"""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import sys
from threading import Lock
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
import main
from src.recommend import clean, expand, models, normal, query

ADDRESS = ("127.0.0.1", 8787)
HOSTS = {"127.0.0.1:8787", "localhost:8787"}
PAGES = {"/": "index.html", "/index.html": "index.html", "/verify.html": "verify.html"}
BUSY = Lock()


def validate(data):
    if not isinstance(data, dict) or set(data) != {"text", "budget", "heat"}:
        raise ValueError("请提供 text、budget 和 heat 三个字段。")
    text, budget, heat = data["text"], data["budget"], data["heat"]
    if not isinstance(text, str) or not 1 <= len(text) <= 200:
        raise ValueError("口味描述须为 1 至 200 个字符。")
    text = normal(text)
    if not text or len(text) > 200 or any(c in text for c in "<>\x00"):
        raise ValueError("请用 1 至 200 个字符描述口味，不要输入标签。")
    try:
        text.encode("utf-8")
    except UnicodeError:
        raise ValueError("口味描述含无效字符。") from None
    if type(budget) not in (int, float) or not 0 < budget <= 2000:
        raise ValueError("每人预算须大于 0 且不超过 2000 元。")
    if type(heat) is not int or heat not in range(4):
        raise ValueError("辣度须为 0 到 3 的整数。")
    return {"label": "自定义", "text": text, "budget": budget, "heat": heat}


def make_profile(p):
    # src.models 的 ProxyHandler({}) 禁用系统代理。网页服务另外限制模型在本机运行。
    url = urlsplit(models.BASE_URL)
    if url.scheme not in {"http", "https"} or url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("仅支持本地 Ollama，请检查 OLLAMA_BASE_URL。")
    shops, _ = clean(main.load("data/raw.json"))
    cache = main.load("results/cache.json")
    # 与 main.py 用相同的输入顺序核对缓存，防止门店换序后错配向量。
    ingredients = [shops, main.load("data/queries.json"), main.load("data/context.json")]
    encoded = json.dumps(ingredients, ensure_ascii=False, sort_keys=True).encode("utf-8")
    picture = (main.ROOT / "assets/scene.jpg").read_bytes()
    vectors = cache["shop_vectors"]
    if (cache["digest"] != hashlib.sha256(picture + (main.ROOT / 'assets/vision.jpg').read_bytes() + encoded).hexdigest()
            or cache["embed"] != models.EMBED_MODEL or not shops or len(vectors) != len(shops)
            or any(not math.isclose(math.hypot(*v), 1, abs_tol=1e-4) for v in vectors)):
        raise ValueError("数据或模型与缓存不一致，请运行 python main.py --refresh 后刷新页面。")
    text = p["text"]
    try:
        extra = expand(text)
    except RuntimeError:
        extra = {"kind":"不限","flavor":"","fallback":True}
    original, rewritten = models.embed([text, text if extra.get('fallback') else query(text, extra)])
    return main.profile(p, extra, original, rewritten, shops, vectors)


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        # 不记录请求文本、网址或客户端信息。
        pass

    def send_body(self, status, body, kind="application/json"):
        if kind == "application/json":
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def error(self, status, reason):
        self.send_body(status, {"error": reason})

    def send_error(self, code, message=None, explain=None):
        self.error(405 if code == 501 else code, "不支持的请求方法。" if code == 501 else "请求格式错误。")

    def local_request(self):
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        if len(hosts) != 1 or hosts[0] not in HOSTS or (origins and origins != ["http://" + hosts[0]]):
            self.error(403, "只允许从当前本机站点访问。")
            return False
        return True

    def do_GET(self):
        if not self.local_request():
            return
        if self.path not in PAGES:
            return self.error(404, "找不到该页面。")
        try:
            page = (main.ROOT / PAGES[self.path]).read_bytes()
        except OSError:
            return self.error(404, "页面文件尚未生成。")
        self.send_body(200, page, "text/html")

    def do_POST(self):
        if not self.local_request():
            return
        if self.path != "/query":
            return self.error(404, "找不到该接口。")
        if self.headers.get_content_type() != "application/json" or len(self.headers.get_all("Content-Type", [])) != 1:
            return self.error(415, "请提交 application/json。")
        lengths = self.headers.get_all("Content-Length", [])
        if "Transfer-Encoding" in self.headers or len(lengths) != 1 or not lengths[0].isdigit():
            return self.error(400, "请求体长度无效。")
        if len(lengths[0]) > 4 or not lengths[0].isascii() or int(lengths[0]) > 4096:
            return self.error(413, "请求体过长。")
        try:
            payload = json.loads(self.rfile.read(int(lengths[0])).decode("utf-8"))
        except (ValueError, RecursionError):
            return self.error(400, "请求体须为 UTF-8 编码的 JSON。")
        except TimeoutError:
            return self.error(408, "请求读取超时。")
        try:
            p = validate(payload)
        except ValueError as exc:
            return self.error(400, str(exc))
        if not BUSY.acquire(blocking=False):
            return self.error(429, "本地模型正处理另一条查询，请稍后再试。")
        try:
            result = make_profile(p)
        except RuntimeError:
            return self.error(503, "本地模型暂不可用，请确认 Ollama 已启动且两个模型已安装。")
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
            return self.error(500, "请检查本地模型、数据文件和向量缓存，必要时运行 python main.py --refresh。")
        finally:
            BUSY.release()
        self.send_body(200, result)


if __name__ == "__main__":
    try:
        with ThreadingHTTPServer(ADDRESS, Handler) as server:
            print("浏览器打开 http://127.0.0.1:8787/ ，按 Ctrl+C 停止服务。", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        raise SystemExit(f"无法启动本地服务，请检查 8787 端口。{exc}") from None
