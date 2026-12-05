#!/usr/bin/env python3
"""
vyos_config.py - Configure a VyOS router from the command line.
Author: Agustin Valenzuela (000382882)
"""

import argparse
import ipaddress
import re
import sys


def valid_ipv4(text, label):
    """Return the address if it's a valid IPv4 address, otherwise raise ValueError."""
    try:
        return str(ipaddress.IPv4Address(text))
    except ipaddress.AddressValueError:
        raise ValueError(f"{label} '{text}' is not a valid IPv4 address.")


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
    parser.add_argument("--dry-run", action="store_true",
                        help="show the commands without connecting to the device")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.desc:
        parser.print_help()
        print("\nError: choose at least one option: --desc")
        sys.exit(2)
    try:
        args.host = valid_ipv4(ask("IPv4 address of the VyOS device", args.host), "Host")
        commands = []
        if args.desc:
            commands += build_description_commands(args.desc)
    except ValueError as err:
        sys.exit(f"Error: {err}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelled.")

    print(f"\nCommands for {args.host}:")
    for command in commands:
        print(f"  {command}")
    if args.dry_run:
        print("\nDry run: nothing was sent to the device.")
        return
    print("\n(Connecting to the device comes in stage 4.)")


if __name__ == "__main__":
    main()