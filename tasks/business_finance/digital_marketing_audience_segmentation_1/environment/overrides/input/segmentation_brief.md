# Segmentation Brief

## Target Audience

Customers who made 3 or more purchases in the last 90 days but have not opened any email in the past 30 days (email_opens_30d = 0 AND last_email_open_days_ago > 30).

## Purpose

Identify high-transaction but email-disengaged customers for a re-engagement campaign via SMS and push notification channels, since email is clearly not reaching them effectively.

## Activation Channel

SMS (requires sms_opt_in = 1) and Push Notification (requires push_opt_in = 1).

Approved campaign copy:

- SMS: "We miss you! Free shipping on your next order through Sunday. Shop now: [link] Reply STOP to opt out of texts."
- Push Notification: "Still thinking about the offer in our last email? The 15% off code we emailed you expires Sunday. Tap to use it."

## Exclusions

- Exclude customers who have opted out of email (email_opt_out = 1) from any cross-channel messaging that references email content.
- Exclude customers with active support tickets (support_tickets_90d > 0).
