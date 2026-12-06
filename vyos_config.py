#!/usr/bin/env python3
"""
vyos_config.py - Configure a VyOS router from the command line.
Author: Agustin Valenzuela (000382882)
"""

import argparse
import getpass
import ipaddress
import json
import re
import sys
from datetime import datetime
from pathlib import Path


def valid_ipv4(text, label):
    """Return the address if it's a valid IPv4 address, otherwise raise ValueError."""
    try:
        return str(ipaddress.IPv4Address(text))
    except ipaddress.AddressValueError:
        raise ValueError(f"{label} '{text}' is not a valid IPv4 address.")


def valid_network(text, label):
    """Return the network if it's a valid IPv4 network/prefix, otherwise raise ValueError."""
    try:
        return str(ipaddress.IPv4Network(text, strict=True))
    except ValueError:
        raise ValueError(f"{label} '{text}' is not a valid IPv4 network (example: 192.168.10.0/24).")

def valid_interface(name):
    """Check that the name looks like a VyOS interface, e.g. eth0 or eth1."""
    if not re.match(r"^eth\d+$", name):
        raise ValueError(f"Interface '{name}' is not a valid interface name (example: eth0).")
    return name


def ask(prompt, current=None):
    """Return the current value, or keep asking the user until they type one."""
    while not current:
        current = input(f"{prompt}: ").strip()
        if not current:
            print("  A value is required.")
    return current

LOG_FILE = "vyos_config.log"


def log(message):
    """Add a timestamped line to the log file."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{stamp}  {message}\n")


def load_config_file(path, args):
    """Fill in options from a JSON file. Options typed on the command line win."""
    try:
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
    except FileNotFoundError:
        raise ValueError(f"Config file '{path}' was not found.")
    except json.JSONDecodeError as err:
        raise ValueError(f"Config file '{path}' is not valid JSON: {err}")

    for key, value in settings.items():
        key = key.replace("-", "_")
        if not hasattr(args, key):
            raise ValueError(f"Unknown setting '{key}' in {path}.")
        if getattr(args, key) in (None, False):
            setattr(args, key, value)


BACKUP_DIR = Path("backups")


def backup_config(conn, host):
    """Save the router's current config to backups/ before changing it."""
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = BACKUP_DIR / f"{host}_{stamp}.txt"
    config = conn.send_command("show configuration commands")
    path.write_text(config, encoding="utf-8")
    print(f"Backup saved to {path}")
    log(f"Backup of {host} saved to {path}")


def build_description_commands(pairs):
    """Turn [['eth0', 'WAN'], ...] into VyOS 'set' commands."""
    commands = []                                  # start with an empty list
    for iface, text in pairs:                      # each pair splits into 2 variables
        iface = valid_interface(iface)             # stop if the name is bad
        text = text.replace("'", "").strip()       # remove ' so it can't break the command
        if not text:
            raise ValueError(f"The description for {iface} is empty.")
        commands.append(f"set interfaces ethernet {iface} description '{text}'")
    return commands

def build_nat_commands(args):
    """Build the VyOS source NAT (masquerade) commands."""
    outbound = valid_interface(ask("NAT outbound (internet-facing) interface, e.g. eth0", args.nat_outbound))
    source = valid_network(ask("NAT inside network, e.g. 192.168.10.0/24", args.nat_source), "NAT source network")
    base = f"set nat source rule {args.nat_rule}"

    if args.vyos_version == "1.3":
        out_cmd = f"{base} outbound-interface '{outbound}'"
    else:
        out_cmd = f"{base} outbound-interface name '{outbound}'"

    return [
        f"{base} description 'Masquerade {source} out {outbound}'",
        out_cmd,
        f"{base} source address '{source}'",
        f"{base} translation address 'masquerade'",
    ]


def build_dhcp_commands(args):
    """Build a DHCP scope, checking that the range and gateway make sense."""
    network = ipaddress.IPv4Network(valid_network(ask("DHCP network, e.g. 192.168.10.0/24", args.dhcp_network), "DHCP network"))
    start = ipaddress.IPv4Address(valid_ipv4(ask("DHCP range start", args.dhcp_start), "DHCP start"))
    stop = ipaddress.IPv4Address(valid_ipv4(ask("DHCP range end", args.dhcp_stop), "DHCP end"))
    router = ipaddress.IPv4Address(valid_ipv4(ask("Default gateway for clients", args.dhcp_router), "Gateway"))
    dns = valid_ipv4(args.dhcp_dns or str(router), "DHCP DNS server")

    for label, address in (("Start", start), ("End", stop), ("Gateway", router)):
        if address not in network:
            raise ValueError(f"{label} address {address} is not inside {network}.")
    if start > stop:
        raise ValueError(f"Range start {start} must come before range end {stop}.")
    if start <= router <= stop:
        raise ValueError(f"Gateway {router} is inside the range {start}-{stop}. Move it outside the range.")

    base = f"set service dhcp-server shared-network-name {args.dhcp_name} subnet {network}"
    if args.vyos_version == "1.3":
        commands = [f"{base} default-router '{router}'", f"{base} name-server '{dns}'"]
    else:
        commands = [f"{base} subnet-id '1'", f"{base} option default-router '{router}'",
                    f"{base} option name-server '{dns}'"]
    commands += [f"{base} range 0 start '{start}'", f"{base} range 0 stop '{stop}'"]
    return commands


def build_dns_commands(args):
    """Set the router's DNS servers, and optionally DNS forwarding for clients."""
    servers = args.dns_servers or ["8.8.8.8", "1.1.1.1"]
    servers = [valid_ipv4(s, "DNS server") for s in servers]
    commands = [f"set system name-server '{s}'" for s in servers]

    if args.dns_listen or args.dns_allow:
        listen = valid_ipv4(ask("Router IP that clients send DNS queries to", args.dns_listen), "DNS listen address")
        allow = valid_network(ask("Network allowed to use DNS forwarding, e.g. 192.168.10.0/24", args.dns_allow), "DNS allow-from network")
        commands += [
            f"set service dns forwarding listen-address '{listen}'",
            f"set service dns forwarding allow-from '{allow}'",
        ]
        commands += [f"set service dns forwarding name-server '{s}'" for s in servers]
    return commands


def push_to_device(args, commands):
    """Log in to the VyOS router, apply the commands, commit and save."""
    try:
        from netmiko import ConnectHandler
        from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException
    except ImportError:
        sys.exit("The 'netmiko' module is required. Install it with:  pip install netmiko")

    password = args.password or getpass.getpass(f"Password for {args.username}@{args.host}: ")
    device = {
        "device_type": "vyos",
        "host": args.host,
        "username": args.username,
        "password": password,
        "port": args.port,
    }

    print(f"Connecting to {args.host} ...")
    try:
        conn = ConnectHandler(**device)
    except NetmikoAuthenticationException:
        print("Error: login failed. Check the username and password.")
        return False
    except NetmikoTimeoutException:
        print(f"Error: could not reach {args.host}. Check the IP and that SSH is enabled.")
        return False

    try:
        backup_config(conn, args.host)
        output = conn.send_config_set(commands, exit_config_mode=False)
        if "Invalid command" in output or "Set failed" in output:
            print("Error: VyOS rejected a command. Nothing was committed.\n" + output)
            conn.exit_config_mode()
            return False
        conn.commit()
        conn.send_command_timing("save")
        conn.exit_config_mode()
        print("Configuration committed and saved.")
        return True
    finally:
        conn.disconnect()

def build_parser():
    parser = argparse.ArgumentParser(
        prog="vyos_config.py",
        description="Configure interface descriptions, NAT, DHCP and DNS on a VyOS router over SSH.",
    )
    conn = parser.add_argument_group("connection")
    conn.add_argument("host", nargs="?", help="IPv4 address of the VyOS device")
    conn.add_argument("-u", "--username", default="vyos", help="SSH username (default: vyos)")
    conn.add_argument("-p", "--password", help="SSH password (you'll be prompted if left out)")
    conn.add_argument("--port", default=22, type=int, help="SSH port (default: 22)")
    conn.add_argument("--vyos-version", choices=["1.3", "1.4"], default="1.4",
                      help="VyOS command syntax (default: 1.4)")
    desc = parser.add_argument_group("interface descriptions")
    desc.add_argument("--desc", nargs=2, action="append", metavar=("INTERFACE", "TEXT"),
                      help="set an interface description; repeat for more interfaces")
    nat = parser.add_argument_group("NAT")
    nat.add_argument("--nat", action="store_true", help="enable source NAT (masquerade)")
    nat.add_argument("--nat-outbound", metavar="IFACE", help="outside interface, e.g. eth0")
    nat.add_argument("--nat-source", metavar="NETWORK", help="inside network, e.g. 192.168.10.0/24")
    nat.add_argument("--nat-rule", type=int, default=100, help="NAT rule number (default: 100)")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the commands without connecting to the device")
    parser.add_argument("--config-file", metavar="FILE",
                        help="load settings from a JSON file")
    dhcp = parser.add_argument_group("DHCP server")
    dhcp.add_argument("--dhcp", action="store_true", help="configure a DHCP scope")
    dhcp.add_argument("--dhcp-name", default="LAN", help="shared network name (default: LAN)")
    dhcp.add_argument("--dhcp-network", metavar="NETWORK", help="scope network, e.g. 192.168.10.0/24")
    dhcp.add_argument("--dhcp-start", metavar="IP", help="first address handed out")
    dhcp.add_argument("--dhcp-stop", metavar="IP", help="last address handed out")
    dhcp.add_argument("--dhcp-router", metavar="IP", help="default gateway for clients")
    dhcp.add_argument("--dhcp-dns", metavar="IP", help="DNS server for clients (default: the gateway)")
    dns = parser.add_argument_group("DNS resolution")
    dns.add_argument("--dns", action="store_true", help="enable DNS resolution on the router")
    dns.add_argument("--dns-servers", nargs="+", metavar="IP", help="upstream DNS servers (default: 8.8.8.8 1.1.1.1)")
    dns.add_argument("--dns-listen", metavar="IP", help="also forward DNS for clients: router IP to listen on")
    dns.add_argument("--dns-allow", metavar="NETWORK", help="network allowed to use DNS forwarding")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.config_file:
        try:
            load_config_file(args.config_file, args)
        except ValueError as err:
            sys.exit(f"Error: {err}")
        log(f"Loaded settings from {args.config_file}")


    if not (args.desc or args.nat or args.dhcp or args.dns):
        parser.print_help()
        print("\nError: choose at least one option: --desc, --nat, --dhcp or --dns")
        sys.exit(2)

    try:
        args.host = valid_ipv4(ask("IPv4 address of the VyOS device", args.host), "Host")
        commands = []
        if args.desc:
            commands += build_description_commands(args.desc)
        if args.nat:
            commands += build_nat_commands(args)
        if args.dhcp:
            commands += build_dhcp_commands(args)
        if args.dns:
            commands += build_dns_commands(args)
    except ValueError as err:
        sys.exit(f"Error: {err}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelled.")

    print(f"\nCommands for {args.host}:")
    for command in commands:
        print(f"  {command}")
    log(f"Built {len(commands)} commands for {args.host}")
    if args.dry_run:
        print("\nDry run: nothing was sent to the device.")
        log("Dry run: nothing sent")
        return
    ok = push_to_device(args, commands)
    log(f"Push to {args.host}: {'success' if ok else 'FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()