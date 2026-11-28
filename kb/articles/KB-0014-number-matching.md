---
id: KB-0014
title: MFA number matching explained
category: mfa
visible_to: [/all-staff]
---
## Overview

When you sign in, the Tidewell sign-in page shows a **two-digit number**. Your phone shows a
prompt asking you to enter that number. You type the number from the screen into Authenticator to
approve. This is called number matching.

## Why we use it

- It proves you're looking at the sign-in screen yourself, not just tapping a notification.
- It stops MFA fatigue attacks, where an attacker sends prompts until someone taps Approve
  (KB-0012).
- It makes accidental approvals almost impossible.

## Steps

1. Sign in with your email and password as usual.
2. Note the two-digit number on the sign-in page, for example 47.
3. Open the notification on your phone. Authenticator asks you to enter the number.
4. Type 47 and choose **Yes**. You may need to unlock the phone with your face, fingerprint or PIN.

## Common questions

- **No number appears?** Make sure you're signing in on the real Tidewell sign-in page. A page
  that skips the number and asks you to "just approve" is suspicious.
- **The number doesn't match?** Choose **No, it's not me** and report it (KB-0012).
- **No notification at all?** Open Authenticator and pull down to refresh, or use the six-digit
  code instead (KB-0015).
