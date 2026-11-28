---
id: KB-0010
title: Move Microsoft Authenticator to a new phone
category: mfa
visible_to: [/all-staff]
---
## Overview

Getting a new phone? Move Authenticator **before** you wipe or trade in the old one. If the old
phone is already gone, you'll need an IT-approved MFA re-registration, which takes longer.

## Steps while you still have the old phone

1. On the new phone, install Microsoft Authenticator.
2. On your laptop, go to https://portal.tidewell.example/security-info.
3. Choose **Add sign-in method**, pick **Microsoft Authenticator** and scan the QR code with the
   **new** phone.
4. Approve the test prompt on the new phone.
5. Back on the security-info page, delete the entry for the old phone.
6. Make the new phone your default method.

App backup on iPhone or Android can restore the account list, but work accounts still need you to
sign in again on the new phone, so follow the steps above anyway.

## If the old phone is lost or broken

You can't add a new method without signing in, and you can't sign in without MFA. In that case:

1. Call the helpdesk at extension 4357, or ask the helpdesk bot for an MFA re-registration.
2. Re-registration needs **approval from IT**, because it's a common way attackers take over
   accounts. IT confirms your identity with your manager by phone.
3. Once approved, IT issues a Temporary Access Pass so you can register the new phone
   (KB-0011).

## If it doesn't work

If prompts still go to the old phone, remove it from the security-info page and sign out of all
sessions there.
