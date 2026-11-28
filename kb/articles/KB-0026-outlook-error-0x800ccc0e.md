---
id: KB-0026
title: Outlook error 0x800CCC0E (can't connect to the server)
category: m365
visible_to: [/all-staff]
---
## Overview

Error 0x800CCC0E means Outlook couldn't reach the mail server. At Tidewell this mostly happens on
a phone or a personal mail app set up with old settings, or on a laptop whose network is blocking
the connection.

## Steps on a laptop

1. Check the internet: open https://portal.tidewell.example in a browser.
2. If you're on a hotel or guest network, sign in to its captive portal first (KB-0024).
3. Restart Outlook.
4. If the error continues, remove and re-add the account: **File**, **Account Settings**, select
   your Tidewell account, **Remove**, then add it again with your work email. Outlook finds the
   right settings automatically.

## Steps on a phone

1. Delete the Tidewell account from the phone's built-in mail app.
2. Install **Microsoft Outlook** from the App Store or Google Play and sign in with your work
   email. Tidewell mail only works in the Outlook app on phones.
3. Approve the MFA prompt and follow the prompt to install Company Portal if asked (KB-0042).

## Why the built-in mail app fails

Tidewell turned off older mail protocols, which some built-in phone mail apps still use. Those
apps then report 0x800CCC0E or "cannot connect to server". The Outlook app uses modern sign-in
with MFA.

## If it doesn't work

Open a ticket with category "m365" with a screenshot of the error.
