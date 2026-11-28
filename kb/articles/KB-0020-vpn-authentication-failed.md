---
id: KB-0020
title: VPN error 691 or "authentication failed"
category: vpn
visible_to: [/all-staff]
---
## Overview

Error 691, or the message "authentication failed", means the gateway reached your account but
the sign-in didn't succeed. The usual cause is a saved old password after you changed yours.

## Steps

1. Open Tidewell Connect and choose **Sign out** (under the account name).
2. Choose **Connect** and sign in again with your current password.
3. Approve the MFA prompt. If no prompt arrives, use the six-digit code (KB-0015).
4. If you recently changed your password, wait 15 minutes for it to reach the VPN, then try again.

## Other causes

- **Account locked:** too many failed tries locks your account for 30 minutes (KB-0003). The VPN
  retrying with an old password is a common cause.
- **Not in the VPN group:** the message says "not authorized" instead (KB-0023).
- **Expired Temporary Access Pass:** if you were using one after losing your phone, it lasts 8
  hours (KB-0011).

## If it doesn't work

Open a ticket with category "vpn", or call the helpdesk at extension 4357. Have the exact error
text ready.
