"""一条诊断：预览与提交共用，前端按 level 上色、按 fix 做一键修正。"""

import dataclasses, typing


@dataclasses.dataclass(frozen=False)
class Diagnosis:
    level: str            # error | warn
    code: str
    note: str
    fix: dict[str, typing.Any] = dataclasses.field(default_factory=dict)

    def as_dict(self) -> dict[str, typing.Any]:
        plain = {"level": self.level, "code": self.code, "message": self.note}
        if self.fix:
            plain["fix"] = self.fix
        return plain


def errors(items: list[Diagnosis]) -> list[Diagnosis]:
    return [d for d in items if d.level == "error"]


def warnings(items: list[Diagnosis]) -> list[Diagnosis]:
    return [d for d in items if d.level == "warn"]