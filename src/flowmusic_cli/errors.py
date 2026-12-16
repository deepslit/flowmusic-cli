from dataclasses import asdict, dataclass
from typing import Any, Literal

Charge = Literal["no", "maybe", "yes"]


@dataclass
class Problem(Exception):
    code: str
    detail: str
    route: str = ""
    charged: Charge = "maybe"
    retryable: bool = False
    next_action: str = "reconcile"
    remediation_hint: str = "Check operation status before resubmitting."
    status: int | None = None
    operation: str | None = None
    retry_after_seconds: int | None = None

    def free(self) -> "Problem":
        self.charged = "no"
        self.retryable = self.code in {"network", "busy"} or self.status in {429, 502, 503, 504}
        self.next_action = (
            "login"
            if self.code == "auth" or self.status == 401
            else "retry_later"
            if self.retryable
            else "check_input"
        )
        self.remediation_hint = self.detail
        return self

    def result(self) -> dict[str, Any]:
        return {"ok": False, "error": asdict(self)}

    @property
    def exit_code(self) -> int:
        if self.charged != "no":
            return 5
        if self.next_action == "login":
            return 3
        return 4 if self.route or self.retryable else 2


def invalid(message: str) -> Problem:
    return Problem("invalid", message).free()
