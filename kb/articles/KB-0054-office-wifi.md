---
id: KB-0054
title: Connect to office Wi-Fi
category: network
visible_to: [/all-staff]
---
## Overview

The office Wi-Fi for Tidewell devices is **TW-Corp**. It uses certificates instead of a password,
so managed laptops and phones connect automatically. There's nothing to type.

## Steps

1. Turn on Wi-Fi on your Tidewell laptop or phone.
2. Choose **TW-Corp**. It should connect within a few seconds, without asking for anything.
3. If you're asked for a password, stop. Your device is probably missing its certificate.

## If TW-Corp asks for a password

1. Open **Company Portal** and choose **Sync** (Windows: Settings, then Sync; Mac: the menu bar).
2. Wait five minutes and try again. The Wi-Fi certificate comes from Intune.
3. If it still asks, the device may not be enrolled or may be non-compliant (KB-0041).

## Personal devices

Personal phones and laptops can't join TW-Corp. Use the guest network instead (KB-0055).

## Which network is which

- **TW-Corp:** Tidewell laptops and phones. Full access to internal systems.
- **TW-Guest:** visitors and personal devices. Internet only (KB-0055).
- **TW-Scan:** warehouse handheld scanners only (KB-0057).

## If it doesn't work

If TW-Corp is visible but won't connect, try another floor or room, then open a ticket with
category "network". Include your location and the time.
