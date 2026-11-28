---
id: KB-0083
title: Reset a user's MFA in the admin console
category: restricted
visible_to: [/roles/it-staff]
---
## Overview

Resetting someone's MFA lets them register a new phone. It's also the most common way attackers
take over accounts through the helpdesk, by pretending to be an employee who lost their phone. So
it requires identity verification and approval by an IT approver. This article is for IT staff.

## Verify identity first

1. Never verify identity using details the caller gives you, such as a phone number or employee ID.
2. Call the employee's **manager** on the number in the directory and confirm the request.
3. If the manager can't be reached, a video call where the employee shows their badge is
   acceptable, with a second IT approver on the call.
4. Record how you verified identity in the ticket.

## Steps

1. Get the reset approved by an IT approver in the IT approvals channel. You can't approve your own
   request.
2. In the identity admin console, open the user, go to **Authentication methods** and delete the
   lost device.
3. Issue a **Temporary Access Pass** valid for **8 hours**, single use.
4. Read the pass to the employee by phone. Never send it by email or chat.
5. Confirm they've registered a new method, then close the ticket.

## Red flags

Stop and escalate to security if the caller pushes for urgency, can't name their manager, asks for
the pass to be sent to a personal email, or the request comes for an executive outside working
hours.
