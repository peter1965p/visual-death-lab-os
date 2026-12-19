import importlib.util
from pathlib import Path

W = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("zentrale_monitor", W / "zentrale/monitor.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def baum(wurzel: Path, dateien: dict):
    for name, inhalt in dateien.items():
        p = wurzel / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(inhalt)


def stat(pid: int, name: str, zeit: int, seiten: int) -> str:
    felder = ["S"] + ["0"] * 10 + [str(zeit), "0"] + ["0"] * 8 + [str(seiten), "0"]
    return f"{pid} ({name}) " + " ".join(felder)


def stand(wurzel: Path, arbeit: int, leer: int, netz: int, sektoren: int, zeit: int):
    baum(wurzel, {
        "proc/stat": f"cpu  0 0 0 0\ncpu0 {arbeit} 0 0 {leer} 0 0 0 0\n",
        "proc/net/dev": f"kopf\n  eth0: {netz} 0 0 0 0 0 0 0 {netz * 2} 0\n  br0: 999999 0 0 0 0 0 0 0 9 0\n",
        "proc/diskstats": f" 8 0 sda 1 0 {sektoren} 0 1 0 {sektoren * 2} 0\n 8 1 sda1 1 0 5 0 1 0 5 0\n",
        "proc/10/stat": stat(10, "clang", zeit, 100), "proc/11/stat": stat(11, "clang", zeit, 100),
    })


def test_raten_entstehen_aus_dem_unterschied(tmp_path):
    baum(tmp_path, {
        "sys/class/net/eth0/device/x": "", "sys/class/net/br0/x": "", "sys/block/sda/device/model": "Testplatte\n",
        "proc/meminfo": "MemTotal: 1000 kB\nMemAvailable: 250 kB\nCached: 100 kB\nSwapTotal: 10 kB\nSwapFree: 4 kB\n",
        "sys/class/hwmon/hwmon0/name": "k10temp\n", "sys/class/hwmon/hwmon0/temp1_input": "82250\n",
        "sys/class/hwmon/hwmon1/name": "nvme\n", "sys/class/hwmon/hwmon1/temp1_input": "41000\n",
        "sys/class/hwmon/hwmon1/temp1_crit": "84850\n",
        "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq": "3600000\n",
    })
    uhr = iter([100.0, 102.0])
    mon = m.Monitor(tmp_path, lambda: next(uhr))
    stand(tmp_path, 100, 100, 1000, 10, 50)
    mon.lesen()
    stand(tmp_path, 250, 150, 5096, 14, 90)
    w = mon.lesen()
    assert w["kerne"] == [{"last": 75, "ghz": 3.6}]
    assert w["netz"] == [{"name": "eth0", "rein": 2048, "raus": 4096}]
    assert w["platten"] == [{"name": "sda", "rein": 1024, "raus": 2048, "modell": "Testplatte"}]
    assert w["speicher"] == {"gesamt": 1024000, "belegt": 768000, "cache": 102400, "swap_gesamt": 10240, "swap": 6144}
    assert [(t["name"], t["grad"], t["grenze"]) for t in w["temperaturen"]] == [("Prozessor", 82, 95), ("NVMe", 41, 85)]
    assert w["prozesse"]["cpu"][0] == {"name": "clang", "anzahl": 2, "cpu": 40.0, "ram": w["prozesse"]["ram"][0]["ram"]}


def test_echtes_system_liefert_alles():
    w = m.Monitor().lesen()
    assert w["kerne"] and w["cpu"]["modell"] and w["speicher"]["gesamt"] > 0 and w["prozesse"]["ram"]
