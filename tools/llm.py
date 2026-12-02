"""LLM backends. Real: llama.cpp (llama-cpp-python) running a GGUF model on the CPU of the GitHub runner, with
JSON-schema constrained decoding (output is guaranteed to be valid JSON of the given shape). Mock: for tests."""
import json, os


class LlamaBackend:
    def __init__(self, model_path, n_ctx=8192, seed=0, threads=None):
        from llama_cpp import Llama                       # imported late: only exists on the runner
        self.llm = Llama(model_path=model_path, n_ctx=n_ctx, n_threads=threads or os.cpu_count(), seed=seed, verbose=False)

    def complete_json(self, system, user, schema, temperature=0.7, max_tokens=2500):
        r = self.llm.create_chat_completion(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object", "schema": schema}, temperature=temperature, top_p=0.95, max_tokens=max_tokens)
        return json.loads(r["choices"][0]["message"]["content"])


class MockBackend:
    """replies = list of dicts (or callables(system,user,schema)->dict), consumed in order; last one repeats."""
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete_json(self, system, user, schema, temperature=0.7, max_tokens=2500):
        self.calls.append({"system": system, "user": user})
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        r = r(system, user, schema) if callable(r) else r
        if isinstance(r, Exception):
            raise r
        return r


def find_model(root, pattern="*q4_k_m*.gguf"):
    from pathlib import Path
    files = sorted(Path(root).rglob(pattern))
    return str(files[0]) if files else None             # first shard is enough for split GGUF files
