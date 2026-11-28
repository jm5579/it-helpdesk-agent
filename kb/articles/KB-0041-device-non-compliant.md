---
id: KB-0041
title: Your device shows as non-compliant
category: devices
visible_to: [/all-staff]
---
## Overview

Intune checks every Tidewell device against a few security rules. A device that fails is marked
**non-compliant**, and after a **3-day grace period** it can no longer open company email or
files. The fix is usually quick.

## The rules

- **BitLocker** (Windows) or **FileVault** (Mac) disk encryption is on.
- Security updates are installed within **14 days** of release.
- Microsoft Defender antivirus is on and up to date.
- A PIN, password or biometric locks the device.
- Phones aren't jailbroken or rooted.

## Steps

1. Open **Company Portal**, select your device, and choose **Check status**. It lists what failed.
2. Fix each item. Usually that means running Windows Update (**Settings**, **Windows Update**,
   **Check for updates**) and restarting.
3. Choose **Check status** again. It can take up to an hour for the new status to show.

## Why this matters

Compliance is checked whenever you open company data, with or without the VPN. It's how Tidewell
knows the device holding customer and freight data is protected.

## If it doesn't work

If Company Portal still shows non-compliant a few hours after you fixed everything, open a ticket
with category "devices". Include a screenshot of the Check status page. Your device inventory
record is visible to you and to IT; ask the helpdesk bot "show my devices" to see what IT sees.
