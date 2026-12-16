"""底座量化推断：底座自己带的量化方式不能乱改，预量化 INT4 的必须配 w4a8/w4a4。

放在独立模块里，是为了让「页面参数转换」和「命令拼装」用同一份判定，
避免在底座还是 auto 的时候先猜一次、解析出真底座后又没跟着改。
"""

TOKENS = (("w4a8", "w4a8"), ("w4a4", "w4a4"), ("w6a8", "w6a8"),
          ("nvfp4", "nvfp4"), ("int4", "w4a8"), ("int8", "int8"))


def for_checkpoint(name: str) -> tuple[str, bool]:
    """按底座文件名推 (量化档, 是否需要把 int4 当成 w4a8)。认不出回 ("", False)。"""
    low = str(name or "").lower()
    if not low:
        return "", False
    for token, quant in TOKENS:
        if token in low:
            return quant, token == "int4"
    return "", False