---
id: KB-0021
title: The VPN keeps disconnecting
category: vpn
visible_to: [/all-staff]
---
## Overview

Tidewell Connect disconnects on purpose after **8 hours**, and after **30 minutes** with no
traffic. If it drops more often than that, the cause is usually Wi-Fi power saving or a weak
connection.

## Steps

1. Check the time: if you've been connected all day, the 8-hour limit is expected. Reconnect.
2. On Windows, open **Settings**, **Network and internet**, **Wi-Fi**, then your network's
   hardware properties, and turn off **Allow the computer to turn off this device to save power**
   if your laptop shows it.
3. Move closer to the router, or plug in a network cable.
4. In Tidewell Connect, open **Settings** and turn on **Reconnect automatically**.
5. If you're on a hotel or cafe network, switch the protocol to **SSL** (KB-0019).

## Check whether it's the network

Leave a browser tab streaming a video for ten minutes without the VPN. If that also stutters or
stops, the problem is your internet connection, not the VPN.

## If it doesn't work

Open a ticket with category "vpn". Include roughly when the drops happen, where you were, and
whether you were on Wi-Fi or cable. The helpdesk can match that with the gateway logs.
