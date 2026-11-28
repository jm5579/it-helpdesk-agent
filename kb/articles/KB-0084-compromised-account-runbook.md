---
id: KB-0084
title: Handle a compromised account
category: restricted
visible_to: [/roles/it-staff]
---
## Overview

Treat any of these as a compromised account until proven otherwise: an employee approved an MFA
prompt they didn't start, entered their password on a phishing page, sees mail rules they didn't
create, or sign-ins appear from an impossible location. Contain first, investigate second. This
article is for IT staff.

## Contain (target: within 15 minutes)

1. **Revoke sessions:** in the identity admin console, choose **Revoke sessions** for the user.
2. **Reset the password** and require a change at next sign-in. Give the temporary password to the
   employee by phone after verifying identity (KB-0083).
3. **Check MFA methods** and remove any the employee doesn't recognise.
4. **Disable inbox rules and forwarding** the employee didn't create.
5. If malware is suspected, **isolate the device** from the Defender console.

## Investigate

- Review sign-in logs for the past **30 days**: locations, devices and apps.
- Search the mailbox audit log for mail read, sent or deleted by the attacker.
- Check whether the account sent phishing to other employees or to carriers and customers.

## Notify

- Open a security incident ticket and assign it to the security lead.
- If customer or employee data may have been exposed, Legal must be told within **24 hours**.
- Send the employee the standard guidance and tell them how to spot follow-up attempts.

## Close

Close the incident only after the security lead confirms containment and the employee has signed
in successfully with a new password and MFA.
