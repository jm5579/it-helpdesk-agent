---
id: KB-0019
title: VPN error 809 (the gateway didn't respond)
category: vpn
visible_to: [/all-staff]
---
## Overview

Error 809 means Tidewell Connect couldn't reach the VPN gateway, vpn.tidewell.example. Almost
always, the network you're on is blocking the ports the VPN uses (UDP 500 and 4500). Hotel, cafe
and some home routers do this.

## Steps

1. Check that the internet works: open https://portal.tidewell.example in a browser.
2. In Tidewell Connect, open **Settings**, then **Protocol**, and change it from **Automatic** to
   **SSL**. SSL mode uses port 443, which almost every network allows.
3. Choose **Connect** again.
4. If it now works, you can leave it on SSL. It's slightly slower but just as secure.

## If you're at home

- Restart your router.
- In the router settings, turn on **IPsec passthrough** (sometimes called VPN passthrough).
- If you use a mobile hotspot, try it: phone networks rarely block VPN ports.

## If it still fails

Note the time of the error and open a ticket with category "vpn", or call the helpdesk at
extension 4357. Say "error 809" and whether SSL mode also failed. The helpdesk can check the
gateway logs for your connection attempts.
