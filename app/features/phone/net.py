"""Which of this computer's addresses a phone on the same Wi-Fi can reach (task #64: phones and VPNs).

With a VPN on, the computer's default route goes through the VPN's adapter, so "the address with the default route"
was the VPN's own address and the QR code pointed the phone at it. Virtual adapters (Hyper-V / WSL, VirtualBox,
VMware, Docker) have private addresses too. So the adapters are listed with their names, and the Wi-Fi and Ethernet
ones with a gateway come first; the others are still offered after them, in case.

rank() is plain logic (tested in build/checks/test_phone_net.py); interfaces() asks the system: PowerShell on
Windows, ifconfig + route on a Mac, ip on Linux. Any failure → [] and the caller falls back to the old way."""
import ipaddress
import json
import re
import subprocess
import sys
import threading
import time

# words in an adapter's name or description that mean it isn't the home network
VIRTUAL = ("vpn", "tap-", "tap ", "tun", "wintun", "wireguard", "nordlynx", "openvpn", "proton", "mullvad", "express",
           "surfshark", "tailscale", "zerotier", "hamachi", "radmin", "fortinet", "forticlient", "anyconnect", "cisco",
           "globalprotect", "pangp", "juniper", "pulse", "sonicwall", "warp", "cloudflare", "hyper-v", "vethernet",
           "wsl", "virtualbox", "vboxnet", "vmware", "vmnet", "docker", "br-", "bridge", "virbr", "veth", "utun",
           "ipsec", "ppp", "awdl", "llw", "anpi", "loopback", "npcap", "teredo", "isatap", "6to4", "bluetooth")


def private(a):
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return False
    # 100.64/10 (carrier-grade NAT) is where Tailscale and some VPNs live: not a home network
    return ip.version == 4 and ip.is_private and not ip.is_loopback and not ip.is_link_local \
        and ip not in ipaddress.ip_network("100.64.0.0/10")


def is_virtual(i):
    text = f"{i.get('name', '')} {i.get('desc', '')}".lower()
    return bool(i.get("virtual")) or any(w in text for w in VIRTUAL)


def rank(ifaces):
    """ifaces: [{addr, name, desc, kind ('wifi' | 'ethernet' | ''), gateway (bool), virtual (bool), up (bool)}].
    → the private IPv4 addresses, the most likely home-network one first."""
    def score(i):
        home = not is_virtual(i)
        net = ipaddress.ip_address(i["addr"])
        usual = 0 if net in ipaddress.ip_network("192.168.0.0/16") else 1 if net in ipaddress.ip_network("172.16.0.0/12") else 2
        return (not home, not i.get("gateway"), i.get("kind") not in ("wifi", "ethernet"), usual)
    ok = [i for i in ifaces if i.get("up", True) and private(i.get("addr", ""))]
    return list(dict.fromkeys(i["addr"] for i in sorted(ok, key=score)))


# ---- asking the system ----
_PS = (r"$gw = @(Get-NetRoute -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | % InterfaceIndex);"
       r"Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | % {"
       r" $a = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue;"
       r" [pscustomobject]@{addr=$_.IPAddress; name=$_.InterfaceAlias; desc=[string]$a.InterfaceDescription;"
       r" media=[string]$a.PhysicalMediaType; virtual=[bool]$a.Virtual; up=([string]$a.Status -eq 'Up');"
       r" gateway=($gw -contains $_.InterfaceIndex)} } | ConvertTo-Json -Compress")


def _windows():
    from paths import NO_WINDOW
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], capture_output=True,
                         text=True, timeout=8, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL).stdout.strip()
    rows = json.loads(out) if out else []
    rows = rows if isinstance(rows, list) else [rows]
    for r in rows:
        media = (r.get("media") or "").lower()
        r["kind"] = "wifi" if "802.11" in media or "wireless" in media else "ethernet" if "802.3" in media else ""
    return rows


def _mac():
    text = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
    route = subprocess.run(["route", "-n", "get", "default"], capture_output=True, text=True, timeout=5).stdout
    m = re.search(r"interface:\s*(\S+)", route)
    gw = m.group(1) if m else ""
    rows, name, up = [], "", False
    for line in text.splitlines():
        h = re.match(r"^(\S+):\s+flags=\d+<([^>]*)>", line)
        if h:
            name, up = h.group(1), "UP" in h.group(2).split(",")
            continue
        a = re.match(r"\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
        if a and name:
            # en* are the built-in Wi-Fi/Ethernet (and USB/Thunderbolt Ethernet); the rest are virtual
            rows.append({"addr": a.group(1), "name": name, "desc": "", "up": up, "gateway": name == gw,
                         "kind": "ethernet" if name.startswith("en") else "", "virtual": not name.startswith("en")})
    return rows


def _linux():
    text = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=5).stdout
    route = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True, timeout=5).stdout
    gws = set(re.findall(r"\bdev\s+(\S+)", route))
    rows = []
    for line in text.splitlines():
        m = re.match(r"\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
        if m:
            n = m.group(1)
            rows.append({"addr": m.group(2), "name": n, "desc": "", "up": True, "gateway": n in gws,
                         "kind": "wifi" if n.startswith("wl") else "ethernet" if n.startswith(("en", "eth")) else ""})
    return rows


_cache = {"t": 0, "v": []}
_asking = threading.Lock()


def interfaces(max_age=20, refresh=False):
    """The adapters with an IPv4 address (cached for max_age seconds: PowerShell takes about a second, more while the
    computer is busy). refresh: the last answer is given at once, and an old one is asked again in the background."""
    if time.time() - _cache["t"] < max_age:
        return _cache["v"]
    if refresh and _cache["v"]:
        if _asking.acquire(blocking=False):
            def again():
                try:
                    interfaces(0)
                finally:
                    _asking.release()
            threading.Thread(target=again, daemon=True, name="lan-addresses").start()
        return _cache["v"]
    try:
        v = _windows() if sys.platform == "win32" else _mac() if sys.platform == "darwin" else _linux()
    except Exception as e:  # noqa: BLE001 (any failure: the caller falls back)
        print(f"phones: couldn't list the network adapters: {e}")
        v = []
    _cache.update(t=time.time(), v=v)
    return v
