---
title: "A Jio iPhone hotspot damages IPv4 packets larger than 1,280 bytes"
description: "Uploads over a Jio iPhone hotspot fail with 'tls: bad record MAC'. IPv4 packets above 1,280 bytes have their last bytes replaced with data from another packet; IPv6 and smaller packets are fine."
permalink: /jio-hotspot-ipv4-corruption/
tags: [networking, ipv6, nat64, 464xlat, mtu, tls, vpn, iphone, jio]
---

On one Mac using one iPhone hotspot on Jio, IPv4 packets of up to 1,280 bytes arrived intact. Above that size, some arrived with their last bytes replaced by bytes from another packet. TCP accepted the damaged data, so TLS uploads failed with `bad record MAC`.

IPv6 uploads were clean, and so were uploads sent straight to Jio's own IPv6-to-IPv4 translator. That points to the IPv4-to-IPv6 translation on the phone. The same size limit probably explains why a VPN on this hotspot connected and then hung.

## Summary

| Question | Answer | Confidence |
| --- | --- | --- |
| What triggers it? | An IPv4 packet larger than 1,280 bytes, sent from the laptop | Measured |
| What is damaged? | The end of the packet, from about byte 1,268 | Measured |
| Where do the wrong bytes come from? | Mostly the same position in another segment of the same upload | Measured |
| Is it Jio's NAT64? | No sign of it: 30 of 30 uploads through it were clean | Measured |
| Is it the phone? | It is the main step left that differs between the failing and working paths | Inferred |
| Does it explain the VPN hang? | The size limit matches to the byte for OpenVPN with AES-GCM | Inferred |

## Symptoms

- HTTPS uploads over IPv4 fail with `remote error: tls: bad record MAC` or `decryption failed or bad record mac`. Helm and `kubectl` fail when they send large objects.
- Small requests and large downloads work.
- The same upload over IPv6 works.
- Inside a VPN, ping and TCP connect work, but SSH hangs at `expecting SSH2_MSG_KEX_ECDH_REPLY` and TLS handshakes time out.
- The failure rate changes from minute to minute.

## Quick check

On an affected hotspot, with no VPN connected, the second command loses many replies and the first loses none:

```sh
ping -D -c 40 -i 0.1 -s 1252 1.1.1.1   # 1,280-byte packet
ping -D -c 40 -i 0.1 -s 1253 1.1.1.1   # 1,281-byte packet
```

These are macOS options. On Linux, use `-M do` instead of `-D`.

## What to do

1. **Use the phone's DNS server.** This Mac was set to 8.8.8.8 and 1.1.1.1, which hides the NAT64 addresses. With the phone's DNS, IPv4-only names also get an IPv6 address and skip the phone's translation. Uploads on that path were clean, but changing the setting itself was not tested. It does not help software that connects to IPv4 addresses directly.

    ```sh
    networksetup -setdnsservers Wi-Fi empty
    ```

2. **Lower the Wi-Fi MTU to 1,280.** This should keep every packet within the safe size. Packets of that size were clean, but uploads with this setting have not been measured yet.

    ```sh
    sudo networksetup -setMTU en0 1280
    ```

3. **Lower the VPN's MTU.** Setting the tunnel to 1,200 fixed the VPN hang. It resets on reconnect, and IPv6 inside a tunnel needs at least 1,280.

    ```sh
    sudo ifconfig <utunN> mtu 1200
    ```

4. **Use another network, or a VPN that works on the hotspot.** Proton VPN did.

## How IPv4 leaves the hotspot

The hotspot gives the laptop a public IPv6 address and a private IPv4 address. The phone's DNS server returns `64:ff9b::` addresses for `ipv4only.arpa`, while 8.8.8.8 and 1.1.1.1 return none. That shows DNS64 on the phone's resolver and NAT64 in the network.

This matches [464XLAT (RFC 6877)](https://www.rfc-editor.org/rfc/rfc6877). The phone translates IPv4 to IPv6 (the CLAT), and the carrier translates it back (the PLAT, or NAT64). The laptop can also reach the carrier's translator by itself, by sending IPv6 to `64:ff9b::` plus the IPv4 address. This skips the phone's translation and gives three paths to compare:

| Path | Phone translates | Carrier translates |
| --- | --- | --- |
| IPv4 | Yes | Yes |
| IPv6 to a `64:ff9b::` address | No | Yes |
| Native IPv6 | No | No |

## Evidence

All results are from December 30, 2026, unless noted. The laptop was an Apple silicon Mac on macOS 27.3, connected over Wi-Fi. The main results are also available [as CSV]({{ '/assets/jio-hotspot-ipv4-corruption/results.csv' | relative_url }}).

### Only the path through the phone's translation fails

Each test uploaded 300 KB over HTTPS to the same service. The two rows in test 2 used the same IPv4 server and were interleaved.

| Test | Path | Succeeded |
| --- | --- | --- |
| 1 | IPv4 | 3 of 30 |
| 1 | Native IPv6 | 30 of 30 |
| 2 | IPv4 | 0 of 30 |
| 2 | IPv6 to the carrier's NAT64 | 30 of 30 |
| 3 | IPv4 | 1 of 30 |
| 3 | Native IPv6 | 30 of 30 |

Twenty 300 KB downloads over IPv4 all succeeded.

### The limit is exactly 1,280 bytes

Pings show it without TCP or TLS. Each size was sent 40 times.

| Destination | IPv4 packet size | Replies |
| --- | --- | --- |
| Internet host | Nine sizes from 1,256 to 1,280 | 40 of 40 at every size |
| Internet host | 1,281 | 20 of 40 |
| Internet host | 1,300 | 22 of 40 |
| Internet host | 1,480 | 28 of 40 |
| The phone itself | Five sizes from 1,280 to 1,500 | 40 of 40 at every size |

The phone answers large IPv4 pings perfectly, so the laptop and Wi-Fi handle these packets correctly. They are lost only when they go beyond the phone. Pings of 1,300 to 1,500 bytes sent directly to the carrier's NAT64 got 38 to 40 replies of 40.

TCP has the same limit. This test sent numbered data over plain HTTP, one segment at a time per connection, and compared the server's echo:

| IPv4 packet size | Damaged segments |
| --- | --- |
| 1,052 | 0 of 720 |
| 1,280 | 0 of 1,728 |
| 1,281 | 193 of 608 |
| 1,300 | 34 of 1,344 |

Only completed uploads are counted. At 1,281 bytes, 11 of 30 uploads timed out.

### The wrong bytes are real data from another segment

Normal bulk uploads used 1,300-byte IPv4 packets with 1,248 bytes of data each. In one run of 10 completed uploads, 30 segments were damaged. All 30 were damaged in the last 32 bytes, starting at data byte 1,216, which is byte 1,268 of the packet. In 29 of the 30, the wrong bytes came from the same position in another segment.

An example from an earlier run:

```
sent: 0007002 0007003 0007004 0007005
got:  0007626 0007627 0007628 0007629
```

Record 7,626 is 4,992 bytes after record 7,002, which is exactly four segments. The wrong bytes came from both earlier and later segments. Radio errors do not look like this. It looks like a packet buffer being reused or overwritten while it is still in use.

## Why TCP does not catch it

TCP's checksum should reject a damaged segment. These were accepted, so the checksum must have matched the damaged data. The simplest explanation is that the checksum was calculated after the damage.

[RFC 7915](https://www.rfc-editor.org/rfc/rfc7915) requires a translator to update the TCP checksum when the address change affects it. A translator that recalculates it from the packet contents would make damaged data look valid. One that only adjusts the old checksum would not. We cannot see which method the phone uses.

TLS catches the damage because it authenticates every record. Plain HTTP does not, so **unencrypted uploads can be corrupted silently**. The test server returned HTTP 200 for damaged data.

## Why the VPN hung

On December 28, packets above about 1,228 bytes were lost inside an OpenVPN tunnel over this hotspot. OpenVPN wraps each packet, and with AES-GCM the sizes add up to the same limit:

```
1,228  inner packet
+  24  OpenVPN header, packet ID, and authentication tag
+   8  UDP
+  20  IPv4
= 1,280
```

A VPN discards any packet that fails authentication, so damage looks like loss. This is an inference: the cipher used that day was not recorded, and damage to UDP packets has not been measured directly.

Proton VPN carried 30 of 30 uploads cleanly on the same hotspot. A likely reason is that damaged tunnel packets are dropped and TCP resends the data. Its packet sizes were not checked.

## Is IPv6 to blame?

Not IPv6 itself, which is the path that works. The problem is IPv4 being carried across an IPv6 network. The 1,280-byte limit is a clue: it is the smallest packet size every IPv6 link must support, and RFC 7915 uses it as the default point for splitting packets. A code path that starts above 1,280 bytes would fit the results, but we have not seen the phone's code.

Whether Jio plays a part is open. The same phone on another carrier would settle it.

## Reproduce it

[This script]({{ '/assets/jio-hotspot-ipv4-corruption/v4tail.py' | relative_url }}) checks the data itself. On December 30 it reported 0 of 384 damaged segments at 1,280 bytes and 12 of 384 at 1,300.

```python
# macOS. Usage: python3 v4tail.py <IPv4 packet size>   e.g. 1280, then 1300
# Uploads numbered data over plain HTTP, one TCP segment at a time, and
# compares the server's echo with what was sent.
import json, socket, sys, time
from concurrent.futures import ThreadPoolExecutor

HOST, SO_NWRITE = "postman-echo.com", 0x1024   # SO_NWRITE: unacknowledged bytes (macOS)
seg = int(sys.argv[1]) - 52                    # 20 IPv4 + 20 TCP + 12 timestamp option
body = b"".join(b"%07d\n" % i for i in range(5000))
head = (f"POST /post HTTP/1.0\r\nHost: {HOST}\r\nContent-Type: text/plain\r\n"
        f"Content-Length: {len(body)}\r\n\r\n").encode()
data = head + body
addr = socket.getaddrinfo(HOST, 80, socket.AF_INET)[0][4]

def upload(_):
    try:
        s = socket.create_connection(addr, 20)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        end = time.time() + 45
        for i in range(0, len(data), seg):
            s.sendall(data[i:i + seg])
            while s.getsockopt(socket.SOL_SOCKET, SO_NWRITE):
                if time.time() > end: return None
                time.sleep(0.001)
        reply = b""
        while chunk := s.recv(65536): reply += chunk
        got = json.loads(reply[reply.index(b"{"):reply.rindex(b"}") + 1])["data"].encode()
    except (OSError, ValueError, KeyError):
        return None
    bad = {}
    for i, (a, b) in enumerate(zip(body, got)):
        if a != b: bad.setdefault((i + len(head)) // seg, (i + len(head)) % seg + 52)
    return sorted(bad.values())

with ThreadPoolExecutor(6) as pool: runs = list(pool.map(upload, range(12)))
done = [r for r in runs if r is not None]
print(f"packet {seg + 52}: {len(done)} uploads finished, {len(runs) - len(done)} did not")
print("damaged segments:", sum(map(len, done)), "of", len(done) * (len(data) // seg))
print("first damaged byte, as an offset in the IPv4 packet:", sorted({x for r in done for x in r}))
```

## Pitfalls when testing this

- **Setting `TCP_MAXSEG` after connecting did not shrink packets on macOS.** Smaller caps still left as 1,248-byte segments, which first led us to conclude, wrongly, that packet size did not matter. The position of the damage gave it away.
- **Small writes get merged.** Even with `TCP_NODELAY` and pauses, the Mac combined them. Waiting for each acknowledgment fixed that.
- **STUN replies do not prove UDP is intact.** Servers answered requests above 1,280 bytes, but they also answered requests with a deliberately wrong checksum field.
- **Heavy parallel testing causes its own losses.** One run lost packets on every path at once, so its results are not used here.

## Limits and open questions

This is one laptop, one phone, and one carrier, tested over a few hours. The iPhone model and iOS version were not recorded.

- Same iPhone with another carrier's SIM: is Jio needed to trigger it?
- Same Jio SIM in an Android phone: is it specific to the iPhone?
- A different laptop on the hotspot: this would rule out the Mac's TCP sending. The ping results already argue against it.
- A packet capture on a server we control would show the checksums, and whether UDP is damaged too.
- IPv4 pings above 1,480 bytes got almost no replies and no error message. They would exceed 1,500 bytes after translation.

If you can test another phone or carrier, please [open an issue](https://github.com/boddumanohar/blog/issues) with your results.

## Sources

- [RFC 6877: 464XLAT](https://www.rfc-editor.org/rfc/rfc6877)
- [RFC 7915: IP/ICMP translation](https://www.rfc-editor.org/rfc/rfc7915)
