"""把仓库根塞进 sys.path，让测试能直接 `import app.*`。

pytest 的默认 import 模式只会把 tests/unit 自己加进 sys.path，
而 app 包在仓库根下，所以要手动补一层。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))