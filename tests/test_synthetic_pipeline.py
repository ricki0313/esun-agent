"""Synthetic cases only. Run with python -B -m pytest -p no:cacheprovider."""
from decimal import Decimal as D
import pandas as pd
from src.rebalancer import build_orders
from src.execution_estimate import estimate_cash_amounts
from src.agent.portfolio.common import sector_weights
from src.agent.schemas import EvidenceItem
from src.benchmark_security import normalize_benchmark_security_id
from src.factors import calculate_factors
from src.active_share import calculate_active_share

def test_synthetic_account():
    data = pd.DataFrame({"ticker":["SYN_A","SYN_B"],"weight":[0.1,0.2]})
    orders = build_orders(data, {"SYN_A":1000,"SYN_C":2000}, 1000000,
                          {"SYN_A":100,"SYN_B":50,"SYN_C":20})
    assert list(zip(orders.ticker,orders.side,orders.shares)) == [
        ("SYN_B","BUY",4000),("SYN_C","SELL",2000)]
    ledger = estimate_cash_amounts(D(200000),D(40000),D(300000),D(1000000))
    assert ledger["estimated_cash"] == D(139538)
    assert sector_weights({"X":.08,"Y":.05},{"X":"blue","Y":"blue"}) == {"blue":D(".13")}

def test_no_trade():
    codes = [f"X{i}" for i in range(20)]
    selection = pd.DataFrame({"ticker":codes,"weight":[.04]*20})
    assert build_orders(selection, dict.fromkeys(codes,1000), 1000000,dict.fromkeys(codes,40)).empty
    assert calculate_active_share({"X1":1.0},{"X2":1.0}) == 1.0

def test_synthetic_observations():
    frame = pd.DataFrame({"ticker":["SYN"]*61, "date":pd.bdate_range("2001-01-01",periods=61),"close":list(range(60,121))})
    assert calculate_factors(frame).iloc[0].momentum_60d == 1
    assert normalize_benchmark_security_id("US:FAKE.X") == "US:FAKE.X"
    record = EvidenceItem(evidence_id="synthetic",source_type="example",source_name="generated",
        source_ref=None,observed_at=None,published_at=None,collected_at="2001-06-01T00:00:00Z",
        summary="Synthetic series",metric="test",value=1.0,unit=None)
    assert record.evidence_id == "synthetic"
