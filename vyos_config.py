#!/usr/bin/env python3
"""
vyos_config.py - Configure a VyOS router from the command line.
Author: Agustin Valenzuela (000382882)
"""

import argparse
import getpass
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
    ok = push_to_device(args, commands)
    sys.exit(0 if ok else 1) 


if __name__ == "__main__":
    main()