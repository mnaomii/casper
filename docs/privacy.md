# Privacy note

This is what the demo does with data. It is designed to support GDPR principles. It is not legal advice.

## What we collect
- Presence per zone, and a people count at the door.
- The holder name of a badge swipe. Only demo cards are used.
- Hashed radio addresses (MAC), hashed badge UIDs and hashed USB volume serials.
- Events from our own laptops: login, lock, USB and upload spikes.

## What we do not collect
- No images and no audio.
- No identification of people from Wi-Fi or radio.
- No gait or breathing identification.
- No emotion or stress inference. The EU AI Act prohibits it at work (Art. 5).
- No payloads of other people's Wi-Fi traffic. We read management-frame headers only.
- No tracking of bystander devices over time.

## How identifiers are protected
- Each identifier becomes the first 8 hex characters of sha256(BVL_SALT + normalised value).
- This happens at ingestion, before anything is stored or shown.
- A MAC is normalised to lowercase with colons. A badge UID is normalised to uppercase hex.
- The salt lives in `.env` and never in git.
- Our own devices are shown by name, from `config/radio.yaml`.
- The radio and badge hooks emit only hashes.

## Retention
- Data is kept for at most 30 days.
- `py tools\purge.py --days 30` deletes event logs and recordings older than that.
- It removes .jsonl files under `data/` and `recordings/`.

## Where the data lives
- On the SOC laptop only. Processing happens on site. There is no cloud.
- The repo is public, so it holds no personal data. It has demo badges only.

## Legal basis and proportionality (GDPR)
- Purpose limitation: we only check that physical access and logical access are consistent.
- Data minimisation: we keep counts and hashes, and no identities from radio.
- Storage limitation: data is deleted after 30 days.
- Transparency: the sign below tells people about the sensing.
- Security: token authentication on a local network.

## Employee information sign
> NOTICE: this room uses Wi-Fi sensing (Body-vs-Logs demo).
> It detects presence and counts only (no cameras, no images, no identification,
> no emotion or behaviour analysis). Radio addresses are hashed. Data stays on this laptop
> and is deleted after 30 days. Questions: ask any team member.

## Honest limits
- A short hash is pseudonymisation, not anonymisation.
- The salt must stay secret. Anyone with it can test guessed addresses.
- A replayed recording is labelled REPLAY.
- Recordings contain raw radio addresses. They are kept local and are not in git.
