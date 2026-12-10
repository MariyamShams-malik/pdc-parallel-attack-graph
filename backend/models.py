from datetime import datetime, timezone
from sqlalchemy import BigInteger, Column, DateTime, Float, Integer, String, Text
from .database import Base


class TelemetryRun(Base):
    __tablename__ = "telemetry_runs"

    id = Column(Integer, primary_key=True, index=True)
    dataset = Column(String(64), index=True, nullable=False)
    operation = Column(String(64), nullable=False)
    mode = Column(String(16), nullable=False)
    threads = Column(Integer, nullable=False, default=1)
    num_nodes = Column(Integer, nullable=False)
    num_edges = Column(BigInteger, nullable=False)
    queries = Column(Integer, nullable=False, default=1)
    elapsed_ms = Column(Float, nullable=False)
    baseline_ms = Column(Float, nullable=True)
    speedup = Column(Float, nullable=True)
    efficiency_pct = Column(Float, nullable=True)
    summary_text = Column(String(256), nullable=False)
    path_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
