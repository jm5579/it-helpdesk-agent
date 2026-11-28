---
id: KB-0040
title: Intune error 0x80180014 when setting up a laptop
category: devices
visible_to: [/all-staff]
---
## Overview

Error 0x80180014 during laptop setup means Intune refused to enroll the device. At Tidewell this
almost always means the laptop was used by someone else before and its old record is still
registered, or it was reset without being released by IT.

## What you can do

1. Note the laptop's serial number. It's on a sticker on the bottom, or in **Settings**,
   **System**, **About**.
2. Open a ticket with category "devices" and include the serial number and the error code.
3. Leave the laptop on the error screen or turn it off. Don't keep retrying; each attempt adds
   noise to the logs.

## What IT does

The helpdesk removes the old device record and checks that the laptop is registered for
Autopilot. This usually takes **less than one business day**. Then you restart the laptop and run
setup again (KB-0039).

## Why you can't fix it yourself

Only IT administrators can delete device records. That's deliberate: if anyone could remove a
device record, a stolen laptop could be re-enrolled by someone else.

## If it doesn't work

If the same error returns after IT has cleared the record, the laptop may need to be re-imaged.
Bring it to the IT desk or ask for a replacement.
