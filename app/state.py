"""进程内单例：运行态 + 队列。API 层只拿这两个对象。"""

from .queueing import Queue
from .runtime import Runtime

RUNTIME = Runtime()
QUEUE = Queue()
