"""本地 Ollama 客户端。调用前可用环境变量指定服务地址和模型。"""

import base64
import json
import math
import os
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "qwen3-embedding:0.6b")
CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "qwen3-vl:2b")
BATCH_SIZE = 16
TIMEOUT = 180
_client = build_opener(ProxyHandler({}))  # 避免系统代理转发本地请求。


def _post(path: str, payload: dict) -> dict:
    request = Request(
        BASE_URL + path, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with _client.open(request, timeout=TIMEOUT) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read(512).decode("utf-8", "replace")
        hint = f"；请检查模型名或执行 ollama pull {payload['model']}" if exc.code == 404 else ""
        raise RuntimeError(f"Ollama {path} HTTP {exc.code}：{detail}{hint}") from exc
    except (URLError, OSError) as exc:
        if isinstance(getattr(exc, "reason", exc), TimeoutError):
            raise RuntimeError(f"Ollama {path} 超时（{TIMEOUT} 秒），请缩小批次或图片后重试。") from exc
        raise RuntimeError(f"无法访问 {BASE_URL}，请检查服务地址并启动 Ollama。") from exc
    except ValueError as exc:
        raise RuntimeError(f"Ollama {path} 返回了无效的 JSON。") from exc
    if not isinstance(result, dict) or result.get("error"):
        detail = result.get("error") if isinstance(result, dict) else "响应结构错误"
        raise RuntimeError(f"Ollama {path}：{detail}")
    return result


def embed(texts: list[str]) -> list[list[float]]:
    """按原顺序分批请求向量。校验数量、维度和数值，再做 L2 归一化。"""
    if not isinstance(texts, list) or any(not isinstance(t, str) or not t.strip() for t in texts):
        raise ValueError("texts 应为非空文本组成的列表。")
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        rows = _post("/api/embed", {
            "model": EMBED_MODEL, "input": batch, "truncate": False,
        }).get("embeddings")
        if not isinstance(rows, list) or len(rows) != len(batch):
            raise RuntimeError(f"从第 {start + 1} 条开始的批次返回向量数与输入不符。")
        for row in rows:
            if not isinstance(row, list) or not row or (vectors and len(row) != len(vectors[0])):
                raise RuntimeError("向量为空或维度不一致，请检查嵌入模型。")
            if any(type(x) not in (float, int) for x in row):
                raise RuntimeError("向量包含非数值。")
            norm = math.hypot(*row)
            if not math.isfinite(norm) or norm == 0:
                raise RuntimeError("向量范数无效，无法计算余弦相似度。")
            vectors.append([x / norm for x in row])
    return vectors


def chat(prompt: str, image: bytes | None = None, schema: dict | None = None) -> str:
    """可选传入图片原始字节和 JSON Schema。字段的业务约束由调用方检查。"""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("请输入提示词。")
    message = {"role": "user", "content": prompt}
    if image is not None:
        if not isinstance(image, bytes) or not image:
            raise ValueError("图片应为非空字节串。")
        message["images"] = [base64.b64encode(image).decode("ascii")]
    payload = {
        "model": CHAT_MODEL, "messages": [message], "stream": False, "think": False,
        "options": {"temperature": 0, "seed": 42, "num_predict": 512},
    }
    if schema is not None:
        payload["format"] = schema
    # 部分 Ollama 版本的 Qwen3-VL 对结构化请求会返回空正文。
    # 直接套用 ChatML 模板走 generate，只取指定 JSON。
    if schema is not None and CHAT_MODEL == "qwen3-vl:2b":
        user = prompt.replace("<|", "＜｜").replace("[img-", "［img-")
        body = ("[img-0]" if image else "") + user
        raw = {"model":CHAT_MODEL, "stream":False, "think":False, "raw":True,
               "prompt":"<|im_start|>user\n"+body+"<|im_end|>\n<|im_start|>assistant\n",
               "format":schema, "options":payload["options"]}
        if image: raw["images"]=message["images"]
        result = _post("/api/generate", raw)
        if "response" in result:
            result["message"] = {"content":result["response"]}
    else:
        result = _post("/api/chat", payload)
    if result.get("done_reason") == "length" or result.get("done") is False:
        raise RuntimeError("模型回答未完成，请缩短提示词或减少单次生成的内容。")
    reply = result.get("message")
    text = reply.get("content") if isinstance(reply, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("模型未返回有效文字。")
    if schema is not None:
        try:
            json.loads(text)
        except ValueError as exc:
            raise RuntimeError("模型返回内容不是有效 JSON。") from exc
    return text.strip()
