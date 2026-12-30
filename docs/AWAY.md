# Watching away from home

*[Version française](EXTERIEUR.md)*

The Luciole server is made for your home network. To use it from outside (the phone app on 4G, a laptop on
holiday), **go through a VPN**: a private, encrypted tunnel that puts your device back "at home". Never open the
server's port (8765) to the Internet on your router.

Two common choices:

- **WireGuard on your router**, if it can do it (FRITZ!Box, some Asus, OpenWrt, pfSense…). Nothing to install at
  home, the app on the phone is free.
- **Tailscale**, if your router cannot: a small program on the server machine and on the phone, nothing to set on
  the router.

## WireGuard on a FRITZ!Box

1. In the FRITZ!Box, open **Internet › Permit Access › VPN (WireGuard)** and add a connection for **a single
   device** (your phone).
2. The box shows a **QR code**. Keep it to yourself: it opens your whole home network.
3. On the phone, install the **WireGuard** app, tap **+**, **Scan from QR code**, and scan it.
4. To try it, turn off Wi-Fi, stay on 4G, turn the tunnel on, and open `http://192.168.1.1` (the address of your
   router) in the phone's browser. If the router's page opens, the tunnel works.

In the Luciole phone app, the **At home** address is then enough: through the tunnel, the phone reaches the server
at its usual address. Leave **Away from home** empty.

### If the FRITZ!Box is behind your internet provider's box

Many homes have two boxes: the provider's modem (Proximus, VOO, BASE, Telenet, Orange…) and, behind it, a FRITZ!Box
or another router. In that case the tunnel works on home Wi-Fi but **not on 4G**, because the connection stops at
the provider's box. Two things to set:

**1. Forward the WireGuard port to the FRITZ!Box.**
The port is the number after the `:` of the **Endpoint** line of the tunnel, in the WireGuard app (for example
`51820`). In the provider's box (often in its web page or in your customer account, under "port forwarding"), add a
rule:

- protocol **UDP**, external and internal port: that number;
- destination: the address of the FRITZ!Box **on the provider's side**, shown in the FRITZ!Box under **Internet ›
  Online Monitor** (for example `192.168.0.10`).

Forward only that UDP port: no "DMZ", and never port 8765.

So that this address does not change, you can fix it in the FRITZ!Box: **Internet › Account Information ›
Change connection settings**, IPv4 set by hand (same address, mask `255.255.255.0`, gateway and DNS: the address
of the provider's box).

**2. Use a name that follows your public address.**
Behind another box, the FRITZ!Box only knows its private address, and its **MyFRITZ!** name points to that private
address: useless from outside. Use a dynamic DNS service instead, for example **DuckDNS** (free):

1. On duckdns.org, sign in, choose a subdomain, and note your **token** (a secret: keep it to yourself).
2. In the FRITZ!Box, **Internet › Permit Access › DynDNS**, tick **Use DynDNS**, provider **User-defined**:
   - update URL: `https://www.duckdns.org/update?domains=YOURNAME&token=YOURTOKEN` (no `ip=`: DuckDNS then takes
     the public address the update comes from);
   - domain name: `YOURNAME.duckdns.org`; username and password: `none`.
3. In the WireGuard app, set the **Endpoint** of the tunnel to `YOURNAME.duckdns.org:` followed by the port.

To check: `getent ahosts YOURNAME.duckdns.org` on a computer at home must show the same address as
`curl -4 ifconfig.me`.

## Tailscale

1. Install Tailscale on the machine that runs the Luciole server (for a Proxmox container, see the Tailscale
   documentation about `/dev/net/tun`) and on the phone, with the same account.
2. In the Tailscale app, note the address of the server machine (it starts with `100.`).
3. In the Luciole phone app, put that address in **Away from home**, for example `100.101.102.103:8765`.

## The other apps

- **The web page** works the same way through the VPN, at the usual address.
- **The TV apps** stay at home: they do not need any of this.
