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
