from __future__ import annotations
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class TradeRecord:
    session: str
    side: str
    entry: float
    stop: float
    target: float
    exit_price: float | None = None
    quantity: float = 0.0
    net_pnl: float = 0.0
    exit_reason: str = ""


@dataclass
class SessionState:
    session_date: str
    equity: float
    trades: list[TradeRecord] = field(default_factory=list)
    trades_today: int = 0


class SessionTracker:
    """Persiste el estado de una sesión de trading para un agente (paper o live).

    Solo guarda en disco; no envía órdenes. Útil para recuperar el estado tras
    un reinicio sin recomputar desde cero.
    """

    def __init__(self, state_path: str):
        self.path = Path(state_path)

    def load(self) -> SessionState | None:
        if not self.path.exists():
            return None
        data = json.loads(self.path.read_text(encoding="utf-8"))
        trades = [TradeRecord(**t) for t in data.get("trades", [])]
        return SessionState(
            session_date=data["session_date"],
            equity=data["equity"],
            trades=trades,
            trades_today=data.get("trades_today", len(trades)),
        )

    def save(self, state: SessionState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "session_date": state.session_date,
            "equity": state.equity,
            "trades_today": state.trades_today,
            "trades": [asdict(t) for t in state.trades],
        }
        # Atomic write: write to a temp file in the same directory, then rename.
        # Prevents corrupting the state file if the process dies mid-write.
        tmp_fd, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(payload, indent=2))
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
            raise

    def add_trade(self, state: SessionState, trade: TradeRecord) -> SessionState:
        state.trades.append(trade)
        state.trades_today = len(state.trades)
        self.save(state)
        return state
