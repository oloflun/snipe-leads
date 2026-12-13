"""scripts/railway_kostnad.py: omräkningen från Railways mätvärden till USD."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import railway_kostnad as rk  # noqa: E402


def test_en_gb_ram_i_en_manad_kostar_tio_dollar():
    usage = [{"measurement": "MEMORY_USAGE_GB", "value": 1.0 * rk.MINUTER_PER_MANAD,
              "tags": {"environmentId": "e1", "serviceId": "s1"}}]
    rad = rk.kostnader(usage, {"e1": "main"}, {"s1": "Postgres"})[("main", "Postgres")]
    assert round(rad["usd"]["MEMORY_USAGE_GB"], 6) == 10.0


def test_matt_summeras_per_miljo_och_tjanst_och_okanda_id_behalls():
    usage = [
        {"measurement": "CPU_USAGE", "value": rk.MINUTER_PER_MANAD / 2, "tags": {"environmentId": "e1", "serviceId": "s1"}},
        {"measurement": "CPU_USAGE", "value": rk.MINUTER_PER_MANAD / 2, "tags": {"environmentId": "e1", "serviceId": "s1"}},
        {"measurement": "NETWORK_TX_GB", "value": 10, "tags": {"environmentId": "e2", "serviceId": "okand"}},
    ]
    tabell = rk.kostnader(usage, {"e1": "main", "e2": "development"}, {"s1": "api"})
    assert round(tabell[("main", "api")]["usd"]["CPU_USAGE"], 6) == 20.0
    assert round(tabell[("development", "okand")]["usd"]["NETWORK_TX_GB"], 6) == 0.5
