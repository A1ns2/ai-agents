# Networks, week 3

## TCP and UDP
TCP makes a connection first with three messages: SYN, SYN-ACK and ACK. This is called the three-way handshake.
TCP sends lost packets again and keeps them in the right order. That makes it reliable, but slower.
UDP sends packets without a connection. Nothing checks if they arrive. It is used for video calls and games, because speed matters more than a lost packet.

## Ports
A port is a number that tells the computer which program a packet is for. HTTPS uses port 443 and SSH uses port 22.
A firewall can block a port, so that nobody outside can reach the program behind it.

## NAT
NAT lets many devices share one public address. The router remembers which device started a connection and sends the answer to that device.
NAT is not a firewall. It hides devices, but it does not check if traffic is harmful.

## DNS
DNS translates a name such as example.org into an address. A resolver asks the root server, then the server of the top-level domain, and then the authoritative server.
The answer is kept for a while. This is called caching, and the TTL says how long the answer may be kept.
