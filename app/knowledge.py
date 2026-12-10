"""Seeded runbook + synthetic tickets. No real customer data anywhere."""
RUNBOOK = [
    ("2FA login loop", "If a user is stuck in a 2FA loop after entering a correct "
     "code: 1) confirm the device clock is synced (TOTP drifts with clock skew), "
     "2) ask them to use a backup code once, 3) reset the TOTP seed only if both "
     "fail. Never reset the password first — it does not fix clock skew."),
    ("Password reset email missing", "Check spam, then confirm the account email "
     "matches the billing email. Resend from the admin panel; the link expires "
     "in 15 minutes. If the mailbox is corporate, ask IT to allowlist noreply@."),
    ("Invoice charge looks wrong", "Pull the invoice by ID, compare plan + "
     "proration lines, and check for a mid-cycle plan change. Refunds under $20 "
     "can be issued by support; larger ones need finance approval."),
    ("SSO / SAML failure", "Check the IdP clock skew and the certificate expiry "
     "date first — expired IdP certificates are the most common cause. Then "
     "verify the ACS URL matches exactly, including trailing slash."),
]

# (ticket_id, user, subject, body, category)
TICKETS = [
    ("T-101", "ana@example.com", "Can't log in — 2FA code keeps failing",
     "I enter the correct 2FA code from my authenticator app and it just loops "
     "back to the code screen. Password works fine.", "login"),
    ("T-102", "ben@example.com", "2FA loop again, different account",
     "Same as my colleague — authenticator code accepted then back to login. "
     "Tried twice, code is definitely right.", "login"),
    ("T-103", "cara@example.com", "Didn't get password reset email",
     "Requested a reset twice, nothing in inbox or spam. Need access today.", "login"),
    ("T-104", "dan@example.com", "Charged twice this month?",
     "Invoice INV-8841 shows two charges for the Pro plan in one month. "
     "Did we upgrade mid-cycle?", "billing"),
    ("T-105", "eli@example.com", "SSO login fails after IdP change",
     "After our IT team changed identity providers, SSO redirects and fails. "
     "Regular login still works.", "login"),
]
