"""A real multilingual encoder, reachable only via loopback in the disposable QA network."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from fastembed import TextEmbedding

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
encoder = TextEmbedding(model_name=MODEL, cache_dir="/models", threads=2)
next(iter(encoder.embed(["Ready."])))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/ready" else 404)
        self.end_headers()

    def do_POST(self):
        if self.path != "/v1/embeddings":
            return self.send_error(404)
        params = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert params["model"] == MODEL and 0 < len(params["input"]) <= 32
        results = [{"index":i, "embedding":v.tolist()} for i,v in enumerate(encoder.embed(params["input"]))]
        body = json.dumps({"data":results}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


HTTPServer(("127.0.0.1",8099),Handler).serve_forever()
