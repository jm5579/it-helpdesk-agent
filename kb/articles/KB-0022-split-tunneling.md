---
id: KB-0022
title: What goes through the VPN (split tunneling)
category: vpn
visible_to: [/all-staff]
---
## Overview

Tidewell Connect uses split tunneling. Only traffic for internal Tidewell systems goes through
the VPN. Everything else, including Microsoft 365, goes straight to the internet. This keeps
calls and file sync fast and leaves the VPN free for the systems that need it.

## Goes through the VPN

- The dispatch board and other internal web apps under tidewell.example.
- File shares such as \files.tidewell.example.
- The FollowMe print queue (KB-0049).
- Warehouse management screens.

## Doesn't go through the VPN

- Outlook, Teams, OneDrive and SharePoint.
- Public websites.
- Teams calls and meetings, so their quality depends on your internet, not the VPN.

## Why this is still secure

Microsoft 365 traffic is encrypted and protected by your sign-in and MFA wherever you are. Your
laptop is also checked for compliance (KB-0041) before it can open company data, with or without
the VPN.

## If something internal won't open

Make sure Tidewell Connect shows **Connected**. If an internal site still won't load, note the
address and open a ticket with category "vpn". New internal systems are sometimes missing from
the VPN route list, and IT can add them.
