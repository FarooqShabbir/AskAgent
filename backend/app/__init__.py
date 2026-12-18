"""AskAgent backend package.

faiss and torch each bundle an OpenMP runtime; on macOS, running both multi-threaded
in one process segfaults. One OpenMP thread avoids it (the corpus is small).
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
