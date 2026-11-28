---
id: KB-0015
title: Use MFA without phone signal or data
category: mfa
visible_to: [/all-staff]
---
## Overview

In the warehouse cold store, on a plane, or abroad without data, push notifications won't reach
your phone. Microsoft Authenticator still works: it shows a **six-digit code** that changes every
30 seconds and needs no signal at all.

## Steps

1. On the sign-in page, choose **I can't use my Microsoft Authenticator app right now**, or
   **Sign in another way**.
2. Pick **Use a verification code**.
3. Open Authenticator on your phone and tap your Tidewell account. The six-digit code is shown
   under the account name.
4. Type the code before the timer runs out. If it changes while you type, use the new one.

## Good to know

- The code works offline because it's calculated from the phone's clock. If codes keep failing,
  set your phone's date and time to automatic.
- Text message codes need signal, so they won't help in a dead zone.
- Warehouse handheld scanners don't need MFA; they use device sign-in (KB-0057).

## If it doesn't work

If no code is accepted, check the clock first, then call the helpdesk at extension 4357 from a
desk phone. The helpdesk can't read codes for you, but can check whether your registration is
healthy.
