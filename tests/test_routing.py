from docai.lab.study import designs
from docai.route.gate import Gate, calibrate
from docai.world.sim import DAY, Pool, arrivals, run


def test_clerks_only_work_office_hours():
    p = Pool(1, (8, 18))
    start, end = p.book(DAY + 17.9 * 3600, 600)
    assert start == 2 * DAY + 8 * 3600 and end == start + 600


def test_gate_calibration_respects_target(pool):
    for i, d in enumerate(pool):
        d["p_edge"] = 0.4 + (i % 7) / 10
    g, stats = calibrate(pool, {"cls": [0.5, 0.9], "ocr": [0, 50]}, 0.01, min_accept=5)
    assert isinstance(g, Gate) and stats["silent"] <= 0.01


def _small_world(W):
    W = dict(W, days=3)
    W["clients"] = [dict(c, docs_per_day=40) for c in W["clients"]]
    return W


def test_platform_never_sends_restricted_documents_to_the_cloud(W, T, L, pool):
    Ws = _small_world(W)
    arr = arrivals(Ws, "dev", 1, pool)
    out = run(Ws, T, L, "dev", 1, pool, arr, Gate(0.5, 30), designs(L)["platform"])
    assert out["residency_violations"] == 0 and out["restricted_docs"] > 0


def test_ignoring_residency_during_an_outage_leaks(W, T, L, pool):
    Ws = _small_world(W)
    Ws["shocks"] = {"dev": [{"kind": "outage", "target": "onprem_gpu", "start": 0, "days": 3}]}
    arr = arrivals(Ws, "dev", 1, pool)
    d = dict(designs(L)["platform"], gate=False, residency=False)
    assert run(Ws, T, L, "dev", 1, pool, arr, Gate(0.5, 30), d)["residency_violations"] > 0


def test_manual_design_keys_everything(W, T, L, pool):
    Ws = _small_world(W)
    arr = arrivals(Ws, "dev", 1, pool)
    out = run(Ws, T, L, "dev", 1, pool, arr, Gate(0.5, 30), designs(L)["manual"])
    assert out["keyed_share"] == 1.0 and out["straight_through"] == 0.0
