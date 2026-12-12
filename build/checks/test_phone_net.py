"""Tests for app/features/phone/net.py: the address put in the phone's QR code when a VPN or virtual adapters are on
(task #64). Run by build/checks/run.sh."""
import importlib.util
from pathlib import Path

# loaded on its own (the features package imports the whole app)
_spec = importlib.util.spec_from_file_location("net", Path(__file__).resolve().parents[2] / "app/features/phone/net.py")
net = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(net)


def i(addr, name, desc="", kind="", gateway=False, virtual=False, up=True):
    return dict(addr=addr, name=name, desc=desc, kind=kind, gateway=gateway, virtual=virtual, up=up)


WIFI = i("192.168.1.20", "Wi-Fi", "Intel(R) Wi-Fi 6E AX211 160MHz", "wifi", gateway=True)
ETH = i("192.168.1.21", "Ethernet", "Realtek PCIe 2.5GbE Family Controller", "ethernet", gateway=True)


def main():
    # WireGuard-based VPN with the default route: the Wi-Fi still comes first
    assert net.rank([i("10.5.0.2", "NordLynx", "NordLynx Tunnel", gateway=True), WIFI])[0] == "192.168.1.20"
    # OpenVPN / TAP, Proton (WireGuard), Mullvad (Wintun)
    for vpn in (i("10.8.0.6", "Ethernet 3", "TAP-Windows Adapter V9", "ethernet", gateway=True),
                i("10.2.0.2", "ProtonVPN", "WireGuard Tunnel", gateway=True),
                i("10.64.0.1", "Mullvad", "Mullvad Wintun", gateway=True)):
        assert net.rank([vpn, WIFI]) == ["192.168.1.20", vpn["addr"]], vpn
    # Hyper-V / WSL (172.x) and VirtualBox host-only adapters don't win
    hv = i("172.24.160.1", "vEthernet (WSL (Hyper-V firewall))", "Hyper-V Virtual Ethernet Adapter", "ethernet", virtual=True)
    vb = i("192.168.56.1", "Ethernet 2", "VirtualBox Host-Only Ethernet Adapter", "ethernet")
    assert net.rank([hv, vb, ETH])[0] == "192.168.1.21"
    # a home network on 10.x (some routers) still wins over a virtual 192.168 one
    assert net.rank([vb, i("10.0.0.15", "Wi-Fi", "Killer Wi-Fi", "wifi", gateway=True)])[0] == "10.0.0.15"
    # Tailscale (100.64/10), link-local, loopback, adapters that are down: never offered
    assert net.rank([i("100.101.102.103", "Tailscale", "Tailscale Tunnel"), i("169.254.3.4", "Ethernet 4"),
                     i("127.0.0.1", "Loopback Pseudo-Interface 1"), i("192.168.1.30", "Ethernet 5", up=False), WIFI]) == ["192.168.1.20"]
    # a Mac: en0 Wi-Fi, utun VPN with the default route, bridge100 (Internet Sharing / VMs)
    mac = [i("10.7.0.3", "utun4", virtual=True, gateway=True), i("192.168.2.1", "bridge100", virtual=True),
           i("192.168.1.40", "en0", kind="ethernet")]
    assert net.rank(mac)[0] == "192.168.1.40"
    # only virtual adapters: they're still offered (better than nothing)
    assert net.rank([hv]) == ["172.24.160.1"]
    # nothing usable
    assert net.rank([]) == []
    # no duplicates
    assert net.rank([WIFI, WIFI]) == ["192.168.1.20"]
    print("phone net ok")


if __name__ == "__main__":
    main()
