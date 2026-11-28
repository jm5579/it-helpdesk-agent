---
id: KB-0082
title: Break-glass account procedure
category: restricted
visible_to: [/roles/it-staff]
---
## Overview

Tidewell keeps two emergency administrator accounts, **bg-admin1** and **bg-admin2**, for the rare
case where normal admin sign-in is broken, for example an MFA outage or a misconfigured access
policy that locks out every administrator. They're excluded from normal sign-in policies, so they
must be used only in a real emergency. This article is for IT staff.

## Where the credentials are

- Each account's password is split into two halves, sealed in separate envelopes.
- Envelope A is in the safe in the IT office; envelope B is in the safe at the Finance office.
- Each account also has a FIDO2 security key, kept with envelope A.

## When you may use one

Only when the IT manager, or the on-call security lead if the IT manager can't be reached,
approves it by phone. Record the approval, the time and the reason in the incident ticket.

## Steps

1. Two people collect both envelopes and the key together. Nobody handles the full password alone.
2. Sign in from an IT workstation in the office, never from home.
3. Fix only what's needed to restore normal admin access.
4. Sign out, and tell the security lead immediately.

## Afterwards

- Every sign-in to a break-glass account triggers an alert to the security team.
- The passwords are changed within **24 hours** and resealed.
- Both accounts are tested every quarter, under the same two-person rule.
