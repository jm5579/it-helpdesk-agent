---
id: KB-0074
title: Groups you can't request
category: access
visible_to: [/all-staff]
---
## Overview

Some groups can't be requested through the helpdesk bot or the access form. That's deliberate:
they're either managed automatically or carry so much power that a chat request isn't the right
way to grant them.

## Managed automatically

- **All staff** and **department groups** come from your role in the HR system. They change when
  HR records a hire, transfer or departure (KB-0070).
- **IT staff** and **IT approver** roles are assigned by the IT manager when someone joins IT.

If one of these is wrong, ask HR or your manager to correct your record, rather than requesting
the group.

## Privileged groups

**IT administrators** and **global administrators** control the directory, devices and email for
the whole company. Nobody, including IT staff, can request these through the helpdesk. They're
granted only by the IT manager through a separate privileged access process, with a second
approval from security and time limits on use.

## Why this matters

If an attacker took over an account, or tricked the helpdesk bot, the most valuable thing they
could ask for is admin access. Making these groups impossible to request this way removes that
path completely.

## If you think you need one

Talk to the IT manager. If you're in IT and need admin rights for a task, they'll set up
time-limited access for that task.
