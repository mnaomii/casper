# Honest limits: short answers for the judges

Plain answers to the questions a cyber-track jury usually asks. Each one is meant to be said out loud in about 15-20 seconds and ends with what production would do instead.

Full threat model: [threat-model.md](threat-model.md).

## Why is there no TLS?

The demo runs plain HTTP and WebSockets on a private hotspot that only our three laptops join, so we could focus the 48 hours on the detection logic. Every write call and the agent channel still need a shared token, and the portal keeps password hashes, not passwords. In production every hop would use TLS, the agents would use mutual TLS with pinned certificates, and the token would be replaced by per-device credentials.

## Can an attacker just kill the desk agent?

Yes, today the desk agent is an ordinary Python process started from an elevated PowerShell, with no code signing and no self-protection. Someone with local admin rights on that laptop could stop it or change it. We do notice when it disconnects, because the dashboard shows the agent as offline. In production it would be a signed service with tamper monitoring and self-protection, like an EDR agent.

## What happens if the SOC laptop goes down?

The backend and the rule engine are one process on one laptop. If it is down, the portal fails closed (nobody can log in, which is safe but not available), and sensing and alerting stop until it comes back. Production would run redundant backends behind a message queue, so one machine failing does not stop detection.

## What does "isolation" really mean here?

In the demo, "isolate" changes the Windows Firewall on the desk laptop itself: block all outgoing traffic except to the SOC, with an automatic release after 10 minutes so we never strand a machine. Because it is a local setting, an attacker with admin rights on that same laptop could undo it. In production the same button would shut the switch port or move the machine to a quarantine VLAN, which the endpoint cannot override.

## Is the dashboard token exposed?

Yes. The backend writes the API token into the dashboard page so the buttons work, so anyone who can open that page can read the token. Read-only views such as the event timeline are also open to anyone on the demo network. Production would use per-user login with short-lived session tokens and keep the API key on the server.

## Can someone sniff the agent's connection?

The agent talks to the SOC over plain `ws://`, so someone on the same network could in principle capture the token in its first message. We reduce that risk by using our own private hotspot instead of the venue Wi-Fi. Production would use `wss://` with mutual authentication, so the token never crosses the network in clear text.

## Is the badge reader real?

No. We have no RC522, so the badge reader is emulated in software: a tap page sends the same `BADGE` record the reader would, and the timeline marks those swipes "(emulated)". Production would use a real door reader.
