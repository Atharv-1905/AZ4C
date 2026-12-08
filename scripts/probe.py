import time
from llm import chat

t = time.time()
try:
    chat([{"role": "user", "content": "hi"}], timeout=5)
except Exception as e:
    print(type(e).__name__, e)
print(f"one failed call took {time.time() - t:.2f}s")