# VyOS Config Tool

This script creates a command line interface where i can enter values to confiure the selected services and properties of VyOS router device over SSH at my specified IPv4 address. This script is meant for me to configure interface descriptions, enable NAT, configure DHCP services and DNS servers.

Author: Agustin Valenzuela (000382882)

## Requirements

- Python 3.10 or newer
- netmiko: `pip install netmiko`
- A VyOS router reachable over SSH (tested on VyOS 1.4 rolling, 192.168.56.10)

## Usage

```
py vyos_config.py HOST [options]
```

If HOST is left out, the script asks for it. The password is asked for with a hidden prompt unless `-p` is given.

## Options

| Option | What it does |
|---|---|
| `-u`, `-p`, `--port` | SSH username (default vyos), password, port (default 22) |
| `--vyos-version 1.3/1.4` | Command syntax to use (default 1.4) |
| `--desc INTERFACE TEXT` | Set an interface description; repeat for more |
| `--nat`, `--nat-outbound`, `--nat-source`, `--nat-rule` | Source NAT (masquerade) |
| `--dhcp`, `--dhcp-network`, `--dhcp-start`, `--dhcp-stop`, `--dhcp-router`, `--dhcp-dns`, `--dhcp-name` | DHCP scope |
| `--dns`, `--dns-servers`, `--dns-listen`, `--dns-allow` | DNS servers and optional forwarding |
| `--config-file FILE` | Load settings from a JSON file |
| `--dry-run` | Show the commands without connecting |

## Examples

Show the commands for one interface description without connecting:
```
py vyos_config.py 192.168.56.10 --desc eth1 LAN --dry-run
```

Set up NAT on the router:
```
py vyos_config.py 192.168.56.10 --nat --nat-outbound eth0 --nat-source 192.168.56.0/24
```

Load everything from a file:
```
py vyos_config.py --config-file sample_config.json
```

## Files

| File | Purpose |
|---|---|
| `vyos_config.py` | The script |
| `sample_config.json` | Example settings file; keys match the option names with `_` instead of `-` |
| `vyos_config.log` | Created on each run; timestamped record of what happened (not in Git) |
| `backups/` | The router's config, saved before every change (not in Git) |

## Modules used

argparse, getpass, ipaddress, json, re, sys, datetime, pathlib (standard library) and netmiko (installed).

## Error handling

The script checks everything i type before it connects to the router. If an IP address, network, interface name or DHCP range is wrong, it stops and tells me what is wrong, and nothing is sent to the router. If the password is wrong or the router can't be reached, it tells me which problem it is instead of crashing. If the config file is missing or broken, it tells me the file name. If the router says no to a command, nothing gets saved.

## Reflection

1. What did i find challenging or rewarding?
2. How did this activity help me apply or extend my learning from the Python for Networking course?

Firstly, this assignment was an in-depth configuration of a VyOS networking router device and its interface descriptions, NAT, DHCP and DNS all over SSH. It involved using Git and VS Code with python in the terminal. Because python is format-sensitive especially with indentation, it was challenging to ensure the configuration was done properly. It was also challenging because initially the VM was on the wrong network adapter. It was rewarding to see "configuration committed and saved" at the different steps of the process because it was a good sign of progression. Also this assignment helped me solidify my understanding of the VS Code interface, Git Hub repositories as well as developing new python skills for networking device configurations. There was a lot of work to do in this assignment and having to troubleshoot a few challenges made it feel worth the time once i got everything working successfully. 
