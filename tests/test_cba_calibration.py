from CBA.backtest import fit_platt, _apply, _metrics

def test_platt_calibration_reduces_overconfidence():
    raw = [0.95,0.90,0.85,0.80,0.75,0.25,0.20,0.15,0.10,0.05]*20
    labels = [1,0,1,0,1,0,1,0,1,0]*20
    cal = fit_platt(raw, labels)
    assert cal["slope"] > 0
    assert 0 < _apply(0.8, cal) < 1
    assert _metrics([_apply(p,cal) for p in raw],labels)["log_loss"] < _metrics(raw,labels)["log_loss"]
